"""Result file locations (docs 03 §7.4): Parquet time series, JSON sidecars, figures, exports."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd

from ..config import PACKAGE_ROOT


def results_dir() -> Path:
    p = Path(os.environ.get("VB_RESULTS", "results"))
    return p if p.is_absolute() else PACKAGE_ROOT / p


def figures_dir(batch_id: str | None = None) -> Path:
    p = PACKAGE_ROOT / "reports" / "figures"
    if batch_id:
        p = results_dir() / "figs" / batch_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def exports_dir() -> Path:
    p = PACKAGE_ROOT / "exports"
    p.mkdir(parents=True, exist_ok=True)
    return p


def load_timeseries(path: str) -> pd.DataFrame:
    return pd.read_parquet(path)


def load_sidecar(ts_path: str) -> dict:
    side = Path(ts_path).with_suffix(".json")
    if not side.exists():
        return {}
    with open(side, encoding="utf-8") as fh:
        return json.load(fh)
