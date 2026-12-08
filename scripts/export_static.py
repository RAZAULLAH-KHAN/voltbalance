"""Export a read-only snapshot of every API answer the website reads, for static hosting (Vercel).

The website, built with VITE_STATIC=1, reads /static-api/<key>.json instead of calling the
Python server. Run from the project root after the experiments:

    python scripts/export_static.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

os.environ["VB_MODE"] = "reviewer"  # the snapshot is read-only: run/delete controls are hidden
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

OUT = ROOT / "web" / "public" / "static-api"
CSV_OUT = ROOT / "web" / "public" / "static-export"


def enc(s: str) -> str:
    """Same as JavaScript encodeURIComponent."""
    return quote(str(s), safe="-_.!~*'()")


def key(path: str) -> str:
    """Same as staticKey() in web/src/api/client.ts."""
    return re.sub(r"[^A-Za-z0-9.-]", lambda m: f"_{ord(m.group()):02x}", path)


client = TestClient(app)
saved: dict[str, int] = {}


def save(path: str, required: bool = True):
    r = client.get("/api" + path)
    if r.status_code != 200:
        if required:
            print(f"  ! {r.status_code} {path}")
        return None
    data = r.json()
    name = key(path) + ".json"
    if len(name) > 200:
        raise SystemExit(f"file name too long for {path}")
    text = json.dumps(data, separators=(",", ":"))
    (OUT / name).write_text(text, encoding="utf-8")
    saved[path] = len(text)
    return data


def save_csv(name: str, table: str) -> None:
    r = client.get(f"/api/export/{enc(name)}.csv", params={"table": table})
    if r.status_code == 200:
        d = CSV_OUT / f"{name}.csv"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{table}.csv").write_bytes(r.content)


def main() -> None:
    for d in (OUT, CSV_OUT):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)

    save("/system")
    save("/overview")
    hist = save("/history")
    save("/benchmarks")
    save("/runs?limit=10&kind=single")
    grids = save("/batches?kind=grid") or []
    abls = save("/batches?kind=ablation") or []

    for cond in ("normal", "reduced"):
        for seed in range(1, 6):
            save(f"/scenario?condition={cond}&seed={seed}")

    for b in grids:
        save(f"/compare/{enc(b['id'])}", required=False)
        save_csv(b["id"], "compare")
    for b in abls:
        save(f"/ablation/{enc(b['id'])}", required=False)
        save_csv(b["id"], "ablation")
    for b in hist["batches"]:
        save_csv(b["id"], "runs")

    for bm in hist["benchmarks"]:
        full = save(f"/benchmarks/{enc(bm['id'])}")
        save_csv(bm["id"], "benchmark")
        for t in (full or {}).get("trials", []):
            save(f"/benchmarks/{enc(bm['id'])}/gantt?workers={t['workers']}&rep={t['rep']}", required=False)

    # Every run a page can open: detail + time series, and the "compare with" list of its seed.
    runs = client.get("/api/runs", params={"limit": 100000}).json()
    peers = set()
    for r in runs:
        if not r.get("timeseries_path"):
            continue
        save(f"/runs/{enc(r['id'])}")
        save(f"/runs/{enc(r['id'])}/timeseries")
        peers.add((r["power_condition"], r["seed"]))
    for cond, seed in sorted(peers):
        save(f"/runs?condition={cond}&seed={seed}&limit=200")

    total = sum(saved.values())
    print(f"saved {len(saved)} answers, {total / 1e6:.1f} MB -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
