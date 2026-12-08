"""T-MET-01: hand-computed metrics on a 2-slot toy case (FR-MET-01..06)."""
import pytest

from voltbalance.cluster import Cluster
from voltbalance.metrics import compute_metrics, metrics_hash


def test_t_met_01_toy_case(cfg):
    slots = [
        {"power_kw": 40.0, "limit_kw": 45.0, "carbon_actual": 500.0, "urgent_demand_wu": 20, "urgent_served_wu": 20,
         "flex_served_wu": 10, "gpus_H100_idle": 32, "gpus_A100_idle": 64, "gpus_L4_idle": 96},
        {"power_kw": 50.0, "limit_kw": 45.0, "carbon_actual": 300.0, "urgent_demand_wu": 30, "urgent_served_wu": 27,
         "flex_served_wu": 5, "gpus_H100_idle": 16, "gpus_A100_idle": 64, "gpus_L4_idle": 96},
    ]
    jobs = [{"on_time": True, "lateness_slots": 0, "restarts": 1, "net_progress_wu": 8.0},
            {"on_time": False, "lateness_slots": 3, "restarts": 0, "net_progress_wu": 0.0}]
    m = compute_metrics(slots, jobs, Cluster(cfg), flex_total_wu=20, flex_ontime_wu=15)
    assert m["energy_kwh"] == pytest.approx(40 * 0.5 + 50 * 0.5)                 # 45 kWh
    assert m["co2_kg"] == pytest.approx(20 * 500 / 1000 + 25 * 300 / 1000)        # 10 + 7.5 = 17.5 kg
    assert m["useful_work_wu"] == pytest.approx(47 + 15 + 8)
    assert m["energy_per_wu"] == pytest.approx(45 / 70)
    assert m["urgent_service_pct"] == pytest.approx(100 * 47 / 50)
    assert m["flexible_ontime_pct"] == pytest.approx(75.0)
    assert m["breach_slots"] == 1 and m["breach_max_kw"] == pytest.approx(5.0)
    assert m["breach_kwh"] == pytest.approx(2.5)
    assert m["jobs_on_time"] == 1 and m["missed_deadlines"] == 1 and m["total_lateness_slots"] == 3
    assert m["restarts"] == 1
    assert m["util_H100"] == pytest.approx(100 * 16 / 64)


def test_hash_ignores_runtime():
    a = {"co2_kg": 1.0, "energy_kwh": 2.0, "runtime_s": 3.0}
    b = {"co2_kg": 1.0, "energy_kwh": 2.0, "runtime_s": 9.0}
    c = {"co2_kg": 1.1, "energy_kwh": 2.0, "runtime_s": 3.0}
    assert metrics_hash(a) == metrics_hash(b) != metrics_hash(c)
