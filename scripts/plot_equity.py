"""Rebuild docs/equity_curve.png from the published daily return files.

Run from the repository root: python scripts/plot_equity.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "v3_validation" / "reports"
OUT = ROOT / "docs" / "equity_curve.png"
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
SERIES = [
    ("daily_portfolio_returns.csv", "Original backtest", "#f47230"),
    ("execution_daily_returns_E0.csv", "Realistic fills", "#257de0"),
]


def stats(d):
    years = (d.date.iloc[-1] - d.date.iloc[0]).days / 365.25
    cagr = d.equity.iloc[-1] ** (1 / years) - 1
    mdd = (d.equity / d.equity.cummax() - 1).min()
    return cagr, mdd


def main():
    plt.rcParams["font.family"] = ["Inter", "DejaVu Sans"]
    fig, ax = plt.subplots(figsize=(10, 5.4), dpi=160)
    for file, name, color in SERIES:
        d = pd.read_csv(REPORTS / file, parse_dates=["date"])
        cagr, mdd = stats(d)
        print(f"{name}: CAGR {cagr:.1%}, max drawdown {mdd:.1%}, final {d.equity.iloc[-1]:.2f}x")
        ax.plot(d.date, d.equity, color=color, lw=2, solid_capstyle="round")
        x, y = d.date.iloc[-1], d.equity.iloc[-1]
        ax.plot([x], [y], "o", color=color, ms=8, mec="white", mew=2, clip_on=False)
        ax.annotate(f"{name}\n{cagr:.0%} a year, {y:.1f}x", (x, y), xytext=(12, 0),
                    textcoords="offset points", va="center", fontsize=11, color=INK)
    ax.set_yscale("log")
    ax.yaxis.set_major_locator(FixedLocator([1, 2, 5, 10, 20, 40]))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}x"))
    ax.set_ylim(0.85, 45)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(length=0, colors=MUTED, labelsize=10)
    fig.subplots_adjust(left=0.07, right=0.79, top=0.83, bottom=0.12)
    fig.text(0.03, 0.935, "Most of the backtest return came from trades that could not have filled",
             fontsize=15, fontweight="bold", color=INK)
    fig.text(0.03, 0.885, "Growth of 1, log scale, both marked to market daily",
             fontsize=11, color=MUTED)
    fig.text(0.03, 0.03, "January 2021 to June 2026. Prices are not dividend-adjusted.",
             fontsize=9, color=MUTED)
    OUT.parent.mkdir(exist_ok=True)
    fig.savefig(OUT, facecolor="white")


if __name__ == "__main__":
    main()
