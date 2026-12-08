"""`vb` command-line interface (FR-CLI-01…05). Official report numbers come from these commands."""

from __future__ import annotations

import json
import os
import time
from dataclasses import replace

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(add_completion=False, help="VoltBalance: power- and carbon-aware GPU scheduler simulator "
                                             "with a parallel experiment runner.")
console = Console()
EXTRA = {"allow_extra_args": True, "ignore_unknown_options": True}


def _ints(first: list[int], extra: list[str]) -> list[int]:
    """Accept both `--workers 1 2 4 8` and `--workers 1 --workers 2`."""
    vals = list(first)
    for a in extra:
        for tok in a.replace(",", " ").split():
            if tok.lstrip("-").isdigit():
                vals.append(int(tok))
    return vals


def _progress_printer(total_label: str = ""):
    def cb(e: dict) -> None:
        if e.get("type") == "task_done":
            tr = f" trial {e['trial']}" if "trial" in e else ""
            console.print(f"  [{e.get('done', '?')}/{e.get('total', '?')}]{tr} {e['run_key']} "
                          f"(pid {e.get('worker_pid')}, t={e.get('t', 0):.1f}s) {e.get('status', '')}",
                          highlight=False)
        elif e.get("type") in ("phase", "trial_started", "trial_done"):
            console.print(f"[bold]{e}[/bold]", highlight=False)
    return cb


@app.command()
def simulate(scheduler: str = typer.Option("voltbalance", help="fifo | reactive | cadf | voltbalance"),
             condition: str = typer.Option("normal", help="normal | reduced"),
             seed: int = 1, ablation: str = "full", config: str = "config/default.yaml",
             threads: int = typer.Option(1, help="HiGHS threads"), log: bool = typer.Option(False, help="print the "
                                                                                             "4-phase log per slot"),
             save: bool = typer.Option(True, help="store the run in the database")):
    """Run one simulation and print all metrics (FR-CLI-01)."""
    from .config import load_config
    from .metrics import metrics_hash
    from .simulator import simulate as sim

    cfg = load_config(config)
    if save:
        from .runner.benchmark import run_and_store
        from .runner.spec import RunSpec

        bid, res, _ = run_and_store("single", [RunSpec(scheduler, condition, seed, ablation, config_path=config,
                                                       highs_threads=threads)], 1, backend="serial")
        r = res.results[0]
        if r.status != "done":
            console.print(r.error)
            raise typer.Exit(1)
        m = r.to_dict()
        console.print(f"stored as batch {bid}")
    else:
        res = sim(cfg, scheduler, condition, seed, ablation=ablation, highs_threads=threads, keep_log=log)
        m = res.metrics
        m["metrics_hash"] = metrics_hash(m)
        if log:
            for line in res.log:
                console.print(line, highlight=False)
    t = Table(title=f"{scheduler} | {condition} | seed {seed} | {ablation}")
    t.add_column("metric")
    t.add_column("value", justify="right")
    for k in ("co2_kg", "energy_kwh", "useful_work_wu", "energy_per_wu", "jobs_on_time", "missed_deadlines",
              "total_lateness_slots", "urgent_service_pct", "flexible_ontime_pct", "breach_slots", "breach_max_kw",
              "breach_kwh", "restarts", "fallbacks", "solver_timeouts", "runtime_s", "solver_time_s", "metrics_hash"):
        v = m.get(k)
        t.add_row(k, f"{v:.4f}" if isinstance(v, float) else str(v))
    console.print(t)


@app.command()
def scenario(show: bool = True, condition: str = "reduced", seed: int = 1, config: str = "config/default.yaml"):
    """Print the scenario (GPU table, limit, carbon, demand, jobs)."""
    from .config import load_config
    from .scenario import scenario_payload

    p = scenario_payload(load_config(config), condition, seed)
    t = Table(title="GPU inventory")
    for c in ("type", "count", "tdp_w", "idle_w", "thr_infer", "thr_train", "wu_per_kw"):
        t.add_column(c)
    for g in p["gpus"]:
        t.add_row(*[str(g[c]) for c in ("type", "count", "tdp_w", "idle_w", "thr_infer", "thr_train", "wu_per_kw")])
    console.print(t)
    console.print(p["totals"])
    j = Table(title=f"Training jobs (seed {seed})")
    for c in ("id", "release", "deadline", "work_wu", "max_gpus", "types"):
        j.add_column(c)
    for r in p["jobs"]:
        j.add_row(*[str(r[c]) for c in ("id", "release", "deadline", "work_wu", "max_gpus", "types")])
    console.print(j)
    if show:
        s = Table(title=f"48 slots ({condition})")
        for c in ("clock", "limit_kw", "carbon_actual", "urgent_actual", "flex_actual"):
            s.add_column(c)
        for r in p["slots"]:
            s.add_row(*[str(r[c]) for c in ("clock", "limit_kw", "carbon_actual", "urgent_actual", "flex_actual")])
        console.print(s)


