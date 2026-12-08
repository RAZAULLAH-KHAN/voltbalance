"""Configuration loading and validation (Pydantic v2).

`config/default.yaml` is the single source of all numbers. Every value not tagged [A1]/[A2]
in the design documents is an [ASSUMPTION] and can be changed here.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, model_validator

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PACKAGE_ROOT / "config" / "default.yaml"


class Meta(BaseModel):
    name: str = "default"
    version: int = 1


class TimeCfg(BaseModel):
    slots: int = 48
    slot_minutes: int = 30

    @property
    def slot_hours(self) -> float:
        return self.slot_minutes / 60.0


class GPUCfg(BaseModel):
    count: int = Field(ge=0)
    tdp_w: float = Field(gt=0)
    idle_w: float = Field(ge=0)
    thr_infer: float = Field(ge=0)
    thr_train: float = Field(ge=0)


class PowerLimitCfg(BaseModel):
    normal_kw: float = Field(gt=0)
    reduced_kw: float = Field(gt=0)
    reduced_slots: tuple[int, int] = (34, 41)


class CarbonCfg(BaseModel):
    hourly_g_per_kwh: list[float]
    noise_actual_pct: float = 3
    forecast_error_pct: float = 5

    @model_validator(mode="after")
    def _check(self) -> CarbonCfg:
        if len(self.hourly_g_per_kwh) != 24:
            raise ValueError("carbon.hourly_g_per_kwh must have 24 hourly values")
        return self


class UrgentCfg(BaseModel):
    base_wu: float = 22
    peak_wu: float = 58
    peak_hours: tuple[int, int] = (18, 21)
    noise_pct: float = 8
    forecast_error_pct: float = 10
    safety_margin: float = 0.10


class FlexibleCfg(BaseModel):
    mean_wu: float = 18
    noise_pct: float = 15
    max_delay_slots: int = 6


class DemandCfg(BaseModel):
    urgent: UrgentCfg
    flexible: FlexibleCfg


class JobCfg(BaseModel):
    id: str
    release: int
    deadline: int
    work_wu: float
    max_gpus: int
    types: list[str]


class JitterCfg(BaseModel):
    work_pct: float = 10
    release_slots: int = 1


class JobsCfg(BaseModel):
    list: list[JobCfg]
    jitter: JitterCfg = JitterCfg()
    restart_cost_wu: float = 5


class WeightsCfg(BaseModel):
    flex_backlog: float = 0.002
    restart: float = 0.05
    urgent_slack: float = 1000
    power_slack: float = 1000
    deadline_slack: float = 100
    flex_late_slack: float = 10
    energy_tiebreak: float = 1e-4


class VoltBalanceCfg(BaseModel):
    horizon_slots: int = 8
    weights: WeightsCfg = WeightsCfg()
    pace_safety: float = 0.7
    aggregate_capacity_frac: float = 0.6


class SolverCfg(BaseModel):
    threads: int = 1
    time_limit_s: float = 20
    mip_rel_gap: float = 0.01
    random_seed: int = 0
    mip_max_nodes: int | None = None


class ExperimentCfg(BaseModel):
    schedulers: list[str] = ["fifo", "reactive", "cadf", "voltbalance"]
    conditions: list[str] = ["normal", "reduced"]
    seeds: list[int] = [1, 2, 3, 4, 5]
    workers: list[int] = [1, 2, 4, 8]
    reps: int = 3


class Config(BaseModel):
    meta: Meta = Meta()
    time: TimeCfg = TimeCfg()
    gpus: dict[str, GPUCfg]
    power_levels: dict[str, float]
    power_limit: PowerLimitCfg
    carbon: CarbonCfg
    demand: DemandCfg
    jobs: JobsCfg
    voltbalance: VoltBalanceCfg = VoltBalanceCfg()
    solver: SolverCfg = SolverCfg()
    experiment: ExperimentCfg = ExperimentCfg()

    @property
    def levels(self) -> list[float]:
        """Power levels sorted high → low, e.g. [1.0, 0.8, 0.6]."""
        return sorted((float(k) for k in self.power_levels), reverse=True)

    def speed(self, level: float) -> float:
        for k, v in self.power_levels.items():
            if abs(float(k) - level) < 1e-9:
                return float(v)
        raise KeyError(level)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    def config_hash(self) -> str:
        blob = json.dumps(self.to_dict(), sort_keys=True).encode()
        return hashlib.sha256(blob).hexdigest()[:16]


def load_config(path: str | Path | None = None) -> Config:
    """Load and validate a YAML config (default: config/default.yaml)."""
    p = Path(path) if path else DEFAULT_CONFIG_PATH
    if not p.is_absolute() and not p.exists():
        p = PACKAGE_ROOT / p
    with open(p, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return Config.model_validate(data)


def config_from_yaml_text(text: str) -> Config:
    return Config.model_validate(yaml.safe_load(text))
