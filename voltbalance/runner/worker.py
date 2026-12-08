"""Worker side: `worker_init` (oversubscription guard) and `execute_run` (one complete experiment).

Both are top-level functions so they can be pickled with the Windows *spawn* start method (NFR-05).
Workers are pure functions of the RunSpec: no shared state, no worker-to-worker messages (FR-PAR-02).
"""

from __future__ import annotations

import json
import os
import time
import traceback
from pathlib import Path

THREAD_VARS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
               "VECLIB_MAXIMUM_THREADS")


def worker_init() -> None:
    """Limit BLAS/OpenMP threads to 1 in each worker (FR-PAR-06). HiGHS threads come from RunSpec."""
    for v in THREAD_VARS:
        os.environ[v] = "1"


def safe_key(run_key: str) -> str:
    return run_key.replace("|", "__")


def execute_run(spec, t0: float = 0.0, events=None, slot_progress=None):
    """Run one simulation for `spec` and return a small RunSummary.

    t_start/t_end are `time.perf_counter()` values relative to the coordinator's batch start `t0`
    (perf_counter is a system-wide monotonic clock on Windows and Linux, so values are comparable)."""
    from ..config import load_config
    from ..metrics import metrics_hash
    from ..simulator import simulate
    from .spec import RunSummary

    pid = os.getpid()
    t_start = time.perf_counter() - t0
    if events is not None:
        try:
            events.put({"type": "task_started", "run_key": spec.run_key, "worker_pid": pid, "t": t_start})
        except Exception:  # pragma: no cover - progress is best effort
            pass
    summary = RunSummary(spec.run_key, spec.scheduler, spec.power_condition, spec.seed, spec.ablation,
                         worker_pid=pid, t_start=t_start)
    try:
        cfg = load_config(spec.config_path)
        res = simulate(cfg, spec.scheduler, spec.power_condition, spec.seed, ablation=spec.ablation,
                       highs_threads=spec.highs_threads, progress=slot_progress)
        m = res.metrics
        for k, v in m.items():
            if k in RunSummary.__dataclass_fields__ and k not in ("runtime_s",):
                setattr(summary, k, v)
        summary.runtime_s = m["runtime_s"]
        summary.metrics_hash = metrics_hash(m)
        if spec.write_timeseries:
            summary.timeseries_path = write_run_files(spec, res)
    except Exception:
        summary.status = "failed"
        summary.error = traceback.format_exc(limit=8)
    summary.t_end = time.perf_counter() - t0
    if events is not None:
        try:
            events.put({"type": "task_done", "run_key": spec.run_key, "worker_pid": pid, "t": summary.t_end,
                        "status": summary.status})
        except Exception:  # pragma: no cover
            pass
    return summary


def execute_block(specs, t0: float = 0.0, events=None):
    """Static mode: one task = a contiguous block of runs executed in sequence on one worker."""
    return [execute_run(s, t0, events) for s in specs]


def write_run_files(spec, res) -> str:
    """Write the 48-slot time series (Parquet) and a JSON sidecar with job records + solver log."""
    import pandas as pd

    from ..config import PACKAGE_ROOT

    out = Path(spec.out_dir)
    if not out.is_absolute():
        out = PACKAGE_ROOT / out
    out = out / spec.batch_id
    out.mkdir(parents=True, exist_ok=True)
    base = out / safe_key(spec.run_key)
    df = pd.DataFrame(res.slots).fillna(0)
    ts_path = base.with_suffix(".parquet")
    df.to_parquet(ts_path, index=False)
    side = {"spec": spec.to_dict(), "metrics": res.metrics, "jobs": res.jobs, "solver_log": res.solver_log}
    with open(base.with_suffix(".json"), "w", encoding="utf-8") as fh:
        json.dump(side, fh, default=float)
    return str(ts_path)


class SlotReporter:
    """Picklable slot-progress callback that forwards (slot, n) to a multiprocessing queue."""

    def __init__(self, queue) -> None:
        self.queue = queue

    def __call__(self, slot: int, n: int) -> None:
        try:
            self.queue.put({"type": "slot", "slot": slot, "of": n})
        except Exception:  # pragma: no cover
            pass


def execute_isolated(spec, t0: float = 0.0, events=None):
    """Run one experiment in a fresh spawned process. HiGHS fixes its thread pool size once per process, so
    a run that asks for a different `highs_threads` must not share a process with earlier solves."""
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context("spawn"), initializer=worker_init) as ex:
        return ex.submit(execute_run, spec, t0, None, SlotReporter(events) if events is not None else None).result()
