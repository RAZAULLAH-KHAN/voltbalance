"""Scheduler registry: FIFO, Reactive, CADF and VoltBalance (MILP)."""

from __future__ import annotations

from .cadf import CADFScheduler
from .fifo import FIFOScheduler
from .reactive import ReactiveScheduler
from .voltbalance_milp import ABLATIONS, VoltBalanceScheduler

SCHEDULERS = ("fifo", "reactive", "cadf", "voltbalance")


def make_scheduler(name: str, ablation: str = "full", highs_threads: int | None = None):
    """Create a fresh scheduler instance (schedulers may keep per-run state, e.g. Reactive's ladder step)."""
    name = name.lower()
    if name == "fifo":
        return FIFOScheduler()
    if name == "reactive":
        return ReactiveScheduler()
    if name == "cadf":
        return CADFScheduler()
    if name == "voltbalance":
        return VoltBalanceScheduler(ablation=ablation, highs_threads=highs_threads)
    raise ValueError(f"unknown scheduler {name!r}; choose from {SCHEDULERS}")


__all__ = ["SCHEDULERS", "ABLATIONS", "make_scheduler", "FIFOScheduler", "ReactiveScheduler",
           "CADFScheduler", "VoltBalanceScheduler"]
