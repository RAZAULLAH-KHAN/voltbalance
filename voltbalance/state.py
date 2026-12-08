"""SimState: the measured state fed back to the scheduler every slot (feedback loop, A1 Fig. 1)."""

from __future__ import annotations

from dataclasses import dataclass, field

from .allocation import Allocation


@dataclass
class SimState:
    slot: int
    job_remaining_wu: dict[str, float]
    job_running_prev: dict[str, bool]           # ran in the previous slot (restart detection)
    job_ever_started: dict[str, bool]           # first start is free
    job_done_slot: dict[str, int | None]
    flex_backlog: list[list[float]] = field(default_factory=list)  # [arrival slot, WU] FIFO buckets
    flex_arrivals: list[float] = field(default_factory=list)       # measured arrivals of past slots
    last_power_kw: float = 0.0
    last_breach: bool = False
    prev_alloc: Allocation = field(default_factory=Allocation)

    def backlog_wu(self) -> float:
        return float(sum(b[1] for b in self.flex_backlog))

    def active_jobs(self, jobs, t: int) -> list:
        """Released and unfinished jobs at slot t."""
        return [j for j in jobs if j.release <= t and self.job_done_slot[j.id] is None]
