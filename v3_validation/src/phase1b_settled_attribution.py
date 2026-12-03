# -*- coding: utf-8 -*-
"""
v3_validation Phase 1b: re-run the Phase 1 return-attribution regression on the
SETTLED (realistic-execution) daily return series from Phase 0b, instead of the
look-ahead baseline series Phase 1 originally used. Requested follow-up: if the
execution-adjusted series is really just TAIEX with extra steps, alpha should
no longer be statistically distinguishable from zero.

Read-only. Writes only to reports/.
"""
import os
import sys

import numpy as np
import pandas as pd
import yfinance as yf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TWSTOCK = os.path.dirname(ROOT)
SRC = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SRC)
sys.path.insert(0, os.path.join(TWSTOCK, "results"))

from phase1_attribution import ols_alpha_beta, annualize_alpha  # noqa: E402
import dynamic_exposure_backtest as dyn  # noqa: E402

OUT = os.path.join(ROOT, "reports")


def main():
    settled = pd.read_csv(os.path.join(OUT, "settled_daily_returns.csv"), parse_dates=["date"]).set_index("date")
    baseline = pd.read_csv(os.path.join(OUT, "daily_portfolio_returns.csv"), parse_dates=["date"]).set_index("date")

    twii = dyn.load_twii()
    mkt_r_settled = twii["r"].reindex(settled.index).fillna(0.0)
    otc = yf.download("^TWOII", start="2020-11-01", end="2026-06-10", progress=False, auto_adjust=True)["Close"]
    otc = otc.squeeze()
    otc.index = pd.to_datetime(otc.index).normalize()
    otc_r_settled = otc.pct_change().reindex(settled.index).fillna(0.0)

    rf = 0.0
    y_settled = settled["portfolio_return"].values - rf
    res_settled_mkt = ols_alpha_beta(y_settled, mkt_r_settled.values - rf)
    res_settled_otc = ols_alpha_beta(y_settled, otc_r_settled.values - rf)

    # baseline, re-run for a clean side-by-side (should match original phase1_attribution.md)
    mkt_r_base = twii["r"].reindex(baseline.index).fillna(0.0)
    y_base = baseline["portfolio_return"].values - rf
    res_base_mkt = ols_alpha_beta(y_base, mkt_r_base.values - rf)

    print("=== Settled (realistic execution) vs TAIEX ===")
    print(f"  alpha (daily)={res_settled_mkt['alpha']:+.5f} annualized~{annualize_alpha(res_settled_mkt['alpha']):+.2%}")
    print(f"  beta={res_settled_mkt['beta']:+.3f}  t(alpha)={res_settled_mkt['t_alpha']:+.2f}  "
          f"t(beta)={res_settled_mkt['t_beta']:+.2f}  R^2={res_settled_mkt['r2']:.3f}")

    print("\n=== Settled (realistic execution) vs OTC (size-control fallback) ===")
    print(f"  alpha (daily)={res_settled_otc['alpha']:+.5f} annualized~{annualize_alpha(res_settled_otc['alpha']):+.2%}")
    print(f"  beta={res_settled_otc['beta']:+.3f}  t(alpha)={res_settled_otc['t_alpha']:+.2f}  "
          f"t(beta)={res_settled_otc['t_beta']:+.2f}  R^2={res_settled_otc['r2']:.3f}")

    print(f"\n=== For reference, original look-ahead baseline vs TAIEX (re-derived here) ===")
    print(f"  alpha (daily)={res_base_mkt['alpha']:+.5f} annualized~{annualize_alpha(res_base_mkt['alpha']):+.2%}")
    print(f"  beta={res_base_mkt['beta']:+.3f}  t(alpha)={res_base_mkt['t_alpha']:+.2f}  R^2={res_base_mkt['r2']:.3f}")

    gate_pass = abs(res_settled_mkt["t_alpha"]) >= 2
    print(f"\n=== Gate: |t(alpha)| = {abs(res_settled_mkt['t_alpha']):.2f} "
          f"{'>=' if gate_pass else '<'} 2 -> {'alpha survives execution' if gate_pass else 'alpha does NOT survive execution'}")

    write_report(res_settled_mkt, res_settled_otc, res_base_mkt, gate_pass)


