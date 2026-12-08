"""The simulation loop: Predict → Plan → Apply → Measure every 30-minute slot (FR-SIM-10, docs 03 §5).

The simulator — not the scheduler — computes actual power, CO₂ and breaches, so every scheduler is
measured the same way. Apply and Measure follow docs 04 §3.6.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .allocation import FLEX, URGENT, Allocation, train_key
from .cluster import Cluster
from .config import Config
from .forecast import make_forecast, public_info
from .metrics import compute_metrics
from .scenario import Scenario, generate_scenario, slot_clock
from .schedulers import make_scheduler
from .state import SimState

EPS = 1e-9


@dataclass
class SimResult:
    scheduler: str
    condition: str
    seed: int
    ablation: str
    metrics: dict
    slots: list[dict]
    jobs: list[dict]
    solver_log: list[dict] = field(default_factory=list)
    log: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- Apply helpers
def _capacity(alloc: Allocation, workload: str, cluster: Cluster, kind: str) -> float:
    rate = cluster.infer_rate if kind == "infer" else cluster.train_rate
    return sum(rate(g, lv) * n for g, by_l in alloc.counts.get(workload, {}).items() for lv, n in by_l.items())


def _trim(alloc: Allocation, workload: str, need: float, cluster: Cluster, kind: str) -> None:
    """Release GPUs that would have no work: remove the most power-hungry GPUs first while capacity ≥ need."""
    rate = cluster.infer_rate if kind == "infer" else cluster.train_rate
    cap = _capacity(alloc, workload, cluster, kind)
    excess = cap - max(need, 0.0)
    if excess <= EPS:
        return
    buckets = [(g, lv, n) for g, by_l in alloc.counts.get(workload, {}).items() for lv, n in by_l.items() if n]
    buckets.sort(key=lambda b: -cluster.delta_kw(b[0], b[1]))
    for g, lv, n in buckets:
        r = rate(g, lv)
        if r <= 0:
            alloc.add(workload, g, lv, -n)
            continue
        k = min(n, int(math.floor((excess + EPS) / r)))
        if k > 0:
            alloc.add(workload, g, lv, -k)
            excess -= k * r
    if need <= EPS:
        alloc.remove_workload(workload)


def _pick_level(alloc: Allocation, g: str, cluster: Cluster, limit: float, ignore_limit: bool,
                minus: tuple[str, float] | None = None) -> float:
    """Highest level that keeps power ≤ limit (CADF/VoltBalance); FIFO/Reactive always use 100 %."""
    levels = cluster.levels
    if ignore_limit:
        return levels[0]
    base = cluster.power_kw(alloc.active_by_type_level())
    if minus is not None:
        base -= cluster.delta_kw(*minus)
    for lv in levels:
        if base + cluster.delta_kw(g, lv) <= limit + EPS:
            return lv
    return levels[-1]


def urgent_top_up(alloc: Allocation, need: float, cluster: Cluster, limit: float, ignore_limit: bool,
                  jobs_by_deadline_desc: list[str]) -> int:
    """Real-time correction when actual urgent demand exceeds planned urgent capacity (docs 04 §3.6).
    Order: idle GPUs (L4 → A100 → H100), then GPUs taken from flexible, then from the training job with
    the latest deadline. Returns the number of GPUs added."""
    added = 0
    order = [g for g in ("L4", "A100", "H100") if g in cluster.types]
    cap = _capacity(alloc, URGENT, cluster, "infer")
    # 1) idle GPUs
    for g in order:
        while cap < need - EPS and alloc.n_type(g) < cluster.types[g].count:
            lv = _pick_level(alloc, g, cluster, limit, ignore_limit)
            alloc.add(URGENT, g, lv, 1)
            cap += cluster.infer_rate(g, lv)
            added += 1
        if cap >= need - EPS:
            return added
    # 2) flexible, then 3) training (latest deadline first)
    donors = [FLEX] + [train_key(j) for j in jobs_by_deadline_desc]
    for donor in donors:
        for g in order:
            while cap < need - EPS:
                by_l = alloc.counts.get(donor, {}).get(g, {})
                lvls = [lv for lv, n in by_l.items() if n > 0]
                if not lvls:
                    break
                src_lv = max(lvls)
                lv = _pick_level(alloc, g, cluster, limit, ignore_limit, minus=(g, src_lv))
                alloc.add(donor, g, src_lv, -1)
                alloc.add(URGENT, g, lv, 1)
                cap += cluster.infer_rate(g, lv)
                added += 1
            if cap >= need - EPS:
                return added
    return added


def power_guard(alloc: Allocation, cluster: Cluster, limit: float, jobs_by_deadline_desc: list[str]) -> int:
    """Real-time correction for limit-aware schedulers (CADF, VoltBalance) after the urgent top-up:
    gentle options first — lower training then flexible power levels, then drop flexible GPUs, then drop
    training GPUs (latest deadline first). Urgent work is never cut. Returns the number of actions taken."""
    def over() -> bool:
        return cluster.power_kw(alloc.active_by_type_level()) > limit + EPS
    actions = 0
    trains = [train_key(j) for j in jobs_by_deadline_desc]
    for group in (trains, [FLEX]):
        for lv in cluster.levels[1:]:
            if not over():
                return actions
            for wl in group:
                if alloc.n_workload(wl):
                    alloc.set_level(wl, lv)
                    actions += 1
    for wl in [FLEX] + trains:
        while over() and alloc.n_workload(wl) > 0:
            buckets = [(g, lv) for g, by_l in alloc.counts.get(wl, {}).items() for lv, n in by_l.items() if n]
            g, lv = max(buckets, key=lambda b: cluster.delta_kw(*b))
            alloc.add(wl, g, lv, -1)
            actions += 1
    return actions


# ---------------------------------------------------------------- main loop
def simulate(cfg: Config, scheduler: str, condition: str, seed: int, ablation: str = "full",
             highs_threads: int | None = None, progress: Callable[[int, int], None] | None = None,
             keep_log: bool = False, scenario: Scenario | None = None) -> SimResult:
    """Run one full simulated day and return metrics + time series + job records + solver log."""
    t_run0 = time.perf_counter()
    sc = scenario or generate_scenario(cfg, condition, seed)
    cluster = Cluster(cfg)
    info = public_info(cfg, cluster, sc)
    sched = make_scheduler(scheduler, ablation=ablation, highs_threads=highs_threads)
    T, dt = sc.slots, sc.slot_h
    R = cfg.jobs.restart_cost_wu
    max_delay = cfg.demand.flexible.max_delay_slots
    capacity = {g: t.count for g, t in cluster.types.items()}
    jobs = {j.id: j for j in sc.jobs}

    st = SimState(
        slot=0,
        job_remaining_wu={j.id: j.work_wu for j in sc.jobs},
        job_running_prev={j.id: False for j in sc.jobs},
        job_ever_started={j.id: False for j in sc.jobs},
        job_done_slot={j.id: None for j in sc.jobs},
    )
    restarts = {j.id: 0 for j in sc.jobs}
    gpu_slots = {j.id: {g: 0 for g in cluster.type_names} for j in sc.jobs}
    net_progress_total = {j.id: 0.0 for j in sc.jobs}
    flex_total_wu = 0.0
    flex_ontime_wu = 0.0
    flex_delay_wsum = 0.0
    flex_served_total = 0.0
    records: list[dict] = []
    log: list[str] = []
    sched_time = 0.0

    for t in range(T):
        st.slot = t
        limit = float(sc.limit_kw[t])
        # ---- 1. Predict
        fc = make_forecast(sc, t)
        # ---- 2. Plan
        t0 = time.perf_counter()
        alloc = sched.plan(st, fc, info)
        sched_time += time.perf_counter() - t0
        # ---- 3. Apply
        alloc.validate(capacity)
        arrived = float(sc.flex_actual[t])
        st.flex_backlog.append([t, arrived])
        flex_total_wu += arrived
        _trim(alloc, FLEX, st.backlog_wu(), cluster, "infer")
        for jid, job in jobs.items():
            key = train_key(jid)
            if alloc.n_workload(key) == 0:
                continue
            if st.job_done_slot[jid] is not None or job.release > t:
                alloc.remove_workload(key)
                continue
            for g in list(alloc.counts.get(key, {})):
                if g not in job.types:
                    raise RuntimeError(f"{jid} placed on disallowed type {g}")
            will_restart = st.job_ever_started[jid] and not st.job_running_prev[jid]
            _trim(alloc, key, st.job_remaining_wu[jid] + (R if will_restart else 0.0), cluster, "train")
        u_need = float(sc.urgent_actual[t])
        by_deadline_desc = sorted(
            [jid for jid in jobs if alloc.n_workload(train_key(jid)) > 0],
            key=lambda j: (-jobs[j].deadline, j))
        topped = urgent_top_up(alloc, u_need, cluster, limit, sched.ignores_limit, by_deadline_desc)
        guarded = 0 if sched.ignores_limit else power_guard(alloc, cluster, limit, by_deadline_desc)
        alloc.validate(capacity)
        # ---- 4. Measure
        active = alloc.active_by_type_level()
        power = cluster.power_kw(active)
        energy = power * dt
        carbon = float(sc.carbon_actual[t])
        co2 = energy * carbon / 1000.0
        breach = max(0.0, power - limit)
        u_cap = _capacity(alloc, URGENT, cluster, "infer")
        u_served = min(u_need, u_cap)
        # flexible: serve oldest first
        f_cap = _capacity(alloc, FLEX, cluster, "infer")
        f_served = 0.0
        new_backlog = []
        for a_slot, wu in st.flex_backlog:
            take = min(wu, max(0.0, f_cap - f_served))
            if take > EPS:
                f_served += take
                age = t - int(a_slot)
                flex_delay_wsum += take * age
                if age <= max_delay:
                    flex_ontime_wu += take
            if wu - take > EPS:
                new_backlog.append([a_slot, wu - take])
        st.flex_backlog = new_backlog
        flex_served_total += f_served
        flex_late = sum(wu for a_slot, wu in st.flex_backlog if t - int(a_slot) >= max_delay)
        # training progress
        running_now: dict[str, bool] = {}
        for jid in jobs:
            key = train_key(jid)
            n = alloc.n_workload(key)
            running = n > 0 and st.job_done_slot[jid] is None
            running_now[jid] = running
            if not running:
                continue
            work = _capacity(alloc, key, cluster, "train")
            penalty = 0.0
            if st.job_ever_started[jid] and not st.job_running_prev[jid]:
                penalty = R
                restarts[jid] += 1
            st.job_ever_started[jid] = True
            net = work - penalty
            before = st.job_remaining_wu[jid]
            after = min(jobs[jid].work_wu, before - net)
            net_progress_total[jid] += before - max(after, 0.0)
            st.job_remaining_wu[jid] = max(after, 0.0)
            for g, by_l in alloc.counts.get(key, {}).items():
                gpu_slots[jid][g] += sum(by_l.values())
            if after <= 1e-6:
                st.job_remaining_wu[jid] = 0.0
                st.job_done_slot[jid] = t
        st.job_running_prev = running_now
        st.flex_arrivals.append(arrived)
        st.last_power_kw = power
        st.last_breach = breach > 1e-6
        st.prev_alloc = alloc

        rec = {
            "slot": t, "clock": slot_clock(t, cfg.time.slot_minutes), "limit_kw": limit,
            "power_kw": power, "breach_kw": breach, "carbon_actual": carbon,
            "carbon_forecast": float(sc.carbon_forecast[t]), "energy_kwh": energy, "co2_kg": co2,
            "urgent_demand_wu": u_need, "urgent_served_wu": u_served, "urgent_forecast_wu": float(sc.urgent_forecast[t]),
            "flex_arrived_wu": arrived, "flex_served_wu": f_served, "flex_backlog_wu": st.backlog_wu(),
            "flex_late_wu": flex_late, "urgent_topup_gpus": topped, "plan_note": alloc.note, "power_guard_actions": guarded,
        }
        rec.update(alloc.to_flat())
        for g in cluster.type_names:
            rec[f"gpus_{g}_idle"] = cluster.types[g].count - alloc.n_type(g)
        for jid in jobs:
            rec[f"train_progress_{jid}"] = st.job_remaining_wu[jid]
            rec[f"train_running_{jid}"] = int(running_now[jid])
        records.append(rec)
        if keep_log:
            log.append(
                f"[{rec['clock']}] PREDICT Ĉ={fc.carbon[0]:.0f} D̂U={fc.urgent[0]:.1f} Λ={limit:.0f} | "
                f"PLAN {sched.name} {alloc.note} | APPLY top-up={topped} guard={guarded} | "
                f"MEASURE P={power:.2f}kW breach={breach:.2f} U={u_served:.1f}/{u_need:.1f} F={f_served:.1f}")
        if progress:
            progress(t + 1, T)

    job_records = []
    for jid, job in jobs.items():
        done = st.job_done_slot[jid]
        lateness = 0 if (done is not None and done <= job.deadline) else (
            (done - job.deadline) if done is not None else (T - job.deadline))
        job_records.append({
            "job_id": jid, "release": job.release, "deadline": job.deadline, "work_wu": job.work_wu,
            "done_slot": done, "on_time": done is not None and done <= job.deadline,
            "lateness_slots": int(lateness), "restarts": restarts[jid],
            "gpu_slots_H100": gpu_slots[jid].get("H100", 0), "gpu_slots_A100": gpu_slots[jid].get("A100", 0),
            "net_progress_wu": net_progress_total[jid],
        })

    runtime = time.perf_counter() - t_run0
    metrics = compute_metrics(
        records, job_records, cluster,
        flex_total_wu=flex_total_wu, flex_ontime_wu=flex_ontime_wu,
        avg_flex_delay=(flex_delay_wsum / flex_served_total) if flex_served_total > 0 else 0.0,
        solver_log=getattr(sched, "solver_log", []),
    )
    metrics["runtime_s"] = runtime
    metrics["scheduler_time_s"] = sched_time
    return SimResult(scheduler, condition, seed, ablation, metrics, records, job_records,
                     list(getattr(sched, "solver_log", [])), log)
