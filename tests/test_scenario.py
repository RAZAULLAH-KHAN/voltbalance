"""T-SCN-01..03 and scenario generation (FR-SIM-01, 03, 05, 08, 09, 12)."""
import numpy as np

from voltbalance.cluster import Cluster
from voltbalance.scenario import carbon_pattern, generate_scenario


def test_t_scn_01_default_counts(cfg):
    cl = Cluster(cfg)
    assert {g: t.count for g, t in cl.types.items()} == {"H100": 32, "A100": 64, "L4": 96}
    assert cl.total_gpus == 192
    sc = generate_scenario(cfg, "normal", 1)
    assert sc.slots == 48 and len(sc.limit_kw) == 48
    assert len(sc.jobs) == 8
    assert abs(cl.max_kw - 54.912) < 1e-9          # all GPUs at 100 %
    assert abs(cl.idle_kw - 6.976) < 1e-9          # all idle


def test_t_scn_02_reduced_window(cfg):
    n = generate_scenario(cfg, "normal", 1).limit_kw
    r = generate_scenario(cfg, "reduced", 1).limit_kw
    assert np.all(n == 45.0)
    assert np.all(r[34:42] == 30.0)
    assert r[33] == 45.0 and r[42] == 45.0          # drops exactly at slot 34, recovers at 42


def test_t_scn_03_urgent_peak_feasible_under_reduced_limit(cfg):
    """Urgent peak (+10 % margin, +25 % noise head-room) fits under 30 kW using L4 + A100."""
    cl = Cluster(cfg)
    peak = cfg.demand.urgent.peak_wu * 1.10 * 1.25
    l4 = cl.types["L4"]
    l4_wu = l4.count * cl.infer_rate("L4", 1.0)
    a100_needed = int(np.ceil((peak - l4_wu) / cl.infer_rate("A100", 1.0)))
    power = cl.power_kw({"L4": {1.0: l4.count}, "A100": {1.0: a100_needed}})
    assert a100_needed <= cl.types["A100"].count
    assert power < cfg.power_limit.reduced_kw


def test_carbon_shape(cfg):
    c = carbon_pattern(cfg)
    assert len(c) == 48 and c[0] == c[1]                       # 24 hourly values expanded to 48 slots
    assert c[12 * 2] < c[0] and c[19 * 2] > c[0]               # midday solar dip, evening peak


def test_seed_determinism_and_condition_independence(cfg):
    a, b = generate_scenario(cfg, "normal", 3), generate_scenario(cfg, "normal", 3)
    r = generate_scenario(cfg, "reduced", 3)
    assert np.array_equal(a.urgent_actual, b.urgent_actual) and a.jobs == b.jobs
    assert np.array_equal(a.urgent_actual, r.urgent_actual) and np.array_equal(a.carbon_actual, r.carbon_actual)
    other = generate_scenario(cfg, "normal", 4)
    assert not np.array_equal(a.urgent_actual, other.urgent_actual)


def test_job_jitter_bounds(cfg):
    for seed in range(1, 20):
        for j, base in zip(generate_scenario(cfg, "normal", seed).jobs, cfg.jobs.list, strict=True):
            assert abs(j.work_wu / base.work_wu - 1) <= 0.10 + 1e-9
            assert abs(j.release - base.release) <= 1 and 0 <= j.release <= base.deadline - 4
