"""Metric definitions (FR-MET-01…08, docs 04 §4) and the correctness hash (docs 04 §5.5)."""

from __future__ import annotations

import hashlib
import json

BREACH_TOL = 1e-6

# Metrics that must be identical between serial and parallel runs (no timings, PIDs or timestamps).
HASHED_METRICS = (
    "co2_kg", "energy_kwh", "useful_work_wu", "energy_per_wu", "jobs_on_time", "missed_deadlines",
    "total_lateness_slots", "urgent_service_pct", "flexible_ontime_pct", "avg_flex_delay_slots",
    "breach_slots", "breach_max_kw", "breach_kwh", "restarts", "fallbacks", "solver_timeouts",
    "util_H100", "util_A100", "util_L4",
)


def compute_metrics(slots: list[dict], jobs: list[dict], cluster, *, flex_total_wu: float, flex_ontime_wu: float,
                    avg_flex_delay: float = 0.0, solver_log: list[dict] | None = None,
                    slot_h: float = 0.5) -> dict:
    """Compute all run metrics from the 48 slot records and 8 job records."""
    energy = sum(r["power_kw"] * slot_h for r in slots)
    co2 = sum(r["power_kw"] * slot_h * r["carbon_actual"] / 1000.0 for r in slots)
    urgent_dem = sum(r["urgent_demand_wu"] for r in slots)
    urgent_srv = sum(r["urgent_served_wu"] for r in slots)
    flex_srv = sum(r["flex_served_wu"] for r in slots)
    train_net = sum(j.get("net_progress_wu", 0.0) for j in jobs)
    useful = urgent_srv + flex_srv + train_net
    breaches = [max(0.0, r["power_kw"] - r["limit_kw"]) for r in slots]
    on_time = sum(1 for j in jobs if j["on_time"])
    solver_log = solver_log or []
    util = {}
    for g, gt in cluster.types.items():
        idle = [r.get(f"gpus_{g}_idle", gt.count) for r in slots]
        util[f"util_{g}"] = (1.0 - sum(idle) / (gt.count * len(slots))) * 100 if slots and gt.count else 0.0
    return {
        "co2_kg": co2,
        "energy_kwh": energy,
        "useful_work_wu": useful,
        "energy_per_wu": energy / useful if useful > 0 else 0.0,
        "jobs_on_time": on_time,
        "missed_deadlines": len(jobs) - on_time,
        "total_lateness_slots": int(sum(j["lateness_slots"] for j in jobs)),
        "urgent_service_pct": 100.0 * urgent_srv / urgent_dem if urgent_dem > 0 else 100.0,
        "flexible_ontime_pct": 100.0 * flex_ontime_wu / flex_total_wu if flex_total_wu > 0 else 100.0,
        "avg_flex_delay_slots": avg_flex_delay,
        "breach_slots": int(sum(1 for b in breaches if b > BREACH_TOL)),
        "breach_max_kw": max(breaches) if breaches else 0.0,
        "breach_kwh": sum(b * slot_h for b in breaches),
        "restarts": int(sum(j["restarts"] for j in jobs)),
        "fallbacks": int(sum(1 for s in solver_log if s.get("status") == "fallback")),
        "solver_timeouts": int(sum(1 for s in solver_log if s.get("hit_time_limit"))),
        "solver_time_s": float(sum(s.get("solve_time_s", 0.0) for s in solver_log)),
        **util,
    }


def metrics_hash(metrics: dict) -> str:
    """SHA-256 of all comparable metric values rounded to 6 decimals (excludes runtime, PID, timestamps)."""
    payload = {k: round(float(metrics[k]), 6) for k in HASHED_METRICS if k in metrics}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
