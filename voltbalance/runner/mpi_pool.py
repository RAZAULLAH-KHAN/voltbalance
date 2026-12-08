"""Optional mpi4py.futures backend (FR-PAR-12, priority C).

Uses the same RunSpec / execute_run / verify as the process pool. Launch with, e.g.:
    mpiexec -n 5 python -m mpi4py.futures -m voltbalance.cli grid --backend mpi --workers 4
Not part of the main speedup test (Assignment 2 §3.2); provided for multi-PC lab use.
"""

from __future__ import annotations

import time

from .grid import order_tasks
from .worker import execute_run


def run_mpi(specs, workers: int, order: str = "given", progress=None):
    try:
        from mpi4py.futures import MPIPoolExecutor  # type: ignore
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("mpi4py is not installed; the MPI backend is optional (FR-PAR-12)") from exc
    from concurrent.futures import as_completed

    from .pool import BatchResult, sort_key

    tasks = order_tasks(specs, order)
    t0 = time.perf_counter()
    results = []
    with MPIPoolExecutor(max_workers=workers) as ex:  # pragma: no cover - needs an MPI runtime
        futs = [ex.submit(execute_run, s, t0) for s in tasks]
        for f in as_completed(futs):
            r = f.result()
            results.append(r)
            if progress:
                progress({"type": "task_done", "run_key": r.run_key, "done": len(results), "total": len(tasks)})
    return BatchResult(sorted(results, key=sort_key), time.perf_counter() - t0, "mpi", workers, order)
