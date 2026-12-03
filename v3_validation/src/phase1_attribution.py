# -*- coding: utf-8 -*-
"""
v3_validation Phase 1: return attribution (alpha vs beta), per spec §4.
Runs entirely off Phase 0's reports/trades_baseline.csv + daily_portfolio_returns.csv
plus read-only tw_cache. No new backtest, no statsmodels/scipy dependency (manual OLS).

rf: no TW T-bill series available in this codebase; per spec §4.1 fallback, rf=0 is
used and stated explicitly.

3-factor (SMB/HML): full construction requires book-to-market data not present in
this codebase (finmind_stockinfo.parquet has no book value / equity field). Per
spec §4.1's own fallback clause ("If TW factor construction is too heavy, at
minimum add a size control..."), this run does the minimal fallback: regress
against the OTC index (^TWOII) in addition to TAIEX, and reports both betas.
Documented here, not silently skipped, per Hard Rule 4.
"""
import os
import sys
import glob
import json

import numpy as np
import pandas as pd
import yfinance as yf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TWSTOCK = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(TWSTOCK, "results"))
sys.path.insert(0, os.path.join(TWSTOCK, "strategy_lib"))
import dynamic_exposure_backtest as dyn  # noqa: E402
from twse_volspike_ma_fvg_backtest import add_indicators  # noqa: E402

CACHE = os.path.join(TWSTOCK, "data", "tw_cache")
OUT = os.path.join(ROOT, "reports")
BETA_WINDOW, BETA_MIN = 252, 60


def ols_alpha_beta(y, x):
    """Simple OLS y = a + b*x, manual (no statsmodels). Returns a, b, se_a, se_b, t_a, t_b, r2, resid_std."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    n = len(y)
    X = np.column_stack([np.ones(n), x])
    beta_hat, _, _, _ = np.linalg.lstsq(X, y, rcond=None)
    a, b = beta_hat
    resid = y - X @ beta_hat
    dof = n - 2
    sigma2 = (resid @ resid) / dof
    XtX_inv = np.linalg.inv(X.T @ X)
    se = np.sqrt(np.diag(sigma2 * XtX_inv))
    se_a, se_b = se[0], se[1]
    t_a, t_b = a / se_a, b / se_b
    ss_tot = ((y - y.mean()) ** 2).sum()
    ss_res = (resid ** 2).sum()
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    return dict(alpha=a, beta=b, se_alpha=se_a, se_beta=se_b, t_alpha=t_a, t_beta=t_b,
                r2=r2, resid_std=resid.std(ddof=1), n=n)


def annualize_alpha(daily_alpha):
    return (1 + daily_alpha) ** 252 - 1


# ───────────────────────── 4.1 portfolio-level regression ─────────────────────────
def section_4_1():
    daily = pd.read_csv(os.path.join(OUT, "daily_portfolio_returns.csv"), parse_dates=["date"])
    daily = daily.set_index("date")

    twii = dyn.load_twii()  # has "r" = daily pct_change
    mkt_r = twii["r"].reindex(daily.index).fillna(0.0)

    otc = yf.download("^TWOII", start="2020-11-01", end="2026-06-10", progress=False, auto_adjust=True)["Close"]
    otc = otc.squeeze()
    otc.index = pd.to_datetime(otc.index).normalize()
    otc_r = otc.pct_change().reindex(daily.index).fillna(0.0)

    rf = 0.0  # no TW T-bill series in this codebase; stated per spec §4.1 fallback

    y = daily["portfolio_return"].values - rf
    res_mkt = ols_alpha_beta(y, mkt_r.values - rf)
    res_otc = ols_alpha_beta(y, otc_r.values - rf)

    return dict(daily=daily, mkt_r=mkt_r, otc_r=otc_r, rf=rf, res_mkt=res_mkt, res_otc=res_otc)


# ───────────────────────── 4.2 / 4.3 ex-ante beta of candidate pool ─────────────────────────
def build_return_panel():
    """Wide DataFrame date x symbol of daily returns, from tw_cache (read-only)."""
    files = sorted(glob.glob(os.path.join(CACHE, "*.parquet")))
    series = {}
    for f in files:
        sym = os.path.splitext(os.path.basename(f))[0]
        try:
            df = pd.read_parquet(f, columns=["date", "close"])
        except Exception:
            continue
        df["date"] = pd.to_datetime(df["date"]).dt.normalize()
        df = df.drop_duplicates("date").set_index("date").sort_index()
        r = df["close"].pct_change()
        series[sym] = r
    panel = pd.DataFrame(series)
    return panel


def rolling_beta_panel(panel, mkt_r):
    """Rolling BETA_WINDOW-day (min BETA_MIN) beta of every symbol vs market, aligned to panel's index."""
    mkt_aligned = mkt_r.reindex(panel.index).fillna(0.0)
    mkt_var = mkt_aligned.rolling(BETA_WINDOW, min_periods=BETA_MIN).var()
    betas = {}
    for sym in panel.columns:
        cov = panel[sym].rolling(BETA_WINDOW, min_periods=BETA_MIN).cov(mkt_aligned)
        betas[sym] = cov / mkt_var
    return pd.DataFrame(betas)


