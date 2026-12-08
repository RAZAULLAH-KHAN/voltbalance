"""Report figures with Matplotlib, 300 dpi PNG (FR-REP-02, docs 04 §6.3).

Colours follow docs 05 §2.1 (Okabe–Ito, colour-blind safe, validated); every scheduler also has its own
marker and line style so identity never depends on colour alone (NFR-10).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from .tables import ABL_LABEL, ABL_ORDER, SCHED_LABEL, SCHED_ORDER, compare_table  # noqa: E402

SCHED_COLOR = {"fifo": "#E69F00", "reactive": "#56B4E9", "cadf": "#CC79A7", "voltbalance": "#009E73"}
SCHED_MARK = {"fifo": "o", "reactive": "s", "cadf": "^", "voltbalance": "D"}
SCHED_LS = {"fifo": "-", "reactive": "--", "cadf": ":", "voltbalance": "-"}
GPU_COLOR = {"H100": "#1E3A8A", "A100": "#3B82F6", "L4": "#93C5FD"}
LEVEL_ALPHA = {1.0: 1.0, 0.8: 0.7, 0.6: 0.45}
DANGER, INK, MUTED, GRID = "#B91C1C", "#0F172A", "#64748B", "#E2E8F0"
CAPTION = "Simulated data; assumptions in config/default.yaml."

plt.rcParams.update({
    "font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9, "axes.edgecolor": MUTED,
    "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "figure.dpi": 100, "savefig.dpi": 300, "savefig.bbox": "tight",
})

HOURS = np.arange(48) / 2


def _xhours(ax, reduced_window: tuple[int, int] | None = (34, 41), label: bool = True) -> None:
    ax.set_xlim(0, 24)
    ax.set_xticks(range(0, 25, 3))
    ax.set_xticklabels([f"{h:02d}:00" for h in range(0, 25, 3)])
    if reduced_window:
        a, b = reduced_window
        ax.axvspan(a / 2, (b + 1) / 2, color="#94A3B8", alpha=0.18, lw=0)
    if label:
        ax.set_xlabel("Time of day")


def _save(fig, out: Path, name: str, caption: str | None = None) -> Path:
    if caption:
        fig.text(0.01, -0.02, caption, ha="left", va="top", fontsize=7.5, color=MUTED, wrap=True)
    p = out / name
    fig.savefig(p)
    plt.close(fig)
    return p


def _step(values) -> tuple[np.ndarray, np.ndarray]:
    v = np.asarray(values, dtype=float)
    return np.r_[HOURS, 24.0], np.r_[v, v[-1]]


# ----------------------------------------------------------------------------- scheduler results
def fig_power_vs_limit(ts: dict[str, pd.DataFrame], out: Path, condition="reduced", seed=1) -> Path:
    fig, axes = plt.subplots(2, 2, figsize=(10, 5.6), sharex=True, sharey=True)
    for ax, s in zip(axes.flat, SCHED_ORDER, strict=False):
        df = ts.get(s)
        if df is None:
            ax.set_visible(False)
            continue
        x, p = _step(df["power_kw"])
        _, lim = _step(df["limit_kw"])
        ax.fill_between(x, 0, p, step="post", color=SCHED_COLOR[s], alpha=0.25, lw=0)
        ax.step(x, p, where="post", color=SCHED_COLOR[s], lw=2, ls=SCHED_LS[s], label="Actual power")
        ax.step(x, lim, where="post", color=DANGER, lw=1.6, ls=(0, (5, 3)), label="Power limit")
        ax.fill_between(x, lim, p, where=p > lim + 1e-6, step="post", color=DANGER, alpha=0.35, lw=0,
                        label="Breach")
        nb = int((df["breach_kw"] > 1e-6).sum())
        ax.set_title(f"{SCHED_LABEL[s]} — {nb} breach slot{'s' if nb != 1 else ''}", loc="left")
        _xhours(ax, label=ax in axes[1])
        ax.set_ylim(0, 60)
        if ax in axes[:, 0]:
            ax.set_ylabel("Power (kW)")
    axes[0, 0].legend(loc="lower left", fontsize=7.5, ncol=3)
    fig.suptitle(f"Cluster power vs. limit over 24 h ({condition} limit, seed {seed})", x=0.01,
                 ha="left", fontsize=11, color=INK)
    fig.tight_layout()
    return _save(fig, out, "fig01_power_vs_limit.png",
                 "Red areas = slots where power exceeded the limit (breaches). Grey band = reduced-limit window "
                 "17:00–21:00. " + CAPTION)


def fig_carbon_co2(ts: dict[str, pd.DataFrame], out: Path, condition="reduced", seed=1) -> Path:
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 5.6), sharex=True, height_ratios=[1, 1.4])
    any_df = next(iter(ts.values()))
    x, c = _step(any_df["carbon_actual"])
    _, cf = _step(any_df["carbon_forecast"])
    a1.step(x, c, where="post", color=INK, lw=2, label="Actual")
    a1.step(x, cf, where="post", color=MUTED, lw=1.2, ls="--", label="Forecast")
    a1.set_ylabel("gCO₂/kWh")
    a1.set_title("Grid carbon intensity", loc="left")
    a1.legend(loc="upper left", ncol=2, fontsize=7.5)
    _xhours(a1, label=False)
    for s in SCHED_ORDER:
        if s in ts:
            a2.plot(HOURS + 0.25, ts[s]["co2_kg"], color=SCHED_COLOR[s], ls=SCHED_LS[s], marker=SCHED_MARK[s],
                    ms=3.5, lw=2, label=f"{SCHED_LABEL[s]} ({ts[s]['co2_kg'].sum():.0f} kg)")
    a2.set_ylabel("CO₂ per slot (kg)")
    a2.set_title("CO₂ emitted per 30-min slot", loc="left")
    a2.legend(ncol=4, fontsize=7.5, loc="upper left")
    _xhours(a2)
    fig.suptitle(f"Carbon intensity and CO₂ per slot ({condition}, seed {seed})", x=0.01, ha="left",
                 fontsize=11, color=INK)
    fig.tight_layout()
    return _save(fig, out, "fig02_carbon_co2.png",
                 "Two panels share the time axis (no dual y-axis). " + CAPTION)


def _alloc_stack(ax, df: pd.DataFrame, title: str) -> None:
    bottom = np.zeros(48)
    handles = []
    for g in ("H100", "A100", "L4"):
        for lv in (1.0, 0.8, 0.6):
            cols = [c for c in df.columns if c.startswith(f"gpus_{g}_") and c.endswith(f"_{lv:.1f}")]
            v = df[cols].sum(axis=1).to_numpy(dtype=float) if cols else np.zeros(48)
            if v.sum() == 0:
                continue
            ax.bar(HOURS + 0.25, v, width=0.5, bottom=bottom, color=GPU_COLOR[g], alpha=LEVEL_ALPHA[lv],
                   edgecolor="white", linewidth=0.3)
            handles.append(Patch(color=GPU_COLOR[g], alpha=LEVEL_ALPHA[lv], label=f"{g} @ {int(lv * 100)}%"))
            bottom += v
    ax.set_title(title, loc="left")
    ax.set_ylabel("Active GPUs")
    ax.set_ylim(0, 192)
    ax.legend(handles=handles, ncol=5, fontsize=7, loc="upper left")


def fig_allocation(ts: dict[str, pd.DataFrame], out: Path, condition="reduced", seed=1) -> Path:
    fig, axes = plt.subplots(2, 1, figsize=(10, 6.2), sharex=True)
    for ax, s in zip(axes, ("fifo", "voltbalance"), strict=True):
        if s in ts:
            _alloc_stack(ax, ts[s], f"{SCHED_LABEL[s]}: active GPUs by type × power level")
        _xhours(ax, label=ax is axes[-1])
    fig.suptitle(f"The chosen schedule — GPU allocation ({condition}, seed {seed})", x=0.01, ha="left",
                 fontsize=11, color=INK)
    fig.tight_layout()
    return _save(fig, out, "fig03_allocation.png",
                 "Colour = GPU type (navy H100, blue A100, light-blue L4); opacity = power level (solid 100 %, "
                 "70 % = 80 % level, 45 % = 60 % level). " + CAPTION)


def _grouped_bars(ax, tbl: pd.DataFrame, metric: str, ylabel: str, title: str, nd: int = 1) -> None:
    conds = ["normal", "reduced"]
    width = 0.2
    for i, s in enumerate(SCHED_ORDER):
        sub = tbl[tbl["scheduler"].astype(str) == s].set_index(tbl[tbl["scheduler"].astype(str) == s]
                                                                 ["power_condition"].astype(str))
        if sub.empty:
            continue
        means = [float(sub.loc[c, f"{metric}_mean"]) if c in sub.index else 0 for c in conds]
        stds = [float(sub.loc[c, f"{metric}_std"]) if c in sub.index else 0 for c in conds]
        xs = np.arange(len(conds)) + (i - 1.5) * width
        bars = ax.bar(xs, means, width=width * 0.92, yerr=stds, capsize=2.5, color=SCHED_COLOR[s],
                      edgecolor="white", linewidth=0.6, label=SCHED_LABEL[s], error_kw={"elinewidth": 0.8})
        hatch = {"fifo": "", "reactive": "//", "cadf": "..", "voltbalance": ""}[s]
        for b in bars:
            b.set_hatch(hatch)
        for x, m in zip(xs, means, strict=True):
            ax.text(x, m, f"{m:.{nd}f}", ha="center", va="bottom", fontsize=6.5, color=INK)
    ax.set_xticks(range(len(conds)))
    ax.set_xticklabels(["Normal limit", "Reduced limit (17–21 h)"])
    ax.set_ylabel(ylabel)
    ax.set_title(title, loc="left")
    ax.grid(axis="x", visible=False)


def fig_co2_energy_bars(runs: pd.DataFrame, out: Path) -> Path:
    tbl = compare_table(runs)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.8))
    _grouped_bars(a1, tbl, "co2_kg", "CO₂ (kg / day)", "Total CO₂ (lower is better)", 0)
    _grouped_bars(a2, tbl, "energy_per_wu", "kWh per work unit", "Energy per useful work (lower is better)", 3)
    a1.legend(ncol=4, fontsize=7.5, loc="lower center", bbox_to_anchor=(1.1, -0.32))
    fig.suptitle("CO₂ and energy efficiency by scheduler (mean ± std over 5 seeds)", x=0.01, ha="left",
                 fontsize=11, color=INK)
    fig.tight_layout()
    return _save(fig, out, "fig04_co2_energy_bars.png", "Error bars = standard deviation across seeds 1–5. " + CAPTION)


def fig_service_bars(runs: pd.DataFrame, out: Path) -> Path:
    tbl = compare_table(runs)
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.6))
    _grouped_bars(axes[0], tbl, "jobs_on_time", "Jobs on time (of 8)", "Training jobs on time", 1)
    axes[0].set_ylim(0, 9)
    _grouped_bars(axes[1], tbl, "breach_slots", "Slots over the limit", "Power-limit breaches", 1)
    _grouped_bars(axes[2], tbl, "flexible_ontime_pct", "% of flexible WU", "Flexible work on time", 0)
    axes[1].legend(ncol=4, fontsize=7.5, loc="lower center", bbox_to_anchor=(0.5, -0.34))
    fig.suptitle("Deadlines, breaches and service (mean ± std over 5 seeds)", x=0.01, ha="left",
                 fontsize=11, color=INK)
    fig.tight_layout()
    return _save(fig, out, "fig04b_service_bars.png",
                 "Urgent service was 100 % for every scheduler and run (not plotted). " + CAPTION)


def fig_job_gantt(df: pd.DataFrame, jobs: list[dict], out: Path, sched="voltbalance", condition="reduced",
                  seed=1, name="fig05_job_gantt.png") -> Path:
    fig, ax = plt.subplots(figsize=(10, 3.8))
    for i, j in enumerate(jobs):
        y = len(jobs) - 1 - i
        run = df[f"train_running_{j['job_id']}"].to_numpy()
        ax.barh(y, (j["deadline"] - j["release"] + 1) / 2, left=j["release"] / 2, height=0.7, color="#F1F5F9",
                edgecolor="#CBD5E1", lw=0.6)
        for t in range(48):
            if run[t]:
                ax.barh(y, 0.5, left=t / 2, height=0.5, color=SCHED_COLOR[sched], edgecolor="white", lw=0.3)
        ax.plot([(j["deadline"] + 1) / 2] * 2, [y - 0.42, y + 0.42], color=DANGER, lw=1.8)
        if j["done_slot"] is not None:
            ax.text((j["done_slot"] + 1) / 2 + 0.1, y, "✓" if j["on_time"] else "late", va="center", fontsize=8,
                    color="#15803D" if j["on_time"] else DANGER)
        if j["restarts"]:
            ax.text(j["release"] / 2 - 0.15, y, f"⟳{j['restarts']}", va="center", ha="right", fontsize=7,
                    color=MUTED)
    ax.set_yticks(range(len(jobs)))
    ax.set_yticklabels([j["job_id"] for j in reversed(jobs)])
    _xhours(ax)
    ax.grid(axis="y", visible=False)
    ax.legend(handles=[Patch(color="#F1F5F9", ec="#CBD5E1", label="release → deadline window"),
                       Patch(color=SCHED_COLOR[sched], label="running"),
                       plt.Line2D([], [], color=DANGER, lw=1.8, label="deadline")],
              ncol=3, fontsize=7.5, loc="lower left", bbox_to_anchor=(0, -0.38))
    ax.set_title(f"Training-job schedule — {SCHED_LABEL[sched]} ({condition}, seed {seed})", loc="left",
                 fontsize=11, color=INK)
    fig.tight_layout()
    return _save(fig, out, name, "Gaps inside a window are pauses (carbon shifting); ⟳n = restarts. " + CAPTION)


# ----------------------------------------------------------------------------- parallel results
def fig_speedup(summary: list[dict], out: Path, machine: dict, extra: dict[str, list[dict]] | None = None) -> Path:
    fig, ax = plt.subplots(figsize=(5.6, 4))
    ps = [r["workers"] for r in summary]
    ax.plot([1, max(ps)], [1, max(ps)], color=MUTED, ls="--", lw=1.2, label="Ideal S(p) = p")
    phys = machine.get("physical_cores")
    if phys:
        ax.axvline(phys, color="#B45309", ls=":", lw=1.2, label=f"{phys} physical cores")
    sp = [r["speedup"] for r in summary]
    t1 = summary[0]["mean_s"]
    err = [r["speedup"] * np.hypot(r["std_s"] / r["mean_s"], summary[0]["std_s"] / t1) for r in summary]
    ax.errorbar(ps, sp, yerr=err, color="#009E73", marker="D", ms=6, lw=2, capsize=3, label="Measured (dynamic queue)")
    for p, s in zip(ps, sp, strict=True):
        ax.annotate(f"{s:.2f}×", (p, s), textcoords="offset points", xytext=(6, -12), fontsize=8, color=INK)
    styles = {"static": ("#E69F00", "o", "--"), "longest_first": ("#CC79A7", "^", ":")}
    for name, summ in (extra or {}).items():
        c, mk, ls = styles.get(name, ("#56B4E9", "s", "-."))
        ax.plot([r["workers"] for r in summ], [r["speedup"] for r in summ], color=c, marker=mk, ls=ls, lw=1.6,
                label=f"Measured ({name.replace('_', '-')})")
    ax.set_xticks(ps)
    ax.set_xlabel("Workers p")
    ax.set_ylabel("Speedup S(p) = T(1) / T(p)")
    ax.set_title("Speedup of the 40-run grid", loc="left", fontsize=11, color=INK)
    ax.legend(fontsize=7.5, loc="upper left")
    fig.tight_layout()
    return _save(fig, out, "fig06_speedup.png",
                 f"Measured on {machine.get('cpu_model', '?')} ({phys} physical / {machine.get('logical_cores')} "
                 f"logical cores). Mean of reps; error bars propagate the std of T(1) and T(p).")


def fig_efficiency(summary: list[dict], out: Path, machine: dict) -> Path:
    fig, ax = plt.subplots(figsize=(5.6, 4))
    ps = [r["workers"] for r in summary]
    eff = [100 * r["efficiency"] for r in summary]
    bars = ax.bar([str(p) for p in ps], eff, color="#009E73", width=0.55, edgecolor="white")
    phys = machine.get("physical_cores") or 0
    for b, p in zip(bars, ps, strict=True):
        if phys and p > phys:
            b.set_hatch("//")
            b.set_color("#7BC8A4")
    ax.axhline(100, color=MUTED, ls="--", lw=1.2, label="Ideal 100 %")
    for i, e in enumerate(eff):
        ax.text(i, e + 1.5, f"{e:.0f}%", ha="center", fontsize=8, color=INK)
    ax.set_ylim(0, 115)
    ax.set_xlabel("Workers p")
    ax.set_ylabel("Efficiency E(p) = S(p) / p  (%)")
    ax.set_title("Parallel efficiency", loc="left", fontsize=11, color=INK)
    ax.legend(fontsize=7.5, loc="lower left")
    ax.grid(axis="x", visible=False)
    fig.tight_layout()
    return _save(fig, out, "fig07_efficiency.png",
                 "Lighter bar = more workers than physical cores (oversubscription).")


def fig_worker_gantt(panels: list[tuple[str, list[dict], float]], out: Path, name="fig08_worker_gantt.png",
                     title="Worker Gantt chart — which worker ran which experiment") -> Path:
    fig, axes = plt.subplots(len(panels), 1, figsize=(10, 1.1 + 0.42 * sum(
        len({r["worker_pid"] for r in p[1]}) for p in panels) + 0.6 * len(panels)), squeeze=False)
    for ax, (label, runs, wall) in zip(axes[:, 0], panels, strict=True):
        pids = sorted({r["worker_pid"] for r in runs}, key=lambda pid: min(r["t_start"] for r in runs
                                                                           if r["worker_pid"] == pid))
        row = {pid: i for i, pid in enumerate(pids)}
        for r in runs:
            y = len(pids) - 1 - row[r["worker_pid"]]
            ax.barh(y, r["t_end"] - r["t_start"], left=r["t_start"], height=0.72, color=SCHED_COLOR[r["scheduler"]],
                    edgecolor="white", lw=0.8)
        ax.axvline(wall, color=INK, lw=1, ls="--")
        ax.text(wall, len(pids) - 0.4, f" T(p) = {wall:.1f} s", fontsize=7.5, color=INK, va="bottom")
        ax.set_yticks(range(len(pids)))
        ax.set_yticklabels([f"W{len(pids) - i}" for i in range(len(pids))])
        ax.set_title(label, loc="left")
        ax.set_xlim(0, wall * 1.08)
        ax.grid(axis="y", visible=False)
    axes[-1, 0].set_xlabel("Seconds since batch start")
    axes[0, 0].legend(handles=[Patch(color=SCHED_COLOR[s], label=SCHED_LABEL[s]) for s in SCHED_ORDER], ncol=4,
                      fontsize=7.5, loc="lower right", bbox_to_anchor=(1, 1.08))
    fig.suptitle(title, x=0.01, ha="left", fontsize=11, color=INK)
    fig.tight_layout()
    return _save(fig, out, name, "Each bar is one complete experiment; gaps after a worker's last bar are idle time "
                                 "(load imbalance / tail).")


def fig_ablation(abl: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    variants = [a for a in ABL_ORDER if a != "full" and a in set(abl["variant"])]
    conds = ["normal", "reduced"]
    h = 0.36
    for k, cond in enumerate(conds):
        sub = abl[abl["condition"] == cond].set_index("variant")
        vals = [float(sub.loc[v, "d_co2_kg_pct"]) if v in sub.index else 0.0 for v in variants]
        ys = np.arange(len(variants)) + (k - 0.5) * h
        bars = ax.barh(ys, vals, height=h * 0.9, color="#009E73" if cond == "normal" else "#0F766E",
                       alpha=1.0 if cond == "reduced" else 0.55, label=f"{cond.title()} limit", edgecolor="white")
        for y, v, var in zip(ys, vals, variants, strict=True):
            extra = ""
            if var in sub.index:
                r = sub.loc[var]
                flags = []
                if r["breach_slots"] > 0:
                    flags.append(f"{r['breach_slots']:.1f} breaches")
                if r["jobs_on_time"] < 8:
                    flags.append(f"{r['jobs_on_time']:.1f}/8 on time")
                extra = ("  ⚠ " + ", ".join(flags)) if flags else ""
            ax.text(v + (0.1 if v >= 0 else -0.1), y, f"{v:+.1f}%{extra}", va="center",
                    ha="left" if v >= 0 else "right", fontsize=7.5, color=INK)
        del bars
    ax.axvline(0, color=INK, lw=0.8)
    ax.set_yticks(range(len(variants)))
    ax.set_yticklabels([ABL_LABEL[v] for v in variants])
    ax.invert_yaxis()
    ax.set_xlabel("ΔCO₂ vs full VoltBalance (%)   (positive = worse)")
    ax.set_title("Ablation — CO₂ change when one feature is turned off", loc="left", fontsize=11, color=INK)
    lo, hi = ax.get_xlim()
    ax.set_xlim(min(lo, -1), hi + (hi - lo) * 0.45)
    ax.legend(fontsize=7.5, loc="lower right")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    return _save(fig, out, "fig09_ablation.png", "Bigger bar = that feature matters more. Mean over 5 seeds. " + CAPTION)


def fig_scenario(payload: dict, out: Path) -> Path:
    s = pd.DataFrame(payload["slots"])
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.3))
    x, ln = _step(s["limit_normal_kw"])
    _, lr = _step(s["limit_reduced_kw"])
    axes[0].step(x, ln, where="post", color=MUTED, lw=1.6, label="Normal")
    axes[0].step(x, lr, where="post", color=DANGER, lw=1.8, ls=(0, (5, 3)), label="Reduced")
    axes[0].set_ylim(0, 60)
    axes[0].set_ylabel("Power limit (kW)")
    axes[0].set_title("Power limit", loc="left")
    axes[0].legend(fontsize=7.5, loc="lower left")
    x, c = _step(s["carbon_actual"])
    axes[1].step(x, c, where="post", color=INK, lw=1.8, label="Actual")
    _, cf = _step(s["carbon_forecast"])
    axes[1].step(x, cf, where="post", color=MUTED, lw=1.1, ls="--", label="Forecast")
    axes[1].set_ylabel("gCO₂/kWh")
    axes[1].set_title("Carbon intensity", loc="left")
    axes[1].legend(fontsize=7.5, loc="lower left")
    x, u = _step(s["urgent_actual"])
    axes[2].fill_between(x, 0, u, step="post", color="#3B82F6", alpha=0.3, lw=0)
    axes[2].step(x, u, where="post", color="#1E3A8A", lw=1.8, label="Urgent (actual)")
    _, f = _step(s["flex_actual"])
    axes[2].step(x, f, where="post", color="#B45309", lw=1.6, ls="--", label="Flexible (actual)")
    axes[2].set_ylabel("Work units per slot")
    axes[2].set_title("Inference demand", loc="left")
    axes[2].legend(fontsize=7.5, loc="upper left")
    for ax in axes:
        _xhours(ax)
        ax.set_xticks(range(0, 25, 6))
        ax.set_xticklabels([f"{h:02d}:00" for h in range(0, 25, 6)])
    fig.suptitle(f"Scenario inputs (seed {payload['seed']})", x=0.01, ha="left", fontsize=11, color=INK)
    fig.tight_layout()
    return _save(fig, out, "fig00_scenario.png", "Grey band = reduced-limit window 17:00–21:00. " + CAPTION)


def fig_highs_threads(rows: list[dict], out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(5.6, 3.6))
    th = [r["threads"] for r in rows]
    ax.plot(th, [r["solver_time_s"] for r in rows], color="#009E73", marker="D", lw=2)
    for r in rows:
        ax.annotate(f"{r['solver_time_s']:.1f}s", (r["threads"], r["solver_time_s"]), textcoords="offset points",
                    xytext=(5, 5), fontsize=8)
    ax.set_xticks(th)
    ax.set_xlabel("HiGHS threads (single process)")
    ax.set_ylabel("Total solver time per run (s)")
    ax.set_ylim(0, max(r["solver_time_s"] for r in rows) * 1.3)
    ax.set_title("HiGHS thread study (one VoltBalance run)", loc="left", fontsize=11, color=INK)
    fig.tight_layout()
    return _save(fig, out, "fig10_highs_threads.png", "Separate from the main speedup test (A2 §3.2).")
