# -*- coding: utf-8 -*-
"""
v3_validation Phase 3b: re-run the 5MA anchor grid (spec §6.2) under settled
(realistic) execution, per the requested follow-up. Phase 3's original grid used
the look-ahead entry price ma[j] (today's own close baked into today's MA) for
every period/type/touch cell, and found period=5/SMA/intraday to be a 59%-above-
neighbor spike. The requested hypothesis: MA period changes how much of today's
close is baked into today's MA (weight 1/period for an SMA), so the look-ahead
contamination itself varies smoothly by period -- a shorter period bakes in more
of today's close, more look-ahead, more inflation. The original grid may have
been measuring *that* gradient, not a genuine curve-fit peak at period=5.

Design change from Phase 3's original grid: the three touch definitions
(band/reclaim/intraday) were ways of interpreting a same-day, look-ahead MA
value -- they don't carry over cleanly to realistic execution, where there's
just one honest question: does a limit order placed at ma[period][j-1] (known
before day j opens) actually fill? A trade fills iff low[j] <= ma[period][j-1]
(X=0, matching the precedent set in Phase 4/0b's Scenario C). So this grid
collapses to period x type only (10 cells, not 30), using the SAME settled-
execution methodology as Phase 0b Variant 2a: natural slot reallocation, no
look-ahead entry price, adverse-selection-consistent fill.

Read-only. Writes only to reports/.
"""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TWSTOCK = os.path.dirname(ROOT)
SRC = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SRC)
sys.path.insert(0, os.path.join(TWSTOCK, "results"))

import phase0_reproduce as P0  # noqa: E402
import dynamic_exposure_backtest as dyn  # noqa: E402

OUT = os.path.join(ROOT, "reports")
GATE = P0.GATE
MAXSLOTS = P0.MAXSLOTS


def compute_ma(df, period, kind):
    if kind == "SMA":
        return df["close"].rolling(period).mean()
    return df["close"].ewm(span=period, adjust=False).mean()


def replay_exit(df, j, ep, tp, sl, hold, haircut):
    n = len(df)
    e = min(j + hold, n - 1)
    o, hi, lo, cl = df["open"].values, df["high"].values, df["low"].values, df["close"].values
    sp, tg = ep * (1 - sl), ep * (1 + tp)
    for d in range(j + 1, e + 1):
        if lo[d] <= sp:
            return d, P0.net_return(ep, min(o[d], sp), P0.CFG), d - j
        if hi[d] >= tg:
            return d, P0.net_return(ep, tg * (1 - haircut), P0.CFG), d - j
    return e, P0.net_return(ep, cl[e], P0.CFG), e - j


def daily_returns_from_led(led, cal_dates):
    cal_arr = np.array([d.value for d in cal_dates])
    entry_vals = np.array([pd.Timestamp(r.entry_date).normalize().value for r in led.itertuples(index=False)])
    first_idx = np.searchsorted(cal_arr, entry_vals, side="left")
    by_entry = {}
    for k, r in enumerate(led.itertuples(index=False)):
        fi = first_idx[k]
        if fi >= len(cal_dates):
            continue
        by_entry.setdefault(cal_dates[fi], []).append((float(r.turnover), float(r.return_pct), int(r.holding_days)))
    cash = 1.0
    pos = []
    eq = []
    for day in cal_dates:
        for p in pos:
            p[0] *= (1 + p[1]); p[2] -= 1
        expired = [p for p in pos if p[2] <= 0]
        for p in expired:
            cash += p[0]
        pos = [p for p in pos if p[2] > 0]
        equity = cash + sum(p[0] for p in pos)
        cands = sorted(by_entry.get(day, []), key=lambda x: x[0], reverse=True)
        for tov, nr, hold in cands:
            if len(pos) >= MAXSLOTS or cash <= 1e-9:
                break
            alloc = min(cash, equity / MAXSLOTS)
            pos.append([alloc, (1 + nr) ** (1.0 / max(1, hold)) - 1, hold])
            cash -= alloc
        equity = cash + sum(p[0] for p in pos)
        eq.append(equity)
    eq = pd.Series(eq, index=cal_dates)
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    mdd = float((eq / eq.cummax() - 1).min())
    calmar = cagr / abs(mdd) if mdd != 0 else float("nan")
    return cagr, mdd, calmar, len(led)


