"""README figure: auto-approval vs false-accept on VAL, with the chosen point and the 1% limit.

Reads eval/theta_curve.csv (from eval/calibrate.py). One series, so no legend: the title names it.
Colour: the stamp violet for the data, neutral ink for the limit (status colours stay reserved).
-> eval/reports/e6_tradeoff.png
"""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import MultipleLocator, PercentFormatter  # noqa: E402

from eval.calibrate import FA_MAX, Point, choose  # noqa: E402

CURVE = Path("eval/theta_curve.csv")
OUT = Path("eval/reports/e6_tradeoff.png")

SURFACE, INK, INK_SOFT, GRID = "#fafbfd", "#141926", "#424a5c", "#dde1ea"
STAMP = "#3730a3"


def load() -> list[Point]:
    pts = []
    with CURVE.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            n_auto = int(r["n_auto"])
            n = round(n_auto / float(r["auto_rate"])) if float(r["auto_rate"]) else 100
            pts.append(
                Point(float(r["theta"]), Decimal(r["tol_rel"]), n_auto, int(r["n_auto_wrong"]), n)
            )
    return pts


def main() -> None:
    pts = load()
    best = choose(pts)
    tol = best.tol_rel if best else Decimal("0.005")
    series = sorted((p for p in pts if p.tol_rel == tol), key=lambda p: (p.auto_rate, p.fa_rate))
    xs = [100 * p.auto_rate for p in series]
    ys = [100 * p.fa_rate for p in series]
    n = series[0].n if series else 100

    fig, ax = plt.subplots(figsize=(7.6, 4.6), dpi=170, facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    ax.plot(xs, ys, color=STAMP, linewidth=2, solid_capstyle="round", zorder=3)
    ax.axhline(100 * FA_MAX, color=INK_SOFT, linewidth=1.2, linestyle=(0, (5, 4)), zorder=2)
    ax.text(
        99, 100 * FA_MAX + 0.12, "1% limit on wrong filings", color=INK_SOFT, fontsize=9, ha="right"
    )
    if best:
        bx, by = 100 * best.auto_rate, 100 * best.fa_rate
        ax.scatter([bx], [by], s=110, color=STAMP, edgecolor=SURFACE, linewidth=2.2, zorder=5)
        ax.annotate(
            f"Chosen: confidence ≥ {best.theta:g}\n"
            f"{bx:.0f}% filed automatically, {by:.1f}% of those wrong",
            xy=(bx, by),
            xytext=(10, 3.1),
            textcoords="data",
            ha="left",
            fontsize=9.5,
            color=INK,
            arrowprops={"arrowstyle": "-", "color": INK_SOFT, "linewidth": 1},
        )
    ax.set_xlim(0, 100)
    ax.set_ylim(0, max(4.0, max(ys, default=0) * 1.15))
    ax.xaxis.set_major_formatter(PercentFormatter(decimals=0))
    ax.yaxis.set_major_locator(MultipleLocator(1))
    ax.yaxis.set_major_formatter(PercentFormatter(decimals=0))
    ax.set_xlabel("Receipts approved automatically", color=INK_SOFT, fontsize=10, labelpad=8)
    ax.set_ylabel("Of those, share that were wrong", color=INK_SOFT, fontsize=10, labelpad=8)
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK_SOFT, labelsize=9, length=0)
    fig.suptitle(
        "Filing more receipts automatically lets more wrong ones through",
        x=0.07,
        ha="left",
        fontsize=13,
        fontweight="bold",
        color=INK,
        y=0.985,
    )
    fig.text(
        0.07,
        0.91,
        f"Validation split, {n} receipts. Each point on the line is one confidence threshold.",
        fontsize=9.5,
        color=INK_SOFT,
        ha="left",
    )
    fig.text(
        0.07,
        0.875,
        "One wrong receipt among the 57 filed at 99% confidence already breaks the 1% limit.",
        fontsize=9.5,
        color=INK_SOFT,
        ha="left",
    )
    fig.subplots_adjust(top=0.78, left=0.09, right=0.97, bottom=0.14)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, facecolor=SURFACE)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
