"""Messages between the coordinator and the workers (docs 03 §6.1, FR-PAR-04).

RunSpec (≈200 bytes) goes coordinator → worker; RunSummary (< 10 KB, summary numbers only) comes back.
Large time series are written to disk by the worker; only the file path is returned.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class RunSpec:
    scheduler: str                   # fifo | reactive | cadf | voltbalance
    power_condition: str             # normal | reduced
    seed: int
    ablation: str = "full"           # full | no_power_levels | no_carbon | no_lookahead | no_pausing
    config_path: str = "config/default.yaml"
    highs_threads: int = 1
    write_timeseries: bool = True
    out_dir: str = "results/ts"
    batch_id: str = "adhoc"

    @property
    def run_key(self) -> str:
        return f"{self.scheduler}|{self.power_condition}|s{self.seed}|{self.ablation}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["run_key"] = self.run_key
        return d


@dataclass
class RunSummary:
    run_key: str
    scheduler: str
    power_condition: str
    seed: int
    ablation: str
    status: str = "done"                         # done | failed
    co2_kg: float = 0.0
    energy_kwh: float = 0.0
    useful_work_wu: float = 0.0
    energy_per_wu: float = 0.0
    jobs_on_time: int = 0
    missed_deadlines: int = 0
    total_lateness_slots: int = 0
    urgent_service_pct: float = 0.0
    flexible_ontime_pct: float = 0.0
    avg_flex_delay_slots: float = 0.0
    breach_slots: int = 0
    breach_max_kw: float = 0.0
    breach_kwh: float = 0.0
    restarts: int = 0
    solver_timeouts: int = 0
    fallbacks: int = 0
    util_H100: float = 0.0
    util_A100: float = 0.0
    util_L4: float = 0.0
    runtime_s: float = 0.0
    solver_time_s: float = 0.0
    scheduler_time_s: float = 0.0
    worker_pid: int = 0
    t_start: float = 0.0                         # relative to the batch start t0 (Gantt)
    t_end: float = 0.0
    timeseries_path: str | None = None
    metrics_hash: str = ""
    error: str | None = None
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> RunSummary:
        names = cls.__dataclass_fields__.keys()
        return cls(**{k: v for k, v in d.items() if k in names})
