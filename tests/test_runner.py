"""T-PAR-01..03 and runner messages (FR-PAR-01..09, FR-EXP-01, FR-EXP-03)."""
import pickle
from dataclasses import replace

import pytest

from voltbalance.runner.benchmark import alternating_orders, karp_flatt, load_balance, summarize_trials
from voltbalance.runner.grid import build_ablation_grid, build_grid, grid_hash, order_tasks
from voltbalance.runner.pool import _blocks, run_pool, run_serial
from voltbalance.runner.spec import RunSpec, RunSummary
from voltbalance.runner.verify import verify


def _small(tmp_out):
    return [RunSpec(s, c, seed, write_timeseries=False, out_dir=tmp_out)
            for s in ("fifo", "reactive", "cadf") for c in ("normal", "reduced") for seed in (1, 2)]


def test_grid_sizes_and_hash(cfg):
    g = build_grid(cfg)
    assert len(g) == 40 and len({s.run_key for s in g}) == 40
    assert grid_hash(g) == grid_hash(build_grid(cfg))
    assert len(build_ablation_grid(cfg)) == 50


def test_t_par_01_serial_1_and_4_workers_identical(tmp_out):
    specs = _small(tmp_out)
    ref = run_serial(specs)
    one = run_pool(specs, 1)
    four = run_pool(specs, 4)
    assert verify(one.results, ref.results)["status"] == "pass"
    v4 = verify(four.results, ref.results)
    assert v4["status"] == "pass" and v4["n_identical"] == len(specs)
    assert len({r.worker_pid for r in four.results}) > 1         # really ran on several processes


def test_t_par_02_order_independent(tmp_out):
    specs = _small(tmp_out)
    a = run_pool(specs, 3)
    b = run_pool(list(reversed(specs)), 3)
    assert [r.run_key for r in a.results] == [r.run_key for r in b.results]
    assert [r.metrics_hash for r in a.results] == [r.metrics_hash for r in b.results]


def test_t_par_03_static_blocks_and_dynamic_queue(tmp_out):
    specs = _small(tmp_out)
    blocks = _blocks(specs, 4)
    assert [len(b) for b in blocks] == [3, 3, 3, 3]
    assert sum(blocks, []) == specs                                    # contiguous blocks in order
    st = run_pool(specs, 4, mode="static")
    assert verify(st.results, run_serial(specs).results)["status"] == "pass"
    dyn = run_pool(specs, 2, mode="dynamic")
    # dynamic: a worker never sits idle while tasks are still waiting → its tasks run back-to-back
    for pid in {r.worker_pid for r in dyn.results}:
        mine = sorted((r for r in dyn.results if r.worker_pid == pid), key=lambda r: r.t_start)
        gaps = [mine[i + 1].t_start - mine[i].t_end for i in range(len(mine) - 1)]
        assert all(g < 0.5 for g in gaps)


def test_verify_detects_mismatch_and_missing():
    ref = [RunSummary("a", "fifo", "normal", 1, "full", metrics_hash="x"),
           RunSummary("b", "fifo", "normal", 2, "full", metrics_hash="y")]
    got = [replace(ref[0], metrics_hash="z")]
    v = verify(got, ref)
    assert v["status"] == "fail" and v["missing"] == ["b"] and v["mismatches"][0]["run_key"] == "a"


def test_result_message_is_small():
    r = run_serial([RunSpec("fifo", "normal", 1, write_timeseries=False)]).results[0]
    assert len(pickle.dumps(r)) < 10_000


def test_speedup_math():
    trials = [{"workers": 1, "wall_time_s": 100, "imbalance_ratio": 1, "verify_status": "pass"},
              {"workers": 1, "wall_time_s": 100, "imbalance_ratio": 1, "verify_status": "pass"},
              {"workers": 4, "wall_time_s": 30, "imbalance_ratio": 1.2, "verify_status": "pass"},
              {"workers": 4, "wall_time_s": 20, "imbalance_ratio": 1.4, "verify_status": "pass"}]
    s = {r["workers"]: r for r in summarize_trials(trials)}
    assert s[4]["speedup"] == pytest.approx(4.0) and s[4]["efficiency"] == pytest.approx(1.0)
    assert karp_flatt(4.0, 4) == pytest.approx(0.0)
    assert karp_flatt(2.0, 4) == pytest.approx((0.5 - 0.25) / 0.75)
    assert alternating_orders([1, 2, 4, 8], 3)[:8] == [(1, 1), (2, 1), (4, 1), (8, 1), (8, 2), (4, 2), (2, 2), (1, 2)]


def test_load_balance_and_ordering():
    rs = [RunSummary("a", "fifo", "normal", 1, "full", worker_pid=1, t_start=0, t_end=10),
          RunSummary("b", "fifo", "normal", 2, "full", worker_pid=2, t_start=0, t_end=2)]
    lb = load_balance(rs, 10, 2)
    assert lb["imbalance_ratio"] == pytest.approx(10 / 6)
    specs = [RunSpec("fifo", "normal", 1), RunSpec("voltbalance", "normal", 1)]
    assert order_tasks(specs, "longest_first")[0].scheduler == "voltbalance"
