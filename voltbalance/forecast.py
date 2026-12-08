"""Predict step: noisy forecasts handed to schedulers (docs 04 §2.7).

Schedulers only ever receive a `Forecast` (and the public job queue / cluster description),
never the actual future demand or carbon values (FR-SIM-10).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .cluster import Cluster
from .config import Config
from .scenario import Job, Scenario


@dataclass(frozen=True)
class Forecast:
    t: int                       # current slot
    limit_kw: np.ndarray         # Λ_τ for τ = t … 47 (exact: announced in advance)
    carbon: np.ndarray           # Ĉ_τ for τ = t … t+47 (24 h look-ahead)
    urgent: np.ndarray           # D̂^U_τ for τ = t … 47
    flexible: np.ndarray         # D̂^F_τ for τ = t … 47


@dataclass(frozen=True)
class PublicInfo:
    """What a scheduler may know about the world: config, cluster and the job queue."""

    cfg: Config
    cluster: Cluster
    jobs: list[Job]
    slots: int
    slot_h: float
    condition: str


def make_forecast(sc: Scenario, t: int) -> Forecast:
    T = sc.slots
    return Forecast(
        t=t,
        limit_kw=sc.limit_kw[t:].copy(),
        carbon=sc.carbon_forecast[t : t + T].copy(),
        urgent=sc.urgent_forecast[t:].copy(),
        flexible=sc.flex_forecast[t:].copy(),
    )


def public_info(cfg: Config, cluster: Cluster, sc: Scenario) -> PublicInfo:
    return PublicInfo(cfg=cfg, cluster=cluster, jobs=list(sc.jobs), slots=sc.slots, slot_h=sc.slot_h,
                      condition=sc.condition)
