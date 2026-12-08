"""System, config, scenario, runs, batches, benchmarks and live progress (SSE) endpoints."""

from __future__ import annotations

import asyncio
import json
import math
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from voltbalance.config import PACKAGE_ROOT, config_from_yaml_text
from voltbalance.runner.grid import build_ablation_grid, build_grid, grid_hash
from voltbalance.runner.machine import machine_info, oversubscription_warning
from voltbalance.runner.spec import RunSpec
from voltbalance.scenario import scenario_payload
from voltbalance.storage import db
from voltbalance.storage.files import load_sidecar, load_timeseries

from ..deps import load_preset, mode, preset_path, require_experimenter, with_overrides
from ..jobs import MANAGER, RunnerBusy, batch_job, benchmark_job, single_run_job

router = APIRouter()
_MACHINE: dict | None = None


def _clean(o):
    """Make floats JSON-safe (NaN/inf → None)."""
    if isinstance(o, float):
        return None if (math.isnan(o) or math.isinf(o)) else o
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_clean(v) for v in o]
    return o


# ----------------------------------------------------------------------------- system & config
@router.get("/system")
def system():
    global _MACHINE
    _MACHINE = _MACHINE or machine_info()
    cur = MANAGER.current
    return {"mode": mode(), "machine": _MACHINE, "busy": MANAGER.busy,
            "current_job": cur.public() if cur else None, "app": "VoltBalance", "version": "1.0.0"}


@router.get("/jobs/current")
def current_job():
    cur = MANAGER.current
    return cur.public() if cur else None


@router.get("/config")
def get_config(preset: str | None = None):
    cfg = load_preset(preset)
    return {"preset": preset or "default", "config": cfg.to_dict(), "config_hash": cfg.config_hash(),
            "yaml": (PACKAGE_ROOT / preset_path(preset)).read_text(encoding="utf-8")}


@router.get("/config/presets")
def presets():
    files = sorted(p.stem for p in (PACKAGE_ROOT / "config" / "presets").glob("*.yaml"))
    return {"presets": ["default"] + files, "saved": db.list_presets()}


class PresetIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    yaml: str


@router.post("/config/presets", dependencies=[Depends(require_experimenter)])
def save_preset(body: PresetIn):
    try:
        cfg = config_from_yaml_text(body.yaml)
    except Exception as exc:
        raise HTTPException(422, f"invalid config: {exc}") from exc
    rec = db.save_preset(body.name, body.yaml, cfg.config_hash())
    if rec["id"] in ("default",):
        raise HTTPException(422, "name 'default' is reserved")
    (PACKAGE_ROOT / "config" / "presets" / f"{rec['id']}.yaml").write_text(body.yaml, encoding="utf-8")
    return rec


@router.get("/scenario")
def scenario(condition: Literal["normal", "reduced"] = "reduced", seed: int = Query(1, ge=1, le=1000),
             preset: str | None = None):
    return scenario_payload(load_preset(preset), condition, seed)


# ----------------------------------------------------------------------------- runs
class RunIn(BaseModel):
    scheduler: Literal["fifo", "reactive", "cadf", "voltbalance"] = "voltbalance"
    power_condition: Literal["normal", "reduced"] = "reduced"
    seed: int = Field(1, ge=1, le=1000)
    ablation: Literal["full", "no_power_levels", "no_carbon", "no_lookahead", "no_pausing"] = "full"
    highs_threads: int = Field(1, ge=1, le=16)
    preset: str | None = None
    horizon_slots: int | None = Field(None, ge=1, le=16)
    time_limit_s: float | None = Field(None, ge=1, le=120)
    mip_rel_gap: float | None = Field(None, ge=0.0001, le=0.5)


