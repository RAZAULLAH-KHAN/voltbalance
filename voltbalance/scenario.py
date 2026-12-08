"""Scenario generation from (config, power condition, seed) — FR-SIM-03…09, FR-SIM-12.

All randomness comes from one seed with separate streams (docs 04 §2.8):
0 = jobs, 1 = urgent actual, 2 = flexible actual, 3 = carbon actual, 4 = forecasts.
The power condition does NOT touch any random stream, so normal/reduced share the same workload.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .cluster import Cluster
from .config import Config

STREAM_JOBS, STREAM_URGENT, STREAM_FLEX, STREAM_CARBON, STREAM_FORECAST = 0, 1, 2, 3, 4
CONDITIONS = ("normal", "reduced")


def rng_for(seed: int, stream: int) -> np.random.Generator:
    return np.random.default_rng(np.random.SeedSequence([int(seed), int(stream)]))


@dataclass(frozen=True)
class Job:
    id: str
    release: int
    deadline: int
    work_wu: float
    max_gpus: int
    types: tuple[str, ...]


@dataclass
class Scenario:
    """Complete ground truth of one simulated day (the simulator owns it; schedulers never see actuals)."""

    condition: str
    seed: int
    slots: int
    slot_h: float
    limit_kw: np.ndarray              # Λ_t (announced, so forecast == actual)
    carbon_base: np.ndarray           # 48 slots from the hourly pattern
    carbon_actual: np.ndarray         # C_t
    carbon_forecast: np.ndarray       # Ĉ_τ for 2 days (96 slots) so a 24 h look-ahead always exists
    urgent_curve: np.ndarray          # noise-free diurnal curve
    urgent_actual: np.ndarray         # D^U_t
    urgent_forecast: np.ndarray       # D̂^U_t
    flex_actual: np.ndarray           # D^F_t
    flex_forecast: np.ndarray         # D̂^F_t (= mean)
    jobs: list[Job] = field(default_factory=list)


def slot_clock(t: int, slot_minutes: int = 30) -> str:
    m = t * slot_minutes
    return f"{m // 60:02d}:{m % 60:02d}"


def power_limit(cfg: Config, condition: str) -> np.ndarray:
    if condition not in CONDITIONS:
        raise ValueError(f"unknown power condition {condition!r}")
    lim = np.full(cfg.time.slots, cfg.power_limit.normal_kw, dtype=float)
    if condition == "reduced":
        a, b = cfg.power_limit.reduced_slots
        lim[a : b + 1] = cfg.power_limit.reduced_kw
    return lim


def carbon_pattern(cfg: Config, n_slots: int | None = None) -> np.ndarray:
    """24 hourly values expanded to slots (each hour → 60/slot_minutes slots); periodic beyond one day."""
    per_hour = 60 // cfg.time.slot_minutes
    day = np.repeat(np.asarray(cfg.carbon.hourly_g_per_kwh, dtype=float), per_hour)
    n = n_slots or cfg.time.slots
    reps = int(np.ceil(n / len(day)))
    return np.tile(day, reps)[:n]


def urgent_curve(cfg: Config) -> np.ndarray:
    """Piecewise-linear diurnal urgent demand: base until 08:00, linear rise to the peak at 18:00,
    flat peak 18:00–21:00, linear fall back to base by 24:00 (docs 04 §2.4)."""
    u = cfg.demand.urgent
    p0, p1 = u.peak_hours
    out = np.empty(cfg.time.slots)
    for t in range(cfg.time.slots):
        h = t * cfg.time.slot_hours
        if h < 8:
            v = u.base_wu
        elif h < p0:
            v = u.base_wu + (u.peak_wu - u.base_wu) * (h - 8) / (p0 - 8)
        elif h < p1:
            v = u.peak_wu
        else:
            v = u.peak_wu - (u.peak_wu - u.base_wu) * (h - p1) / (24 - p1)
        out[t] = v
    return out


def generate_jobs(cfg: Config, seed: int) -> list[Job]:
    rng = rng_for(seed, STREAM_JOBS)
    jit = cfg.jobs.jitter
    jobs: list[Job] = []
    for jc in cfg.jobs.list:
        work = jc.work_wu * (1.0 + rng.uniform(-jit.work_pct / 100, jit.work_pct / 100))
        shift = int(rng.integers(-jit.release_slots, jit.release_slots + 1))
        release = int(min(max(jc.release + shift, 0), jc.deadline - 4))
        jobs.append(Job(jc.id, release, jc.deadline, round(float(work), 6), jc.max_gpus, tuple(jc.types)))
    return jobs


def generate_scenario(cfg: Config, condition: str, seed: int) -> Scenario:
    T = cfg.time.slots
    base_c = carbon_pattern(cfg, T)
    r_c = rng_for(seed, STREAM_CARBON)
    carbon_actual = base_c * (1.0 + r_c.normal(0, cfg.carbon.noise_actual_pct / 100, T))

    curve = urgent_curve(cfg)
    r_u = rng_for(seed, STREAM_URGENT)
    urgent_actual = np.clip(curve * (1.0 + r_u.normal(0, cfg.demand.urgent.noise_pct / 100, T)), 0, None)

    fl = cfg.demand.flexible
    r_f = rng_for(seed, STREAM_FLEX)
    flex_actual = np.clip(fl.mean_wu * (1.0 + r_f.normal(0, fl.noise_pct / 100, T)), 0, None)

    r_fc = rng_for(seed, STREAM_FORECAST)
    two_days = carbon_pattern(cfg, 2 * T)
    truth = np.concatenate([carbon_actual, two_days[T:]])
    carbon_fc = truth * (1.0 + r_fc.normal(0, cfg.carbon.forecast_error_pct / 100, 2 * T))
    urgent_fc = np.clip(curve * (1.0 + r_fc.normal(0, cfg.demand.urgent.forecast_error_pct / 100, T)), 0, None)
    flex_fc = np.full(T, fl.mean_wu)

    return Scenario(
        condition=condition, seed=seed, slots=T, slot_h=cfg.time.slot_hours,
        limit_kw=power_limit(cfg, condition), carbon_base=base_c, carbon_actual=carbon_actual,
        carbon_forecast=carbon_fc, urgent_curve=curve, urgent_actual=urgent_actual,
        urgent_forecast=urgent_fc, flex_actual=flex_actual, flex_forecast=flex_fc,
        jobs=generate_jobs(cfg, seed),
    )


def scenario_payload(cfg: Config, condition: str, seed: int) -> dict:
    """JSON-friendly scenario description (Scenario page, `vb scenario --show`)."""
    sc = generate_scenario(cfg, condition, seed)
    other = generate_scenario(cfg, "reduced" if condition == "normal" else "normal", seed)
    cl = Cluster(cfg)
    T = sc.slots
    gpus = [
        {
            "type": g.name, "count": g.count, "tdp_w": g.tdp_w, "idle_w": g.idle_w,
            "thr_infer": g.thr_infer, "thr_train": g.thr_train,
            "wu_per_kw": round(g.thr_infer / (g.tdp_w / 1000), 2),
        }
        for g in cl.types.values()
    ]
    return {
        "condition": condition, "seed": seed,
        "gpus": gpus,
        "totals": {"gpus": cl.total_gpus, "max_kw": round(cl.max_kw, 3), "idle_kw": round(cl.idle_kw, 3)},
        "power_levels": [{"level": lv, "speed": cl.speed[lv]} for lv in cl.levels],
        "slots": [
            {
                "slot": t, "clock": slot_clock(t, cfg.time.slot_minutes),
                "limit_kw": float(sc.limit_kw[t]),
                "limit_normal_kw": float((sc if condition == "normal" else other).limit_kw[t]),
                "limit_reduced_kw": float((sc if condition == "reduced" else other).limit_kw[t]),
                "carbon_actual": round(float(sc.carbon_actual[t]), 3),
                "carbon_forecast": round(float(sc.carbon_forecast[t]), 3),
                "urgent_actual": round(float(sc.urgent_actual[t]), 3),
                "urgent_forecast": round(float(sc.urgent_forecast[t]), 3),
                "flex_actual": round(float(sc.flex_actual[t]), 3),
                "flex_forecast": round(float(sc.flex_forecast[t]), 3),
            }
            for t in range(T)
        ],
        "jobs": [
            {"id": j.id, "release": j.release, "deadline": j.deadline, "work_wu": round(j.work_wu, 2),
             "max_gpus": j.max_gpus, "types": list(j.types)}
            for j in sc.jobs
        ],
        "restart_cost_wu": cfg.jobs.restart_cost_wu,
        "max_delay_slots": cfg.demand.flexible.max_delay_slots,
    }
