"""Carbon-aware deadline-first, CADF (docs 04 §3.3): greedy, earliest deadline first, shifts training to
cleaner hours when slack allows, and respects the forecast power limit with "gentle options first"."""

from __future__ import annotations

import math

import numpy as np

from ..allocation import FLEX, URGENT, Allocation, train_key
from ..forecast import Forecast, PublicInfo
from ..state import SimState
from .base import assign_inference, assign_training, est_power, job_rate, late_backlog_wu, train_need

URGENT_ORDER = ["L4", "A100", "H100"]
FLEX_ORDER = ["L4", "A100", "H100"]
TRAIN_ORDER = ["H100", "A100"]      # best training WU/kWh first


def cadf_allocation(state: SimState, forecast: Forecast, info: PublicInfo) -> Allocation:
    cl, cfg = info.cluster, info.cfg
    t = forecast.t
    top, levels = cl.levels[0], cl.levels
    R = cfg.jobs.restart_cost_wu
    max_delay = cfg.demand.flexible.max_delay_slots
    margin = cfg.demand.urgent.safety_margin
    limit = float(forecast.limit_kw[0])
    theta = float(np.median(forecast.carbon[: 24 * 60 // cfg.time.slot_minutes]))   # next 24 h
    c_now = float(forecast.carbon[0])
    alloc = Allocation(note="cadf")

    # 1) URGENT: forecast + 10 % margin, efficient GPUs first, at 100 %
    assign_inference(alloc, cl, URGENT, float(forecast.urgent[0]) * (1 + margin), URGENT_ORDER, top)

    # 2) TRAINING: earliest deadline first, defer to cleaner hours when slack allows
    slack: dict[str, float] = {}
    jobs = sorted(state.active_jobs(info.jobs, t), key=lambda j: (j.deadline, j.id))
    for j in jobs:
        rate = job_rate(cl, j, alloc)
        need = train_need(state, j.id, R)
        s = (j.deadline - t + 1) - (math.ceil(need / rate) if rate > 0 else 10**6)
        slack[j.id] = s
        if c_now > theta and s >= 2:
            alloc.paused_jobs.add(j.id)          # carbon shifting
            continue
        assign_training(alloc, cl, j, need, TRAIN_ORDER, top)

    # 3) FLEXIBLE: serve when clean or when the oldest item is about to become late
    backlog = state.backlog_wu() + float(forecast.flexible[0])
    urgent_flex = late_backlog_wu(state, t, max_delay, min_age=max_delay - 1)
    serve = backlog if c_now <= theta else urgent_flex
    if serve > 0:
        assign_inference(alloc, cl, FLEX, serve, FLEX_ORDER, top)
    alloc.flexible_deferred_wu = max(0.0, backlog - serve)

    # 4) POWER CHECK against the (exact) forecast limit — gentle options first
    def over() -> bool:
        return est_power(alloc, cl) > limit + 1e-9

    trains = [train_key(j.id) for j in jobs if alloc.n_workload(train_key(j.id)) > 0]
    for lv in levels[1:]:                                   # a) training 100 → 80 → 60 %
        if not over():
            break
        for w in trains:
            alloc.set_level(w, lv)
    if over():                                              # b) defer flexible not yet late
        late = late_backlog_wu(state, t, max_delay)
        alloc.remove_workload(FLEX)
        if late > 0:
            assign_inference(alloc, cl, FLEX, late, FLEX_ORDER, levels[-1])
        alloc.flexible_deferred_wu = max(0.0, backlog - late)
    for lv in levels[1:]:                                   # c) inference 100 → 80 → 60 %
        if not over():
            break
        for w in (URGENT, FLEX):
            alloc.set_level(w, lv)
    for jid in sorted(slack, key=lambda j: -slack[j]):      # d) pause the job with the largest slack
        if not over():
            break
        if alloc.n_workload(train_key(jid)) > 0:
            alloc.remove_workload(train_key(jid))
            alloc.paused_jobs.add(jid)
    return alloc


class CADFScheduler:
    name = "cadf"
    ignores_limit = False

    def plan(self, state: SimState, forecast: Forecast, info: PublicInfo) -> Allocation:
        return cadf_allocation(state, forecast, info)
