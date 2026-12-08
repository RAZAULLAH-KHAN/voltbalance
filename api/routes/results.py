"""Aggregated results: compare, ablation, overview, history and CSV export."""

from __future__ import annotations

import io

import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from voltbalance.reporting.tables import ablation_table, compare_records, paired_co2, runs_df
from voltbalance.storage import db

from .core import _clean

router = APIRouter()


def _insight(recs: list[dict]) -> list[str]:
    """Auto-generated insight sentences — computed from the data, never hard-coded (05 §4.5)."""
    out = []
    by = {(r["power_condition"], r["scheduler"]): r for r in recs}
    for cond in ("normal", "reduced"):
        vb, fifo = by.get((cond, "voltbalance")), by.get((cond, "fifo"))
        if not vb or not fifo:
            continue
        base = [r for (c, s), r in by.items() if c == cond and s != "voltbalance"]
        best = min(base, key=lambda r: r["co2_kg_mean"])
        d_fifo = 100 * (vb["co2_kg_mean"] - fifo["co2_kg_mean"]) / fifo["co2_kg_mean"]
        d_best = 100 * (vb["co2_kg_mean"] - best["co2_kg_mean"]) / best["co2_kg_mean"]
        out.append(
            f"On the {cond} condition, VoltBalance emitted {abs(d_fifo):.1f}% {'less' if d_fifo < 0 else 'more'} CO₂ "
            f"than FIFO and {abs(d_best):.1f}% {'less' if d_best < 0 else 'more'} than the best baseline "
            f"({best['scheduler'].upper()}), with {vb['breach_slots_mean']:.1f} breach slots, "
            f"{vb['jobs_on_time_mean']:.1f}/8 jobs on time and {vb['urgent_service_pct_mean']:.1f}% urgent service; "
            f"FIFO breached the limit in {fifo['breach_slots_mean']:.1f} slots on average.")
    return out


@router.get("/compare/{batch_id}")
def compare(batch_id: str):
    b = db.latest_batch("grid") if batch_id == "latest" else db.get_batch(batch_id)
    if not b:
        raise HTTPException(404, "batch not found")
    df = runs_df(b["runs"])
    if df.empty:
        return {"batch": {k: v for k, v in b.items() if k != "runs"}, "rows": [], "per_seed": [], "insights": []}
    recs = compare_records(df)
    pc = paired_co2(df)
    per_seed = df[["scheduler", "power_condition", "seed", "co2_kg", "energy_per_wu", "jobs_on_time",
                   "urgent_service_pct", "breach_slots", "runtime_s", "id"]].astype({"scheduler": str,
                                                                                    "power_condition": str})
    return _clean({"batch": {k: v for k, v in b.items() if k != "runs"}, "rows": recs,
                   "per_seed": per_seed.to_dict(orient="records"), "paired": pc.to_dict(orient="records"),
                   "insights": _insight(recs)})


@router.get("/ablation/{batch_id}")
def ablation(batch_id: str):
    b = db.latest_batch("ablation") if batch_id == "latest" else db.get_batch(batch_id)
    if not b:
        raise HTTPException(404, "batch not found")
    df = runs_df(b["runs"])
    at = ablation_table(df) if not df.empty else pd.DataFrame()
    return _clean({"batch": {k: v for k, v in b.items() if k != "runs"}, "rows": at.to_dict(orient="records")})


@router.get("/overview")
def overview():
    grid = db.latest_batch("grid")
    main = [b for b in db.list_benchmarks() if b["status"] == "done" and b["mode"] == "dynamic"
            and b["task_order"] == "given"]
    bm = db.get_benchmark(main[0]["id"]) if main else db.latest_benchmark()
    out: dict = {"grid": None, "benchmark": None}
    if grid:
        df = runs_df(grid["runs"])
        if not df.empty:
            recs = compare_records(df)
            out["grid"] = {"id": grid["id"], "created_at": grid["created_at"], "rows": recs,
                           "insights": _insight(recs)}
    if bm and bm.get("summary"):
        best = max(bm["summary"], key=lambda r: r["speedup"])
        out["benchmark"] = {"id": bm["id"], "summary": bm["summary"], "best": best, "machine": bm["machine"],
                            "verify": bm["verify_status"]}
    return _clean(out)


@router.get("/history")
def history():
    return _clean({"batches": db.list_batches(), "benchmarks": db.list_benchmarks(),
                   "runs": db.list_runs(limit=500)})


@router.get("/export/{name}")
def export(name: str, table: str = "runs"):
    """CSV export (FR-REP-01): table = runs | compare | benchmark | ablation."""
    bid = name[:-4] if name.endswith(".csv") else name
    if table == "benchmark":
        bm = db.get_benchmark(bid)
        if not bm:
            raise HTTPException(404, "benchmark not found")
        df = pd.DataFrame(bm.get("summary") or [])
        trials = pd.DataFrame(bm["trials"])
        df = pd.concat([df.assign(section="summary"), trials.assign(section="trial")], ignore_index=True)
    else:
        b = db.get_batch(bid)
        if not b:
            raise HTTPException(404, "batch not found")
        rdf = runs_df(b["runs"])
        if table == "compare":
            df = pd.DataFrame(compare_records(rdf))
        elif table == "ablation":
            df = ablation_table(rdf)
        else:
            df = rdf
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return StreamingResponse(iter(["﻿" + buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{bid}_{table}.csv"'})
