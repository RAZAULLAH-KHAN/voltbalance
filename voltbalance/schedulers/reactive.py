"""Reactive baseline (docs 04 §3.2): FIFO allocation + a throttle ladder that is raised only AFTER a
measured breach and relaxed one step when there is headroom (≤ 90 % of the limit)."""

from __future__ import annotations

from ..allocation import FLEX, URGENT, Allocation, is_train, job_of
from ..forecast import Forecast, PublicInfo
from ..state import SimState
from .base import assign_inference, est_power, late_backlog_wu
from .fifo import FASTEST_INFER, fifo_allocation

LADDER = {
    0: "none",
    1: "training GPUs -> 80%",
    2: "training GPUs -> 60%",
    3: "inference GPUs -> 80%",
    4: "inference GPUs -> 60%",
    5: "defer flexible work not yet late",
}


def apply_ladder(base: Allocation, k: int, state: SimState, info: PublicInfo, t: int) -> Allocation:
    """Apply throttle steps 1..k cumulatively to a copy of `base`."""
    a = base.copy()
    lv = info.cluster.levels  # [1.0, 0.8, 0.6]
    trains = [w for w in a.workloads() if is_train(w)]
    if k >= 1:
        for w in trains:
            a.set_level(w, lv[1] if k == 1 else lv[-1])
    if k >= 3:
        for w in (URGENT, FLEX):
            a.set_level(w, lv[1] if k == 3 else lv[-1])
    if k >= 5:
        late = late_backlog_wu(state, t, info.cfg.demand.flexible.max_delay_slots)
        level = lv[-1]
        a.remove_workload(FLEX)
        if late > 0:
            assign_inference(a, info.cluster, FLEX, late, FASTEST_INFER, level)
    if k >= 6:
        by_dl = sorted(trains, key=lambda w: next(j.deadline for j in info.jobs if j.id == job_of(w)), reverse=True)
        for w in by_dl[: k - 5]:
            a.remove_workload(w)
            a.paused_jobs.add(job_of(w))
    a.note = f"reactive k={k}"
    return a


class ReactiveScheduler:
    name = "reactive"
    ignores_limit = True

    def __init__(self) -> None:
        self.k = 0

    def plan(self, state: SimState, forecast: Forecast, info: PublicInfo) -> Allocation:
        t = forecast.t
        limit = float(forecast.limit_kw[0])
        base = fifo_allocation(state, forecast, info)
        n_train = sum(1 for w in base.workloads() if is_train(w))
        k_max = 5 + n_train
        cl = info.cluster
        if state.last_breach:                                   # measured, not predicted
            k = min(self.k + 1, k_max)
            while k < k_max and est_power(apply_ladder(base, k, state, info, t), cl) > limit:
                k += 1
            self.k = k
        elif self.k > 0 and est_power(apply_ladder(base, self.k - 1, state, info, t), cl) <= 0.9 * limit:
            self.k -= 1                                         # relax one step when there is headroom
        self.k = min(self.k, k_max)
        return apply_ladder(base, self.k, state, info, t)