def section_4_2_4_3(twii_r):
    trades_base = pd.read_csv(os.path.join(OUT, "trades_baseline.csv"), parse_dates=["entry_date", "exit_date"],
                               dtype={"ticker": str})
    v2 = pd.read_parquet(os.path.join(TWSTOCK, "scorer_validation", "v2_trades.parquet"))
    v2["symbol"] = v2["symbol"].astype(str)
    merged = trades_base.merge(
        v2[["symbol", "entry_date", "signal_idx"]].rename(columns={"symbol": "ticker"}),
        on=["ticker", "entry_date"], how="left"
    )

    print("Building return panel from tw_cache (read-only, ~1,186 symbols)...")
    panel = build_return_panel()
    print(f"Panel shape: {panel.shape}")
    print("Computing rolling 252d (min 60d) beta for every symbol...")
    beta_panel = rolling_beta_panel(panel, twii_r)

    cand_betas, cand_dates = [], []
    for r in merged.itertuples(index=False):
        sym = r.ticker
        if sym not in beta_panel.columns or pd.isna(r.signal_idx):
            cand_betas.append(np.nan)
            cand_dates.append(pd.NaT)
            continue
        df = add_indicators(pd.read_parquet(os.path.join(CACHE, f"{sym}.parquet"))).reset_index(drop=True)
        si = int(r.signal_idx)
        if si < 0 or si >= len(df):
            cand_betas.append(np.nan)
            cand_dates.append(pd.NaT)
            continue
        sig_date = pd.Timestamp(df.at[si, "date"]).normalize()
        b = beta_panel[sym].reindex([sig_date]).iloc[0] if sig_date in beta_panel.index else np.nan
        cand_betas.append(b)
        cand_dates.append(sig_date)

    merged["signal_date"] = cand_dates
    merged["ex_ante_beta"] = cand_betas

    valid = merged.dropna(subset=["ex_ante_beta", "signal_date"])

    # market-wide cross-sectional pool on the same signal dates
    unique_dates = valid["signal_date"].unique()
    market_pool = []
    for d in unique_dates:
        if d in beta_panel.index:
            row = beta_panel.loc[d].dropna()
            market_pool.append(row.values)
    market_pool = np.concatenate(market_pool) if market_pool else np.array([])

    # beta quintiles -> WR/EV/hold/profit factor
    valid = valid.copy()
    valid["beta_quintile"] = pd.qcut(valid["ex_ante_beta"], 5, labels=[1, 2, 3, 4, 5], duplicates="drop")
    quintile_stats = []
    for q, g in valid.groupby("beta_quintile", observed=True):
        wins = g.loc[g.return_pct > 0, "return_pct"]
        losses = g.loc[g.return_pct <= 0, "return_pct"]
        pf = abs(wins.mean() / losses.mean()) if len(losses) and losses.mean() != 0 else float("nan")
        quintile_stats.append(dict(
            quintile=q, n=len(g), beta_range=(g.ex_ante_beta.min(), g.ex_ante_beta.max()),
            wr=(g.return_pct > 0).mean(), ev=g.return_pct.mean(), avg_hold=g.holding_days.mean(),
            profit_factor=pf,
        ))

    return dict(merged=valid, market_pool=market_pool, quintile_stats=quintile_stats,
                cand_beta_median=valid["ex_ante_beta"].median(),
                market_beta_median=np.median(market_pool) if len(market_pool) else float("nan"))