def _print_verify(ver: dict) -> None:
    color = {"pass": "green", "fail": "red"}.get(ver["status"], "yellow")
    console.print(f"verify: [{color}]{ver['status'].upper()}[/{color}] "
                  + (f"{ver.get('n_identical')}/{ver.get('n_runs')} identical" if "n_runs" in ver else ""))
    if ver.get("mismatches"):
        console.print(ver["mismatches"])
    if ver.get("timing_sensitive"):
        console.print(f"timing-sensitive runs: {ver['timing_sensitive']}")


@app.command(context_settings=EXTRA)
def grid(ctx: typer.Context, workers: int = 4, mode: str = "dynamic", order: str = "given",
         backend: str = typer.Option("pool", help="pool | serial | mpi"), config: str = "config/default.yaml"):
    """Run the 40-run grid (FR-CLI-02)."""
    from .config import load_config
    from .runner.benchmark import run_and_store
    from .runner.grid import build_grid, grid_hash

    specs = build_grid(load_config(config), config_path=config)
    console.print(f"40-run grid, hash {grid_hash(specs)}, workers={workers}, mode={mode}, order={order}, "
                  f"backend={backend}")
    bid, res, ver = run_and_store("grid", specs, workers, mode=mode, order=order, backend=backend,
                                  progress=_progress_printer())
    console.print(f"batch {bid}: wall time T({workers}) = {res.wall_time_s:.2f} s")
    _print_verify(ver)


@app.command(context_settings=EXTRA)
def benchmark(ctx: typer.Context, workers: list[int] = typer.Option([1], help="worker counts, e.g. --workers 1 2 4 8"),
              reps: int = 3, mode: str = "dynamic", order: str = "given",
              config: str = typer.Option("config/presets/deterministic.yaml", help="config for the runs"),
              warmup: bool = True, note: str = ""):
    """Speedup benchmark: same 40-run list with each worker count, reps, verify (FR-CLI-03)."""
    from .config import load_config
    from .reporting.tables import benchmark_markdown
    from .runner.benchmark import run_benchmark
    from .runner.grid import build_grid
    from .runner.machine import machine_info, oversubscription_warning

    ws = sorted(set(_ints(workers, ctx.args)))
    info = machine_info()
    console.print(f"machine: {info['cpu_model']} — {info['physical_cores']} physical / {info['logical_cores']} "
                  f"logical cores, {info['ram_gb']} GB RAM")
    for p in ws:
        w = oversubscription_warning(p, info)
        if w:
            console.print(f"[yellow]warning:[/yellow] {w}")
    specs = build_grid(load_config(config), config_path=config)
    t0 = time.perf_counter()
    out = run_benchmark(specs, ws, reps=reps, mode=mode, order=order, warmup=warmup, progress=_progress_printer(),
                        note=note)
    console.print(f"benchmark {out['benchmark_id']} finished in {time.perf_counter() - t0:.0f} s; "
                  f"verify: {out['verify'].upper()}")
    console.print(benchmark_markdown(out["summary"], out["serial_wall_s"]))


@app.command(name="benchmark-extend", context_settings=EXTRA)
def benchmark_extend(ctx: typer.Context, benchmark_id: str = typer.Option(..., "--benchmark"),
                     workers: list[int] = typer.Option([1]), rep: int = typer.Option(..., help="repetition number")):
    """Add replacement repetitions to a stored benchmark (e.g. after a stalled trial), then re-summarise."""
    from .reporting.tables import benchmark_markdown
    from .runner.benchmark import extend_benchmark

    summary = extend_benchmark(benchmark_id, sorted(set(_ints(workers, ctx.args))), rep, _progress_printer())
    console.print(benchmark_markdown(summary))


