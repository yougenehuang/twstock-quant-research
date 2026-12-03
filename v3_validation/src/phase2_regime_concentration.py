# -*- coding: utf-8 -*-
"""
v3_validation Phase 2: regime, concentration, robustness, per spec §5.
Covers §5.1 (regime split), §5.2 (sector/correlation audit + max-2-per-sector
counterfactual), part of §5.3 (market cap decile + vol multiple bucket splits
that reuse data already in trades_baseline.csv), and §5.4 (bootstrap, naive +
block). The 券資比/千張大戶/當沖比 splits in §5.3 need new historical data
acquisition (TWSE bulk daily margin-trading + day-trade files, TDCC weekly
holder-distribution history) not present in this codebase as time series
(only current snapshots exist) -- deliberately deferred to a separate script,
documented rather than silently skipped, per Hard Rule 4.

Read-only against tw_cache / trades_baseline.csv. Writes only to reports/.
"""
import os
import sys
import glob

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TWSTOCK = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(TWSTOCK, "results"))
import dynamic_exposure_backtest as dyn  # noqa: E402

CACHE = os.path.join(TWSTOCK, "data", "tw_cache")
OUT = os.path.join(ROOT, "reports")
MAXSLOTS = 6
np.random.seed(42)


def load_trades():
    t = pd.read_csv(os.path.join(OUT, "trades_baseline.csv"), parse_dates=["entry_date", "exit_date"],
                     dtype={"ticker": str})
    d = pd.read_csv(os.path.join(OUT, "daily_portfolio_returns.csv"), parse_dates=["date"])
    return t, d


# ───────────────────────── §5.1 regime split ─────────────────────────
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


def vol_tercile(twii):
    r = twii["r"]
    rv = r.rolling(20).std()
    q = rv.quantile([1 / 3, 2 / 3])
    terc = pd.cut(rv, bins=[-np.inf, q.iloc[0], q.iloc[1], np.inf], labels=["Low", "Mid", "High"])
    return terc


def trade_metrics(g):
    if len(g) == 0:
        return dict(n=0, wr=float("nan"), ev=float("nan"), pf=float("nan"))
    wins = g.loc[g.return_pct > 0, "return_pct"]
    losses = g.loc[g.return_pct <= 0, "return_pct"]
    pf = abs(wins.mean() / losses.mean()) if len(losses) and losses.mean() != 0 else float("nan")
    return dict(n=len(g), wr=(g.return_pct > 0).mean(), ev=g.return_pct.mean(), pf=pf)


def section_5_1(trades, twii):
    regime = classify_regime(twii)
    vol_t = vol_tercile(twii)

    trades = trades.copy()
    trades["regime"] = trades["entry_date"].map(regime)
    trades["vol_tercile"] = trades["entry_date"].map(vol_t)

    regime_days = regime.value_counts()
    total_days = len(regime)

    by_regime = {}
    for r in ["Bull", "Bear", "Choppy"]:
        g = trades[trades.regime == r]
        m = trade_metrics(g)
        m["calendar_days"] = int(regime_days.get(r, 0))
        m["calendar_pct"] = regime_days.get(r, 0) / total_days
        by_regime[r] = m

    by_vol = {}
    for v in ["Low", "Mid", "High"]:
        g = trades[trades.vol_tercile == v]
        by_vol[v] = trade_metrics(g)

    return by_regime, by_vol


# ───────────────────────── §5.2 sector / correlation audit ─────────────────────────
def build_return_panel():
    files = sorted(glob.glob(os.path.join(CACHE, "*.parquet")))
    series = {}
    for f in files:
        sym = os.path.splitext(os.path.basename(f))[0]
        if not sym.isdigit():
            continue  # skip non-OHLC cache files (dealer_net.parquet, institutional.parquet, ...)
        try:
            df = pd.read_parquet(f, columns=["date", "close"])
        except Exception:
            continue
        df["date"] = pd.to_datetime(df["date"]).dt.normalize()
        df = df.drop_duplicates("date").set_index("date").sort_index()
        series[sym] = df["close"].pct_change()
    return pd.DataFrame(series)


