# -*- coding: utf-8 -*-
"""
v3_execution_resolution_spec Phase D: re-run attribution, regime split, sector
concentration, and block bootstrap on E0 -- the Phase B winning execution
variant -- using the Phase A-corrected true-MTM series. Everything here
supersedes the equivalent sections in the original summary.md (which used the
uncorrected smoothed series and, for attribution, the look-ahead ma5[j] price).

Read-only. Writes only to reports/.
"""
import os
import sys
import glob

import numpy as np
import pandas as pd
import yfinance as yf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TWSTOCK = os.path.dirname(ROOT)
SRC = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SRC)
sys.path.insert(0, os.path.join(TWSTOCK, "results"))

import phase0_reproduce as P0  # noqa: E402
import dynamic_exposure_backtest as dyn  # noqa: E402
from mtm_engine import trade_daily_path, MAXSLOTS  # noqa: E402
from phase1_attribution import ols_alpha_beta, annualize_alpha  # noqa: E402

OUT = os.path.join(ROOT, "reports")
np.random.seed(42)


def load_e0():
    trades = pd.read_csv(os.path.join(OUT, "execution_trades_E0.csv"), parse_dates=["entry_date"],
                          dtype={"symbol": str})
    daily = pd.read_csv(os.path.join(OUT, "execution_daily_returns_E0.csv"), parse_dates=["date"])
    return trades, daily


# ───────────────────────── D.1 Attribution ─────────────────────────
def section_attribution(daily, cal):
    mkt_r = cal["r"].reindex(daily["date"]).fillna(0.0)
    otc = yf.download("^TWOII", start="2020-11-01", end="2026-06-10", progress=False, auto_adjust=True)["Close"]
    otc = otc.squeeze()
    otc.index = pd.to_datetime(otc.index).normalize()
    otc_r = otc.pct_change().reindex(daily["date"]).fillna(0.0)

    y = daily["portfolio_return"].values
    res_mkt = ols_alpha_beta(y, mkt_r.values)
    res_otc = ols_alpha_beta(y, otc_r.values)
    return res_mkt, res_otc


# ───────────────────────── D.2 Regime split ─────────────────────────
def classify_regime(twii):
    c = twii["close"]
    ma200 = c.rolling(200).mean()
    slope = ma200.diff(5)
    above = c > ma200
    crossed_recently = (np.sign(c - ma200) != np.sign((c - ma200).shift(20))).rolling(20).max().fillna(0).astype(bool)
    regime = pd.Series(index=c.index, dtype=object)
    regime[above & (slope > 0) & ~crossed_recently] = "Bull"
    regime[~above] = "Bear"
    regime[regime.isna()] = "Choppy"
    return regime


def section_regime(trades, twii):
    regime = classify_regime(twii)
    trades = trades.copy()
    trades["regime"] = trades["entry_date"].map(regime)
    regime_days = regime.value_counts()
    total_days = len(regime)
    out = {}
    for r in ["Bull", "Bear", "Choppy"]:
        g = trades[trades.regime == r]
        n = len(g)
        wr = (g.return_pct > 0).mean() if n else float("nan")
        ev = g.return_pct.mean() if n else float("nan")
        out[r] = dict(n=n, wr=wr, ev=ev, calendar_days=int(regime_days.get(r, 0)),
                      calendar_pct=regime_days.get(r, 0) / total_days)
    return out


# ───────────────────────── D.3 Sector concentration (true MTM) ─────────────────────────
def load_sector_map():
    info = pd.read_parquet(os.path.join(TWSTOCK, "data", "finmind_stockinfo.parquet"))
    return info.drop_duplicates("stock_id").set_index("stock_id")["industry_category"].to_dict()


