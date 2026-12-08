"""SQLite storage for metadata and run summaries (docs 03 §7.3). Time series live in Parquet files.

Implementation note: plain `sqlite3` (stdlib) with the table layout of docs 03 §7.3, instead of SQLModel,
to keep the dependency list short. Per-run job records and solver logs are stored in the JSON sidecar
written next to each run's Parquet file.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from ..config import PACKAGE_ROOT

SCHEMA = """
CREATE TABLE IF NOT EXISTS machine (
  id TEXT PRIMARY KEY, hostname TEXT, cpu_model TEXT, physical_cores INT, logical_cores INT,
  ram_gb REAL, os TEXT, python_version TEXT);
CREATE TABLE IF NOT EXISTS config_preset (
  id TEXT PRIMARY KEY, name TEXT, yaml TEXT, config_hash TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS batch (
  id TEXT PRIMARY KEY, kind TEXT, config_id TEXT, grid_hash TEXT, backend TEXT, mode TEXT, task_order TEXT,
  workers INT, status TEXT, n_tasks INT, wall_time_s REAL, verify_status TEXT, verify_detail TEXT,
  git_commit TEXT, versions TEXT, machine_id TEXT, benchmark_id TEXT, created_at TEXT, finished_at TEXT,
  error TEXT);
CREATE TABLE IF NOT EXISTS run (
  id TEXT PRIMARY KEY, batch_id TEXT, run_key TEXT, scheduler TEXT, power_condition TEXT, ablation TEXT,
  seed INT, status TEXT, co2_kg REAL, energy_kwh REAL, useful_work_wu REAL, energy_per_wu REAL,
  jobs_on_time INT, missed_deadlines INT, total_lateness_slots INT, urgent_service_pct REAL,
  flexible_ontime_pct REAL, avg_flex_delay_slots REAL, breach_slots INT, breach_max_kw REAL, breach_kwh REAL,
  restarts INT, solver_timeouts INT, fallbacks INT, util_H100 REAL, util_A100 REAL, util_L4 REAL,
  runtime_s REAL, solver_time_s REAL, scheduler_time_s REAL, worker_pid INT, t_start REAL, t_end REAL,
  timeseries_path TEXT, metrics_hash TEXT, error TEXT, created_at TEXT);
CREATE INDEX IF NOT EXISTS ix_run_batch ON run(batch_id);
CREATE TABLE IF NOT EXISTS benchmark (
  id TEXT PRIMARY KEY, created_at TEXT, finished_at TEXT, grid_hash TEXT, mode TEXT, task_order TEXT, reps INT,
  workers_list TEXT, reference_batch_id TEXT, serial_wall_s REAL, machine_id TEXT, machine TEXT, status TEXT,
  summary TEXT, verify_status TEXT, git_commit TEXT, versions TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS bench_trial (
  benchmark_id TEXT, workers INT, rep INT, batch_id TEXT, wall_time_s REAL, busy_time_s REAL,
  max_worker_busy_s REAL, imbalance_ratio REAL, verify_status TEXT, mode TEXT, task_order TEXT, stalled INT DEFAULT 0);
"""

RUN_COLS = ["co2_kg", "energy_kwh", "useful_work_wu", "energy_per_wu", "jobs_on_time", "missed_deadlines",
            "total_lateness_slots", "urgent_service_pct", "flexible_ontime_pct", "avg_flex_delay_slots",
            "breach_slots", "breach_max_kw", "breach_kwh", "restarts", "solver_timeouts", "fallbacks",
            "util_H100", "util_A100", "util_L4", "runtime_s", "solver_time_s", "scheduler_time_s",
            "worker_pid", "t_start", "t_end", "timeseries_path", "metrics_hash", "error"]


def db_path() -> Path:
    p = Path(os.environ.get("VB_DB", "data/voltbalance.db"))
    return p if p.is_absolute() else PACKAGE_ROOT / p


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def new_id(prefix: str = "") -> str:
    return prefix + datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]


@contextmanager
def connect():
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(SCHEMA)
        cols = {r[1] for r in con.execute("PRAGMA table_info(bench_trial)")}
        if "stalled" not in cols:
            con.execute("ALTER TABLE bench_trial ADD COLUMN stalled INT DEFAULT 0")
        yield con
        con.commit()
    finally:
        con.close()


def rows(cur) -> list[dict]:
    return [dict(r) for r in cur.fetchall()]


# --------------------------------------------------------------------------- machine / config
def save_machine(info: dict) -> str:
    mid = f"{info['hostname']}-{info['physical_cores']}c{info['logical_cores']}t"
    with connect() as con:
        con.execute("INSERT OR REPLACE INTO machine VALUES (?,?,?,?,?,?,?,?)",
                    (mid, info["hostname"], info["cpu_model"], info["physical_cores"], info["logical_cores"],
                     info["ram_gb"], info["os"], info["python_version"]))
    return mid


def save_preset(name: str, yaml_text: str, config_hash: str) -> dict:
    pid = "".join(ch if ch.isalnum() else "-" for ch in name.lower()).strip("-") or "preset"
    with connect() as con:
        con.execute("INSERT OR REPLACE INTO config_preset VALUES (?,?,?,?,?)",
                    (pid, name, yaml_text, config_hash, now()))
    return {"id": pid, "name": name, "config_hash": config_hash}


def list_presets() -> list[dict]:
    with connect() as con:
        return rows(con.execute("SELECT id, name, config_hash, created_at FROM config_preset ORDER BY created_at"))


def get_preset(pid: str) -> dict | None:
    with connect() as con:
        r = con.execute("SELECT * FROM config_preset WHERE id=?", (pid,)).fetchone()
        return dict(r) if r else None


# --------------------------------------------------------------------------- batches & runs
def create_batch(kind: str, *, workers: int, mode: str, order: str, backend: str, grid_hash: str, n_tasks: int,
                 config_id: str = "default", machine_id: str | None = None, git_commit: str = "",
                 versions: dict | None = None, benchmark_id: str | None = None, batch_id: str | None = None) -> str:
    bid = batch_id or new_id("b-")
    with connect() as con:
        con.execute(
            "INSERT INTO batch (id, kind, config_id, grid_hash, backend, mode, task_order, workers, status, n_tasks,"
            " git_commit, versions, machine_id, benchmark_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (bid, kind, config_id, grid_hash, backend, mode, order, workers, "running", n_tasks, git_commit,
             json.dumps(versions or {}), machine_id, benchmark_id, now()))
    return bid


def finish_batch(bid: str, *, status: str, wall_time_s: float | None, verify: dict | None = None,
                 error: str | None = None) -> None:
    with connect() as con:
        con.execute("UPDATE batch SET status=?, wall_time_s=?, verify_status=?, verify_detail=?, finished_at=?,"
                    " error=? WHERE id=?",
                    (status, wall_time_s, (verify or {}).get("status", "n/a"), json.dumps(verify or {}), now(),
                     error, bid))


def save_runs(bid: str, results) -> None:
    with connect() as con:
        for r in results:
            d = r.to_dict()
            con.execute(
                f"INSERT OR REPLACE INTO run (id, batch_id, run_key, scheduler, power_condition, ablation, seed,"
                f" status, {', '.join(RUN_COLS)}, created_at) VALUES ({', '.join(['?'] * (9 + len(RUN_COLS)))})",
                [f"{bid}:{r.run_key}", bid, r.run_key, r.scheduler, r.power_condition, r.ablation, r.seed,
                 r.status] + [d.get(c) for c in RUN_COLS] + [now()])


def get_batch(bid: str) -> dict | None:
    with connect() as con:
        b = con.execute("SELECT * FROM batch WHERE id=?", (bid,)).fetchone()
        if not b:
            return None
        out = dict(b)
        out["verify_detail"] = json.loads(out["verify_detail"] or "{}")
        out["versions"] = json.loads(out["versions"] or "{}")
        out["runs"] = rows(con.execute("SELECT * FROM run WHERE batch_id=? ORDER BY scheduler, power_condition,"
                                       " ablation, seed", (bid,)))
        return out


def list_batches(kind: str | None = None, limit: int = 200) -> list[dict]:
    q = "SELECT id, kind, grid_hash, backend, mode, task_order, workers, status, n_tasks, wall_time_s," \
        " verify_status, benchmark_id, created_at, finished_at FROM batch"
    args: list = []
    if kind:
        q += " WHERE kind=?"
        args.append(kind)
    q += " ORDER BY created_at DESC LIMIT ?"
    args.append(limit)
    with connect() as con:
        return rows(con.execute(q, args))


def latest_batch(kind: str, status: str = "done") -> dict | None:
    with connect() as con:
        r = con.execute("SELECT id FROM batch WHERE kind=? AND status=? ORDER BY created_at DESC LIMIT 1",
                        (kind, status)).fetchone()
    return get_batch(r["id"]) if r else None


def list_runs(**filters) -> list[dict]:
    q, args = "SELECT r.*, b.kind AS batch_kind FROM run r LEFT JOIN batch b ON r.batch_id=b.id WHERE 1=1", []
    for k in ("scheduler", "power_condition", "seed", "batch_id", "status", "ablation"):
        if filters.get(k) not in (None, ""):
            q += f" AND r.{k}=?"
            args.append(filters[k])
    if filters.get("kind"):
        q += " AND b.kind=?"
        args.append(filters["kind"])
    q += " ORDER BY r.created_at DESC LIMIT ?"
    args.append(int(filters.get("limit") or 500))
    with connect() as con:
        return rows(con.execute(q, args))


def get_run(run_id: str) -> dict | None:
    with connect() as con:
        r = con.execute("SELECT * FROM run WHERE id=?", (run_id,)).fetchone()
        return dict(r) if r else None


def delete_run(run_id: str) -> bool:
    with connect() as con:
        cur = con.execute("DELETE FROM run WHERE id=?", (run_id,))
        return cur.rowcount > 0


def delete_batch(bid: str) -> bool:
    with connect() as con:
        con.execute("DELETE FROM run WHERE batch_id=?", (bid,))
        cur = con.execute("DELETE FROM batch WHERE id=?", (bid,))
        return cur.rowcount > 0


# --------------------------------------------------------------------------- benchmarks
def create_benchmark(*, grid_hash: str, mode: str, order: str, reps: int, workers_list: list[int],
                     machine_id: str, machine: dict, git_commit: str, versions: dict, note: str = "",
                     benchmark_id: str | None = None) -> str:
    bid = benchmark_id or new_id("bm-")
    with connect() as con:
        con.execute("INSERT INTO benchmark (id, created_at, grid_hash, mode, task_order, reps, workers_list,"
                    " machine_id, machine, status, git_commit, versions, note) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (bid, now(), grid_hash, mode, order, reps, json.dumps(workers_list), machine_id,
                     json.dumps(machine), "running", git_commit, json.dumps(versions), note))
    return bid


def update_benchmark(bid: str, **fields) -> None:
    sets, args = [], []
    for k, v in fields.items():
        sets.append(f"{k}=?")
        args.append(json.dumps(v) if isinstance(v, dict | list) else v)
    args.append(bid)
    with connect() as con:
        con.execute(f"UPDATE benchmark SET {', '.join(sets)} WHERE id=?", args)


def save_trial(bm_id: str, trial: dict) -> None:
    with connect() as con:
        con.execute("INSERT INTO bench_trial (benchmark_id, workers, rep, batch_id, wall_time_s, busy_time_s,"
                    " max_worker_busy_s, imbalance_ratio, verify_status, mode, task_order, stalled)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (bm_id, trial["workers"], trial["rep"], trial["batch_id"], trial["wall_time_s"],
                     trial["busy_time_s"], trial["max_worker_busy_s"], trial["imbalance_ratio"],
                     trial["verify_status"], trial["mode"], trial["order"], int(trial.get("stalled", 0))))


def set_trial_stalled(bm_id: str, batch_id: str, stalled: int) -> None:
    with connect() as con:
        con.execute("UPDATE bench_trial SET stalled=? WHERE benchmark_id=? AND batch_id=?", (stalled, bm_id, batch_id))


def get_benchmark(bid: str) -> dict | None:
    with connect() as con:
        b = con.execute("SELECT * FROM benchmark WHERE id=?", (bid,)).fetchone()
        if not b:
            return None
        out = dict(b)
        for k in ("workers_list", "machine", "summary", "versions"):
            out[k] = json.loads(out[k]) if out.get(k) else None
        out["trials"] = rows(con.execute("SELECT * FROM bench_trial WHERE benchmark_id=? ORDER BY workers, rep",
                                         (bid,)))
        return out


def list_benchmarks(limit: int = 100) -> list[dict]:
    with connect() as con:
        return rows(con.execute("SELECT id, created_at, finished_at, grid_hash, mode, task_order, reps,"
                                " workers_list, status, verify_status, serial_wall_s, note FROM benchmark"
                                " ORDER BY created_at DESC LIMIT ?", (limit,)))


def latest_benchmark(status: str = "done") -> dict | None:
    with connect() as con:
        r = con.execute("SELECT id FROM benchmark WHERE status=? ORDER BY created_at DESC LIMIT 1",
                        (status,)).fetchone()
    return get_benchmark(r["id"]) if r else None
