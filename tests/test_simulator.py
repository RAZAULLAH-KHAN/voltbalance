"""T-SIM-01..02 and simulator behaviour (FR-SIM-02, 03, 06, 10, 11, 12)."""
import pytest

from voltbalance.allocation import Allocation, AllocationError
from voltbalance.cluster import Cluster
from voltbalance.metrics import metrics_hash
from voltbalance.simulator import simulate


def test_t_sim_01_invariant(cfg):
    cap = {g: t.count for g, t in Cluster(cfg).types.items()}
    a = Allocation()
    a.add("urgent", "H100", 1.0, 20)
    a.add("train:J1", "H100", 0.8, 12)
    a.validate(cap)                                   # 32 = ok
    a.add("flexible", "H100", 0.6, 1)
    with pytest.raises(AllocationError):
        a.validate(cap)                               # 33 > 32


def test_power_levels_change_power_and_speed(cfg):
    cl = Cluster(cfg)
    p = {lv: cl.power_kw({"A100": {lv: 10}}) - cl.idle_kw for lv in cl.levels}
    assert p[1.0] == pytest.approx(10 * 350 / 1000)
    assert p[0.8] == pytest.approx(10 * 270 / 1000)
    assert p[0.6] == pytest.approx(10 * 190 / 1000)
    assert [cl.infer_rate("A100", lv) for lv in cl.levels] == pytest.approx([1.0, 0.9, 0.75])


@pytest.mark.parametrize("sched", ["fifo", "reactive", "cadf"])
def test_t_sim_02_determinism_and_48_rows(cfg, sched):
    a = simulate(cfg, sched, "reduced", 2)
    b = simulate(cfg, sched, "reduced", 2)
    assert len(a.slots) == 48 and len(a.jobs) == 8
    assert metrics_hash(a.metrics) == metrics_hash(b.metrics)
    for rec in a.slots:                                # chosen schedule stored per slot (FR-SIM-11)
        assert sum(rec[f"gpus_{g}_idle"] for g in ("H100", "A100", "L4")) <= 192
        assert any(k.startswith("gpus_") and "_urgent_" in k for k in rec)


def test_four_phase_log(cfg):
    r = simulate(cfg, "cadf", "normal", 1, keep_log=True)
    assert len(r.log) == 48
    assert all(all(ph in line for ph in ("PREDICT", "PLAN", "APPLY", "MEASURE")) for line in r.log)


def test_restart_penalty_applied_once_per_resume(cfg):
    r = simulate(cfg, "cadf", "normal", 1)
    for j in r.jobs:
        run = [rec[f"train_running_{j['job_id']}"] for rec in r.slots]
        resumes = sum(1 for t in range(1, 48) if run[t] and not run[t - 1] and any(run[:t]))
        assert resumes == j["restarts"]
    assert r.metrics["restarts"] == sum(j["restarts"] for j in r.jobs)


def test_urgent_never_paused(cfg):
    for s in ("fifo", "reactive", "cadf"):
        assert simulate(cfg, s, "reduced", 1).metrics["urgent_service_pct"] == pytest.approx(100.0)
