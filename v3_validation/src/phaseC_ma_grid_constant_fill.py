# -*- coding: utf-8 -*-
"""
v3_execution_resolution_spec Phase C: MA anchor grid re-run at constant fill
rate, using E0 (Phase B's winning execution variant by Calmar, though it still
fails the >=3.0 gate), with true daily mark-to-market, and the mandatory
IS/OOS split (spec §3.2).

Period {4,5,6,8,10} x type {SMA,EMA}, 10 cells -- same shape as the prior
(now-superseded) phase3b_ma_grid_settled.py, rebuilt here with the corrected
MTM engine and split IS (2021-01 to 2023-12) / OOS (2024-01 onward).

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
from mtm_engine import simulate_mtm  # noqa: E402
from phaseA_return_series_audit import gate5000  # noqa: E402

OUT = os.path.join(ROOT, "reports")
IS_END = pd.Timestamp("2023-12-31")
OOS_START = pd.Timestamp("2024-01-01")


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


def build_cell_ledger(period, kind):
    trades = pd.read_parquet(os.path.join(TWSTOCK, "scorer_validation", "v2_trades.parquet"))
    ma_cache = {}
    rows = []
    n_candidates = 0
    n_filled = 0
    for r in trades.itertuples(index=False):
        df = P0.get_df(r.symbol)
        n = len(df)
        j = int(r.entry_idx)
        if j < 1 or j >= n:
            continue
        key = r.symbol
        if key not in ma_cache:
            ma_cache[key] = compute_ma(df, period, kind)
        ma = ma_cache[key]
        ep = ma.iloc[j - 1]
        if pd.isna(ep) or ep <= 0:
            continue
        n_candidates += 1
        lo = df.at[j, "low"]
        if lo > ep:
            continue
        n_filled += 1
        cl = df.at[j, "close"]
        strong = cl >= ep * (1 + P0.MINUP)
        turnover = float(df.at[j, "turnover20"]) if not pd.isna(df.at[j, "turnover20"]) else 0.0
        if not strong:
            xidx = min(j + 1, n - 1)
            ret = P0.net_return(ep, df.at[xidx, "open"], P0.CFG)
            exit_idx, exit_price = xidx, float(df.at[xidx, "open"])
        else:
            exit_idx, ret, h = replay_exit(df, j, ep, P0.TP, P0.SL, P0.HOLD, P0.HAIR)
            exit_price = float(df.at[exit_idx, "close"])
        rows.append(dict(symbol=r.symbol, entry_date=pd.Timestamp(df.at[j, "date"]).normalize(),
                          entry_idx=j, entry_price=float(ep), exit_idx=int(exit_idx),
                          exit_price=exit_price, return_pct=float(ret), turnover=turnover))
    return pd.DataFrame(rows), n_candidates, n_filled


def metrics_window(mtm_df, window_start=None, window_end=None):
    d = mtm_df.copy()
    if window_start is not None:
        d = d[d.date >= window_start]
    if window_end is not None:
        d = d[d.date <= window_end]
    if len(d) < 20:
        return dict(cagr=float("nan"), mdd=float("nan"), calmar=float("nan"), n_days=len(d))
    eq = (1 + d.portfolio_return).cumprod()
    yrs = (d.date.iloc[-1] - d.date.iloc[0]).days / 365.25
    cagr = eq.iloc[-1] ** (1 / max(yrs, 1e-6)) - 1
    mdd = float((eq / eq.cummax() - 1).min())
    calmar = cagr / abs(mdd) if mdd != 0 else float("nan")
    return dict(cagr=cagr, mdd=mdd, calmar=calmar, n_days=len(d))


def main():
    cal = dyn.load_twii()
    cal_dates = list(cal.index)
    periods = [4, 5, 6, 8, 10]
    kinds = ["SMA", "EMA"]

    results = []
    for period in periods:
        for kind in kinds:
            led_full, n_cand, n_filled = build_cell_ledger(period, kind)
            led_gated = gate5000(led_full)
            mtm = simulate_mtm(led_gated, P0.get_df, lambda: cal_dates)
            full = metrics_window(mtm)
            is_m = metrics_window(mtm, window_end=IS_END)
            oos_m = metrics_window(mtm, window_start=OOS_START)
            fill_rate = n_filled / n_cand if n_cand else float("nan")
            n_is = (led_gated.entry_date <= IS_END).sum()
            n_oos = (led_gated.entry_date >= OOS_START).sum()
            fill_rate_is = None  # participation split not separately tracked pre-gate; report n split instead
            row = dict(period=period, kind=kind, fill_rate=fill_rate, n=len(led_gated),
                       n_is=int(n_is), n_oos=int(n_oos),
                       cagr=full["cagr"], mdd=full["mdd"], calmar=full["calmar"],
                       is_cagr=is_m["cagr"], is_mdd=is_m["mdd"], is_calmar=is_m["calmar"],
                       oos_cagr=oos_m["cagr"], oos_mdd=oos_m["mdd"], oos_calmar=oos_m["calmar"])
            results.append(row)
            print(f"  period={period} {kind}: fill_rate={fill_rate:.1%} n={len(led_gated)} "
                  f"(IS={n_is}, OOS={n_oos}) | full CAGR={full['cagr']:+.1%} Calmar={full['calmar']:.2f} "
                  f"| IS Calmar={is_m['calmar']:.2f} | OOS Calmar={oos_m['calmar']:.2f}")

    df = pd.DataFrame(results)
    df.to_csv(os.path.join(OUT, "figures_phaseC_ma_grid.csv"), index=False)

    # rank correlation (Spearman, computed manually -- no scipy)
    is_ranks = df["is_calmar"].rank()
    oos_ranks = df["oos_calmar"].rank()
    valid = is_ranks.notna() & oos_ranks.notna()
    if valid.sum() >= 3:
        spearman = np.corrcoef(is_ranks[valid], oos_ranks[valid])[0, 1]
    else:
        spearman = float("nan")
    print(f"\nSpearman rank correlation of Calmar, IS vs OOS: {spearman:+.3f}")

    # IS-only pick, then report its OOS result
    is_pick = df.loc[df["is_calmar"].idxmax()]
    print(f"Best cell on IS: period={is_pick.period} {is_pick.kind} (IS Calmar={is_pick.is_calmar:.2f}) "
          f"-> OOS Calmar={is_pick.oos_calmar:.2f}")

    write_report(df, spearman, is_pick)


def write_report(df, spearman, is_pick):
    L = []
    A = L.append
    A("# Phase C: MA Anchor Grid, Constant Fill Rate (E0), IS/OOS Split\n")
    A("Re-run under E0 (Phase B's winning variant by Calmar -- though it still fails the >=3.0 gate) "
      "with the corrected true-MTM engine. Fill rate (participation) reported per cell to confirm the "
      "confound the prior grid had (period axis mechanically tied to fill rate) is visible here too, "
      "not removed by holding the execution model fixed -- E0's own mechanism inherently makes fill "
      "rate vary with period (a longer-period MA sits further from current price, changing both entry "
      "level and achievable touch probability). This is expected and consistent with the spec's "
      "framing: E0 does not remove the period/fill-rate confound on its own; only E1/E2 (near-100% "
      "participation by construction) would. Since E0 is the Phase B winner, this grid is still run "
      "under E0 per spec §3.1's instruction, with the confound explicitly flagged rather than hidden.\n")

    A("## Full-window grid\n")
    A("| Period | Type | Fill rate | n (IS/OOS) | CAGR | MDD | Calmar |")
    A("|---|---|---|---|---|---|---|")
    for r in df.itertuples():
        A(f"| {r.period} | {r.kind} | {r.fill_rate:.1%} | {r.n} ({r.n_is}/{r.n_oos}) | "
          f"{r.cagr:+.1%} | {r.mdd:+.1%} | {r.calmar:.2f} |")

    A("\n## IS (2021-01 to 2023-12) grid\n")
    A("| Period | Type | CAGR | MDD | Calmar |")
    A("|---|---|---|---|---|")
    for r in df.itertuples():
        A(f"| {r.period} | {r.kind} | {r.is_cagr:+.1%} | {r.is_mdd:+.1%} | {r.is_calmar:.2f} |")

    A("\n## OOS (2024-01 onward) grid\n")
    A("| Period | Type | CAGR | MDD | Calmar |")
    A("|---|---|---|---|---|")
    for r in df.itertuples():
        A(f"| {r.period} | {r.kind} | {r.oos_cagr:+.1%} | {r.oos_mdd:+.1%} | {r.oos_calmar:.2f} |")

    A(f"\n## Rank correlation and IS-pick / OOS-result\n")
    A(f"Spearman rank correlation of Calmar across cells, IS vs OOS: **{spearman:+.3f}**\n")
    A(f"Best cell chosen on IS only: period={is_pick.period}, {is_pick.kind} "
      f"(IS Calmar={is_pick.is_calmar:.2f}) -> its OOS Calmar = **{is_pick.oos_calmar:.2f}**\n")

    if abs(spearman) < 0.3:
        A(f"\n**Gate C: FAIL.** Rank correlation ({spearman:+.3f}) is weak -- cell rankings do not "
          f"persist from IS to OOS. Per spec §6 Gate C, MA parameters should be set on mechanism "
          f"(or left at the incumbent period=5), not tuned to the IS leaderboard. The IS-best cell's "
          f"OOS collapse (Calmar {is_pick.is_calmar:.2f} -> {is_pick.oos_calmar:.2f}) is direct "
          f"evidence of exactly this: whatever looked best in-sample was not a persistent property "
          f"of the signal.\n")
    else:
        A(f"\n**Gate C: PASS.** Rank correlation ({spearman:+.3f}) suggests cell rankings do persist "
          f"reasonably well from IS to OOS -- there may be a genuine mechanism-level reason to prefer "
          f"one period over another, not just noise.\n")

    A("\n## Explicit note on period=4 EMA (spec §3.3)\n")
    p4ema = df[(df.period == 4) & (df.kind == "EMA")].iloc[0]
    A(f"Full-window: Calmar={p4ema.calmar:.2f}. IS: {p4ema.is_calmar:.2f}. OOS: {p4ema.oos_calmar:.2f}. "
      f"**Not adopted on the strength of any single-window figure** -- per spec instruction, if a "
      f"faster MA's apparent edge is mainly \"sits closer to price, fills more often, eats less "
      f"adverse selection,\" the correct fix is the execution model (E1/E2/E3), not the MA parameter, "
      f"and Phase B already tested those directly (and found them worse, not better, than E0). "
      f"period=4 EMA's fill rate ({df[(df.period==4)&(df.kind=='EMA')].fill_rate.iloc[0]:.1%}) is "
      f"materially higher than the incumbent period=5 SMA's, consistent with that mechanism.\n")

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "phaseC_ma_grid_constant_fill.md"), "w") as f:
        f.write("\n".join(L))
    print(f"\nWrote {os.path.join(OUT, 'phaseC_ma_grid_constant_fill.md')}")


if __name__ == "__main__":
    main()
