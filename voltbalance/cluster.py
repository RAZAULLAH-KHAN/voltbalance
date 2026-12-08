"""GPU cluster model: GPU types, power formula and throughput (FR-SIM-01, FR-SIM-02)."""

from __future__ import annotations

from dataclasses import dataclass

from .config import Config

GPU_TYPES: tuple[str, ...] = ("H100", "A100", "L4")


@dataclass(frozen=True)
class GPUType:
    name: str
    count: int
    tdp_w: float
    idle_w: float
    thr_infer: float
    thr_train: float


class Cluster:
    """Heterogeneous cluster: 32 H100, 64 A100, 96 L4 by default."""

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.types: dict[str, GPUType] = {
            name: GPUType(name, g.count, g.tdp_w, g.idle_w, g.thr_infer, g.thr_train)
            for name, g in cfg.gpus.items()
        }
        self.type_names: list[str] = [t for t in GPU_TYPES if t in self.types] + [
            t for t in self.types if t not in GPU_TYPES
        ]
        self.levels: list[float] = cfg.levels
        self.speed: dict[float, float] = {lv: cfg.speed(lv) for lv in self.levels}
        self.idle_kw: float = sum(g.idle_w * g.count for g in self.types.values()) / 1000.0

    @property
    def total_gpus(self) -> int:
        return sum(g.count for g in self.types.values())

    @property
    def max_kw(self) -> float:
        return sum(g.tdp_w * g.count for g in self.types.values()) / 1000.0

    def delta_kw(self, gtype: str, level: float) -> float:
        """Extra power (kW) of one active GPU above its idle draw: (P_g·l − I_g)/1000."""
        g = self.types[gtype]
        return (g.tdp_w * level - g.idle_w) / 1000.0

    def infer_rate(self, gtype: str, level: float) -> float:
        return self.types[gtype].thr_infer * self.speed[level]

    def train_rate(self, gtype: str, level: float) -> float:
        return self.types[gtype].thr_train * self.speed[level]

    def power_kw(self, active: dict[str, dict[float, int]]) -> float:
        """Slot power P_t = [Σ I_g N_g + Σ (P_g·l − I_g)·n_{g,l}] / 1000 (docs 04 §2.2)."""
        p = self.idle_kw
        for g, by_level in active.items():
            for lv, n in by_level.items():
                if n:
                    p += self.delta_kw(g, lv) * n
        return p