def simulate_positions(trades, cal_dates, sector_cap=None, panel=None, corr_window=60):
    """6-slot turnover-priority sim; tracks daily open positions (symbol, sector) for
    concentration stats and, if panel given, trailing-60d pairwise correlation of
    concurrently-held names sampled per day. sector_cap=N enforces max N concurrent
    positions per sector (next-ranked candidate fills the slot instead)."""
    by_entry = {}
    for _, r in trades.iterrows():
        ed = pd.Timestamp(r.entry_date).normalize()
        s = [d for d in cal_dates if d >= ed]
        if not s:
            continue
        by_entry.setdefault(s[0], []).append(
            (float(r.turnover), float(r.return_pct), int(r.holding_days), r.ticker, r.sector)
        )

    cash = 1.0
    pos = []  # [value, daily_r, days_left, symbol, sector]
    eq = []
    daily_sector_counts = []
    corr_samples = []

    for day in cal_dates:
        for p in pos:
            p[0] *= (1 + p[1]); p[2] -= 1
        expired = [p for p in pos if p[2] <= 0]
        for p in expired:
            cash += p[0]
        pos = [p for p in pos if p[2] > 0]

        equity = cash + sum(p[0] for p in pos)
        cands = sorted(by_entry.get(day, []), key=lambda x: x[0], reverse=True)
        for tov, nr, hold, sym, sec in cands:
            if len(pos) >= MAXSLOTS or cash <= 1e-9:
                break
            if sector_cap is not None:
                n_sector = sum(1 for p in pos if p[4] == sec)
                if n_sector >= sector_cap:
                    continue
            alloc = min(cash, equity / MAXSLOTS)
            pos.append([alloc, (1 + nr) ** (1.0 / max(1, hold)) - 1, hold, sym, sec])
            cash -= alloc
        equity = cash + sum(p[0] for p in pos)
        eq.append((day, equity))

        secs = [p[4] for p in pos]
        daily_sector_counts.append((day, len(pos), secs))

        if panel is not None and len(pos) >= 2 and day in panel.index:
            syms = [p[3] for p in pos if p[3] in panel.columns]
            if len(syms) >= 2:
                window = panel[syms].loc[:day].tail(corr_window)
                if len(window) >= 20:
                    c = window.corr().values
                    iu = np.triu_indices_from(c, k=1)
                    vals = c[iu]
                    vals = vals[~np.isnan(vals)]
                    if len(vals):
                        corr_samples.append(vals.mean())

    eq_s = pd.Series(dict(eq))
    return eq_s, daily_sector_counts, corr_samples


def metrics(eq):
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    mdd = float((eq / eq.cummax() - 1).min())
    return cagr, mdd, (cagr / abs(mdd) if mdd else float("nan"))


def section_5_2(trades, cal_dates):
    panel = build_return_panel()
    eq_base, daily_counts, corr_samples = simulate_positions(trades, cal_dates, sector_cap=None, panel=panel)
    cagr0, mdd0, cmdd0 = metrics(eq_base)

    n_days_with_pos = 0
    ge3 = ge4 = ge5 = 0
    for day, n_pos, secs in daily_counts:
        if n_pos == 0:
            continue
        n_days_with_pos += 1
        counts = pd.Series(secs).value_counts()
        top = counts.max() if len(counts) else 0
        if top >= 3: ge3 += 1
        if top >= 4: ge4 += 1
        if top >= 5: ge5 += 1

    avg_corr = float(np.mean(corr_samples)) if corr_samples else float("nan")

    eq_cap, _, _ = simulate_positions(trades, cal_dates, sector_cap=2, panel=None)
    cagr2, mdd2, cmdd2 = metrics(eq_cap)

    return dict(
        cagr0=cagr0, mdd0=mdd0, cmdd0=cmdd0,
        cagr2=cagr2, mdd2=mdd2, cmdd2=cmdd2,
        n_days_with_pos=n_days_with_pos, ge3=ge3, ge4=ge4, ge5=ge5,
        avg_corr=avg_corr, n_corr_samples=len(corr_samples),
    )