@app.command(name="benchmark-restat")
def benchmark_restat(benchmark_id: str = typer.Option(..., "--benchmark")):
    """Recompute stall flags (documented 3× rule) and the summary of a stored benchmark."""
    from .reporting.tables import benchmark_markdown
    from .runner.benchmark import restat_benchmark

    s = restat_benchmark(benchmark_id)
    console.print(benchmark_markdown(s))
    for r in s:
        console.print(f"p={r['workers']}: {r['n_stalled']} of {r['n_trials']} trials flagged as stalled; "
                      f"raw mean over all trials {r['mean_all_s']:.2f} s")


@app.command()
def ablation(workers: int = 4, config: str = "config/presets/deterministic.yaml", mode: str = "dynamic",
             order: str = "longest_first"):
    """Ablation batch: VoltBalance full vs one feature off (5 variants × 2 conditions × 5 seeds) (FR-CLI-04)."""
    from .config import load_config
    from .reporting.tables import ablation_table, runs_df
    from .runner.benchmark import run_and_store
    from .runner.grid import build_ablation_grid

    specs = build_ablation_grid(load_config(config), config_path=config)
    bid, res, ver = run_and_store("ablation", specs, workers, mode=mode, order=order, progress=_progress_printer())
    console.print(f"ablation batch {bid}: {len(res.results)} runs in {res.wall_time_s:.1f} s")
    from .storage import db

    at = ablation_table(runs_df(db.get_batch(bid)["runs"]))
    console.print(at[["condition", "label", "co2_kg", "d_co2_kg_pct", "jobs_on_time", "breach_slots",
                      "restarts"]].round(2).to_string(index=False))


@app.command(name="highs-threads", context_settings=EXTRA)
def highs_threads(ctx: typer.Context, threads: list[int] = typer.Option([1]), condition: str = "reduced",
                  seed: int = 4, config: str = "config/presets/deterministic.yaml"):
    """(Could, FR-EXP-04) HiGHS thread study on one VoltBalance run, separate from the main speedup test."""
    from .config import PACKAGE_ROOT
    from .runner.spec import RunSpec
    from .runner.worker import execute_isolated

    rows = []
    for th in sorted(set(_ints(threads, ctx.args))):
        # a fresh process per thread count: HiGHS fixes its thread pool once per process
        r = execute_isolated(RunSpec("voltbalance", condition, seed, config_path=config, highs_threads=th,
                                     write_timeseries=False))
        if r.status != "done" or r.fallbacks:
            console.print(f"[red]threads={th}: status {r.status}, {r.fallbacks} fallbacks[/red]")
        rows.append({"threads": th, "solver_time_s": r.solver_time_s, "runtime_s": r.runtime_s,
                     "co2_kg": r.co2_kg, "fallbacks": r.fallbacks, "metrics_hash": r.metrics_hash[:12]})
        console.print(rows[-1])
    p = PACKAGE_ROOT / "results" / "highs_threads.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    console.print(f"saved {p}")


@app.command()
def report(batch: str = typer.Option(None, help="grid batch id (default: latest)"),
           benchmark_id: str = typer.Option(None, "--benchmark"), ablation_id: str = typer.Option(None, "--ablation"),
           static: str = typer.Option(None, help="benchmark id of a static-mode benchmark"),
           longest_first: str = typer.Option(None, help="benchmark id of a longest-first benchmark"),
           out: str = typer.Option(None, help="output directory (default: reports/)")):
    """Write figures (PNG, 300 dpi), CSV tables and summary Markdown (FR-CLI-05, FR-REP-01..03)."""
    from .reporting.build import build_report

    extra = {k: v for k, v in (("static", static), ("longest_first", longest_first)) if v}
    made = build_report(batch, benchmark_id, ablation_id, extra, out)
    console.print(f"{len(made['figures'])} figures, {len(made['tables'])} tables; summary: {made['summary']}")


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000, reviewer: bool = typer.Option(False, help="read-only mode")):
    """Start the website + API at http://localhost:8000 (FR-CLI-05)."""
    import uvicorn

    if reviewer:
        os.environ["VB_MODE"] = "reviewer"
    uvicorn.run("api.main:app", host=host, port=port, log_level="info")


def _replace(spec, **kw):  # pragma: no cover - helper kept for scripts
    return replace(spec, **kw)


if __name__ == "__main__":
    app()
