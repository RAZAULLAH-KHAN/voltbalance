"""Batch execution modes (docs 04 §5.3):

* `serial`        — plain loop in the main process: R × t (FR-PAR-01, correctness reference)
* `dynamic` (main) — ProcessPoolExecutor, one `submit` per run → the executor's shared call queue;
                    an idle worker takes the next waiting experiment (FR-PAR-02/03, A2 Fig. 1)
* `static`        — the list is split into p contiguous blocks, one block-task per worker (FR-PAR-11)

Results are combined only after each experiment finishes (`as_completed`) and are then sorted by run
key, so the combined table is independent of completion order (FR-PAR-05).
"""

from __future__ import annotations

import multiprocessing as mp
import threading
import time
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from dataclasses import dataclass, field

from .grid import order_tasks
from .spec import RunSpec, RunSummary
from .worker import execute_block, execute_run, worker_init

ProgressFn = Callable[[dict], None]


@dataclass
class BatchResult:
    results: list[RunSummary]
    wall_time_s: float
    mode: str
    workers: int
    order: str
    cancelled: bool = False
    events: list[dict] = field(default_factory=list)


def sort_key(r: RunSummary):
    return (r.scheduler, r.power_condition, r.ablation, r.seed)


def run_serial(specs: list[RunSpec], progress: ProgressFn | None = None,
               cancel: threading.Event | None = None) -> BatchResult:
    t0 = time.perf_counter()
    results = []
    for i, s in enumerate(specs):
        if cancel is not None and cancel.is_set():
            break
        if progress:
            progress({"type": "task_started", "run_key": s.run_key, "worker_pid": 0, "t": time.perf_counter() - t0})
        r = execute_run(s, t0)
        results.append(r)
        if progress:
            progress({"type": "task_done", "run_key": s.run_key, "worker_pid": r.worker_pid, "t": r.t_end,
                      "done": i + 1, "total": len(specs), "status": r.status})
    wall = time.perf_counter() - t0
    cancelled = len(results) < len(specs)
    return BatchResult(sorted(results, key=sort_key), wall, "serial", 1, "given", cancelled)


def _blocks(specs: list[RunSpec], p: int) -> list[list[RunSpec]]:
    """Contiguous, (nearly) equal-size blocks."""
    n = len(specs)
    sizes = [n // p + (1 if i < n % p else 0) for i in range(p)]
    out, i = [], 0
    for s in sizes:
        out.append(specs[i : i + s])
        i += s
    return [b for b in out if b]


def run_pool(specs: list[RunSpec], workers: int, mode: str = "dynamic", order: str = "given",
             progress: ProgressFn | None = None, cancel: threading.Event | None = None,
             events_queue=None, est: dict[str, float] | None = None) -> BatchResult:
    """Run the task list on a ProcessPoolExecutor with `workers` processes (spawn start method)."""
    if mode not in ("dynamic", "static"):
        raise ValueError(f"unknown mode {mode!r}")
    tasks = order_tasks(specs, order, est)
    ctx = mp.get_context("spawn")
    t0 = time.perf_counter()                     # T(p) includes pool start-up + all tasks + shutdown
    results: list[RunSummary] = []
    cancelled = False
    with ProcessPoolExecutor(max_workers=workers, initializer=worker_init, mp_context=ctx) as ex:
        if mode == "dynamic":
            futures = {ex.submit(execute_run, s, t0, events_queue): s for s in tasks}
        else:
            futures = {ex.submit(execute_block, b, t0, events_queue): b for b in _blocks(tasks, workers)}
        pending = set(futures)
        while pending:
            done, pending = wait(pending, timeout=0.5, return_when=FIRST_COMPLETED)
            for fut in done:
                try:
                    out = fut.result()
                except Exception as exc:              # BrokenProcessPool etc.: keep what finished
                    spec = futures[fut]
                    items = spec if isinstance(spec, list) else [spec]
                    out = [RunSummary(s.run_key, s.scheduler, s.power_condition, s.seed, s.ablation,
                                      status="failed", error=repr(exc)) for s in items]
                for r in out if isinstance(out, list) else [out]:
                    results.append(r)
                    if progress:
                        progress({"type": "task_done", "run_key": r.run_key, "worker_pid": r.worker_pid,
                                  "t": r.t_end, "done": len(results), "total": len(specs), "status": r.status})
            if cancel is not None and cancel.is_set() and not cancelled:
                cancelled = True
                for fut in pending:
                    fut.cancel()                      # queued tasks are cancelled, running ones finish
                pending = {f for f in pending if not f.cancelled()}
    wall = time.perf_counter() - t0
    return BatchResult(sorted(results, key=sort_key), wall, mode, workers, order, cancelled)


def run_batch(specs: list[RunSpec], workers: int, mode: str = "dynamic", order: str = "given",
              backend: str = "pool", **kw) -> BatchResult:
    if backend == "serial" or mode == "serial":
        return run_serial(specs, kw.get("progress"), kw.get("cancel"))
    if backend == "mpi":
        from .mpi_pool import run_mpi
        return run_mpi(specs, workers, order=order, progress=kw.get("progress"))
    return run_pool(specs, workers, mode, order, **kw)
