# VoltBalance — A Power- and Carbon-Aware Scheduler for Shared GPU Clusters

*(formerly GreenSched)* · CSC-440 Parallel and Distributed Computing · Namal University, Mianwali
Team: Razaullah Khan (NUM-BSCS-2023-28), Ejaz Ahmed (NUM-BSCS-2023-02) · Instructor: Dr. Muzamil Ahmed

VoltBalance simulates a shared data centre with **192 GPUs (32 H100, 64 A100, 96 L4)** over one day
(**48 half-hour slots**). Chat requests (urgent, flexible) and **8 training jobs** compete for GPUs under a
**power limit** (normal 45 kW, reduced to 30 kW from 17:00–21:00) and an hourly **carbon-intensity** pattern.
Four schedulers choose the **GPU type, power level (100/80/60 %)**, and whether work waits or pauses:

| Scheduler | Idea |
|---|---|
| FIFO | arrival order, all GPUs at 100 %, ignores limit and carbon |
| Reactive | FIFO + throttle ladder raised only *after* a measured breach |
| CADF | carbon-aware earliest-deadline-first, greedy limit check |
| **VoltBalance** | rolling-horizon **MILP (HiGHS)** minimising CO₂ s.t. limit, urgent service, deadlines |

The PDC core is a **parallel experiment runner**: the 40 independent experiments
(4 schedulers × 2 power conditions × 5 seeds) run on a **`ProcessPoolExecutor` with a shared task queue**
(one task per experiment), with **1, 2, 4, 8 workers**, HiGHS at **1 thread per worker**, a
**correctness check** against the serial reference, and speedup / efficiency / Karp–Flatt / load-balance analysis.

## Setup

```bash
python -m pip install -e ".[dev]"          # Python 3.11+
cd web && npm install && npm run build      # website (Node 20+); on npm 11 run `npm install-scripts approve esbuild` once
```

## Commands

```bash
vb simulate --scheduler voltbalance --condition reduced --seed 1     # one run, prints all metrics
vb scenario --condition reduced --seed 1                             # GPU table, jobs, 48-slot inputs
vb grid --workers 4 [--mode dynamic|static] [--order given|longest_first] [--backend pool|serial]
vb benchmark --workers 1 2 4 8 --reps 3                              # official speedup numbers (web server stopped)
vb ablation --workers 6                                              # 5 variants × 2 conditions × 5 seeds
vb highs-threads --threads 1 2 4 8                                   # optional HiGHS thread study
vb report                                                            # figures (300 dpi), CSV tables, summary.md
vb serve                                                             # website + API on http://localhost:8000
VB_MODE=reviewer vb serve                                            # read-only demo mode  (or: vb serve --reviewer)
bash scripts/run_experiments.sh                                      # the full official pipeline E1–E5
```

## Layout

```
config/default.yaml            all model numbers (assumptions are labelled); presets/deterministic.yaml for benchmarks
voltbalance/                   core: config, cluster, scenario, forecast, state, allocation, simulator, metrics
voltbalance/schedulers/        fifo, reactive, cadf, voltbalance_milp (HiGHS via highspy)
voltbalance/runner/            spec, grid, worker, pool (serial/dynamic/static), verify, benchmark, machine, mpi_pool
voltbalance/storage/           SQLite (data/voltbalance.db) + Parquet time series (results/ts/)
voltbalance/reporting/         Matplotlib figures, tables, report builder
api/                           FastAPI REST + Server-Sent Events + job manager (one batch at a time)
web/                           React 18 + TypeScript + Vite + Recharts + TanStack Query dashboard (9 pages)
tests/                         pytest: T-SCN, T-SIM, T-SCH, T-MET, T-PAR, API-01..03
reports/                       generated figures, tables and the final report
```

## Testing

```bash
python -m pytest -q            # 43 tests (≈1 min); core coverage 87 %
python -m pytest --cov=voltbalance --cov-report=term
ruff check voltbalance api tests
cd web && npx vitest run
```

## Honesty notes

* Everything is simulated; power/throughput/carbon/demand numbers are assumptions (see `config/default.yaml`).
* Speedups are measured on the machine recorded with each benchmark; published figures from other tools
  (mpi4py.futures, Ray Tune, HiGHS) are related work only, never VoltBalance results.
