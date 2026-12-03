# -*- coding: utf-8 -*-
"""
v3_execution_resolution_spec Phase B: execution variants E0-E3.

All four variants use the SAME fixed 2,582-candidate pool (v2_trades.parquet),
period=5 SMA (matching v3-mod's actual mechanism -- MA period is Phase C's
question, not Phase B's), same TP/SL/hold exit structure, same cost model, and
the corrected true-MTM engine from Phase A. Only the entry mechanism differs.

**Interpretation note on weak_open for E1/E2 (documented per spec rule 0.1 --
not a silent substitution)**: E0's weak_open path exists because entry happens
via an uncertain resting limit, so a post-entry check ("did it actually show
follow-through?") is needed. E1/E2 decide using day j's CLOSE itself (already
known at decision time) via the proximity-band condition -- that band condition
already serves the confirmation-gating role weak_open served for E0. There is
no coherent analogous post-entry bail-out for E1/E2: entry price and the
day-j-close-vs-MA relationship aren't independent the way they are for E0 (see
inline comments). So for E1/E2, strong/weak is still computed (close[j] vs
ma[j]*(1+MINUP), preserving the exit-structure's meaning), but this now
functions purely as which trades qualify for the TP/SL/hold race vs a next-day
weak exit, using the same yardstick as ever -- the MA, not the entry price
itself, which for E1/E2 is by construction very close to that MA already.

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
from phaseA_return_series_audit import build_e0_ledger_with_idx, gate5000  # noqa: E402

OUT = os.path.join(ROOT, "reports")
N_CANDIDATES = 2582  # fixed pool, all variants (spec rule 7)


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


def metrics_full(led_full, gated_led, mtm_df, entry_price_col_is_gross=True):
    """Standard reporting block, spec §4."""
    n = len(gated_led)
    participation = len(gated_led) / N_CANDIDATES if N_CANDIDATES else float("nan")
    mean_deployment = mtm_df["deployment"].mean()
    eq = (1 + mtm_df["portfolio_return"]).cumprod()
    yrs = (mtm_df["date"].iloc[-1] - mtm_df["date"].iloc[0]).days / 365.25
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    mdd = float((eq / eq.cummax() - 1).min())
    calmar = cagr / abs(mdd) if mdd != 0 else float("nan")
    wr_full = (led_full.return_pct > 0).mean() if len(led_full) else float("nan")
    ev_full = led_full.return_pct.mean() if len(led_full) else float("nan")
    wr_gated = (gated_led.return_pct > 0).mean() if len(gated_led) else float("nan")
    ev_gated = gated_led.return_pct.mean() if len(gated_led) else float("nan")
    ror_deployed = cagr / mean_deployment if mean_deployment else float("nan")
    return dict(n=n, participation=participation, mean_deployment=mean_deployment,
                cagr=cagr, mdd=mdd, calmar=calmar,
                wr_full_pool=wr_full, ev_full_pool=ev_full,
                wr_gated=wr_gated, ev_gated=ev_gated, ror_deployed=ror_deployed)


def print_metrics(label, m):
    print(f"  {label}: n={m['n']} participation={m['participation']:.1%} "
          f"deployment={m['mean_deployment']:.1%} CAGR={m['cagr']:+.1%} MDD={m['mdd']:+.1%} "
          f"Calmar={m['calmar']:.2f} EV(gated)={m['ev_gated']:+.2%} WR(gated)={m['wr_gated']:.1%} "
          f"RoDC={m['ror_deployed']:+.1%}")


# ───────────────────────── E0: resting limit (control) ─────────────────────────
def run_E0(cal_dates):
    led_full = build_e0_ledger_with_idx()
    led_gated = gate5000(led_full)
    mtm = simulate_mtm(led_gated, P0.get_df, lambda: cal_dates)
    m = metrics_full(led_full, led_gated, mtm)
    return m, led_gated, mtm


# ───────────────────────── E1: close proximity, fill at close ─────────────────────────
def build_E1_ledger(band, slip_penalty):
    trades = pd.read_parquet(os.path.join(TWSTOCK, "scorer_validation", "v2_trades.parquet"))
    rows = []
    n_qualify = 0
    for r in trades.itertuples(index=False):
        df = P0.get_df(r.symbol)
        n = len(df)
        j = int(r.entry_idx)
        if j < 1 or j >= n:
            continue
        ma = df.at[j, "ma5"]
        if pd.isna(ma) or ma <= 0:
            continue
        cl = df.at[j, "close"]
        prox = (cl - ma) / ma
        if not (0 <= prox <= band):
            continue
        n_qualify += 1
        ep = cl * (1 + slip_penalty)  # chasing into the close costs you the penalty
        strong = cl >= ma * (1 + P0.MINUP)
        turnover = float(df.at[j, "turnover20"]) if not pd.isna(df.at[j, "turnover20"]) else 0.0
        if not strong:
            xidx = min(j + 1, n - 1)
            ret = P0.net_return(ep, df.at[xidx, "open"], P0.CFG)
            exit_idx, exit_price = xidx, df.at[xidx, "open"]
        else:
            exit_idx, ret, h = replay_exit(df, j, ep, P0.TP, P0.SL, P0.HOLD, P0.HAIR)
            exit_price = None  # not needed downstream; ret/exit_idx suffice for MTM calibration path
        rows.append(dict(symbol=r.symbol, entry_date=pd.Timestamp(df.at[j, "date"]).normalize(),
                          entry_idx=j, entry_price=float(ep), exit_idx=int(exit_idx),
                          exit_price=float(df.at[exit_idx, "close"]) if exit_price is None else float(exit_price),
                          return_pct=float(ret), turnover=turnover))
    return pd.DataFrame(rows), n_qualify


def run_E1(cal_dates):
    bands = [0.005, 0.010, 0.015, 0.020]
    penalties = [0.0, 0.0010, 0.0020, 0.0030]
    results = {}
    for band in bands:
        for pen in penalties:
            led_full, n_qualify = build_E1_ledger(band, pen)
            led_gated = gate5000(led_full)
            mtm = simulate_mtm(led_gated, P0.get_df, lambda: cal_dates)
            m = metrics_full(led_full, led_gated, mtm)
            m["participation"] = len(led_gated) / n_qualify if n_qualify else float("nan")
            m["n_qualify"] = n_qualify
            results[(band, pen)] = (m, led_gated, mtm)
            print_metrics(f"E1 band={band:.1%} penalty={pen:.2%}", m)
    return results


# ───────────────────────── E2: next-day open after confirmed touch ─────────────────────────
def build_E2_ledger(band):
    trades = pd.read_parquet(os.path.join(TWSTOCK, "scorer_validation", "v2_trades.parquet"))
    rows = []
    gaps = []
    n_qualify = 0
    for r in trades.itertuples(index=False):
        df = P0.get_df(r.symbol)
        n = len(df)
        j = int(r.entry_idx)
        if j < 1 or j + 1 >= n:
            continue
        ma = df.at[j, "ma5"]
        if pd.isna(ma) or ma <= 0:
            continue
        cl = df.at[j, "close"]
        prox = (cl - ma) / ma
        if not (0 <= prox <= band):
            continue
        n_qualify += 1
        j2 = j + 1
        ep = df.at[j2, "open"]
        gaps.append(ep / cl - 1)
        strong = cl >= ma * (1 + P0.MINUP)
        turnover = float(df.at[j, "turnover20"]) if not pd.isna(df.at[j, "turnover20"]) else 0.0
        if not strong:
            xidx = min(j2 + 1, n - 1)
            ret = P0.net_return(ep, df.at[xidx, "open"], P0.CFG)
            exit_idx, exit_price = xidx, df.at[xidx, "open"]
        else:
            exit_idx, ret, h = replay_exit(df, j2, ep, P0.TP, P0.SL, P0.HOLD, P0.HAIR)
            exit_price = float(df.at[exit_idx, "close"])
        rows.append(dict(symbol=r.symbol, entry_date=pd.Timestamp(df.at[j2, "date"]).normalize(),
                          entry_idx=j2, entry_price=float(ep), exit_idx=int(exit_idx),
                          exit_price=float(exit_price), return_pct=float(ret), turnover=turnover))
    return pd.DataFrame(rows), n_qualify, gaps


def run_E2(cal_dates):
    bands = [0.005, 0.010, 0.015, 0.020]
    results = {}
    for band in bands:
        led_full, n_qualify, gaps = build_E2_ledger(band)
        led_gated = gate5000(led_full)
        mtm = simulate_mtm(led_gated, P0.get_df, lambda: cal_dates)
        m = metrics_full(led_full, led_gated, mtm)
        m["participation"] = len(led_gated) / n_qualify if n_qualify else float("nan")
        m["n_qualify"] = n_qualify
        m["gap_mean"] = np.mean(gaps) if gaps else float("nan")
        m["gap_median"] = np.median(gaps) if gaps else float("nan")
        m["gap_p5"] = np.percentile(gaps, 5) if gaps else float("nan")
        m["gap_p95"] = np.percentile(gaps, 95) if gaps else float("nan")
        results[band] = (m, led_gated, mtm, gaps)
        print_metrics(f"E2 band={band:.1%}", m)
        print(f"    gap dist: mean={m['gap_mean']:+.2%} median={m['gap_median']:+.2%} "
              f"P5={m['gap_p5']:+.2%} P95={m['gap_p95']:+.2%}")
    return results


# ───────────────────────── E3: limit with close fallback ─────────────────────────
def build_E3_ledger(band=0.010, slip_penalty=0.0020):
    trades = pd.read_parquet(os.path.join(TWSTOCK, "scorer_validation", "v2_trades.parquet"))
    rows = []
    n_via_limit = 0
    n_via_fallback = 0
    for r in trades.itertuples(index=False):
        df = P0.get_df(r.symbol)
        n = len(df)
        j = int(r.entry_idx)
        if j < 1 or j >= n:
            continue
        limit_px = df.at[j - 1, "ma5"]
        ma_today = df.at[j, "ma5"]
        if pd.isna(limit_px) or limit_px <= 0 or pd.isna(ma_today) or ma_today <= 0:
            continue
        lo, cl = df.at[j, "low"], df.at[j, "close"]

        via = None
        if lo <= limit_px:
            ep = limit_px
            strong = cl >= limit_px * (1 + P0.MINUP)
            via = "limit"
        else:
            prox = (cl - ma_today) / ma_today
            if 0 <= prox <= band:
                ep = cl * (1 + slip_penalty)
                strong = cl >= ma_today * (1 + P0.MINUP)
                via = "fallback"
        if via is None:
            continue
        if via == "limit":
            n_via_limit += 1
        else:
            n_via_fallback += 1

        turnover = float(df.at[j, "turnover20"]) if not pd.isna(df.at[j, "turnover20"]) else 0.0
        if not strong:
            xidx = min(j + 1, n - 1)
            ret = P0.net_return(ep, df.at[xidx, "open"], P0.CFG)
            exit_idx, exit_price = xidx, df.at[xidx, "open"]
        else:
            exit_idx, ret, h = replay_exit(df, j, ep, P0.TP, P0.SL, P0.HOLD, P0.HAIR)
            exit_price = float(df.at[exit_idx, "close"])
        rows.append(dict(symbol=r.symbol, entry_date=pd.Timestamp(df.at[j, "date"]).normalize(),
                          entry_idx=j, entry_price=float(ep), exit_idx=int(exit_idx),
                          exit_price=float(exit_price), return_pct=float(ret), turnover=turnover, via=via))
    return pd.DataFrame(rows), n_via_limit, n_via_fallback


def run_E3(cal_dates):
    led_full, n_limit, n_fallback = build_E3_ledger()
    led_gated = gate5000(led_full)
    mtm = simulate_mtm(led_gated, P0.get_df, lambda: cal_dates)
    m = metrics_full(led_full, led_gated, mtm)
    print_metrics("E3 (band=1.0%, penalty=0.20%)", m)
    print(f"    via limit: {n_limit}, via fallback: {n_fallback}")

    fallback_only = led_gated[led_gated["via"] == "fallback"]
    fb_n = len(fallback_only)
    fb_ev = fallback_only.return_pct.mean() if fb_n else float("nan")
    fb_wr = (fallback_only.return_pct > 0).mean() if fb_n else float("nan")
    print(f"    fallback subset alone: n={fb_n} EV={fb_ev:+.2%} WR={fb_wr:.1%}")

    return m, led_gated, mtm, dict(n_limit=n_limit, n_fallback=n_fallback,
                                    fb_n=fb_n, fb_ev=fb_ev, fb_wr=fb_wr)


def main():
    cal = dyn.load_twii()
    cal_dates = list(cal.index)

    print("=== E0: resting limit at prior-day MA (control) ===")
    m0, led0, mtm0 = run_E0(cal_dates)
    print_metrics("E0", m0)

    print("\n=== E1: close proximity, fill at close (4 bands x 4 penalties) ===")
    e1_results = run_E1(cal_dates)

    print("\n=== E2: next-day open after confirmed touch (4 bands) ===")
    e2_results = run_E2(cal_dates)

    print("\n=== E3: limit with close fallback ===")
    m3, led3, mtm3, e3_detail = run_E3(cal_dates)

    write_report(m0, e1_results, e2_results, m3, e3_detail)

    for name, mtm in [("E0", mtm0), ("E3", mtm3)]:
        mtm.to_csv(os.path.join(OUT, f"execution_daily_returns_{name}.csv"), index=False)
    led0.to_csv(os.path.join(OUT, "execution_trades_E0.csv"), index=False)
    led3.to_csv(os.path.join(OUT, "execution_trades_E3.csv"), index=False)
    # headline E1/E2 cells (band=1.0%, mid penalty) also saved for Phase D continuity
    m1_headline, led1_headline, mtm1_headline = e1_results[(0.010, 0.0020)]
    m2_headline, led2_headline, mtm2_headline, _ = e2_results[0.010]
    mtm1_headline.to_csv(os.path.join(OUT, "execution_daily_returns_E1.csv"), index=False)
    led1_headline.to_csv(os.path.join(OUT, "execution_trades_E1.csv"), index=False)
    mtm2_headline.to_csv(os.path.join(OUT, "execution_daily_returns_E2.csv"), index=False)
    led2_headline.to_csv(os.path.join(OUT, "execution_trades_E2.csv"), index=False)

    print("\nWrote execution_daily_returns_{E0,E1,E2,E3}.csv and execution_trades_{...}.csv")


def write_report(m0, e1_results, e2_results, m3, e3_detail):
    L = []
    A = L.append
    A("# Phase B: Execution Variants\n")
    A("Fixed 2,582-candidate pool throughout (spec rule 7). Period=5 SMA (matching v3-mod's actual "
      "mechanism; MA period is Phase C's question). True daily mark-to-market via the corrected "
      "Phase A engine.\n")
    A("**Weak_open interpretation for E1/E2** (documented per rule 0.1, not a silent substitution): "
      "E0's weak_open exists to check for follow-through after an uncertain limit fill. E1/E2 decide "
      "using day j's already-known close, so the proximity-band condition itself is the confirmation "
      "gate. Strong/weak is still computed (`close[j]` vs `ma[j]*(1+MINUP)`) to decide TP/SL/hold-race "
      "vs next-day-open exit, preserving the exit structure's meaning -- but there's no analogous "
      "*additional* post-entry bail-out layered on top for these variants.\n")

    A("## E0: resting limit at prior-day MA (control)\n")
    A(f"n={m0['n']}, participation={m0['participation']:.1%}, deployment={m0['mean_deployment']:.1%}, "
      f"CAGR={m0['cagr']:+.1%}, MDD={m0['mdd']:+.1%}, Calmar={m0['calmar']:.2f}, "
      f"EV(gated)={m0['ev_gated']:+.2%}, WR(gated)={m0['wr_gated']:.1%}, "
      f"return-on-deployed-capital={m0['ror_deployed']:+.1%}\n")

    A("## E1: close proximity, fill at close\n")
    A("| Band | Penalty | n | Participation | Deployment | CAGR | MDD | Calmar | EV | WR | RoDC |")
    A("|---|---|---|---|---|---|---|---|---|---|---|")
    for (band, pen), (m, _, _) in sorted(e1_results.items()):
        A(f"| {band:.1%} | {pen:.2%} | {m['n']} | {m['participation']:.1%} | {m['mean_deployment']:.1%} | "
          f"{m['cagr']:+.1%} | {m['mdd']:+.1%} | {m['calmar']:.2f} | {m['ev_gated']:+.2%} | "
          f"{m['wr_gated']:.1%} | {m['ror_deployed']:+.1%} |")
    A("\nThe 0% penalty column is the 盤後定價交易 (closing-price auction) case -- legitimate but "
      "capacity-limited, not the headline number per spec §2 E1.\n")

    A("\n## E2: next-day open after confirmed touch\n")
    A("| Band | n | Participation | Deployment | CAGR | MDD | Calmar | EV | WR | RoDC | Gap mean | Gap P5/P95 |")
    A("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for band, (m, _, _, gaps) in sorted(e2_results.items()):
        A(f"| {band:.1%} | {m['n']} | {m['participation']:.1%} | {m['mean_deployment']:.1%} | "
          f"{m['cagr']:+.1%} | {m['mdd']:+.1%} | {m['calmar']:.2f} | {m['ev_gated']:+.2%} | "
          f"{m['wr_gated']:.1%} | {m['ror_deployed']:+.1%} | {m['gap_mean']:+.2%} | "
          f"{m['gap_p5']:+.2%}/{m['gap_p95']:+.2%} |")

    A("\n## E3: limit with close fallback (band=1.0%, penalty=0.20% for the fallback leg)\n")
    A(f"n={m3['n']} ({e3_detail['n_limit']} via limit, {e3_detail['n_fallback']} via fallback), "
      f"participation={m3['participation']:.1%}, deployment={m3['mean_deployment']:.1%}, "
      f"CAGR={m3['cagr']:+.1%}, MDD={m3['mdd']:+.1%}, Calmar={m3['calmar']:.2f}, "
      f"EV(gated)={m3['ev_gated']:+.2%}, WR(gated)={m3['wr_gated']:.1%}, "
      f"return-on-deployed-capital={m3['ror_deployed']:+.1%}\n")
    A(f"\n**Fallback subset alone** (trades E0 would have missed entirely): "
      f"n={e3_detail['fb_n']}, EV={e3_detail['fb_ev']:+.2%}, WR={e3_detail['fb_wr']:.1%}\n")

    A("\n## Adverse-selection thesis: does E3 beat E0?\n")
    beats = m3["calmar"] > m0["calmar"] and m3["cagr"] > m0["cagr"]
    if beats:
        A(f"**Yes.** E3 Calmar {m3['calmar']:.2f} vs E0 {m0['calmar']:.2f}, CAGR {m3['cagr']:+.1%} vs "
          f"{m0['cagr']:+.1%}. Forcing exactly the trades E0 misses, at a worse (close-fallback) "
          f"price, still adds value net of the extra cost -- supports the adverse-selection thesis: "
          f"the unfilled trades were not uniformly bad, some of what the resting limit left on the "
          f"table was worth taking even at a worse price.\n")
    else:
        A(f"**No.** E3 Calmar {m3['calmar']:.2f} vs E0 {m0['calmar']:.2f}, CAGR {m3['cagr']:+.1%} vs "
          f"{m0['cagr']:+.1%}. Forcing E0's missed trades at a worse price does not improve the "
          f"result -- the thesis does not hold as stated. The fallback subset's own EV "
          f"({e3_detail['fb_ev']:+.2%}, WR {e3_detail['fb_wr']:.1%}) is the direct evidence: "
          f"{'positive, so the issue is more about capital/participation dilution than trade quality' if e3_detail['fb_ev'] > 0 else 'weak or negative, meaning the trades E0 misses genuinely were the worse half after all'}.\n")

    all_calmars = {"E0": m0["calmar"]}
    for (band, pen), (m, _, _) in e1_results.items():
        all_calmars[f"E1(b={band:.1%},p={pen:.2%})"] = m["calmar"]
    for band, (m, _, _, _) in e2_results.items():
        all_calmars[f"E2(b={band:.1%})"] = m["calmar"]
    all_calmars["E3"] = m3["calmar"]
    best_name = max(all_calmars, key=all_calmars.get)
    best_calmar = all_calmars[best_name]
    A(f"\n## Best variant by Calmar: {best_name} ({best_calmar:.2f})\n")
    gate_pass = best_calmar >= 3.0
    A(f"**Gate B (best variant Calmar >= 3.0): {'PASS' if gate_pass else 'FAIL'}**")
    if not gate_pass:
        A(f" -- no execution variant tested clears the gate. Per spec §6, the strategy does not "
          f"proceed to live capital, and per spec order step 5, this triggers writing "
          f"`summary_v2.md` -- though Phases C/D still run per the spec's explicit order (step 3-4 "
          f"precede step 5), to fully characterize what was tested.\n")
    else:
        A(f" -- {best_name} clears the gate.\n")

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "phaseB_execution_variants.md"), "w") as f:
        f.write("\n".join(L))
    print(f"\nWrote {os.path.join(OUT, 'phaseB_execution_variants.md')}")
    print(f"\nBest variant by Calmar: {best_name} ({best_calmar:.2f})")


if __name__ == "__main__":
    main()
