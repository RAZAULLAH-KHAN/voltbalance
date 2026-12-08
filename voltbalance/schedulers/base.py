"""Scheduler protocol and shared allocation helpers."""

from __future__ import annotations

import math
from typing import Protocol

from ..allocation import Allocation, train_key
from ..cluster import Cluster
from ..forecast import Forecast, PublicInfo
from ..state import SimState

EPS = 1e-9


class Scheduler(Protocol):
    name: str
    ignores_limit: bool

    def plan(self, state: SimState, forecast: Forecast, info: PublicInfo) -> Allocation: ...


# --------------------------------------------------------------------------- helpers
def free_count(alloc: Allocation, cluster: Cluster, g: str) -> int:
    return cluster.types[g].count - alloc.n_type(g)


def est_power(alloc: Allocation, cluster: Cluster) -> float:
    return cluster.power_kw(alloc.active_by_type_level())


def assign_inference(alloc: Allocation, cluster: Cluster, workload: str, need_wu: float, order: list[str],
                     level: float) -> float:
    """Assign free GPUs (types in `order`) at `level` until `need_wu` of inference capacity is reached.
    Returns the capacity assigned."""
    got = 0.0
    for g in order:
        r = cluster.infer_rate(g, level)
        if r <= 0:
            continue
        while got < need_wu - EPS and free_count(alloc, cluster, g) > 0:
            k = min(free_count(alloc, cluster, g), max(1, math.ceil((need_wu - got) / r - 1e-9)))
            alloc.add(workload, g, level, k)
            got += k * r
        if got >= need_wu - EPS:
            break
    return got


def train_need(state: SimState, job_id: str, restart_cost: float) -> float:
    """Work needed in this slot to finish the job (remaining + restart cost if it would resume)."""
    resume = state.job_ever_started[job_id] and not state.job_running_prev[job_id]
    return state.job_remaining_wu[job_id] + (restart_cost if resume else 0.0)


def assign_training(alloc: Allocation, cluster: Cluster, job, need_wu: float, order: list[str], level: float,
                    max_gpus: int | None = None) -> int:
    """Give a training job up to M_j free GPUs (types in `order`), but no more than needed to finish."""
    key = train_key(job.id)
    limit = (max_gpus if max_gpus is not None else job.max_gpus) - alloc.n_workload(key)
    got_wu, n_added = 0.0, 0
    for g in order:
        if g not in job.types:
            continue
        r = cluster.train_rate(g, level)
        if r <= 0:
            continue
        while limit > 0 and got_wu < need_wu - EPS and free_count(alloc, cluster, g) > 0:
            k = min(limit, free_count(alloc, cluster, g), max(1, math.ceil((need_wu - got_wu) / r - 1e-9)))
            alloc.add(key, g, level, k)
            got_wu += k * r
            limit -= k
            n_added += k
    return n_added


def job_rate(cluster: Cluster, job, alloc: Allocation | None = None, level: float = 1.0) -> float:
    """Max WU/slot with M_j GPUs on the fastest (free) allowed types."""
    n_left, rate = job.max_gpus, 0.0
    for g in sorted(job.types, key=lambda g: -cluster.train_rate(g, level)):
        avail = cluster.types[g].count if alloc is None else free_count(alloc, cluster, g)
        k = min(n_left, avail)
        rate += k * cluster.train_rate(g, level)
        n_left -= k
        if n_left <= 0:
            break
    return rate


def late_backlog_wu(state: SimState, t: int, max_delay: int, min_age: int | None = None) -> float:
    """Backlog WU whose age at slot t is ≥ min_age (default: max_delay → already late)."""
    a = max_delay if min_age is None else min_age
    return float(sum(wu for s, wu in state.flex_backlog if t - int(s) >= a))
