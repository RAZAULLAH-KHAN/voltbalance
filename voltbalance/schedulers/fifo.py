"""FIFO baseline (docs 04 §3.1): arrival order, non-preemptive training, all GPUs at 100 %,
fastest GPUs first; ignores the power limit and carbon (breaches are recorded, not prevented)."""

from __future__ import annotations

from ..allocation import FLEX, URGENT, Allocation, train_key
from ..forecast import Forecast, PublicInfo
from ..state import SimState
from .base import assign_inference, assign_training, free_count, train_need

FASTEST_INFER = ["H100", "A100", "L4"]
FASTEST_TRAIN = ["H100", "A100"]


class FIFOScheduler:
    name = "fifo"
    ignores_limit = True

    def plan(self, state: SimState, forecast: Forecast, info: PublicInfo) -> Allocation:
        return fifo_allocation(state, forecast, info)


def fifo_allocation(state: SimState, forecast: Forecast, info: PublicInfo) -> Allocation:
    cl, cfg = info.cluster, info.cfg
    t = forecast.t
    top = cl.levels[0]
    R = cfg.jobs.restart_cost_wu
    alloc = Allocation(note="fifo")
    jobs = sorted(state.active_jobs(info.jobs, t), key=lambda j: (j.release, j.id))
    # 1) non-preemptive: running jobs keep the GPUs they held in the previous slot
    for j in jobs:
        if not state.job_running_prev[j.id]:
            continue
        prev = state.prev_alloc.counts.get(train_key(j.id), {})
        for g, by_l in prev.items():
            n = min(sum(by_l.values()), free_count(alloc, cl, g))
            alloc.add(train_key(j.id), g, top, n)
    # 2) running jobs top up to M_j, then waiting jobs in release order take the fastest free GPUs
    for j in jobs:
        need = train_need(state, j.id, R)
        have = sum(cl.train_rate(g, top) * n for g, by_l in alloc.counts.get(train_key(j.id), {}).items()
                   for n in by_l.values())
        assign_training(alloc, cl, j, need - have, FASTEST_TRAIN, top)
    # 3) requests in arrival order: flexible backlog (arrived earlier) → urgent → new flexible
    backlog = state.backlog_wu()
    assign_inference(alloc, cl, FLEX, backlog, FASTEST_INFER, top)
    assign_inference(alloc, cl, URGENT, float(forecast.urgent[0]), FASTEST_INFER, top)
    assign_inference(alloc, cl, FLEX, float(forecast.flexible[0]), FASTEST_INFER, top)
    return alloc
