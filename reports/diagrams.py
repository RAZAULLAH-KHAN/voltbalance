"""Static diagram for the report: the parallel experiment runner (task queue design)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

OUT = Path(__file__).resolve().parent / "assets"


def box(ax, x, y, w, h, title, sub, fc, ec="#94A3B8"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=fc, ec=ec, lw=1.2))
    ax.text(x + w / 2, y + h / 2 + 0.12, title, ha="center", va="center", fontsize=11, fontweight="bold", color="#0F172A")
    ax.text(x + w / 2, y + h / 2 - 0.17, sub, ha="center", va="center", fontsize=8, color="#475569")


def arrow(ax, a, b):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=12, color="#64748B", lw=1.2))


def runner_diagram():
    fig, ax = plt.subplots(figsize=(12, 3.8))
    ax.set_xlim(0, 12.2)
    ax.set_ylim(0, 3.6)
    ax.axis("off")
    box(ax, 0.1, 1.3, 2.6, 1.0, "Experiment list", "build_grid(): 4 × 2 × 5 = 40 RunSpecs\n(fixed order, hashed)", "#F1F5F9")
    box(ax, 3.3, 1.3, 2.4, 1.0, "Shared task queue", "one submit() per experiment\n(executor call queue)", "#FEF3C7", "#D4A72C")
    ys = [2.75, 1.95, 1.15, 0.35]
    for i, y in enumerate(ys):
        box(ax, 6.4, y, 2.3, 0.62, f"Worker {i + 1}" if i < 3 else "Worker p", "own process · HiGHS 1 thread", "#DCFCE7", "#1E7B46")
        arrow(ax, (5.72, 1.8), (6.38, y + 0.31))
        arrow(ax, (8.72, y + 0.31), (9.38, 1.8))
    box(ax, 9.4, 1.3, 2.7, 1.0, "Combined results", "as_completed → sort by key\n→ verify hashes vs serial", "#F1F5F9")
    arrow(ax, (2.72, 1.8), (3.28, 1.8))
    ax.text(6.1, 0.02, "RunSpec in (≈200 B)  ·  RunSummary out (< 1 KB)  ·  time series written to Parquet  ·  "
                       "no worker-to-worker messages", ha="center", fontsize=8.5, color="#475569", style="italic")
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "runner_diagram.png", dpi=250, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    runner_diagram()
    print("ok")