@router.post("/runs", dependencies=[Depends(require_experimenter)])
def start_run(body: RunIn):
    path = with_overrides(body.preset, {"voltbalance.horizon_slots": body.horizon_slots,
                                        "solver.time_limit_s": body.time_limit_s,
                                        "solver.mip_rel_gap": body.mip_rel_gap})
    spec = RunSpec(body.scheduler, body.power_condition, body.seed, body.ablation, config_path=path,
                   highs_threads=body.highs_threads)
    jid = db.new_id("r-")
    spec = RunSpec(**{**spec.__dict__, "batch_id": jid})
    try:
        MANAGER.start(jid, "single", single_run_job(spec), total=1, use_events_queue=True,
                      detail={"run_key": spec.run_key})
    except RunnerBusy as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"job_id": jid, "batch_id": jid, "run_id": f"{jid}:{spec.run_key}"}


@router.get("/runs")
def list_runs(scheduler: str | None = None, condition: str | None = None, seed: int | None = None,
              batch: str | None = None, status: str | None = None, kind: str | None = None, limit: int = 300):
    return _clean(db.list_runs(scheduler=scheduler, power_condition=condition, seed=seed, batch_id=batch,
                               status=status, kind=kind, limit=limit))


@router.get("/runs/{run_id:path}/timeseries")
def run_timeseries(run_id: str):
    r = db.get_run(run_id)
    if not r:
        raise HTTPException(404, "run not found")
    if not r["timeseries_path"]:
        raise HTTPException(404, "no time series stored for this run (benchmark trials skip them)")
    df = load_timeseries(r["timeseries_path"]).fillna(0)
    return _clean(df.to_dict(orient="records"))


@router.get("/runs/{run_id:path}")
def get_run(run_id: str):
    r = db.get_run(run_id)
    if not r:
        raise HTTPException(404, "run not found")
    side = load_sidecar(r["timeseries_path"]) if r["timeseries_path"] else {}
    return _clean({**r, "jobs": side.get("jobs", []), "solver_log": side.get("solver_log", []),
                   "spec": side.get("spec")})


@router.delete("/runs/{run_id:path}", status_code=204, dependencies=[Depends(require_experimenter)])
def delete_run(run_id: str):
    if not db.delete_run(run_id):
        raise HTTPException(404, "run not found")


# ----------------------------------------------------------------------------- batches
class BatchIn(BaseModel):
    kind: Literal["grid", "ablation"] = "grid"
    workers: int = Field(4, ge=1, le=64)
    mode: Literal["dynamic", "static"] = "dynamic"
    order: Literal["given", "longest_first"] = "given"
    preset: str | None = None


@router.post("/batches", dependencies=[Depends(require_experimenter)])
def start_batch(body: BatchIn):
    path = preset_path(body.preset)
    cfg = load_preset(body.preset)
    specs = (build_grid(cfg, config_path=path) if body.kind == "grid"
             else build_ablation_grid(cfg, config_path=path))
    jid = db.new_id("b-")
    try:
        MANAGER.start(jid, body.kind, batch_job(body.kind, specs, body.workers, body.mode, body.order),
                      total=len(specs), use_events_queue=True,
                      detail={"workers": body.workers, "mode": body.mode, "order": body.order,
                              "grid_hash": grid_hash(specs)})
    except RunnerBusy as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"batch_id": jid, "job_id": jid, "n_tasks": len(specs)}


@router.get("/batches")
def list_batches(kind: str | None = None):
    return _clean(db.list_batches(kind))


@router.get("/batches/{bid}")
def get_batch(bid: str):
    b = db.get_batch(bid)
    job = MANAGER.get(bid)
    if not b and not job:
        raise HTTPException(404, "batch not found")
    return _clean({**(b or {"id": bid, "runs": []}), "job": job.public() if job else None})


@router.post("/batches/{bid}/cancel", dependencies=[Depends(require_experimenter)])
def cancel_batch(bid: str):
    job = MANAGER.get(bid)
    if not job:
        raise HTTPException(404, "no running job with this id")
    job.cancel.set()
    job.emit({"type": "cancel_requested"})
    return job.public()


@router.delete("/batches/{bid}", status_code=204, dependencies=[Depends(require_experimenter)])
def delete_batch(bid: str):
    if MANAGER.busy and MANAGER.current and MANAGER.current.id == bid:
        raise HTTPException(409, "batch is running")
    if not db.delete_batch(bid):
        raise HTTPException(404, "batch not found")


