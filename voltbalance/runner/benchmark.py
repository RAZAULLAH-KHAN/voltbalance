"""Coordinator: batches, the speedup benchmark and load-balance analysis (FR-PAR-07…11, docs 04 §5.4–5.6).

Benchmark protocol (docs 04 §5.4):
  1. record machine info   2. warm-up mini batch (discarded)   3. serial reference run of the 40-run grid
  4. for rep = 1..R run p in the order 1,2,4,8 (rep 1), 8,4,2,1 (rep 2), 1,2,4,8 (rep 3) …
  5. verify every trial against the serial reference
  6. per p: mean/std T(p), S(p) = T̄(1)/T̄(p), E(p) = S(p)/p, Karp–Flatt e(p), imbalance ratio
"""

from __future__ import annotations

import statistics
import threading
from collections.abc import Callable
from dataclasses import replace

from ..storage import db
from .grid import build_mini_grid, grid_hash, with_batch
from .machine import git_commit, library_versions, machine_info, oversubscription_warning
from .pool import BatchResult, run_batch, run_serial
from .spec import RunSpec, RunSummary
from .verify import verify

ProgressFn = Callable[[dict], None]


# --------------------------------------------------------------------------- load balance
def load_balance(results: list[RunSummary], wall: float, workers: int) -> dict:
    """busy_w = Σ task durations on worker w; idle_w = T(p) − busy_w; imbalance = max busy / mean busy."""
    busy: dict[int, float] = {}
    for r in results:
        busy[r.worker_pid] = busy.get(r.worker_pid, 0.0) + max(0.0, r.t_end - r.t_start)
    vals = sorted(busy.values(), reverse=True) + [0.0] * max(0, workers - len(busy))
    vals = vals[:max(workers, len(busy))]
    mean = sum(vals) / len(vals) if vals else 0.0
    return {
        "busy_time_s": sum(vals),
        "max_worker_busy_s": max(vals) if vals else 0.0,
        "imbalance_ratio": (max(vals) / mean) if mean > 0 else 1.0,
        "per_worker": [{"worker_pid": pid, "busy_s": b, "idle_s": max(0.0, wall - b)} for pid, b in busy.items()],
    }


def karp_flatt(speedup: float, p: int) -> float | None:
    """Experimentally determined serial fraction e(p) = (1/S − 1/p) / (1 − 1/p), for p > 1."""
    if p <= 1 or speedup <= 0:
        return None
    return (1.0 / speedup - 1.0 / p) / (1.0 - 1.0 / p)


STALL_FACTOR = 3.0


def trial_stalled(runs: list, reference: list, factor: float = STALL_FACTOR) -> bool:
    """Stall rule (documented): a trial is timing-contaminated when any experiment took more than `factor` × its
    own run time in the serial reference AND more than 5 s longer — i.e. the process was frozen/starved by
    something outside the benchmark (OS, other apps, VM). Results are unaffected (verify still applies)."""
    ref = {r.run_key if hasattr(r, "run_key") else r["run_key"]: (r.runtime_s if hasattr(r, "runtime_s")
                                                                    else r["runtime_s"]) for r in reference}
    for r in runs:
        key = r.run_key if hasattr(r, "run_key") else r["run_key"]
        rt = r.runtime_s if hasattr(r, "runtime_s") else r["runtime_s"]
        base = ref.get(key)
        if base is not None and rt > factor * base and rt - base > 5.0:
            return True
    return False


def summarize_trials(trials: list[dict], serial_wall: float | None = None) -> list[dict]:
    """Per p: statistics over the clean (non-stalled) trials; raw mean over all trials is kept as `mean_all_s`."""
    by_p: dict[int, list[dict]] = {}
    for t in trials:
        by_p.setdefault(t["workers"], []).append(t)
    if 1 not in by_p:
        return []

    def clean(ts):
        c = [t for t in ts if not t.get("stalled")]
        return c or ts

    t1 = statistics.mean(t["wall_time_s"] for t in clean(by_p[1]))
    out = []
    for p in sorted(by_p):
        ok = clean(by_p[p])
        walls = [t["wall_time_s"] for t in ok]
        mean = statistics.mean(walls)
        s = t1 / mean
        out.append({
            "workers": p, "reps": len(walls), "mean_s": mean,
            "std_s": statistics.stdev(walls) if len(walls) > 1 else 0.0,
            "min_s": min(walls), "max_s": max(walls),
            "speedup": s, "efficiency": s / p, "karp_flatt": karp_flatt(s, p),
            "speedup_vs_serial": (serial_wall / mean) if serial_wall else None,
            "imbalance": statistics.mean(t["imbalance_ratio"] for t in ok),
            "verify": "pass" if all(t["verify_status"] == "pass" for t in by_p[p]) else "fail",
            "n_trials": len(by_p[p]), "n_stalled": len(by_p[p]) - len(ok),
            "mean_all_s": statistics.mean(t["wall_time_s"] for t in by_p[p]),
        })
    return out