def simulate_mtm_sector_capped(trades, cal_dates, sector_cap=None):
    """Same mechanics as mtm_engine.simulate_mtm, extended with an optional
    max-N-per-sector constraint at entry time (spec's max-2-per-sector counterfactual),
    and daily sector-concentration tracking."""
    cal_arr = np.array([d.value for d in cal_dates])
    trade_paths = []
    for r in trades.itertuples(index=False):
        df = P0.get_df(r.symbol)
        path = trade_daily_path(df, int(r.entry_idx), float(r.entry_price),
                                 int(r.exit_idx), float(r.exit_price), float(r.return_pct))
        date_path = {}
        for row_idx, ret in path:
            d = pd.Timestamp(df.at[row_idx, "date"]).normalize()
            date_path[d] = ret
        if not date_path:
            continue
        fi = np.searchsorted(cal_arr, pd.Timestamp(r.entry_date).normalize().value, side="left")
        if fi >= len(cal_dates):
            continue
        trade_paths.append(dict(symbol=r.symbol, sector=r.sector, entry_date=cal_dates[fi],
                                 turnover=float(r.turnover), path=date_path))

    by_entry = {}
    for tp in trade_paths:
        by_entry.setdefault(tp["entry_date"], []).append(tp)

    cash = 1.0
    pos = []  # [value, path, entry_date, sector]
    rows = []
    prev_equity = 1.0
    daily_sector_counts = []
    for day in cal_dates:
        for p in pos:
            p[0] *= (1 + p[1].get(day, 0.0))
        still_open = []
        for p in pos:
            last_date = max(p[1].keys())
            if day >= last_date:
                cash += p[0]
            else:
                still_open.append(p)
        pos = still_open
        equity = cash + sum(p[0] for p in pos)

        cands = sorted(by_entry.get(day, []), key=lambda x: x["turnover"], reverse=True)
        for tp in cands:
            if len(pos) >= MAXSLOTS or cash <= 1e-9:
                break
            if sector_cap is not None:
                n_sector = sum(1 for p in pos if p[3] == tp["sector"])
                if n_sector >= sector_cap:
                    continue
            alloc_orig = min(cash, equity / MAXSLOTS)
            cash -= alloc_orig
            r_entry_day = tp["path"].get(day, 0.0)
            pos.append([alloc_orig * (1 + r_entry_day), tp["path"], day, tp["sector"]])
        equity = cash + sum(p[0] for p in pos)

        port_ret = equity / prev_equity - 1 if prev_equity > 0 else 0.0
        rows.append((day, port_ret, len(pos)))
        daily_sector_counts.append([p[3] for p in pos])
        prev_equity = equity

    daily = pd.DataFrame(rows, columns=["date", "portfolio_return", "n_positions"])
    return daily, daily_sector_counts


def metrics_from_daily(daily):
    eq = (1 + daily["portfolio_return"]).cumprod()
    yrs = (daily["date"].iloc[-1] - daily["date"].iloc[0]).days / 365.25
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    mdd = float((eq / eq.cummax() - 1).min())
    calmar = cagr / abs(mdd) if mdd != 0 else float("nan")
    return cagr, mdd, calmar


def section_concentration(trades, cal_dates):
    sector_map = load_sector_map()
    trades = trades.copy()
    trades["sector"] = trades["symbol"].map(sector_map)

    daily0, counts0 = simulate_mtm_sector_capped(trades, cal_dates, sector_cap=None)
    cagr0, mdd0, cmdd0 = metrics_from_daily(daily0)
    daily2, _ = simulate_mtm_sector_capped(trades, cal_dates, sector_cap=2)
    cagr2, mdd2, cmdd2 = metrics_from_daily(daily2)

    n_days_with_pos = 0
    ge3 = ge4 = ge5 = 0
    for secs in counts0:
        if not secs:
            continue
        n_days_with_pos += 1
        top = pd.Series(secs).value_counts().max()
        if top >= 3: ge3 += 1
        if top >= 4: ge4 += 1
        if top >= 5: ge5 += 1

    return dict(cagr0=cagr0, mdd0=mdd0, cmdd0=cmdd0, cagr2=cagr2, mdd2=mdd2, cmdd2=cmdd2,
                n_days_with_pos=n_days_with_pos, ge3=ge3, ge4=ge4, ge5=ge5)


# ───────────────────────── D.4 Block bootstrap ─────────────────────────
def block_bootstrap(daily_returns, n_boot=1000, block=20, seed=42):
    rng = np.random.default_rng(seed)
    r = daily_returns.values
    N = len(r)
    n_blocks = int(np.ceil(N / block))
    starts_max = N - block
    cagrs, mdds = [], []
    for _ in range(n_boot):
        idx = []
        for _b in range(n_blocks):
            s = rng.integers(0, starts_max + 1)
            idx.extend(range(s, s + block))
        samp = r[idx[:N]]
        eq = (1 + samp).cumprod()
        yrs = N / 252.0
        cagr = eq[-1] ** (1 / yrs) - 1
        mdd = float((eq / np.maximum.accumulate(eq) - 1).min())
        cagrs.append(cagr); mdds.append(mdd)
    return np.array(cagrs), np.array(mdds)


