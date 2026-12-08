"""`vb report`: build all figures, CSV tables and the Markdown summary from stored batches (FR-REP-01…03)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ..config import PACKAGE_ROOT, load_config
from ..scenario import scenario_payload
from ..storage import db
from ..storage.files import load_sidecar, load_timeseries
from . import figures as F
from .tables import (
    ablation_table,
    benchmark_markdown,
    compare_table,
    export_csv,
    paired_co2,
    runs_df,
    table1_markdown,
)


def _ts_for(batch: dict, condition: str, seed: int) -> tuple[dict, dict]:
    ts, side = {}, {}
    for r in batch["runs"]:
        if r["power_condition"] == condition and r["seed"] == seed and r["ablation"] == "full" and r["timeseries_path"]:
            if Path(r["timeseries_path"]).exists():
                ts[r["scheduler"]] = load_timeseries(r["timeseries_path"])
                side[r["scheduler"]] = load_sidecar(r["timeseries_path"])
    return ts, side


def _gantt_panel(bm: dict, workers: int, rep: int = 1, label: str | None = None):
    for t in bm["trials"]:
        if t["workers"] == workers and t["rep"] == rep:
            b = db.get_batch(t["batch_id"])
            return (label or f"p = {workers} workers ({bm['mode']} queue, rep {rep})", b["runs"], t["wall_time_s"])
    return None


def build_report(grid_id: str | None = None, bench_id: str | None = None, abl_id: str | None = None,
                 extra_bench: dict[str, str] | None = None, out_dir: str | Path | None = None,
                 seed: int = 1) -> dict:
    out = Path(out_dir) if out_dir else PACKAGE_ROOT / "reports"
    figs = out / "figures"
    tabs = out / "tables"
    figs.mkdir(parents=True, exist_ok=True)
    tabs.mkdir(parents=True, exist_ok=True)
    made: dict = {"figures": [], "tables": []}
    md = ["# VoltBalance — results summary", ""]

    cfg = load_config()
    made["figures"].append(str(F.fig_scenario(scenario_payload(cfg, "reduced", seed), figs)))

    grid = db.get_batch(grid_id) if grid_id else db.latest_batch("grid")
    if grid:
        df = runs_df(grid["runs"])
        export_csv(df, tabs / "runs_grid.csv")
        export_csv(compare_table(df), tabs / "table1_compare.csv")
        pc = paired_co2(df)
        export_csv(pc, tabs / "paired_co2.csv")
        made["tables"] += ["runs_grid.csv", "table1_compare.csv", "paired_co2.csv"]
        md += [f"## Table 1 — Scheduler comparison (batch `{grid['id']}`, {len(df)} runs)", "", table1_markdown(df), ""]
        if not pc.empty:
            md += ["### Per-seed paired CO₂ change, VoltBalance vs best baseline", "",
                   pc.round(3).to_markdown(index=False), ""]
        ts, side = _ts_for(grid, "reduced", seed)
        if ts:
            made["figures"] += [str(F.fig_power_vs_limit(ts, figs, "reduced", seed)),
                                str(F.fig_carbon_co2(ts, figs, "reduced", seed)),
                                str(F.fig_allocation(ts, figs, "reduced", seed))]
            if "voltbalance" in ts:
                made["figures"].append(str(F.fig_job_gantt(ts["voltbalance"], side["voltbalance"]["jobs"], figs,
                                                           "voltbalance", "reduced", seed)))
            if "cadf" in ts:
                made["figures"].append(str(F.fig_job_gantt(ts["cadf"], side["cadf"]["jobs"], figs, "cadf", "reduced",
                                                           seed, name="fig05b_job_gantt_cadf.png")))
        made["figures"] += [str(F.fig_co2_energy_bars(df, figs)), str(F.fig_service_bars(df, figs))]

    bm = db.get_benchmark(bench_id) if bench_id else db.latest_benchmark()
    if bm and bm.get("summary"):
        summ = bm["summary"]
        extra = {}
        for name, bid in (extra_bench or {}).items():
            eb = db.get_benchmark(bid)
            if eb and eb.get("summary"):
                extra[name] = eb["summary"]
        export_csv(pd.DataFrame(summ), tabs / "table2_benchmark.csv")
        export_csv(pd.DataFrame(bm["trials"]), tabs / "benchmark_trials.csv")
        made["tables"] += ["table2_benchmark.csv", "benchmark_trials.csv"]
        m = bm["machine"]
        md += [f"## Table 2 — Parallel runner (benchmark `{bm['id']}`, mode {bm['mode']}, order {bm['task_order']})",
               "", benchmark_markdown(summ, bm.get("serial_wall_s")), "",
               f"Machine: {m['cpu_model']}, {m['physical_cores']} physical / {m['logical_cores']} logical cores, "
               f"{m['ram_gb']} GB RAM, {m['os']}, Python {m['python_version']}, highspy {m['versions']['highspy']}.", ""]
        for name, s in extra.items():
            md += [f"### Variant: {name}", "", benchmark_markdown(s), ""]
        made["figures"] += [str(F.fig_speedup(summ, figs, m, extra)), str(F.fig_efficiency(summ, figs, m))]
        panels = [p for p in (_gantt_panel(bm, 4), _gantt_panel(bm, 8)) if p]
        sb = db.get_benchmark(extra_bench["static"]) if extra_bench and "static" in extra_bench else None
        if sb:
            panels += [p for p in (_gantt_panel(sb, 4, label="p = 4 workers (static blocks, rep 1)"),
                                   _gantt_panel(sb, 8, label="p = 8 workers (static blocks, rep 1)")) if p]
        if panels:
            made["figures"].append(str(F.fig_worker_gantt(panels, figs)))

    abl = db.get_batch(abl_id) if abl_id else db.latest_batch("ablation")
    if abl:
        adf = runs_df(abl["runs"])
        at = ablation_table(adf)
        export_csv(at, tabs / "table3_ablation.csv")
        made["tables"].append("table3_ablation.csv")
        md += [f"## Table 3 — Ablation (batch `{abl['id']}`)", "",
               at[["condition", "label", "co2_kg", "d_co2_kg_pct", "energy_kwh", "d_energy_kwh_pct", "jobs_on_time",
                   "urgent_service_pct", "breach_slots", "restarts"]].round(3).to_markdown(index=False), ""]
        made["figures"].append(str(F.fig_ablation(at, figs)))

    hpath = PACKAGE_ROOT / "results" / "highs_threads.json"
    if hpath.exists():
        rows = json.loads(hpath.read_text(encoding="utf-8"))
        made["figures"].append(str(F.fig_highs_threads(rows, figs)))
        md += ["## Table 5 — HiGHS thread study", "", pd.DataFrame(rows).round(3).to_markdown(index=False), ""]

    summary_path = out / f"summary_{(grid or {}).get('id', 'latest')}.md"
    summary_path.write_text("\n".join(md), encoding="utf-8")
    made["summary"] = str(summary_path)
    return made