# --------------------------------------------------------------------------- batches
def run_and_store(kind: str, specs: list[RunSpec], workers: int, mode: str = "dynamic", order: str = "given",
                  backend: str = "pool", progress: ProgressFn | None = None,
                  cancel: threading.Event | None = None, events_queue=None, reference: list[RunSummary] | None = None,
                  benchmark_id: str | None = None, store: bool = True, batch_id: str | None = None,
                  config_id: str = "default") -> tuple[str, BatchResult, dict]:
    """Run one batch, store batch + runs in SQLite, verify against `reference` (or a stored 1-worker batch)."""
    minfo = machine_info()
    bid = batch_id or db.new_id("b-")
    specs = with_batch(specs, bid)
    gh = grid_hash(specs)
    if store:
        mid = db.save_machine(minfo)
        db.create_batch(kind, workers=workers, mode=("serial" if backend == "serial" else mode), order=order,
                        backend=backend, grid_hash=gh, n_tasks=len(specs), machine_id=mid, git_commit=git_commit(),
                        versions=library_versions(), benchmark_id=benchmark_id, batch_id=bid, config_id=config_id)
    try:
        res = run_batch(specs, workers, mode=mode, order=order, backend=backend, progress=progress, cancel=cancel,
                        **({"events_queue": events_queue} if backend == "pool" else {}))
    except Exception as exc:
        if store:
            db.finish_batch(bid, status="failed", wall_time_s=None, error=repr(exc))
        raise
    if reference is None and store and kind in ("grid", "ablation"):
        reference = _stored_reference(kind, gh, exclude=bid)
    ver = verify(res.results, reference) if reference else {"status": "n/a"}
    if store:
        db.save_runs(bid, res.results)
        status = "cancelled" if res.cancelled else ("failed" if any(r.status != "done" for r in res.results)
                                                     else "done")
        db.finish_batch(bid, status=status, wall_time_s=res.wall_time_s, verify=ver)
    return bid, res, ver


def _stored_reference(kind: str, gh: str, exclude: str) -> list[RunSummary] | None:
    """Most recent completed serial / 1-worker batch with the same grid hash (correctness reference)."""
    for b in db.list_batches(kind):
        if b["id"] != exclude and b["grid_hash"] == gh and b["status"] == "done" and b["workers"] == 1:
            full = db.get_batch(b["id"])
            return [RunSummary.from_dict(r) for r in full["runs"]]
    return None


# --------------------------------------------------------------------------- benchmark
def alternating_orders(workers_list: list[int], reps: int) -> list[tuple[int, int]]:
    seq = []
    for rep in range(1, reps + 1):
        ws = list(workers_list) if rep % 2 == 1 else list(reversed(workers_list))
        seq += [(w, rep) for w in ws]
    return seq


