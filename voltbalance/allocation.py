"""Allocation: GPU counts per (workload × GPU type × power level) for one slot (docs 03 §4)."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field

URGENT, FLEX = "urgent", "flexible"


def train_key(job_id: str) -> str:
    return f"train:{job_id}"


def is_train(workload: str) -> bool:
    return workload.startswith("train:")


def job_of(workload: str) -> str:
    return workload.split(":", 1)[1]


class AllocationError(RuntimeError):
    """Raised when an allocation violates the GPU-count invariant (C1)."""


@dataclass
class Allocation:
    # counts[workload][gpu_type][level] = number of GPUs
    counts: dict[str, dict[str, dict[float, int]]] = field(default_factory=dict)
    paused_jobs: set[str] = field(default_factory=set)
    flexible_deferred_wu: float = 0.0
    note: str = ""

    # ---- mutation helpers -------------------------------------------------
    def add(self, workload: str, gtype: str, level: float, n: int) -> None:
        if n == 0:
            return
        by_t = self.counts.setdefault(workload, {}).setdefault(gtype, {})
        by_t[level] = by_t.get(level, 0) + n
        if by_t[level] < 0:
            raise AllocationError(f"negative count for {workload}/{gtype}/{level}")
        if by_t[level] == 0:
            del by_t[level]

    def get(self, workload: str, gtype: str, level: float) -> int:
        return self.counts.get(workload, {}).get(gtype, {}).get(level, 0)

    def n_workload(self, workload: str) -> int:
        return sum(n for by_l in self.counts.get(workload, {}).values() for n in by_l.values())

    def n_type(self, gtype: str) -> int:
        return sum(by_t.get(gtype, {}).get(lv, 0) for by_t in self.counts.values() for lv in by_t.get(gtype, {}))

    def workloads(self) -> list[str]:
        return [w for w in self.counts if self.n_workload(w) > 0]

    def set_level(self, workload: str, level: float) -> None:
        """Move every GPU of `workload` to `level`."""
        by_t = self.counts.get(workload, {})
        for g in list(by_t):
            total = sum(by_t[g].values())
            by_t[g] = {level: total} if total else {}

    def remove_workload(self, workload: str) -> None:
        self.counts.pop(workload, None)

    def active_by_type_level(self) -> dict[str, dict[float, int]]:
        out: dict[str, dict[float, int]] = {}
        for by_t in self.counts.values():
            for g, by_l in by_t.items():
                for lv, n in by_l.items():
                    if n:
                        d = out.setdefault(g, {})
                        d[lv] = d.get(lv, 0) + n
        return out

    def copy(self) -> Allocation:
        return copy.deepcopy(self)

    def validate(self, capacity: dict[str, int]) -> None:
        """Invariant C1: for each type, Σ over workloads and levels ≤ N_g (one level per GPU)."""
        for g, cap in capacity.items():
            used = self.n_type(g)
            if used > cap:
                raise AllocationError(f"{g}: {used} GPUs allocated > {cap} available")
        for w, by_t in self.counts.items():
            for g, by_l in by_t.items():
                if g not in capacity:
                    raise AllocationError(f"unknown GPU type {g} in workload {w}")
                for lv, n in by_l.items():
                    if n < 0 or int(n) != n:
                        raise AllocationError(f"invalid count {n} for {w}/{g}/{lv}")

    def to_flat(self) -> dict[str, int]:
        """Flat columns like `gpus_L4_urgent_0.8` for the time series (the "chosen schedule")."""
        out: dict[str, int] = {}
        for w, by_t in self.counts.items():
            for g, by_l in by_t.items():
                for lv, n in by_l.items():
                    if n:
                        out[f"gpus_{g}_{w}_{lv:.1f}"] = int(n)
        return out
