"""Integration tests: benchmark coordinator (FR-PAR-07/09/10), storage, report figures/tables (FR-REP-01..03), CLI."""
import os

from typer.testing import CliRunner

from voltbalance.cli import app
from voltbalance.runner.benchmark import (
    extend_benchmark,
    restat_benchmark,
    run_and_store,
    run_benchmark,
    trial_stalled,
)
from voltbalance.runner.spec import RunSpec, RunSummary
from voltbalance.storage import db

runner = CliRunner()


def _specs(ts=False):
    return [RunSpec(s, c, 1, write_timeseries=ts) for s in ("fifo", "reactive", "cadf") for c in ("normal", "reduced")]


def test_benchmark_end_to_end_and_storage(monkeypatch):
    import voltbalance.runner.benchmark as B
    import voltbalance.runner.grid as G

    small = _specs()
    out = run_benchmark(small, [1, 2], reps=2, warmup=True, note="test")
    assert out["verify"] == "pass" and {r["workers"] for r in out["summary"]} == {1, 2}
    bm = db.get_benchmark(out["benchmark_id"])
    assert len(bm["trials"]) == 4 and bm["reference_batch_id"] and bm["machine"]["logical_cores"] >= 1
    s = restat_benchmark(out["benchmark_id"])
    assert s[0]["n_trials"] == 2 and s[0]["n_stalled"] == 0
    # extend: same task list required — patch build_grid to return the small list
    monkeypatch.setattr(G, "build_grid", lambda cfg=None, **kw: [RunSpec(**{**x.__dict__, **kw}) for x in small])
    monkeypatch.setattr(B, "grid_hash", lambda specs: bm["grid_hash"])
    s2 = extend_benchmark(out["benchmark_id"], [2], rep=3)
    assert next(r for r in s2 if r["workers"] == 2)["n_trials"] == 3
    assert db.list_benchmarks()[0]["id"] == out["benchmark_id"]
    assert db.latest_benchmark()["id"] == out["benchmark_id"]


def test_stall_rule():
    ref = [RunSummary("a", "voltbalance", "normal", 1, "full", runtime_s=25.0)]
    ok = [RunSummary("a", "voltbalance", "normal", 1, "full", runtime_s=30.0)]
    bad = [RunSummary("a", "voltbalance", "normal", 1, "full", runtime_s=200.0)]
    tiny = [RunSummary("a", "voltbalance", "normal", 1, "full", runtime_s=0.5)]
    assert not trial_stalled(ok, ref) and trial_stalled(bad, ref)
    assert not trial_stalled(tiny, [RunSummary("a", "fifo", "normal", 1, "full", runtime_s=0.01)])


def test_grid_batch_report_and_csv(tmp_path):
    bid, res, ver = run_and_store("grid", _specs(ts=True), 2)
    assert ver["status"] in ("pass", "n/a") and len(res.results) == 6
    b = db.get_batch(bid)
    assert b["status"] == "done" and len(b["runs"]) == 6 and os.path.exists(b["runs"][0]["timeseries_path"])
    bid1, _, _ = run_and_store("grid", _specs(ts=True), 1, backend="serial")
    bid2, _, ver2 = run_and_store("grid", _specs(ts=True), 3)
    assert ver2["status"] == "pass"                       # verified against the stored 1-worker batch
    from voltbalance.reporting.build import build_report
    made = build_report(grid_id=bid2, out_dir=tmp_path)
    names = {os.path.basename(p) for p in made["figures"]}
    assert {"fig00_scenario.png", "fig01_power_vs_limit.png", "fig04_co2_energy_bars.png"} <= names
    assert (tmp_path / "tables" / "table1_compare.csv").exists()
    assert "Table 1" in open(made["summary"], encoding="utf-8").read()
    assert db.delete_batch(bid1) and not db.get_batch(bid1)


def test_cli_commands():
    r = runner.invoke(app, ["simulate", "--scheduler", "cadf", "--condition", "reduced", "--seed", "2", "--no-save"])
    assert r.exit_code == 0 and "co2_kg" in r.output
    r = runner.invoke(app, ["simulate", "--scheduler", "fifo", "--condition", "normal", "--seed", "1"])
    assert r.exit_code == 0 and "stored as batch" in r.output
    r = runner.invoke(app, ["scenario", "--no-show", "--seed", "3"])
    assert r.exit_code == 0 and "H100" in r.output and "J8" in r.output
    r = runner.invoke(app, ["--help"])
    assert r.exit_code == 0 and "benchmark" in r.output


def test_presets_roundtrip():
    rec = db.save_preset("My Preset", "meta: {name: x}", "abc")
    assert rec["id"] == "my-preset" and db.get_preset("my-preset")["config_hash"] == "abc"
    assert any(p["id"] == "my-preset" for p in db.list_presets())
