"""Experiment lists (FR-EXP-01, FR-EXP-03). One function builds each list so every test uses the same list."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace

from ..config import Config, load_config
from .spec import RunSpec

ABLATION_VARIANTS = ("full", "no_power_levels", "no_carbon", "no_lookahead", "no_pausing")


def build_grid(cfg: Config | None = None, **spec_kwargs) -> list[RunSpec]:
    """Main grid: 4 schedulers × 2 power conditions × 5 seeds = 40 runs, in a fixed order."""
    cfg = cfg or load_config()
    e = cfg.experiment
    return [RunSpec(s, c, seed, **spec_kwargs) for s in e.schedulers for c in e.conditions for seed in e.seeds]


def build_ablation_grid(cfg: Config | None = None, conditions: list[str] | None = None,
                        **spec_kwargs) -> list[RunSpec]:
    """Ablation: VoltBalance full + one feature off at a time × 2 conditions × 5 seeds = 50 runs."""
    cfg = cfg or load_config()
    e = cfg.experiment
    conds = conditions or e.conditions
    return [RunSpec("voltbalance", c, seed, ablation=a, **spec_kwargs)
            for a in ABLATION_VARIANTS for c in conds for seed in e.seeds]


def build_mini_grid(n: int = 4, **spec_kwargs) -> list[RunSpec]:
    """Small warm-up batch (benchmark step 3)."""
    return [RunSpec(s, "normal", 1, **spec_kwargs) for s in ("fifo", "reactive", "cadf", "voltbalance")][:n]


def grid_hash(specs: list[RunSpec]) -> str:
    """Hash of the ordered task list (only fields that define the experiment)."""
    keys = [[s.scheduler, s.power_condition, s.seed, s.ablation, s.config_path, s.highs_threads] for s in specs]
    return hashlib.sha256(json.dumps(keys).encode()).hexdigest()[:12]


def with_batch(specs: list[RunSpec], batch_id: str, **changes) -> list[RunSpec]:
    return [replace(s, batch_id=batch_id, **changes) for s in specs]


def order_tasks(specs: list[RunSpec], order: str = "given", est: dict[str, float] | None = None) -> list[RunSpec]:
    """`given` keeps the list order; `longest_first` puts the (expensive) VoltBalance runs first,
    using measured durations from a previous batch when available (docs 04 §5.3)."""
    if order == "given":
        return list(specs)
    if order != "longest_first":
        raise ValueError(f"unknown order {order!r}")
    default_cost = {"voltbalance": 100.0, "cadf": 1.0, "reactive": 1.0, "fifo": 1.0}

    def cost(s: RunSpec) -> float:
        if est and s.run_key in est:
            return est[s.run_key]
        return default_cost.get(s.scheduler, 1.0)

    return sorted(specs, key=lambda s: -cost(s))
