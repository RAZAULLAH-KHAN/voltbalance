"""Aggregations, CSV exports and the Markdown summary (FR-EXP-02, FR-REP-01, FR-REP-03)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

SCHED_ORDER = ["fifo", "reactive", "cadf", "voltbalance"]
SCHED_LABEL = {"fifo": "FIFO", "reactive": "Reactive", "cadf": "CADF", "voltbalance": "VoltBalance"}
COND_ORDER = ["normal", "reduced"]
ABL_ORDER = ["full", "no_power_levels", "no_carbon", "no_lookahead", "no_pausing"]
ABL_LABEL = {"full": "Full VoltBalance", "no_power_levels": "− power levels", "no_carbon": "− carbon awareness",
             "no_lookahead": "− look-ahead (H=1)", "no_pausing": "− pausing"}

METRICS = [  # (column, label, unit, lower_is_better)
    ("co2_kg", "CO₂", "kg", True),
    ("energy_kwh", "Energy", "kWh", True),
    ("energy_per_wu", "Energy / useful work", "kWh/WU", True),
    ("jobs_on_time", "Jobs on time", "/8", False),
    ("missed_deadlines", "Missed deadlines", "count", True),
    ("total_lateness_slots", "Total lateness", "slots", True),
    ("urgent_service_pct", "Urgent served", "%", False),
    ("flexible_ontime_pct", "Flexible on time", "%", False),
    ("breach_slots", "Breach slots", "count", True),
    ("breach_max_kw", "Max breach", "kW", True),
    ("breach_kwh", "Breach energy", "kWh", True),
    ("restarts", "Training restarts", "count", True),
    ("runtime_s", "Run time", "s", True),
    ("solver_time_s", "Solver time", "s", True),
]
METRIC_COLS = [m[0] for m in METRICS]


def runs_df(runs: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(runs)
    if df.empty:
        return df
    df = df[df["status"] == "done"].copy()
    df["scheduler"] = pd.Categorical(df["scheduler"], SCHED_ORDER + sorted(set(df["scheduler"]) - set(SCHED_ORDER)),
                                     ordered=True)
    df["power_condition"] = pd.Categorical(df["power_condition"], COND_ORDER, ordered=True)
    return df.sort_values(["power_condition", "scheduler", "ablation", "seed"])


def compare_table(df: pd.DataFrame) -> pd.DataFrame:
    """Mean and std per (condition, scheduler) for every metric (Table 1)."""
    g = df.groupby(["power_condition", "scheduler"], observed=True)[METRIC_COLS]
    mean, std = g.mean(), g.std(ddof=1).fillna(0.0)
    out = mean.add_suffix("_mean").join(std.add_suffix("_std")).reset_index()
    out["n_seeds"] = g.size().values
    return out


def compare_records(df: pd.DataFrame) -> list[dict]:
    t = compare_table(df)
    t["power_condition"] = t["power_condition"].astype(str)
    t["scheduler"] = t["scheduler"].astype(str)
    return t.to_dict(orient="records")


def paired_co2(df: pd.DataFrame) -> pd.DataFrame:
    """Per-seed paired CO₂ difference: VoltBalance vs the best baseline on that seed (docs 04 §6.2)."""
    rows = []
    for cond in COND_ORDER:
        d = df[(df["power_condition"] == cond) & (df["ablation"] == "full")]
        for seed in sorted(d["seed"].unique()):
            s = d[d["seed"] == seed].set_index(d[d["seed"] == seed]["scheduler"].astype(str))
            if "voltbalance" not in s.index:
                continue
            vb = float(s.loc["voltbalance", "co2_kg"])
            base = s.drop(index="voltbalance")
            if base.empty:
                continue
            best_name = str(base["co2_kg"].astype(float).idxmin())
            best = float(base.loc[best_name, "co2_kg"])
            fifo = float(s.loc["fifo", "co2_kg"]) if "fifo" in s.index else float("nan")
            rows.append({"condition": cond, "seed": int(seed), "voltbalance_co2": vb, "best_baseline": best_name,
                         "best_baseline_co2": best, "change_vs_best_pct": 100 * (vb - best) / best,
                         "change_vs_fifo_pct": 100 * (vb - fifo) / fifo})
    return pd.DataFrame(rows)


def ablation_table(df: pd.DataFrame) -> pd.DataFrame:
    """Mean metrics per (condition, variant) and Δ% vs full VoltBalance (Table 3)."""
    d = df[df["scheduler"].astype(str) == "voltbalance"]
    g = d.groupby(["power_condition", "ablation"], observed=True)[METRIC_COLS].mean().reset_index()
    out = []
    for cond in COND_ORDER:
        sub = g[g["power_condition"] == cond]
        if sub.empty or "full" not in set(sub["ablation"]):
            continue
        full = sub[sub["ablation"] == "full"].iloc[0]
        for a in ABL_ORDER:
            r = sub[sub["ablation"] == a]
            if r.empty:
                continue
            r = r.iloc[0]
            row = {"condition": cond, "variant": a, "label": ABL_LABEL.get(a, a)}
            for c in METRIC_COLS:
                row[c] = float(r[c])
            for c in ("co2_kg", "energy_kwh", "energy_per_wu"):
                row[f"d_{c}_pct"] = 100 * (float(r[c]) - float(full[c])) / float(full[c]) if full[c] else 0.0
            out.append(row)
    return pd.DataFrame(out)


def fmt_pm(mean: float, std: float, nd: int = 2) -> str:
    return f"{mean:.{nd}f} ± {std:.{nd}f}"


def table1_markdown(df: pd.DataFrame) -> str:
    t = compare_table(df)
    lines = ["| Condition | Scheduler | CO₂ (kg) | Energy (kWh) | kWh/WU | Jobs on time (/8) | Urgent % | "
             "Flexible on-time % | Breach slots | Max breach (kW) | Run time (s) |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in t.iterrows():
        lines.append(
            f"| {str(r['power_condition']).title()} | {SCHED_LABEL.get(str(r['scheduler']), r['scheduler'])} | "
            f"{fmt_pm(r['co2_kg_mean'], r['co2_kg_std'])} | {fmt_pm(r['energy_kwh_mean'], r['energy_kwh_std'])} | "
            f"{fmt_pm(r['energy_per_wu_mean'], r['energy_per_wu_std'], 4)} | "
            f"{fmt_pm(r['jobs_on_time_mean'], r['jobs_on_time_std'], 1)} | "
            f"{fmt_pm(r['urgent_service_pct_mean'], r['urgent_service_pct_std'])} | "
            f"{fmt_pm(r['flexible_ontime_pct_mean'], r['flexible_ontime_pct_std'], 1)} | "
            f"{fmt_pm(r['breach_slots_mean'], r['breach_slots_std'], 1)} | "
            f"{fmt_pm(r['breach_max_kw_mean'], r['breach_max_kw_std'])} | "
            f"{fmt_pm(r['runtime_s_mean'], r['runtime_s_std'], 2)} |")
    return "\n".join(lines)


def benchmark_markdown(summary: list[dict], serial_wall: float | None = None) -> str:
    lines = ["| Workers p | Clean reps | Mean T(p) (s) | Std (s) | Speedup S(p) | Efficiency E(p) | Karp–Flatt e(p) | "
             "Imbalance | Verify |", "|---|---|---|---|---|---|---|---|---|"]
    for r in summary:
        kf = "—" if r["karp_flatt"] is None else f"{r['karp_flatt']:.3f}"
        reps = f"{r['reps']}/{r.get('n_trials', r['reps'])}"
        lines.append(f"| {r['workers']} | {reps} | {r['mean_s']:.2f} | {r['std_s']:.2f} | {r['speedup']:.2f} | "
                     f"{100 * r['efficiency']:.1f}% | {kf} | {r['imbalance']:.2f} | {r['verify'].upper()} |")
    if serial_wall:
        lines.append(f"\nSerial loop (no pool): {serial_wall:.2f} s")
    return "\n".join(lines)


def export_csv(df: pd.DataFrame, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(p, index=False, encoding="utf-8-sig")
    return p