def main():
    print("=== Section 4.1: portfolio-level regression ===")
    r41 = section_4_1()
    for label, res in [("vs TAIEX", r41["res_mkt"]), ("vs OTC (size-control fallback)", r41["res_otc"])]:
        ann_a = annualize_alpha(res["alpha"])
        print(f"\n[{label}]")
        print(f"  alpha (daily)   = {res['alpha']:+.5f}   annualized ~ {ann_a:+.2%}")
        print(f"  beta            = {res['beta']:+.3f}")
        print(f"  t(alpha)        = {res['t_alpha']:+.2f}")
        print(f"  t(beta)         = {res['t_beta']:+.2f}")
        print(f"  R^2             = {res['r2']:.3f}")
        print(f"  residual vol(d) = {res['resid_std']:.4f}")

    print("\n=== Section 4.2/4.3: ex-ante beta of candidate pool ===")
    r42 = section_4_2_4_3(r41["mkt_r"])
    print(f"\nCandidate ex-ante beta median: {r42['cand_beta_median']:.3f}")
    print(f"Market-wide ex-ante beta median (same dates, all universe members): {r42['market_beta_median']:.3f}")
    print("\nBeta-quintile trade performance:")
    for s in r42["quintile_stats"]:
        print(f"  Q{s['quintile']} (beta {s['beta_range'][0]:.2f}-{s['beta_range'][1]:.2f}, n={s['n']}): "
              f"WR={s['wr']:.1%} EV={s['ev']:+.2%} avg_hold={s['avg_hold']:.1f}d PF={s['profit_factor']:.2f}")

    gate_fail = abs(r41["res_mkt"]["t_alpha"]) < 2
    print(f"\n=== Interpretation gate ===")
    print(f"|t(alpha)| vs TAIEX = {abs(r41['res_mkt']['t_alpha']):.2f} "
          f"{'< 2 -> FLAG: alpha not distinguishable from zero' if gate_fail else '>= 2'}")

    write_report(r41, r42, gate_fail)


def write_report(r41, r42, gate_fail):
    res_mkt, res_otc = r41["res_mkt"], r41["res_otc"]
    lines = []
    A = lines.append
    A("# Phase 1: Return Attribution (alpha vs beta)\n")
    A("**rf**: no TW T-bill series available in this codebase; rf = 0 used, per spec §4.1 fallback.\n")
    A("**3-factor note**: full SMB/HML construction needs book-to-market data not present in this "
      "codebase (`finmind_stockinfo.parquet` has no equity/book-value field). Per spec §4.1's own "
      "fallback clause, this run does the minimal version instead: a size-control regression against "
      "the OTC index (^TWOII), reported alongside the TAIEX regression. Documented, not silently "
      "skipped, per Hard Rule 4.\n")
    A("## 4.1 Portfolio-level regression\n")
    A("| | vs TAIEX | vs OTC (size-control fallback) |")
    A("|---|---|---|")
    A(f"| alpha (daily) | {res_mkt['alpha']:+.5f} | {res_otc['alpha']:+.5f} |")
    A(f"| alpha (annualized) | {annualize_alpha(res_mkt['alpha']):+.2%} | {annualize_alpha(res_otc['alpha']):+.2%} |")
    A(f"| beta | {res_mkt['beta']:+.3f} | {res_otc['beta']:+.3f} |")
    A(f"| t(alpha) | {res_mkt['t_alpha']:+.2f} | {res_otc['t_alpha']:+.2f} |")
    A(f"| t(beta) | {res_mkt['t_beta']:+.2f} | {res_otc['t_beta']:+.2f} |")
    A(f"| R^2 | {res_mkt['r2']:.3f} | {res_otc['r2']:.3f} |")
    A(f"| residual vol (daily) | {res_mkt['resid_std']:.4f} | {res_otc['resid_std']:.4f} |")
    A(f"| n (days) | {res_mkt['n']} | {res_otc['n']} |\n")

    A("## 4.2 Ex-ante beta of the candidate pool\n")
    A(f"Candidate (signal-date) trailing-252d beta median: **{r42['cand_beta_median']:.3f}**\n")
    A(f"Market-wide (all universe members, same signal dates) beta median: **{r42['market_beta_median']:.3f}**\n")

    A("## 4.3 Beta-bucketed performance\n")
    A("| Quintile | Beta range | n | WR | EV | Avg hold | Profit factor |")
    A("|---|---|---|---|---|---|---|")
    for s in r42["quintile_stats"]:
        A(f"| Q{s['quintile']} | {s['beta_range'][0]:.2f}–{s['beta_range'][1]:.2f} | {s['n']} | "
          f"{s['wr']:.1%} | {s['ev']:+.2%} | {s['avg_hold']:.1f}d | {s['profit_factor']:.2f} |")

    A("\n## Interpretation gate\n")
    if gate_fail:
        A(f"**|t(alpha)| = {abs(res_mkt['t_alpha']):.2f} < 2 — alpha vs TAIEX is NOT statistically "
          f"distinguishable from zero.** Per spec §4.3, Phases 3–5 downstream should be understood as "
          f"optimizing a beta proxy, not a genuine alpha source.")
    else:
        A(f"|t(alpha)| = {abs(res_mkt['t_alpha']):.2f} ≥ 2 — alpha vs TAIEX is statistically "
          f"distinguishable from zero at conventional significance.")

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "phase1_attribution.md"), "w") as f:
        f.write("\n".join(lines))
    print(f"\nWrote {os.path.join(OUT, 'phase1_attribution.md')}")


if __name__ == "__main__":
    main()