# ───────────────────────── §5.3 (partial) market cap decile + vol multiple bucket ─────────────────────────
def section_5_3_partial(trades):
    t = trades.dropna(subset=["market_cap_at_entry"]).copy()
    t["mktcap_decile"] = pd.qcut(t["market_cap_at_entry"], 10, labels=range(1, 11), duplicates="drop")
    mktcap_stats = []
    for d, g in t.groupby("mktcap_decile", observed=True):
        m = trade_metrics(g)
        m["decile"] = d
        mktcap_stats.append(m)

    bins = [2.0, 2.5, 3.0, 5.0, np.inf]
    labels = ["2.0-2.5x", "2.5-3x", "3-5x", ">5x"]
    tv = trades.dropna(subset=["vol_ratio_at_entry"]).copy()
    tv["vol_bucket"] = pd.cut(tv["vol_ratio_at_entry"], bins=bins, labels=labels)
    vol_stats = []
    for b, g in tv.groupby("vol_bucket", observed=True):
        m = trade_metrics(g)
        m["bucket"] = b
        vol_stats.append(m)

    return mktcap_stats, vol_stats


# ───────────────────────── §5.4 bootstrap ─────────────────────────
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


def naive_bootstrap(daily_returns, n_boot=1000, seed=42):
    rng = np.random.default_rng(seed)
    r = daily_returns.values
    N = len(r)
    cagrs, mdds = [], []
    for _ in range(n_boot):
        samp = rng.choice(r, size=N, replace=True)
        eq = (1 + samp).cumprod()
        yrs = N / 252.0
        cagr = eq[-1] ** (1 / yrs) - 1
        mdd = float((eq / np.maximum.accumulate(eq) - 1).min())
        cagrs.append(cagr); mdds.append(mdd)
    return np.array(cagrs), np.array(mdds)


def section_5_4(daily):
    r = daily.set_index("date")["portfolio_return"]
    print("  Running naive bootstrap (1000x)...")
    nc, nm = naive_bootstrap(r)
    print("  Running block bootstrap (1000x, block=20)...")
    bc, bm = block_bootstrap(r)
    pct = lambda a: np.percentile(a, [5, 50, 95])
    return dict(naive_cagr=pct(nc), naive_mdd=pct(nm), block_cagr=pct(bc), block_mdd=pct(bm))


# ───────────────────────── main ─────────────────────────
def main():
    trades, daily = load_trades()
    filled = trades[trades["filled"] == True].copy()  # noqa: E712  -- portfolio-realized trades only
    twii = dyn.load_twii()
    cal_dates = list(daily["date"])

    print("=== 5.1 Regime split ===")
    by_regime, by_vol = section_5_1(filled, twii)
    for r, m in by_regime.items():
        print(f"  {r}: n={m['n']} WR={m['wr']:.1%} EV={m['ev']:+.2%} PF={m['pf']:.2f} "
              f"| calendar {m['calendar_days']}d ({m['calendar_pct']:.1%})")
    for v, m in by_vol.items():
        print(f"  vol_{v}: n={m['n']} WR={m['wr']:.1%} EV={m['ev']:+.2%} PF={m['pf']:.2f}")

    print("\n=== 5.2 Sector / correlation audit (this re-simulates the 6-slot portfolio; ~1-2 min) ===")
    s52 = section_5_2(filled, cal_dates)
    print(f"  Baseline: CAGR={s52['cagr0']:+.0%} MDD={s52['mdd0']:+.0%} Calmar={s52['cmdd0']:.2f}")
    print(f"  Max-2-per-sector counterfactual: CAGR={s52['cagr2']:+.0%} MDD={s52['mdd2']:+.0%} Calmar={s52['cmdd2']:.2f}")
    print(f"  Days with >=3/6 in one sector: {s52['ge3']}/{s52['n_days_with_pos']} "
          f"({s52['ge3']/s52['n_days_with_pos']:.1%}); >=4: {s52['ge4']}; >=5: {s52['ge5']}")
    print(f"  Avg pairwise corr of concurrently-held names (trailing 60d): {s52['avg_corr']:.3f} "
          f"(n_samples={s52['n_corr_samples']})")

    print("\n=== 5.3 (partial) market cap decile + vol multiple bucket ===")
    mktcap_stats, vol_stats = section_5_3_partial(filled)
    for m in mktcap_stats:
        print(f"  decile {m['decile']}: n={m['n']} WR={m['wr']:.1%} EV={m['ev']:+.2%}")
    for m in vol_stats:
        print(f"  {m['bucket']}: n={m['n']} WR={m['wr']:.1%} EV={m['ev']:+.2%}")

    print("\n=== 5.4 Bootstrap ===")
    s54 = section_5_4(daily)
    print(f"  Naive  CAGR P5/P50/P95: {s54['naive_cagr']}")
    print(f"  Naive  MDD  P5/P50/P95: {s54['naive_mdd']}")
    print(f"  Block  CAGR P5/P50/P95: {s54['block_cagr']}")
    print(f"  Block  MDD  P5/P50/P95: {s54['block_mdd']}")

    write_reports(by_regime, by_vol, s52, mktcap_stats, vol_stats, s54)


