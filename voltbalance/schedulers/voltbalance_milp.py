"""VoltBalance (proposed): rolling-horizon MILP solved with HiGHS (docs 04 §3.4).

Every slot: Predict (forecast window τ = t … t+H−1) → Plan (solve the MILP) → Apply (commit only slot t)
→ Measure (the simulator feeds actual values back) → repeat.

Decision variables (aggregated integer counts, not per-GPU binaries — keeps the model small, risk R1):
  u[g,l,τ], f[g,l,τ], x[j,g,l,τ] ∈ ℤ≥0   GPUs serving urgent / flexible / training job j at level l
  y[j,τ], z[j,τ] ∈ {0,1}                 job runs / (re)starts in τ
  B[τ] ≥ 0 flexible backlog, P[τ] slot power (kW), slacks eU, eP, eD, eF ≥ 0 (heavily penalised)

Objective: min Σ P·Δ·Ĉ/1000 + w_B ΣB + w_R Σz + w_U ΣeU + w_P ΣeP + w_D ΣeD + w_F ΣeF + ε ΣP·Δ
Constraints C1–C12 as in docs 04 §3.4. Ablation switches (FR-SCH-07): no_power_levels, no_carbon,
no_lookahead, no_pausing. Fallback (NFR-08): CADF plan for the slot if HiGHS returns no solution.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import highspy
import numpy as np

from ..allocation import FLEX, URGENT, Allocation, train_key
from ..forecast import Forecast, PublicInfo
from ..state import SimState
from .cadf import cadf_allocation

ABLATIONS = ("full", "no_power_levels", "no_carbon", "no_lookahead", "no_pausing")


def training_capacity(cl, limit_kw: float, inference_wu: float) -> float:
    """Training WU/slot that fits under `limit_kw` after serving `inference_wu` of inference demand.
    Greedy estimate: inference on L4 then A100 (H100 kept for training); training on H100 then A100.
    The best of the available power levels is used (100 % when power is not binding, lower when it is)."""
    best = 0.0
    for lv in cl.levels:
        budget = limit_kw - cl.idle_kw
        free = {g: t.count for g, t in cl.types.items()}
        need = inference_wu
        for g in ("L4", "A100", "H100"):
            r = cl.infer_rate(g, lv) if g in cl.types else 0.0
            if r <= 0 or need <= 0:
                continue
            n = min(free[g], int(np.ceil(need / r)))
            free[g] -= n
            need -= n * r
            budget -= n * cl.delta_kw(g, lv)
        wu = 0.0
        for g in ("H100", "A100"):
            r = cl.train_rate(g, lv) if g in cl.types else 0.0
            if r <= 0 or budget <= 0:
                continue
            n = min(free[g], int(budget // cl.delta_kw(g, lv)))
            wu += n * r
            budget -= n * cl.delta_kw(g, lv)
        best = max(best, wu)
    return best


@dataclass
class _Model:
    lb: list[float] = field(default_factory=list)
    ub: list[float] = field(default_factory=list)
    cost: list[float] = field(default_factory=list)
    integer: list[bool] = field(default_factory=list)
    r_start: list[int] = field(default_factory=lambda: [0])
    r_idx: list[int] = field(default_factory=list)
    r_val: list[float] = field(default_factory=list)
    r_lo: list[float] = field(default_factory=list)
    r_hi: list[float] = field(default_factory=list)

    def var(self, lb: float, ub: float, cost: float = 0.0, integer: bool = False) -> int:
        self.lb.append(lb)
        self.ub.append(ub)
        self.cost.append(cost)
        self.integer.append(integer)
        return len(self.lb) - 1

    def row(self, terms: list[tuple[int, float]], lo: float, hi: float) -> None:
        merged: dict[int, float] = {}
        for i, v in terms:
            merged[i] = merged.get(i, 0.0) + v
        for i, v in merged.items():
            if v != 0.0:
                self.r_idx.append(i)
                self.r_val.append(v)
        self.r_start.append(len(self.r_idx))
        self.r_lo.append(lo)
        self.r_hi.append(hi)

    @property
    def n_int(self) -> int:
        return sum(self.integer)

    def to_highs(self, opts: dict) -> highspy.Highs:
        inf = highspy.kHighsInf
        lp = highspy.HighsLp()
        lp.num_col_ = len(self.lb)
        lp.num_row_ = len(self.r_lo)
        lp.col_cost_ = np.asarray(self.cost, dtype=float)
        lp.col_lower_ = np.asarray(self.lb, dtype=float)
        lp.col_upper_ = np.asarray([inf if u == float("inf") else u for u in self.ub], dtype=float)
        lp.row_lower_ = np.asarray([-inf if v == float("-inf") else v for v in self.r_lo], dtype=float)
        lp.row_upper_ = np.asarray([inf if v == float("inf") else v for v in self.r_hi], dtype=float)
        lp.a_matrix_.format_ = highspy.MatrixFormat.kRowwise
        lp.a_matrix_.num_col_ = lp.num_col_
        lp.a_matrix_.num_row_ = lp.num_row_
        lp.a_matrix_.start_ = np.asarray(self.r_start, dtype=np.int32)
        lp.a_matrix_.index_ = np.asarray(self.r_idx, dtype=np.int32)
        lp.a_matrix_.value_ = np.asarray(self.r_val, dtype=float)
        lp.integrality_ = [highspy.HighsVarType.kInteger if b else highspy.HighsVarType.kContinuous
                           for b in self.integer]
        h = highspy.Highs()
        h.setOptionValue("output_flag", False)
        for k, v in opts.items():
            if v is not None:
                h.setOptionValue(k, v)
        h.passModel(lp)
        return h


class VoltBalanceScheduler:
    name = "voltbalance"
    ignores_limit = False

    def __init__(self, ablation: str = "full", highs_threads: int | None = None) -> None:
        if ablation not in ABLATIONS:
            raise ValueError(f"unknown ablation {ablation!r}; choose from {ABLATIONS}")
        self.ablation = ablation
        self.highs_threads = highs_threads
        self.solver_log: list[dict] = []
        self.last_model_size: dict = {}

    # ------------------------------------------------------------------ plan
    def plan(self, state: SimState, forecast: Forecast, info: PublicInfo) -> Allocation:
        t = forecast.t
        t0 = time.perf_counter()
        try:
            alloc, entry = self._solve(state, forecast, info)
        except Exception as exc:  # pragma: no cover - defensive: never crash a whole run on a solver error
            alloc, entry = None, {"status": "error", "error": repr(exc)}
        entry.update(slot=t, solve_time_s=entry.get("solve_time_s", time.perf_counter() - t0))
        if alloc is None:
            alloc = cadf_allocation(state, forecast, info)
            alloc.note = "fallback=CADF"
            entry["status"] = "fallback"
        self.solver_log.append(entry)
        return alloc

    def _solve(self, state: SimState, fc: Forecast, info: PublicInfo) -> tuple[Allocation | None, dict]:
        cfg, cl = info.cfg, info.cluster
        vb, w = cfg.voltbalance, cfg.voltbalance.weights
        t, T, dt = fc.t, info.slots, info.slot_h
        H = 1 if self.ablation == "no_lookahead" else vb.horizon_slots
        window = list(range(t, min(t + H, T)))
        end = window[-1]
        levels = [cl.levels[0]] if self.ablation == "no_power_levels" else list(cl.levels)
        types = cl.type_names
        R = cfg.jobs.restart_cost_wu
        margin = cfg.demand.urgent.safety_margin
        max_delay = cfg.demand.flexible.max_delay_slots
        carbon = np.asarray(fc.carbon[: len(window)], dtype=float)
        if self.ablation == "no_carbon":
            carbon = np.full(len(window), float(np.mean(fc.carbon[: T])))
        max_train_rate = max(cl.train_rate(g, cl.levels[0]) for g in types)

        m = _Model()
        u: dict = {}
        f: dict = {}
        x: dict = {}
        y: dict = {}
        z: dict = {}
        B: dict = {}
        P: dict = {}
        jobs = [j for j in info.jobs if state.job_done_slot[j.id] is None and j.release <= end]

        for k, tau in enumerate(window):
            for g in types:
                N = cl.types[g].count
                for lv in levels:
                    if cl.infer_rate(g, lv) > 0:
                        u[g, lv, tau] = m.var(0, N, integer=True)
                        f[g, lv, tau] = m.var(0, N, integer=True)
            for j in jobs:
                # C7: a job may run only in [a_j, d_j]; an already-overdue job may keep running to finish ASAP
                released = tau >= j.release and (tau <= j.deadline or j.deadline < t)
                y[j.id, tau] = m.var(0, 1 if released else 0, w.restart * 0, integer=True)
                z[j.id, tau] = m.var(0, 1 if released else 0, w.restart, integer=True)
                for g in j.types:
                    for lv in levels:
                        if cl.train_rate(g, lv) > 0:
                            x[j.id, g, lv, tau] = m.var(0, min(j.max_gpus, cl.types[g].count) if released else 0,
                                                        integer=True)
            P[tau] = m.var(0, float("inf"), dt * carbon[k] / 1000.0 + w.energy_tiebreak * dt)
            B[tau] = m.var(0, float("inf"), w.flex_backlog)
            eU = m.var(0, float("inf"), w.urgent_slack)
            eP = m.var(0, float("inf"), w.power_slack)
            eF = m.var(0, float("inf"), w.flex_late_slack)

            # C1 GPU count (one bucket per GPU → one power level per GPU)
            for g in types:
                terms = [(u[g, lv, tau], 1.0) for lv in levels if (g, lv, tau) in u]
                terms += [(f[g, lv, tau], 1.0) for lv in levels if (g, lv, tau) in f]
                terms += [(x[j.id, g, lv, tau], 1.0) for j in jobs for lv in levels if (j.id, g, lv, tau) in x]
                m.row(terms, float("-inf"), cl.types[g].count)
            # C2 power model: P − Σ δ_{g,l}·n = idle
            terms = [(P[tau], 1.0)]
            for (g, lv, tt), i in list(u.items()) + list(f.items()):
                if tt == tau:
                    terms.append((i, -cl.delta_kw(g, lv)))
            for (_jid, g, lv, tt), i in x.items():
                if tt == tau:
                    terms.append((i, -cl.delta_kw(g, lv)))
            m.row(terms, cl.idle_kw, cl.idle_kw)
            # C3 power ≤ limit (+ slack)
            m.row([(P[tau], 1.0), (eP, -1.0)], float("-inf"), float(fc.limit_kw[k]))
            # C4 urgent served with safety margin
            terms = [(i, cl.infer_rate(g, lv)) for (g, lv, tt), i in u.items() if tt == tau] + [(eU, 1.0)]
            m.row(terms, (1 + margin) * float(fc.urgent[k]), float("inf"))
            # C5 flexible backlog balance: B_τ − B_{τ−1} + served ≥ D̂F_τ
            served = [(i, cl.infer_rate(g, lv)) for (g, lv, tt), i in f.items() if tt == tau]
            if k == 0:
                m.row([(B[tau], 1.0)] + served, float(fc.flexible[k]) + state.backlog_wu(), float("inf"))
            else:
                m.row([(B[tau], 1.0), (B[window[k - 1]], -1.0)] + served, float(fc.flexible[k]), float("inf"))
            # C6 flexible delay ≤ max_delay: backlog only from arrivals of the last (max_delay − 1) slots
            # (one slot kept as a safety buffer for flexible forecast error — documented model choice)
            arr = 0.0
            for s in range(tau - (max_delay - 2), tau + 1):
                if s < 0:
                    continue
                arr += state.flex_arrivals[s] if s < t else float(fc.flexible[s - t])
            m.row([(B[tau], 1.0), (eF, -1.0)], float("-inf"), arr)

            for j in jobs:
                xs = [(i, 1.0) for (jid, g, lv, tt), i in x.items() if jid == j.id and tt == tau]
                # C7 job runs only when switched on; running means ≥ 1 GPU
                m.row(xs + [(y[j.id, tau], -float(j.max_gpus))], float("-inf"), 0.0)
                m.row(xs + [(y[j.id, tau], -1.0)], 0.0, float("inf"))
                # C8 restart detection z_τ ≥ y_τ − y_{τ−1}
                if k == 0:
                    prev = 1.0 if state.job_running_prev[j.id] else 0.0
                    m.row([(z[j.id, tau], 1.0), (y[j.id, tau], -1.0)], -prev, float("inf"))
                    if self.ablation == "no_pausing" and prev > 0:
                        m.row([(y[j.id, tau], 1.0)], 1.0, float("inf"))
                else:
                    m.row([(z[j.id, tau], 1.0), (y[j.id, tau], -1.0), (y[j.id, window[k - 1]], 1.0)],
                          0.0, float("inf"))
                    if self.ablation == "no_pausing":
                        m.row([(y[j.id, tau], 1.0), (y[j.id, window[k - 1]], -1.0)], 0.0, float("inf"))

        # C9–C12 training progress per job over the window
        eD_vars = []
        prog_terms: dict[str, list[tuple[int, float]]] = {}
        for j in jobs:
            W = state.job_remaining_wu[j.id]
            prog = [(i, cl.train_rate(g, lv)) for (jid, g, lv, _tt), i in x.items() if jid == j.id]
            zs = [(z[j.id, tau], -R) for tau in window]
            terms = prog + zs
            if not state.job_ever_started[j.id]:       # the first start is free (C8 note)
                s = m.var(0, 1)
                terms.append((s, R))
                m.row([(s, 1.0)] + [(z[j.id, tau], -1.0) for tau in window], float("-inf"), 0.0)
            prog_terms[j.id] = terms
            # C10 no over-allocation (one GPU of slack so the final partial slot is allowed)
            m.row(terms, float("-inf"), W + max_train_rate)
            eD = m.var(0, float("inf"), w.deadline_slack)
            eD_vars.append(eD)
            if j.deadline <= end:                      # C11 finish by the deadline (also: already overdue)
                m.row(terms + [(eD, 1.0)], W, float("inf"))
            else:                                      # C12 pace constraint
                rest = vb.pace_safety * j.max_gpus * max_train_rate * (j.deadline - end)
                if W - rest > 0:
                    m.row(terms + [(eD, 1.0)], W - rest, float("inf"))

        # C12b aggregate (EDF) capacity constraint [documented model change, see report §4.4]:
        # jobs share the same H100/A100 pool and the same power budget, so for every future deadline D the
        # remaining work of all jobs due by D must fit into ρ_c × Σ_{s=end+1..D} cap_s, where cap_s is the
        # training WU that fits under the announced limit Λ_s after urgent + flexible demand (power-aware).
        future = [j for j in info.jobs if state.job_done_slot[j.id] is None and j.deadline > end]
        cap_after = [vb.aggregate_capacity_frac * training_capacity(
            cl, float(fc.limit_kw[s - t]), (1 + margin) * float(fc.urgent[s - t]) + float(fc.flexible[s - t]))
            for s in range(end + 1, T)]
        cum = np.concatenate([[0.0], np.cumsum(cap_after)])
        for D in sorted({j.deadline for j in future}):
            due = [j for j in info.jobs if state.job_done_slot[j.id] is None and j.deadline <= D]
            const = sum(state.job_remaining_wu[j.id] for j in due)
            rhs = float(cum[min(D, T - 1) - end])
            if const - rhs <= 0:
                continue
            eA = m.var(0, float("inf"), w.deadline_slack)
            terms = [(eA, 1.0)]
            for j in due:
                terms += prog_terms.get(j.id, [])
            m.row(terms, const - rhs, float("inf"))

        self.last_model_size = {"n_vars": len(m.lb), "n_int_vars": m.n_int, "n_constraints": len(m.r_lo)}
        threads = self.highs_threads if self.highs_threads is not None else cfg.solver.threads
        opts = {"threads": int(threads), "time_limit": float(cfg.solver.time_limit_s),
                "mip_rel_gap": float(cfg.solver.mip_rel_gap), "random_seed": int(cfg.solver.random_seed),
                "presolve": "on"}
        if cfg.solver.mip_max_nodes:
            opts["mip_max_nodes"] = int(cfg.solver.mip_max_nodes)
        h = m.to_highs(opts)
        ts = time.perf_counter()
        run_status = h.run()
        solve_time = time.perf_counter() - ts
        if run_status == highspy.HighsStatus.kError:
            # e.g. HiGHS cannot change its thread count after its scheduler started in this process
            return None, {"status": "highs_error", "solve_time_s": solve_time, "hit_time_limit": False,
                          "objective": None, "mip_gap": None, **self.last_model_size}
        status = h.getModelStatus()
        info_h = h.getInfo()
        has_sol = info_h.primal_solution_status == 2   # kSolutionStatusFeasible
        hit_tl = status == highspy.HighsModelStatus.kTimeLimit
        entry = {
            "status": "optimal" if status == highspy.HighsModelStatus.kOptimal else
                      ("time_limit" if hit_tl else str(status).split(".")[-1]),
            "objective": float(info_h.objective_function_value) if has_sol else None,
            "mip_gap": float(info_h.mip_gap) if has_sol else None,
            "solve_time_s": solve_time, "hit_time_limit": bool(hit_tl), "nodes": int(info_h.mip_node_count),
            "hit_node_limit": status == highspy.HighsModelStatus.kSolutionLimit, **self.last_model_size,
        }
        if not has_sol:
            return None, entry
        sol = np.asarray(h.getSolution().col_value)
        alloc = Allocation(note=f"milp {entry['status']}")
        for (g, lv, tau), i in u.items():
            if tau == t:
                alloc.add(URGENT, g, lv, int(round(sol[i])))
        for (g, lv, tau), i in f.items():
            if tau == t:
                alloc.add(FLEX, g, lv, int(round(sol[i])))
        for (jid, g, lv, tau), i in x.items():
            if tau == t:
                alloc.add(train_key(jid), g, lv, int(round(sol[i])))
        for j in jobs:
            if j.release <= t and alloc.n_workload(train_key(j.id)) == 0:
                alloc.paused_jobs.add(j.id)
        entry["slack_power_kw"] = 0.0
        entry["deadline_slack_wu"] = float(sum(sol[i] for i in eD_vars))
        return alloc, entry
