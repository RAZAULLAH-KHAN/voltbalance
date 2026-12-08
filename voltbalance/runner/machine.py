"""Machine and library information recorded with every benchmark (FR-PAR-13, NFR-02)."""

from __future__ import annotations

import os
import platform
import socket
import subprocess
from importlib import metadata

import psutil


def cpu_model() -> str:
    if platform.system() == "Windows":
        try:
            import winreg

            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    if platform.system() == "Linux":
        try:
            with open("/proc/cpuinfo", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("model name"):
                        return line.split(":", 1)[1].strip()
        except OSError:
            pass
    return platform.processor() or "unknown"


def _v(pkg: str) -> str:
    try:
        return metadata.version(pkg)
    except metadata.PackageNotFoundError:
        return "n/a"


def library_versions() -> dict:
    return {"python": platform.python_version(), "numpy": _v("numpy"), "pandas": _v("pandas"),
            "highspy": _v("highspy"), "scipy": _v("scipy"), "matplotlib": _v("matplotlib"),
            "fastapi": _v("fastapi"), "voltbalance": _v("voltbalance")}


def git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5,
                             cwd=os.path.dirname(__file__))
        return out.stdout.strip() or "no-git"
    except Exception:
        return "no-git"


def machine_info() -> dict:
    phys = psutil.cpu_count(logical=False) or 0
    logical = psutil.cpu_count(logical=True) or 0
    return {
        "hostname": socket.gethostname(),
        "cpu_model": cpu_model(),
        "physical_cores": phys,
        "logical_cores": logical,
        "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "python_version": platform.python_version(),
        "versions": library_versions(),
    }


def oversubscription_warning(workers: int, info: dict | None = None) -> str | None:
    info = info or machine_info()
    phys = info.get("physical_cores") or 0
    if phys and workers > phys:
        return (f"{workers} workers on {phys} physical cores = oversubscription "
                f"(hyper-threads share execution units); efficiency will drop.")
    return None
