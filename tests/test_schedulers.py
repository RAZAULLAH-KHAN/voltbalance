"""T-SCH-01..04, ablation switches and the MILP fallback (FR-SCH-01..07, NFR-08)."""
import numpy as np
import pytest

from voltbalance.cluster import Cluster
from voltbalance.forecast import Forecast, PublicInfo, make_forecast, public_info
from voltbalance.scenario import generate_scenario
from voltbalance.schedulers.cadf import cadf_allocation
from voltbalance.schedulers.voltbalance_milp import VoltBalanceScheduler
from voltbalance.simulator import simulate
from voltbalance.state import SimState


def _levels_used(rec, part=""):
    return {float(k.rsplit("_", 1)[1]) for k, v in rec.items()
            if k.startswith("gpus_") and not k.endswith("idle") and part in k and v}


def _fresh_state(jobs, slot=0):
    return SimState(slot=slot, job_remaining_wu={j: jobs[j].work_wu for j in jobs},
                    job_running_prev=dict.fromkeys(jobs, False), job_ever_started=dict.fromkeys(jobs, False),
                    job_done_slot=dict.fromkeys(jobs, None))


def test_t_sch_01_fifo_never_lowers_power(cfg):
    r = simulate(cfg, "fifo", "reduced", 1)
    assert all(_levels_used(rec) <= {1.0} for rec in r.slots)
    assert r.metrics["breach_slots"] > 0          # FIFO ignores the limit: breaches are recorded, not prevented


def test_t_sch_02_reactive_throttles_only_after_breach(cfg):
    r = simulate(cfg, "reactive", "reduced", 1)
    k = [int(rec["plan_note"].split("k=")[1]) for rec in r.slots]
    for t in range(1, 48):
        if k[t] > k[t - 1]:
            assert r.slots[t - 1]["breach_kw"] > 1e-6, f"throttle raised at slot {t} without a breach at {t - 1}"
    assert r.slots[34]["breach_kw"] > 0            # it does not look ahead: breach when the limit drops at 17:00
    assert k[35] > k[34]                           # ...and throttles in the next slot


def test_t_sch_03_cadf_defers_slack_rich_job_in_dirty_slot(cfg):
    cl = Cluster(cfg)
    sc = generate_scenario(cfg, "normal", 1)
    info = PublicInfo(cfg, cl, sc.jobs, 48, 0.5, "normal")
    st = _fresh_state({j.id: j for j in sc.jobs}, slot=8)
    dirty = np.r_[np.full(1, 600.0), np.full(95, 300.0)]   # now is dirtier than the 24 h median
    a = cadf_allocation(st, Forecast(8, np.full(40, 45.0), dirty, np.full(40, 22.0), np.full(40, 18.0)), info)
    assert "J4" in a.paused_jobs and a.n_workload("train:J4") == 0          # deadline 40: plenty of slack
    clean = np.full(96, 300.0)
    b = cadf_allocation(st, Forecast(8, np.full(40, 45.0), clean, np.full(40, 22.0), np.full(40, 18.0)), info)
    assert b.n_workload("train:J4") > 0


@pytest.mark.slow
def test_t_sch_04_voltbalance_reduced_no_breach(cfg):
    r = simulate(cfg, "voltbalance", "reduced", 1)
    m = r.metrics
    assert m["breach_slots"] == 0 and m["urgent_service_pct"] == pytest.approx(100.0)
    assert m["jobs_on_time"] == 8 and m["fallbacks"] == 0
    assert all(e["status"] in ("optimal", "time_limit") for e in r.solver_log)
    assert all(e["deadline_slack_wu"] < 1e-6 for e in r.solver_log)


def test_ablation_no_power_levels_only_100(cfg):
    cfg2 = cfg.model_copy(deep=True)
    cfg2.voltbalance.horizon_slots = 2                  # keep the test fast; the switch logic is the same
    sch = VoltBalanceScheduler(ablation="no_power_levels")
    sc = generate_scenario(cfg2, "reduced", 1)
    info = public_info(cfg2, Cluster(cfg2), sc)
    st = _fresh_state({j.id: j for j in sc.jobs})
    for t in (0, 20, 35):
        st.slot = t
        st.flex_arrivals = list(sc.flex_actual[:t])
        a = sch.plan(st, make_forecast(sc, t), info)
        assert set(a.active_by_type_level().get("H100", {})) <= {1.0}
        assert all(set(by_l) <= {1.0} for by_t in a.counts.values() for by_l in by_t.values())


def test_unknown_ablation_rejected():
    with pytest.raises(ValueError):
        VoltBalanceScheduler(ablation="nope")


def test_solver_settings_recorded(cfg):
    cfg2 = cfg.model_copy(deep=True)
    cfg2.voltbalance.horizon_slots = 2
    sch = VoltBalanceScheduler(highs_threads=1)
    sc = generate_scenario(cfg2, "normal", 1)
    info = public_info(cfg2, Cluster(cfg2), sc)
    sch.plan(_fresh_state({j.id: j for j in sc.jobs}), make_forecast(sc, 0), info)
    e = sch.solver_log[0]
    for k in ("status", "objective", "mip_gap", "solve_time_s", "hit_time_limit", "n_vars", "n_int_vars",
              "n_constraints", "nodes"):
        assert k in e


def test_fallback_to_cadf_when_solver_fails(cfg, monkeypatch):
    """NFR-08: if HiGHS returns no solution, the CADF plan is used and the slot is logged as a fallback."""
    monkeypatch.setattr(VoltBalanceScheduler, "_solve", lambda self, s, f, i: (None, {"status": "infeasible"}))
    r = simulate(cfg, "voltbalance", "reduced", 1)
    assert r.metrics["fallbacks"] == 48
    assert all(rec["plan_note"] == "fallback=CADF" for rec in r.slots)


def test_impossible_limit_does_not_crash(cfg):
    """Slack variables keep the MILP always feasible, even when the limit is below the idle power."""
    cfg2 = cfg.model_copy(deep=True)
    cfg2.power_limit.normal_kw = 5.0
    cfg2.voltbalance.horizon_slots = 2
    r = simulate(cfg2, "voltbalance", "normal", 1)
    assert len(r.slots) == 48
    assert r.metrics["urgent_service_pct"] == pytest.approx(100.0)