def main():
    trades, daily = load_e0()
    cal = dyn.load_twii()
    cal_dates = list(cal.index)

    print("=== D.1 Attribution ===")
    res_mkt, res_otc = section_attribution(daily, cal)
    print(f"  vs TAIEX: alpha(d)={res_mkt['alpha']:+.5f} ann~{annualize_alpha(res_mkt['alpha']):+.2%} "
          f"beta={res_mkt['beta']:+.3f} t(alpha)={res_mkt['t_alpha']:+.2f} R2={res_mkt['r2']:.3f}")
    print(f"  vs OTC:   alpha(d)={res_otc['alpha']:+.5f} ann~{annualize_alpha(res_otc['alpha']):+.2%} "
          f"beta={res_otc['beta']:+.3f} t(alpha)={res_otc['t_alpha']:+.2f} R2={res_otc['r2']:.3f}")

    print("\n=== D.2 Regime split ===")
    regime = section_regime(trades, cal)
    for r, m in regime.items():
        print(f"  {r}: n={m['n']} WR={m['wr']:.1%} EV={m['ev']:+.2%} | calendar {m['calendar_days']}d "
              f"({m['calendar_pct']:.1%})")

    print("\n=== D.3 Sector concentration (true MTM) ===")
    conc = section_concentration(trades, cal_dates)
    print(f"  Baseline: CAGR={conc['cagr0']:+.1%} MDD={conc['mdd0']:+.1%} Calmar={conc['cmdd0']:.2f}")
    print(f"  Max-2-per-sector: CAGR={conc['cagr2']:+.1%} MDD={conc['mdd2']:+.1%} Calmar={conc['cmdd2']:.2f}")
    print(f"  Days >=3/6 one sector: {conc['ge3']}/{conc['n_days_with_pos']} "
          f"({conc['ge3']/conc['n_days_with_pos']:.1%}); >=4: {conc['ge4']}; >=5: {conc['ge5']}")

    print("\n=== D.4 Block bootstrap (1000x, block=20) ===")
    cagrs, mdds = block_bootstrap(daily.set_index("date")["portfolio_return"])
    pct = lambda a: np.percentile(a, [5, 50, 95])
    cagr_pct, mdd_pct = pct(cagrs), pct(mdds)
    print(f"  CAGR P5/P50/P95: {cagr_pct}")
    print(f"  MDD  P5/P50/P95: {mdd_pct}")

    gate_d = abs(res_mkt["t_alpha"]) >= 2
    print(f"\n=== Gate D: |t(alpha)|={abs(res_mkt['t_alpha']):.2f} {'>=' if gate_d else '<'} 2 -> "
          f"{'PASS' if gate_d else 'FAIL'}")

    write_report(res_mkt, res_otc, regime, conc, cagr_pct, mdd_pct, gate_d)


