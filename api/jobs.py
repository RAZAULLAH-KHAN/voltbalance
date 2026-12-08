"""Background job manager: runs at most ONE batch at a time in a background thread (docs 03 §6.6).

The thread creates the ProcessPoolExecutor itself, so FastAPI's event loop stays responsive. Progress
events are appended to an in-memory list and streamed to the browser with Server-Sent Events.
"""

from __future__ import annotations

import multiprocessing as mp
import queue
import threading
import time
import traceback
from dataclasses import dataclass, field

from voltbalance.runner.spec import RunSpec


class RunnerBusy(RuntimeError):
    pass


@dataclass
class Job:
    id: str
    kind: str                     # single | grid | ablation | benchmark
    status: str = "running"       # running | done | failed | cancelled
    events: list[dict] = field(default_factory=list)
    cancel: threading.Event = field(default_factory=threading.Event)
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    done: int = 0
    total: int = 0
    detail: dict = field(default_factory=dict)
    error: str | None = None

    def emit(self, e: dict) -> None:
        e = {**e, "ts": time.time()}
        if e.get("type") == "task_done":
            self.done = e.get("done", self.done + 1)
            self.total = e.get("total", self.total)
        self.events.append(e)

    def public(self) -> dict:
        return {"id": self.id, "kind": self.kind, "status": self.status, "done": self.done, "total": self.total,
                "started_at": self.started_at, "finished_at": self.finished_at, "detail": self.detail,
                "error": self.error, "n_events": len(self.events)}


class JobManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.jobs: dict[str, Job] = {}
        self.current: Job | None = None
        self._manager = None

    @property
    def busy(self) -> bool:
        return self.current is not None and self.current.status == "running"

    def _mp_queue(self):
        if self._manager is None:
            self._manager = mp.get_context("spawn").Manager()
        return self._manager.Queue()

    def start(self, job_id: str, kind: str, target, total: int = 0, use_events_queue: bool = False,
              detail: dict | None = None) -> Job:
        with self._lock:
            if self.busy:
                raise RunnerBusy(f"runner busy: {self.current.kind} {self.current.done}/{self.current.total}")
            job = Job(job_id, kind, total=total, detail=detail or {})
            self.jobs[job_id] = job
            self.current = job
        evq = self._mp_queue() if use_events_queue else None
        stop_pump = threading.Event()

        def pump():
            while not stop_pump.is_set():
                try:
                    e = evq.get(timeout=0.3)
                    if e.get("type") in ("task_started", "slot"):
                        job.emit(e)
                except (queue.Empty, EOFError, OSError):
                    continue

        def run():
            if evq is not None:
                threading.Thread(target=pump, daemon=True).start()
            try:
                job.detail.update(target(job, evq) or {})
                job.status = "cancelled" if job.cancel.is_set() else "done"
            except Exception as exc:
                job.status = "failed"
                job.error = f"{exc!r}\n{traceback.format_exc(limit=6)}"
            finally:
                stop_pump.set()
                job.finished_at = time.time()
                job.emit({"type": "batch_done", "batch_id": job.id, "status": job.status,
                          "wall_time_s": job.detail.get("wall_time_s"), "verify": job.detail.get("verify")})

        threading.Thread(target=run, daemon=True, name=f"vb-job-{job_id}").start()
        return job

    def get(self, job_id: str) -> Job | None:
        return self.jobs.get(job_id)


MANAGER = JobManager()


# --------------------------------------------------------------------------- job bodies
def single_run_job(spec: RunSpec):
    from voltbalance.runner.machine import git_commit, library_versions, machine_info
    from voltbalance.runner.worker import execute_isolated
    from voltbalance.storage import db

    def target(job: Job, evq):
        mid = db.save_machine(machine_info())
        db.create_batch("single", workers=1, mode="serial", order="given", backend="serial", grid_hash="single",
                        n_tasks=1, machine_id=mid, git_commit=git_commit(), versions=library_versions(),
                        batch_id=job.id)
        job.emit({"type": "task_started", "run_key": spec.run_key, "worker_pid": 0, "t": 0.0})
        t0 = time.perf_counter()
        r = execute_isolated(spec, t0, events=evq)
        db.save_runs(job.id, [r])
        db.finish_batch(job.id, status="done" if r.status == "done" else "failed", wall_time_s=r.t_end)
        job.emit({"type": "task_done", "run_key": r.run_key, "worker_pid": r.worker_pid, "t": r.t_end, "done": 1,
                  "total": 1, "status": r.status})
        if r.status != "done":
            raise RuntimeError(r.error)
        return {"run_id": f"{job.id}:{r.run_key}", "wall_time_s": r.t_end}
    return target


def batch_job(kind: str, specs: list[RunSpec], workers: int, mode: str, order: str):
    from voltbalance.runner.benchmark import run_and_store

    def target(job: Job, evq):
        bid, res, ver = run_and_store(kind, specs, workers, mode=mode, order=order, progress=job.emit,
                                      cancel=job.cancel, events_queue=evq, batch_id=job.id)
        return {"wall_time_s": res.wall_time_s, "verify": ver.get("status")}
    return target


def benchmark_job(specs: list[RunSpec], workers_list: list[int], reps: int, mode: str, order: str):
    from voltbalance.runner.benchmark import run_benchmark

    def target(job: Job, evq):
        out = run_benchmark(specs, workers_list, reps=reps, mode=mode, order=order, progress=job.emit,
                            cancel=job.cancel, events_queue=evq, benchmark_id=job.id, note="web")
        return {"verify": out["verify"], "summary": out["summary"]}
    return target