def write_report(res_settled_mkt, res_settled_otc, res_base_mkt, gate_pass):
    L = []
    A = L.append
    A("# Phase 1b: Return Attribution on the Settled (Realistic-Execution) Series\n")
    A("Requested follow-up to Phase 0b: Phase 1's original alpha/beta regression ran on the "
      "look-ahead baseline return series. This reruns it on the settled series (Phase 0b Variant "
      "2a: ma5[j-1] entry price, adverse-selection-filtered fills, natural slot reallocation) to "
      "test whether the alpha survives execution.\n")

    A("| | Settled vs TAIEX | Settled vs OTC | Look-ahead baseline vs TAIEX (for reference) |")
    A("|---|---|---|---|")
    A(f"| alpha (daily) | {res_settled_mkt['alpha']:+.5f} | {res_settled_otc['alpha']:+.5f} | {res_base_mkt['alpha']:+.5f} |")
    A(f"| alpha (annualized) | {annualize_alpha(res_settled_mkt['alpha']):+.2%} | "
      f"{annualize_alpha(res_settled_otc['alpha']):+.2%} | {annualize_alpha(res_base_mkt['alpha']):+.2%} |")
    A(f"| beta | {res_settled_mkt['beta']:+.3f} | {res_settled_otc['beta']:+.3f} | {res_base_mkt['beta']:+.3f} |")
    A(f"| t(alpha) | {res_settled_mkt['t_alpha']:+.2f} | {res_settled_otc['t_alpha']:+.2f} | {res_base_mkt['t_alpha']:+.2f} |")
    A(f"| t(beta) | {res_settled_mkt['t_beta']:+.2f} | {res_settled_otc['t_beta']:+.2f} | {res_base_mkt['t_beta']:+.2f} |")
    A(f"| R^2 | {res_settled_mkt['r2']:.3f} | {res_settled_otc['r2']:.3f} | {res_base_mkt['r2']:.3f} |")
    A(f"| n (days) | {res_settled_mkt['n']} | {res_settled_otc['n']} | {res_base_mkt['n']} |\n")

    A("## Verdict\n")
    if gate_pass:
        if res_settled_mkt["alpha"] > 0:
            ann_settled = annualize_alpha(res_settled_mkt['alpha'])
            ann_base = annualize_alpha(res_base_mkt['alpha'])
            haircut = 1 - ann_settled / ann_base
            A(f"**Neither pole of the hypothesis is exactly right. |t(alpha)| = "
              f"{abs(res_settled_mkt['t_alpha']):.2f} >= 2 -- some alpha survives execution, it's not "
              f"zero. But it's a fraction of what Phase 1 originally measured: annualized alpha drops "
              f"from {ann_base:+.0%} (look-ahead) to {ann_settled:+.0%} (settled) -- roughly a "
              f"{haircut:.0%} haircut -- and t(alpha) drops from {res_base_mkt['t_alpha']:.2f} to "
              f"{res_settled_mkt['t_alpha']:.2f}. Both the magnitude and the confidence shrink by "
              f"a similar amount.**\n\n"
              f"So: most of the original alpha genuinely *was* in the execution you can't get "
              f"(roughly {haircut:.0%} of it). What's left ({ann_settled:+.0%} annualized, still "
              f"statistically real at t={res_settled_mkt['t_alpha']:.2f}) is small next to the beta "
              f"itself ({res_settled_mkt['beta']:.3f}) and shows up mainly as *why* Phase 0b's Calmar "
              f"comparison favored the strategy over buy-and-hold despite trailing it on raw CAGR: "
              f"TAIEX's higher CAGR over this window is largely a beta/timing effect this regression "
              f"controls for, and once controlled for, the strategy still clears a small, real, "
              f"risk-adjusted premium. Call it a genuine but modest edge, concentrated in drawdown "
              f"reduction rather than raw return -- not \"no alpha,\" and nowhere near the +88% "
              f"headline either.\n")
        else:
            A(f"**|t(alpha)| = {abs(res_settled_mkt['t_alpha']):.2f} >= 2 but alpha is NEGATIVE.** "
              f"The settled series has a statistically significant *negative* edge vs TAIEX after "
              f"execution costs -- worse than beta-neutral, not just \"no better than the market.\"\n")
    else:
        A(f"**|t(alpha)| = {abs(res_settled_mkt['t_alpha']):.2f} < 2 -- alpha does NOT survive "
          f"execution.** Once fills are realistic, this strategy's return series is not "
          f"statistically distinguishable from a levered/unlevered position in TAIEX. The original "
          f"Phase 1 finding (t=12.07, clean alpha) was measuring an artifact of the look-ahead entry "
          f"price and idealized fill assumption, not a real, tradeable edge. **This confirms the "
          f"user's hypothesis directly: the alpha was in the execution you can't get.**\n")

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "phase1b_settled_attribution.md"), "w") as f:
        f.write("\n".join(L))
    print(f"\nWrote {os.path.join(OUT, 'phase1b_settled_attribution.md')}")


if __name__ == "__main__":
    main()
