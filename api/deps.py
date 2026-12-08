"""Shared API helpers: mode (experimenter / reviewer), config preset resolution."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import yaml
from fastapi import HTTPException

from voltbalance.config import DEFAULT_CONFIG_PATH, PACKAGE_ROOT, Config, load_config


def mode() -> str:
    return "reviewer" if os.environ.get("VB_MODE", "experimenter").lower() == "reviewer" else "experimenter"


def require_experimenter() -> None:
    """State-changing endpoints return 403 in reviewer (read-only) mode (FR-WEB-12)."""
    if mode() == "reviewer":
        raise HTTPException(status_code=403, detail="Reviewer mode: read-only")


def preset_path(preset: str | None) -> str:
    if not preset or preset == "default":
        return "config/default.yaml"
    p = PACKAGE_ROOT / "config" / "presets" / f"{preset}.yaml"
    if not p.exists():
        raise HTTPException(404, f"unknown preset {preset!r}")
    return f"config/presets/{preset}.yaml"


def load_preset(preset: str | None) -> Config:
    return load_config(preset_path(preset))


def with_overrides(preset: str | None, overrides: dict) -> str:
    """Write a derived config (advanced run settings) and return its path; identical overrides reuse a file."""
    base = PACKAGE_ROOT / preset_path(preset)
    data = yaml.safe_load(Path(base).read_text(encoding="utf-8"))
    changed = False
    for dotted, value in overrides.items():
        if value is None:
            continue
        node = data
        *parents, leaf = dotted.split(".")
        for k in parents:
            node = node[k]
        if node.get(leaf) != value:
            node[leaf] = value
            changed = True
    if not changed:
        return preset_path(preset)
    Config.model_validate(data)
    text = yaml.safe_dump(data, sort_keys=False)
    h = hashlib.sha256(text.encode()).hexdigest()[:10]
    out = PACKAGE_ROOT / "results" / "configs" / f"cfg-{h}.yaml"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return str(out.relative_to(PACKAGE_ROOT)).replace("\\", "/")


DEFAULT_PATH = DEFAULT_CONFIG_PATH