def run_benchmark(specs: list[RunSpec], workers_list: list[int], reps: int = 3, mode: str = "dynamic",
                  order: str = "given", warmup: bool = True, progress: ProgressFn | None = None,
                  cancel: threading.Event | None = None, events_queue=None, note: str = "",
                  benchmark_id: str | None = None, write_timeseries: bool = False) -> dict:
    """Run the full speedup benchmark and store everything (benchmark + trials + batches + runs)."""
    specs = [replace(s, write_timeseries=write_timeseries) for s in specs]
    minfo = machine_info()
    mid = db.save_machine(minfo)
    gh = grid_hash(specs)
    bm = db.create_benchmark(grid_hash=gh, mode=mode, order=order, reps=reps, workers_list=list(workers_list),
                             machine_id=mid, machine=minfo, git_commit=git_commit(), versions=library_versions(),
                             note=note, benchmark_id=benchmark_id)
    emit = progress or (lambda e: None)
    emit({"type": "benchmark_started", "benchmark_id": bm, "machine": minfo,
          "warnings": [w for w in (oversubscription_warning(p, minfo) for p in workers_list) if w]})
    try:
        if warmup:
            emit({"type": "phase", "phase": "warm-up"})
            run_serial(build_mini_grid(2, write_timeseries=False))
        emit({"type": "phase", "phase": "serial reference"})
        ref_id, ref, _ = run_and_store("bench_ref", specs, 1, backend="serial", benchmark_id=bm, cancel=cancel,
                                       progress=lambda e: emit({**e, "trial": "serial"}))
        db.update_benchmark(bm, reference_batch_id=ref_id, serial_wall_s=ref.wall_time_s)
        trials: list[dict] = []
        plan = alternating_orders(workers_list, reps)
        for i, (p, rep) in enumerate(plan, start=1):
            if cancel is not None and cancel.is_set():
                break
            emit({"type": "trial_started", "trial": i, "n_trials": len(plan), "workers": p, "rep": rep})
            tid, res, ver = run_and_store(
                "bench_trial", specs, p, mode=mode, order=order, benchmark_id=bm, cancel=cancel,
                events_queue=events_queue, reference=ref.results,
                progress=lambda e, p=p, rep=rep, i=i: emit({**e, "trial": i, "workers": p, "rep": rep}))
            lb = load_balance(res.results, res.wall_time_s, p)
            trial = {"workers": p, "rep": rep, "batch_id": tid, "wall_time_s": res.wall_time_s,
                     "busy_time_s": lb["busy_time_s"], "max_worker_busy_s": lb["max_worker_busy_s"],
                     "imbalance_ratio": lb["imbalance_ratio"], "verify_status": ver["status"], "mode": mode,
                     "order": order, "stalled": int(trial_stalled(res.results, ref.results))}
            db.save_trial(bm, trial)
            trials.append(trial)
            emit({"type": "trial_done", **trial})
        summary = summarize_trials(trials, ref.wall_time_s)
        all_pass = all(t["verify_status"] == "pass" for t in trials) and bool(trials)
        status = "cancelled" if (cancel is not None and cancel.is_set()) else "done"
        db.update_benchmark(bm, summary=summary, status=status, verify_status="pass" if all_pass else "fail",
                            finished_at=db.now())
        emit({"type": "benchmark_done", "benchmark_id": bm, "summary": summary})
        return {"benchmark_id": bm, "summary": summary, "trials": trials, "serial_wall_s": ref.wall_time_s,
                "machine": minfo, "verify": "pass" if all_pass else "fail"}
    except Exception as exc:
        db.update_benchmark(bm, status="failed", note=f"{note} error: {exc!r}")
        raise


def restat_benchmark(bm_id: str) -> list[dict]:
    """Recompute stall flags and the summary of a stored benchmark from its stored runs."""
    bm = db.get_benchmark(bm_id)
    ref = db.get_batch(bm["reference_batch_id"])["runs"]
    trials = []
    for t in bm["trials"]:
        runs = db.get_batch(t["batch_id"])["runs"]
        t = {**t, "stalled": int(trial_stalled(runs, ref))}
        db.set_trial_stalled(bm_id, t["batch_id"], t["stalled"])
        trials.append(t)
    summary = summarize_trials(trials, bm.get("serial_wall_s"))
    all_pass = all(t["verify_status"] == "pass" for t in trials)
    db.update_benchmark(bm_id, summary=summary, verify_status="pass" if all_pass else "fail")
    return summary


def extend_benchmark(bm_id: str, workers_list: list[int], rep: int, progress: ProgressFn | None = None) -> list[dict]:
    """Add replacement repetitions to a stored benchmark (same task list, mode, order and reference)."""
    from ..config import load_config
    from .grid import build_grid
    bm = db.get_benchmark(bm_id)
    ref_batch = db.get_batch(bm["reference_batch_id"])
    ref = [RunSummary.from_dict(r) for r in ref_batch["runs"]]
    cfg_path = "config/presets/deterministic.yaml"
    specs = [replace(s, write_timeseries=False) for s in build_grid(load_config(cfg_path), config_path=cfg_path)]
    if grid_hash(specs) != bm["grid_hash"]:
        raise RuntimeError("task list differs from the benchmark's grid hash")
    for p in workers_list:
        tid, res, ver = run_and_store("bench_trial", specs, p, mode=bm["mode"], order=bm["task_order"],
                                      benchmark_id=bm_id, reference=ref, progress=progress)
        lb = load_balance(res.results, res.wall_time_s, p)
        trial = {"workers": p, "rep": rep, "batch_id": tid, "wall_time_s": res.wall_time_s,
                 "busy_time_s": lb["busy_time_s"], "max_worker_busy_s": lb["max_worker_busy_s"],
                 "imbalance_ratio": lb["imbalance_ratio"], "verify_status": ver["status"], "mode": bm["mode"],
                 "order": bm["task_order"], "stalled": int(trial_stalled(res.results, ref))}
        db.save_trial(bm_id, trial)
    return restat_benchmark(bm_id)