def write_report(res_mkt, res_otc, regime, conc, cagr_pct, mdd_pct, gate_d):
    L = []
    A = L.append
    A("# Phase D: Attribution, Regime, Concentration, Bootstrap on E0 (Winning Series)\n")
    A("Everything here supersedes the equivalent sections of the original `summary.md` (which used "
      "the smoothed daily-return approximation and, for the original Phase 1, the look-ahead "
      "`ma5[j]` price) and `phase1b_settled_attribution.md` (void per Phase A).\n")

    A("## D.1 Attribution\n")
    A("| | vs TAIEX | vs OTC |")
    A("|---|---|---|")
    A(f"| alpha (daily) | {res_mkt['alpha']:+.5f} | {res_otc['alpha']:+.5f} |")
    A(f"| alpha (annualized) | {annualize_alpha(res_mkt['alpha']):+.2%} | {annualize_alpha(res_otc['alpha']):+.2%} |")
    A(f"| beta | {res_mkt['beta']:+.3f} | {res_otc['beta']:+.3f} |")
    A(f"| t(alpha) | {res_mkt['t_alpha']:+.2f} | {res_otc['t_alpha']:+.2f} |")
    A(f"| t(beta) | {res_mkt['t_beta']:+.2f} | {res_otc['t_beta']:+.2f} |")
    A(f"| R^2 | {res_mkt['r2']:.3f} | {res_otc['r2']:.3f} |\n")
    A(f"For reference, prior (now-void) figures: original Phase 1 (look-ahead price, smoothed "
      f"series): t(alpha)=12.07, beta=0.147. Phase 1b (E0 price, smoothed series): t(alpha)=4.30, "
      f"beta=0.080. This run (E0 price, true MTM): t(alpha)={res_mkt['t_alpha']:.2f}, "
      f"beta={res_mkt['beta']:+.3f}.\n")

    A("\n## D.2 Regime split\n")
    A("| Regime | n | WR | EV | Calendar days | % of sample |")
    A("|---|---|---|---|---|---|")
    for r, m in regime.items():
        A(f"| {r} | {m['n']} | {m['wr']:.1%} | {m['ev']:+.2%} | {m['calendar_days']} | {m['calendar_pct']:.1%} |")
    bear_pct = regime["Bear"]["calendar_pct"]
    if bear_pct < 0.10:
        A(f"\nBear days are {bear_pct:.1%} of the sample -- not enough to draw conclusions from.\n")

    A("\n## D.3 Sector concentration (true MTM)\n")
    A(f"| | Baseline | Max-2-per-sector | Delta |")
    A(f"|---|---|---|---|")
    A(f"| CAGR | {conc['cagr0']:+.1%} | {conc['cagr2']:+.1%} | {conc['cagr2']-conc['cagr0']:+.1%} pts |")
    A(f"| MDD | {conc['mdd0']:+.1%} | {conc['mdd2']:+.1%} | {conc['mdd2']-conc['mdd0']:+.1%} pts |")
    A(f"| Calmar | {conc['cmdd0']:.2f} | {conc['cmdd2']:.2f} | {conc['cmdd2']-conc['cmdd0']:+.2f} |\n")
    A(f"Days with >=3 of up-to-6 slots in one sector: {conc['ge3']}/{conc['n_days_with_pos']} "
      f"({conc['ge3']/conc['n_days_with_pos']:.1%}); >=4: {conc['ge4']}; >=5: {conc['ge5']}.\n")
    A(f"\nAt E0's ~34% deployment, this checks the spec's concern that concentration risk might rise "
      f"at higher deployment relative to the original ~34% figure computed on the look-ahead series -- "
      f"deployment here is already at that same level (E0 IS the realistic-deployment series), so "
      f"this is a direct, not a hypothetical, read.\n")

    A("\n## D.4 Block bootstrap (1000x, block=20)\n")
    A("| | P5 | P50 | P95 |")
    A("|---|---|---|---|")
    A(f"| CAGR | {cagr_pct[0]:+.1%} | {cagr_pct[1]:+.1%} | {cagr_pct[2]:+.1%} |")
    A(f"| MDD | {mdd_pct[0]:+.1%} | {mdd_pct[1]:+.1%} | {mdd_pct[2]:+.1%} |\n")
    A(f"For reference, the original (look-ahead, smoothed-series) bootstrap found MDD P95 of -13.1%. "
      f"This run's P95 ({mdd_pct[2]:+.1%}) is the figure to trust going forward.\n")

    A("\n## Gate D\n")
    if gate_d:
        A(f"**|t(alpha)| = {abs(res_mkt['t_alpha']):.2f} >= 2 -- PASS.** There is a measured, "
          f"statistically real edge on the verified series to condition factors onto, if Phase 5 "
          f"were to run. (It remains gated behind Gate B, which failed -- see summary_v2.md.)\n")
    else:
        A(f"**|t(alpha)| = {abs(res_mkt['t_alpha']):.2f} < 2 -- FAIL.** On the verified return series, "
          f"there is no statistically measured edge to condition factors onto.\n")

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "phaseD_attribution_regime_settled.md"), "w") as f:
        f.write("\n".join(L))
    print(f"\nWrote {os.path.join(OUT, 'phaseD_attribution_regime_settled.md')}")


if __name__ == "__main__":
    main()