async def _sse(job_id: str, start: int = 0):
    i = start
    while True:
        job = MANAGER.get(job_id)
        if job is None:
            yield f"data: {json.dumps({'type': 'unknown_job'})}\n\n"
            return
        while i < len(job.events):
            yield f"data: {json.dumps(_clean(job.events[i]), default=str)}\n\n"
            i += 1
        if job.status != "running" and i >= len(job.events):
            return
        yield ": keep-alive\n\n"
        await asyncio.sleep(0.4)


@router.get("/batches/{bid}/events")
async def batch_events(bid: str, start: int = 0):
    """Server-Sent Events stream: task_started / task_done / batch_done (FR-WEB-10)."""
    return StreamingResponse(_sse(bid, start), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/jobs/{jid}/events")
async def job_events(jid: str, start: int = 0):
    return await batch_events(jid, start)


@router.get("/jobs/{jid}")
def job_status(jid: str, since: int = 0):
    job = MANAGER.get(jid)
    if not job:
        raise HTTPException(404, "job not found")
    return _clean({**job.public(), "events": job.events[since:]})


# ----------------------------------------------------------------------------- benchmarks
class BenchIn(BaseModel):
    workers: list[int] = [1, 2, 4, 8]
    reps: int = Field(3, ge=1, le=10)
    mode: Literal["dynamic", "static"] = "dynamic"
    order: Literal["given", "longest_first"] = "given"
    preset: str | None = "deterministic"


@router.post("/benchmarks", dependencies=[Depends(require_experimenter)])
def start_benchmark(body: BenchIn):
    ws = sorted({w for w in body.workers if 1 <= w <= 64})
    if 1 not in ws:
        ws = [1] + ws
    path = preset_path(body.preset)
    specs = build_grid(load_preset(body.preset), config_path=path)
    jid = db.new_id("bm-")
    try:
        MANAGER.start(jid, "benchmark", benchmark_job(specs, ws, body.reps, body.mode, body.order),
                      total=len(specs) * (len(ws) * body.reps + 1), use_events_queue=True,
                      detail={"workers": ws, "reps": body.reps, "mode": body.mode, "order": body.order,
                              "warnings": [w for w in (oversubscription_warning(p) for p in ws) if w]})
    except RunnerBusy as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"benchmark_id": jid, "job_id": jid}


@router.get("/benchmarks")
def list_benchmarks():
    return _clean(db.list_benchmarks())


@router.get("/benchmarks/{bid}")
def get_benchmark(bid: str):
    b = db.get_benchmark(bid)
    job = MANAGER.get(bid)
    if not b and not job:
        raise HTTPException(404, "benchmark not found")
    out = {**(b or {"id": bid, "trials": []}), "job": job.public() if job else None}
    if b and b.get("machine"):
        out["warnings"] = [w for w in (oversubscription_warning(p, b["machine"])
                                       for p in (b.get("workers_list") or [])) if w]
    if b and b.get("reference_batch_id"):
        ref = db.get_batch(b["reference_batch_id"])
        if ref:
            out["reference"] = {"id": ref["id"], "wall_time_s": ref["wall_time_s"],
                                "timing_sensitive": [r["run_key"] for r in ref["runs"] if r["solver_timeouts"]]}
    return _clean(out)


@router.get("/benchmarks/{bid}/gantt")
def benchmark_gantt(bid: str, workers: int = 4, rep: int = 1):
    b = db.get_benchmark(bid)
    if not b:
        raise HTTPException(404, "benchmark not found")
    for t in b["trials"]:
        if t["workers"] == workers and t["rep"] == rep:
            batch = db.get_batch(t["batch_id"])
            bars = [{"worker_pid": r["worker_pid"], "run_key": r["run_key"], "scheduler": r["scheduler"],
                     "start": r["t_start"], "end": r["t_end"]} for r in batch["runs"]]
            return _clean({"workers": workers, "rep": rep, "wall_time_s": t["wall_time_s"], "bars": bars,
                           "imbalance_ratio": t["imbalance_ratio"], "verify": t["verify_status"]})
    raise HTTPException(404, "no such trial")