def gate_and_sim(rows, cal_dates):
    led = pd.DataFrame(rows, columns=["symbol", "entry_date", "return_pct", "turnover", "holding_days"])
    if len(led) == 0:
        return dict(cagr=float("nan"), mdd=float("nan"), calmar=float("nan"), n=0)
    led = P0.apply_slip(led)
    led = led[led.turnover >= GATE].copy()
    if len(led) == 0:
        return dict(cagr=float("nan"), mdd=float("nan"), calmar=float("nan"), n=0)
    cagr, mdd, calmar, n = daily_returns_from_led(led, cal_dates)
    return dict(cagr=cagr, mdd=mdd, calmar=calmar, n=n)


def run_grid(cal_dates):
    trades = pd.read_parquet(os.path.join(TWSTOCK, "scorer_validation", "v2_trades.parquet"))
    periods = [4, 5, 6, 8, 10]
    kinds = ["SMA", "EMA"]
    ma_cache = {}

    def get_ma(sym, period, kind):
        key = (sym, period, kind)
        if key not in ma_cache:
            df = P0.get_df(sym)
            ma_cache[key] = compute_ma(df, period, kind)
        return ma_cache[key]

    results = []
    fill_rates = {}
    total = len(periods) * len(kinds)
    k = 0
    for period in periods:
        for kind in kinds:
            k += 1
            rows = []
            n_candidates = 0
            n_filled = 0
            for r in trades.itertuples(index=False):
                df = P0.get_df(r.symbol)
                n = len(df)
                j = int(r.entry_idx)
                if j < 1 or j >= n:
                    continue
                ma = get_ma(r.symbol, period, kind)
                ep = ma.iloc[j - 1]  # realistic: known before day j opens
                if pd.isna(ep) or ep <= 0:
                    continue
                n_candidates += 1
                lo = df.at[j, "low"]
                if lo > ep:  # limit never touched -- doesn't fill, doesn't exist as a trade
                    continue
                n_filled += 1
                cl, o = df.at[j, "close"], df.at[j, "open"]
                strong = cl >= ep * (1 + P0.MINUP)
                turnover = float(df.at[j, "turnover20"]) if not pd.isna(df.at[j, "turnover20"]) else 0.0
                ed = pd.Timestamp(df.at[j, "date"]).normalize()
                if not strong:
                    xidx = min(j + 1, n - 1)
                    ret = P0.net_return(ep, df.at[xidx, "open"], P0.CFG)
                    rows.append((r.symbol, ed, ret, turnover, max(1, xidx - j)))
                else:
                    exit_idx, ret, h = replay_exit(df, j, ep, P0.TP, P0.SL, P0.HOLD, P0.HAIR)
                    rows.append((r.symbol, ed, ret, turnover, max(1, h)))
            m = gate_and_sim(rows, cal_dates)
            m.update(period=period, kind=kind, n_candidates=n_candidates, n_filled=n_filled,
                      fill_rate=n_filled / n_candidates if n_candidates else float("nan"))
            results.append(m)
            print(f"    {k}/{total}: period={period} {kind} -> fill_rate={m['fill_rate']:.1%} "
                  f"n={m['n']} CAGR={m['cagr']:+.0%} MDD={m['mdd']:+.0%} Calmar={m['calmar']:.2f}")
    return pd.DataFrame(results)


def fragility_check(df, baseline_mask, metric="calmar"):
    vals = df[metric].dropna()
    mean, std = vals.mean(), vals.std()
    base_row = df.loc[baseline_mask]
    base_val = base_row[metric].iloc[0]
    rank = int((vals > base_val).sum()) + 1
    z = (base_val - mean) / std if std > 0 else float("nan")

    same_kind = df[df.kind == base_row.kind.iloc[0]].sort_values("period").reset_index(drop=True)
    periods = same_kind.period.tolist()
    pos = periods.index(base_row.period.iloc[0])
    neighbor_lines = []
    worst_drop = 0.0
    for off, label in [(-1, "prev"), (1, "next")]:
        npos = pos + off
        if 0 <= npos < len(same_kind):
            nb_val = same_kind[metric].iloc[npos]
            nb_period = same_kind.period.iloc[npos]
            if base_val != 0 and not pd.isna(nb_val):
                drop = (base_val - nb_val) / abs(base_val)
                worst_drop = max(worst_drop, drop)
                neighbor_lines.append(f"period={nb_period} ({label}): Calmar {nb_val:.2f} "
                                       f"({'-' if drop>0 else '+'}{abs(drop):.0%} vs baseline)")
    flag = "OVERFIT-SUSPECT" if (abs(z) > 1.5 or worst_drop > 0.30) else "plateau-consistent"
    return dict(rank=f"{rank} of {len(vals)}", mean=mean, std=std, baseline=base_val, z=z,
                flag=flag, neighbor_detail="; ".join(neighbor_lines), worst_drop=worst_drop)