def write_reports(by_regime, by_vol, s52, mktcap_stats, vol_stats, s54):
    os.makedirs(OUT, exist_ok=True)

    L = []
    A = L.append
    A("# Phase 2.1: Regime Split\n")
    A("Bull = TAIEX>200MA & 5d-slope(200MA)>0 & not crossed in trailing 20d. "
      "Bear = TAIEX<200MA. Choppy = everything else (incl. TAIEX>200MA with flat/negative slope, "
      "or a 200MA cross within the trailing 20 days). Trade population = **portfolio-realized "
      "(filled) trades only**, n=1,495 (see Phase 0 point 3 on filled vs. candidate population).\n")
    A("| Regime | n | WR | EV | PF | Calendar days | % of sample |")
    A("|---|---|---|---|---|---|---|")
    for r, m in by_regime.items():
        A(f"| {r} | {m['n']} | {m['wr']:.1%} | {m['ev']:+.2%} | {m['pf']:.2f} | "
          f"{m['calendar_days']} | {m['calendar_pct']:.1%} |")
    bear_pct = by_regime["Bear"]["calendar_pct"]
    if bear_pct < 0.10:
        A(f"\n**Bear days are {bear_pct:.1%} of the sample (<10%) — the Bear row above is not "
          f"evidence of anything; there isn't enough of it.**\n")
    A("\n### Secondary cut: TAIEX 20-day realized volatility terciles\n")
    A("| Vol tercile | n | WR | EV | PF |")
    A("|---|---|---|---|---|")
    for v, m in by_vol.items():
        A(f"| {v} | {m['n']} | {m['wr']:.1%} | {m['ev']:+.2%} | {m['pf']:.2f} |")
    with open(os.path.join(OUT, "phase2_regime.md"), "w") as f:
        f.write("\n".join(L))

    L = []
    A = L.append
    A("# Phase 2.2: Sector & Correlation Audit\n")
    A(f"| | Baseline | Max-2-per-sector counterfactual | Delta |")
    A(f"|---|---|---|---|")
    A(f"| CAGR | {s52['cagr0']:+.0%} | {s52['cagr2']:+.0%} | {s52['cagr2']-s52['cagr0']:+.1%} pts |")
    A(f"| MaxDD | {s52['mdd0']:+.0%} | {s52['mdd2']:+.0%} | {s52['mdd2']-s52['mdd0']:+.1%} pts |")
    A(f"| Calmar | {s52['cmdd0']:.2f} | {s52['cmdd2']:.2f} | {s52['cmdd2']-s52['cmdd0']:+.2f} |\n")
    A(f"Days with ≥3 of up-to-6 slots in one sector: {s52['ge3']}/{s52['n_days_with_pos']} "
      f"({s52['ge3']/s52['n_days_with_pos']:.1%})  \n"
      f"Days with ≥4: {s52['ge4']} ({s52['ge4']/s52['n_days_with_pos']:.1%})  \n"
      f"Days with ≥5: {s52['ge5']} ({s52['ge5']/s52['n_days_with_pos']:.1%})\n")
    A(f"Average pairwise correlation of concurrently-held names (trailing 60-day returns, sampled "
      f"per day with ≥2 positions, averaged): **{s52['avg_corr']:.3f}** (n_samples={s52['n_corr_samples']})\n")
    if abs(s52['mdd2']) < abs(s52['mdd0']) * 0.9 and abs(s52['cagr2']-s52['cagr0']) < 0.05:
        A("**Sector cap materially reduces MDD at small CAGR cost — the baseline's −9% MDD understates "
          "forward-looking sector-concentration risk.**")
    else:
        A("Sector cap's effect on MDD is not large relative to its CAGR cost in this sample — sector "
          "concentration does not appear to be the dominant driver of the baseline MDD.")
    with open(os.path.join(OUT, "phase2_concentration.md"), "w") as f:
        f.write("\n".join(L))

    L = []
    A = L.append
    A("# Phase 2.3: Existing-Log Splits\n")
    A("**Status: partial.** Market cap decile and actual volume multiple use data already carried "
      "in `trades_baseline.csv`. 券資比 (margin/short ratio), 千張大戶 % , and 當沖比 all require "
      "*historical* time series (TWSE daily bulk margin-trading / day-trade files, TDCC weekly "
      "holder-distribution history) that this codebase only caches as a **current snapshot**, not "
      "history — building them is a separate, larger data-acquisition step (see `phase2_splits_pending.md`), "
      "not run in this pass. Documented per Hard Rule 4, not silently dropped.\n")
    A("## Market cap decile at entry\n")
    A("| Decile | n | WR | EV |")
    A("|---|---|---|---|")
    for m in mktcap_stats:
        A(f"| {m['decile']} | {m['n']} | {m['wr']:.1%} | {m['ev']:+.2%} |")
    A("\n## Actual volume multiple at signal (vs 5-day trailing avg volume — see Phase 0 point 1 "
      "on why this isn't the 20MA the spec text describes)\n")
    A("| Bucket | n | WR | EV |")
    A("|---|---|---|---|")
    for m in vol_stats:
        A(f"| {m['bucket']} | {m['n']} | {m['wr']:.1%} | {m['ev']:+.2%} |")
    with open(os.path.join(OUT, "phase2_splits.md"), "w") as f:
        f.write("\n".join(L))

    L = []
    A = L.append
    A("# Phase 2.4: Bootstrap Confidence Intervals\n")
    A("1,000-iteration resample of the daily portfolio return series (not the trade log directly, "
      "since CAGR/MDD are path-dependent portfolio quantities). Naive = i.i.d. daily resample. "
      "Block = 20-day block bootstrap to preserve autocorrelation.\n")
    A("| | P5 | P50 | P95 |")
    A("|---|---|---|---|")
    A(f"| CAGR (naive) | {s54['naive_cagr'][0]:+.0%} | {s54['naive_cagr'][1]:+.0%} | {s54['naive_cagr'][2]:+.0%} |")
    A(f"| CAGR (block) | {s54['block_cagr'][0]:+.0%} | {s54['block_cagr'][1]:+.0%} | {s54['block_cagr'][2]:+.0%} |")
    A(f"| MaxDD (naive) | {s54['naive_mdd'][0]:+.0%} | {s54['naive_mdd'][1]:+.0%} | {s54['naive_mdd'][2]:+.0%} |")
    A(f"| MaxDD (block) | {s54['block_mdd'][0]:+.0%} | {s54['block_mdd'][1]:+.0%} | {s54['block_mdd'][2]:+.0%} |")
    naive_block_gap = abs(s54['block_mdd'][2] - s54['naive_mdd'][2])
    if naive_block_gap > 0.02:
        A(f"\n**Naive and block MDD P95 differ by {naive_block_gap:.1%} pts — trust the block version "
          f"({s54['block_mdd'][2]:+.0%}), it accounts for autocorrelated drawdown clusters the naive "
          f"resample destroys.**")
    with open(os.path.join(OUT, "phase2_bootstrap.md"), "w") as f:
        f.write("\n".join(L))

    print(f"\nWrote phase2_regime.md, phase2_concentration.md, phase2_splits.md, phase2_bootstrap.md to {OUT}")


if __name__ == "__main__":
    main()