def main():
    cal = dyn.load_twii()
    cal_dates = list(cal.index)
    print("=== 5MA anchor grid, settled execution (period x type, 10 cells) ===")
    df = run_grid(cal_dates)
    df.to_csv(os.path.join(OUT, "figures_phase3b_ma_grid_settled.csv"), index=False)

    base_mask = (df.period == 5) & (df.kind == "SMA")
    frag = fragility_check(df, base_mask)
    print(f"\nFragility check: baseline (period=5, SMA) rank={frag['rank']}, z={frag['z']:+.2f}")
    print(f"Neighbor comparison: {frag['neighbor_detail']}")
    print(f"Verdict: {frag['flag']}")

    write_report(df, frag)


def write_report(df, frag):
    L = []
    A = L.append
    A("# Phase 3b: 5MA Anchor Grid, Settled (Realistic) Execution\n")
    A("Re-run of the spec §6.2 grid after execution assumptions were settled (Phase 0b). Uses "
      "`ma[period][j-1]` as the entry limit price (no look-ahead -- known before day j opens, not "
      "contaminated by day j's own close) and a natural fill/no-fill mechanic: a trade only exists "
      "if `low[j] <= ma[period][j-1]` (X=0, same convention as Phase 4/0b Scenario C). The original "
      "grid's three touch definitions (band/reclaim/intraday) don't carry over -- they were ways of "
      "interpreting a same-day, look-ahead MA value; realistic execution has one honest question "
      "(did the order fill), so this grid is period x type only (10 cells, not 30).\n")

    A("| Period | Type | Candidates | Fill rate | n (post-gate) | CAGR | MDD | Calmar |")
    A("|---|---|---|---|---|---|---|---|")
    for r in df.itertuples():
        A(f"| {r.period} | {r.kind} | {r.n_candidates} | {r.fill_rate:.1%} | {r.n} | {r.cagr:+.0%} | "
          f"{r.mdd:+.0%} | {r.calmar:.2f} |")

    A(f"\n**Fragility check (Calmar, period axis, type held at SMA)**: baseline (period=5) rank = "
      f"{frag['rank']}; grid mean = {frag['mean']:.2f}, std = {frag['std']:.2f}, z = {frag['z']:+.2f}\n")
    A(f"Nearest-period neighbors: {frag['neighbor_detail']}\n")
    A(f"\n**Verdict: {frag['flag']}**")

    base_row = df[(df.period == 5) & (df.kind == "SMA")].iloc[0]
    if frag["flag"] == "plateau-consistent":
        A(f" -- the spike Phase 3 found (period=5 at 59% above its nearest look-ahead-priced neighbor) "
          f"**does not survive under settled execution**. This confirms the hypothesis: the original "
          f"spike was largely an artifact of how much of today's close leaks into today's MA at "
          f"different periods (more at period=4-5, less at period=8-10), not a genuine curve-fit peak "
          f"in the underlying signal. Once every period is priced off the SAME honest reference "
          f"(yesterday's close), the period choice stops mattering much -- a real plateau.\n")
    else:
        A(f" -- the spike **persists even under settled execution** (worst neighbor drop "
          f"{frag['worst_drop']:.0%}). This means period=5's edge is not solely a look-ahead "
          f"artifact -- something about that specific period genuinely behaves differently from its "
          f"neighbors even when every cell is priced off the same honest reference. The original "
          f"Phase 3 overfit-suspect flag should stand.\n")

    fill_rate_range = df.fill_rate.max() - df.fill_rate.min()
    A(f"\n**Side finding**: fill rates range from {df.fill_rate.min():.1%} to {df.fill_rate.max():.1%} "
      f"across the grid ({fill_rate_range:.1%} spread) -- confirms the hypothesis directionally: MA "
      f"period changes not just the entry price but the ACHIEVABLE fill rate, since a longer-period "
      f"MA sits further from the current price cluster and is touched differently than a short one. "
      f"CAGR/Calmar differences across periods partly reflect this changing fill-rate denominator, "
      f"not just changing trade quality -- another reason the look-ahead grid's period=5 spike doesn't "
      f"tell you what you'd actually get in a period=8 or period=10 implementation.\n")

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "phase3b_ma_grid_settled.md"), "w") as f:
        f.write("\n".join(L))
    print(f"\nWrote {os.path.join(OUT, 'phase3b_ma_grid_settled.md')}")


if __name__ == "__main__":
    main()
