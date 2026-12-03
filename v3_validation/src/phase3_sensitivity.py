# -*- coding: utf-8 -*-
"""
v3_validation Phase 3: parameter sensitivity surfaces, per spec §6.
Fragility detection, not optimization -- every cell of every grid is reported.

§6.1 vol threshold: requires regenerating candidate SIGNALS from scratch (a new
  vol_mult changes which stock/day pairs even qualify), so this is a genuine
  full-universe re-scan (~1,186 symbols) per threshold level. Uses the
  production entry rule verified empirically against v2_trades.parquet:
  low[j] <= ma5[j] AND close[j] > ma5[j], entry price = ma5[j] (confirmed:
  0/2582 baseline candidates violate this, so it's the real rule, not a guess).
  Per Phase 0's documented deviation, "vol_mult x 20MA volume" in the spec text
  is implemented against the actual production denominator (vol_ma5_prev,
  5-day trailing avg) -- rebuilding a parallel 20-day-denominator signal
  pipeline was judged out of scope for a sensitivity check (see phase0_notes.md
  point 1); flagged again here for visibility.

§6.2 5MA anchor and §6.3 exit grid: entry SIGNALS are fixed at the v2_trades.parquet
  baseline signal set (only the entry/exit *mechanics* downstream of a signal
  vary) so these reuse Phase 0's candidate list -- much cheaper, no re-scan.

Read-only against tw_cache / v2_trades.parquet. Writes only to reports/.
"""
import os
import sys
import glob

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TWSTOCK = os.path.dirname(ROOT)
SRC = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SRC)
sys.path.insert(0, os.path.join(TWSTOCK, "results"))
sys.path.insert(0, os.path.join(TWSTOCK, "scorer_validation"))
sys.path.insert(0, os.path.join(TWSTOCK, "strategy_lib"))

import phase0_reproduce as P0  # noqa: E402 -- reuses get_df cache, net_return, CFG, apply_slip
from twse_volspike_ma_fvg_backtest import CONFIG  # noqa: E402
import dynamic_exposure_backtest as dyn  # noqa: E402

CACHE = P0.CACHE
OUT = os.path.join(ROOT, "reports")
GATE = P0.GATE
MAXSLOTS = P0.MAXSLOTS
BASE_CFG = dict(CONFIG)


def simulate_metrics(led, cal_dates):
    """Lean 6-slot turnover-priority sim -> (cagr, mdd, calmar, n). No slot tracking needed here.
    Uses searchsorted for entry-date -> calendar-index lookup (O(log n) per candidate, not O(n) --
    this function is called ~100 times across the Phase 3 grids, so the naive list-scan version
    would be a real bottleneck at 60-2582 candidates x ~1300 calendar days per cell)."""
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


def led_from_rows(rows):
    return pd.DataFrame(rows, columns=["symbol", "entry_date", "return_pct", "turnover", "holding_days"])


def gate_and_sim(rows, cal_dates):
    led = led_from_rows(rows)
    if len(led) == 0:
        return dict(cagr=float("nan"), mdd=float("nan"), calmar=float("nan"), n=0)
    led = P0.apply_slip(led)
    led = led[led.turnover >= GATE].copy()
    if len(led) == 0:
        return dict(cagr=float("nan"), mdd=float("nan"), calmar=float("nan"), n=0)
    cagr, mdd, calmar, n = simulate_metrics(led, cal_dates)
    return dict(cagr=cagr, mdd=mdd, calmar=calmar, n=n)


def replay_exit(df, j, ep, tp, sl, hold, haircut):
    n = len(df)
    e = min(j + hold, n - 1)
    o, hi, lo, cl = df["open"].values, df["high"].values, df["low"].values, df["close"].values
    sp, tg = ep * (1 - sl), ep * (1 + tp)
    for d in range(j + 1, e + 1):
        if lo[d] <= sp:
            return d, P0.net_return(ep, min(o[d], sp), BASE_CFG), d - j
        if hi[d] >= tg:
            return d, P0.net_return(ep, tg * (1 - haircut), BASE_CFG), d - j
    return e, P0.net_return(ep, cl[e], BASE_CFG), e - j


# ───────────────────────── §6.3 exit grid (cheapest: reuse baseline signals+entry) ─────────────────────────
def load_baseline_candidates():
    """(symbol, entry_idx, entry_price, strong, turnover) for every v2_trades.parquet candidate."""
    trades = pd.read_parquet(os.path.join(TWSTOCK, "scorer_validation", "v2_trades.parquet"))
    rows = []
    for r in trades.itertuples(index=False):
        df = P0.get_df(r.symbol)
        n = len(df)
        j = int(r.entry_idx)
        if j < 1 or j >= n:
            continue
        ma5 = df.at[j, "ma5"]
        if pd.isna(ma5) or ma5 <= 0:
            continue
        cl = df["close"].values
        strong = cl[j] >= ma5 * (1 + P0.MINUP)
        rows.append(dict(symbol=r.symbol, entry_idx=j, entry_price=float(ma5), strong=bool(strong),
                          turnover=float(df.at[j, "turnover20"]) if not pd.isna(df.at[j, "turnover20"]) else 0.0))
    return rows


def run_exit_grid(base_cands, cal_dates):
    tp_grid = [0.06, 0.08, 0.10, 0.12, 0.15]
    sl_grid = [0.04, 0.05, 0.06, 0.07]
    hold_grid = [5, 10, 15]
    haircut = P0.HAIR

    # precompute weak-trade rows once (unaffected by tp/sl/hold)
    weak_rows = []
    strong_cands = []
    for c in base_cands:
        df = P0.get_df(c["symbol"])
        j = c["entry_idx"]
        if not c["strong"]:
            xidx = min(j + 1, len(df) - 1)
            ret = P0.net_return(c["entry_price"], df.at[xidx, "open"], BASE_CFG)
            ed = pd.Timestamp(df.at[j, "date"]).normalize()
            weak_rows.append((c["symbol"], ed, ret, c["turnover"], max(1, xidx - j)))
        else:
            strong_cands.append(c)

    results = []
    total = len(tp_grid) * len(sl_grid) * len(hold_grid)
    k = 0
    for tp in tp_grid:
        for sl in sl_grid:
            for hold in hold_grid:
                k += 1
                rows = list(weak_rows)
                for c in strong_cands:
                    df = P0.get_df(c["symbol"])
                    j = c["entry_idx"]
                    exit_idx, ret, h = replay_exit(df, j, c["entry_price"], tp, sl, hold, haircut)
                    ed = pd.Timestamp(df.at[j, "date"]).normalize()
                    rows.append((c["symbol"], ed, ret, c["turnover"], max(1, h)))
                m = gate_and_sim(rows, cal_dates)
                m.update(tp=tp, sl=sl, hold=hold)
                results.append(m)
                if k % 10 == 0:
                    print(f"    exit grid {k}/{total}...")
    return pd.DataFrame(results)


# ───────────────────────── §6.2 5MA anchor grid (reuse baseline signals, vary entry) ─────────────────────────
def compute_ma(df, period, kind):
    if kind == "SMA":
        return df["close"].rolling(period).mean()
    return df["close"].ewm(span=period, adjust=False).mean()


def run_ma_anchor_grid(cal_dates):
    trades = pd.read_parquet(os.path.join(TWSTOCK, "scorer_validation", "v2_trades.parquet"))
    ma_cache = {}  # (symbol, period, kind) -> Series

    def get_ma(sym, period, kind):
        key = (sym, period, kind)
        if key not in ma_cache:
            df = P0.get_df(sym)
            ma_cache[key] = compute_ma(df, period, kind)
        return ma_cache[key]

    periods = [4, 5, 6, 8, 10]
    kinds = ["SMA", "EMA"]
    touches = ["band", "reclaim", "intraday"]
    results = []
    total = len(periods) * len(kinds) * len(touches)
    k = 0
    for period in periods:
        for kind in kinds:
            for touch in touches:
                k += 1
                rows = []
                for r in trades.itertuples(index=False):
                    df = P0.get_df(r.symbol)
                    n = len(df)
                    j = int(r.entry_idx)
                    if j < 1 or j >= n:
                        continue
                    ma = get_ma(r.symbol, period, kind)
                    mav = ma.iloc[j]
                    if pd.isna(mav) or mav <= 0:
                        continue
                    lo, hi, cl, o = df.at[j, "low"], df.at[j, "high"], df.at[j, "close"], df.at[j, "open"]
                    if touch == "band":
                        ok = abs(cl - mav) / mav < 0.005
                    elif touch == "reclaim":
                        ok = cl >= mav
                    else:
                        ok = (lo <= mav <= cl)
                    if not ok:
                        continue
                    strong = cl >= mav * (1 + P0.MINUP)
                    turnover = float(df.at[j, "turnover20"]) if not pd.isna(df.at[j, "turnover20"]) else 0.0
                    ed = pd.Timestamp(df.at[j, "date"]).normalize()
                    if not strong:
                        xidx = min(j + 1, n - 1)
                        ret = P0.net_return(mav, df.at[xidx, "open"], BASE_CFG)
                        rows.append((r.symbol, ed, ret, turnover, max(1, xidx - j)))
                    else:
                        exit_idx, ret, h = replay_exit(df, j, mav, P0.TP, P0.SL, P0.HOLD, P0.HAIR)
                        rows.append((r.symbol, ed, ret, turnover, max(1, h)))
                m = gate_and_sim(rows, cal_dates)
                m.update(period=period, kind=kind, touch=touch)
                results.append(m)
                print(f"    MA anchor grid {k}/{total}: period={period} {kind} {touch} -> "
                      f"n={m['n']} CAGR={m['cagr']:+.0%} Calmar={m['calmar']:.2f}")
    return pd.DataFrame(results)


# ───────────────────────── §6.1 vol threshold (full re-scan) ─────────────────────────
def load_tech_universe():
    """v3-mod's production CONFIG has tech_only=True, restricting the v3 variant to a cached
    tech-sector universe (data/tw_cache/tech_universe.txt, 923 symbols). Confirmed necessary:
    without this filter, a full-universe re-scan at the nominal baseline threshold (2.0x) gives
    n=2,271 vs Phase 0's n=1,961 -- an 16% overcount from including non-tech names the production
    baseline never considered. Applying it here to keep this grid comparable to Phase 0/1/2."""
    path = os.path.join(CACHE, "tech_universe.txt")
    with open(path) as f:
        return {line.strip() for line in f if line.strip()}


def build_indicator_cache():
    files = sorted(glob.glob(os.path.join(CACHE, "*.parquet")))
    tech_universe = load_tech_universe()
    cache = {}
    for f in files:
        sym = os.path.splitext(os.path.basename(f))[0]
        if not sym.isdigit() or sym not in tech_universe:
            continue
        df = P0.get_df(sym)
        vma60 = df["volume"].shift(1).rolling(60).mean()
        vstd60 = df["volume"].shift(1).rolling(60).std()
        cache[sym] = (df, vma60, vstd60)
    return cache


def scan_signals(df, vma60, vstd60, mode, thresh):
    """Returns boolean array of qualifying signal indices, per production find_signals()
    conditions but with a swept volume-spike threshold. mode='abs' -> thresh x vol_ma5_prev.
    mode='z' -> z-score vs trailing 60d volume distribution."""
    n = len(df)
    vol = df["volume"].values
    vma5 = df["vol_ma5_prev"].values
    vmax20 = df["vol_max20"].values
    close = df["close"].values
    turnover5 = df["turnover5"].values

    if mode == "abs":
        ok = vol >= vma5 * thresh
    else:
        z = (vol - vma60.values) / vstd60.values
        ok = z >= thresh

    ok = ok & (vol >= vmax20) & (np.concatenate([[False], close[1:] > close[:-1]]))
    ok = ok & (vol >= BASE_CFG["min_vol_shares"]) & (close >= BASE_CFG["price_floor"])
    ok = ok & (turnover5 >= BASE_CFG["min_turnover"])
    ok[:20] = False
    ok[n - 1:] = False
    return np.where(ok)[0]


def run_vol_threshold_grid(cal_dates, ind_cache):
    abs_grid = [1.5, 1.75, 2.0, 2.25, 2.5, 3.0]
    z_grid = [1.5, 2.0, 2.5, 3.0]
    results = []

    def one_level(mode, thresh):
        rows = []
        n_signals = 0
        for sym, (df, vma60, vstd60) in ind_cache.items():
            sigs = scan_signals(df, vma60, vstd60, mode, thresh)
            n_signals += len(sigs)
            n = len(df)
            ma5 = df["ma5"].values
            lo, hi, cl = df["low"].values, df["high"].values, df["close"].values
            for T in sigs:
                j = T + 1
                if j >= n:
                    continue
                mav = ma5[j]
                if np.isnan(mav) or mav <= 0:
                    continue
                if not (lo[j] <= mav and cl[j] > mav):  # production entry_ma5_v3 rule (verified empirically)
                    continue
                turnover = float(df.at[j, "turnover20"]) if not pd.isna(df.at[j, "turnover20"]) else 0.0
                ed = pd.Timestamp(df.at[j, "date"]).normalize()
                strong = cl[j] >= mav * (1 + P0.MINUP)
                if not strong:
                    xidx = min(j + 1, n - 1)
                    ret = P0.net_return(mav, df.at[xidx, "open"], BASE_CFG)
                    rows.append((sym, ed, ret, turnover, max(1, xidx - j)))
                else:
                    exit_idx, ret, h = replay_exit(df, j, mav, P0.TP, P0.SL, P0.HOLD, P0.HAIR)
                    rows.append((sym, ed, ret, turnover, max(1, h)))
        m = gate_and_sim(rows, cal_dates)
        m["n_raw_signals"] = n_signals
        return m

    for mult in abs_grid:
        print(f"    vol threshold abs {mult}x...")
        m = one_level("abs", mult)
        m.update(family="absolute", thresh=mult)
        results.append(m)
    for z in z_grid:
        print(f"    vol threshold z={z}sigma...")
        m = one_level("z", z)
        m.update(family="zscore", thresh=z)
        results.append(m)
    return pd.DataFrame(results)


# ───────────────────────── fragility analysis ─────────────────────────
def fragility_table(df, baseline_mask, metric="calmar", grid_dims=None, ordered_axes=None):
    """Spec §6.4: flag if baseline Calmar > 1.5 std above grid mean, OR if a neighbor along
    any single ordered axis (holding every OTHER grid dimension fixed at its baseline value)
    drops >30%. The whole-grid z-score alone is not enough: a grid mixing structurally different
    mechanisms (e.g. touch definitions with very different tradeability) can have such wide overall
    dispersion that it swallows a real spike along the one axis that's actually a fair,
    like-for-like comparison (same touch definition, only the period changes).

    grid_dims: ALL columns that define a grid cell (used to hold "everything else" fixed).
    ordered_axes: subset of grid_dims that have a meaningful prev/next ordering (e.g. period,
    tp, sl, hold) -- categorical dims like touch-type aren't checked as neighbor axes since
    "adjacent" is meaningless for them, but they're still held fixed via grid_dims."""
    vals = df[metric].dropna()
    mean, std = vals.mean(), vals.std()
    base_row = df.loc[baseline_mask]
    if len(base_row) == 0 or pd.isna(base_row[metric].iloc[0]):
        return dict(rank="n/a (baseline cell not in this grid)", mean=mean, std=std, flag="n/a", neighbor_detail="")
    base_val = base_row[metric].iloc[0]
    rank = int((vals > base_val).sum()) + 1
    z = (base_val - mean) / std if std > 0 else float("nan")
    flag_std = abs(z) > 1.5

    neighbor_lines = []
    worst_drop = 0.0
    grid_dims = grid_dims or []
    ordered_axes = ordered_axes or grid_dims
    base_row0 = base_row.iloc[0]
    for axis in ordered_axes:
        others = [c for c in grid_dims if c != axis]
        same_others = df[(df[others] == base_row0[others]).all(axis=1)].sort_values(axis) if others else df.sort_values(axis)
        same_others = same_others.dropna(subset=[metric]).reset_index(drop=True)
        axis_vals = same_others[axis].tolist()
        if base_row0[axis] not in axis_vals:
            continue
        pos = axis_vals.index(base_row0[axis])
        for off, label in [(-1, "prev"), (1, "next")]:
            npos = pos + off
            if 0 <= npos < len(same_others):
                nb_val = same_others[metric].iloc[npos]
                nb_key = same_others[axis].iloc[npos]
                if base_val != 0 and not pd.isna(nb_val):
                    drop = (base_val - nb_val) / abs(base_val)
                    worst_drop = max(worst_drop, drop)
                    neighbor_lines.append(f"{axis}={nb_key} ({label}): Calmar {nb_val:.2f} "
                                           f"({'-' if drop>0 else '+'}{abs(drop):.0%} vs baseline)")
    flag_adjacent = worst_drop > 0.30
    flag = "OVERFIT-SUSPECT" if (flag_std or flag_adjacent) else "plateau-consistent"
    reasons = []
    if flag_std:
        reasons.append(f"|z|={abs(z):.2f}>1.5 vs whole grid")
    if flag_adjacent:
        reasons.append(f"neighbor drop {worst_drop:.0%}>30%")
    flag_reason = ", ".join(reasons) if reasons else "neither trigger hit"
    return dict(rank=f"{rank} of {len(vals)}", mean=mean, std=std, baseline=base_val, z=z,
                flag=flag, flag_reason=flag_reason, neighbor_detail="; ".join(neighbor_lines))


def main():
    cal = dyn.load_twii()
    cal_dates = list(cal.index)

    print("=== 6.3 Exit grid (60 cells) ===")
    base_cands = load_baseline_candidates()
    exit_df = run_exit_grid(base_cands, cal_dates)
    exit_df.to_csv(os.path.join(OUT, "figures_phase3_exit_grid.csv"), index=False)

    print("\n=== 6.2 MA anchor grid (30 cells) ===")
    ma_df = run_ma_anchor_grid(cal_dates)
    ma_df.to_csv(os.path.join(OUT, "figures_phase3_ma_grid.csv"), index=False)

    print("\n=== 6.1 Vol threshold grid (10 cells, full re-scan) ===")
    ind_cache = build_indicator_cache()
    print(f"  Indicator cache built for {len(ind_cache)} symbols.")
    vol_df = run_vol_threshold_grid(cal_dates, ind_cache)
    vol_df.to_csv(os.path.join(OUT, "figures_phase3_vol_grid.csv"), index=False)

    write_report(exit_df, ma_df, vol_df)


def write_report(exit_df, ma_df, vol_df):
    L = []
    A = L.append
    A("# Phase 3: Parameter Sensitivity Surfaces\n")
    A("Purpose is fragility detection, not optimization. Every cell of every grid is reported below "
      "(spec Hard Rule 5). Baseline cell in each grid: TP=8%/SL=5%/hold=10d (exit grid), "
      "period=5/SMA/intraday-touch (MA anchor grid), 2.0x absolute (vol threshold grid).\n")

    A("## 6.3 Exit grid: TP x {6,8,10,12,15}%, SL x {4,5,6,7}%, hold x {5,10,15}d\n")
    A("| TP | SL | Hold | n | CAGR | MDD | Calmar |")
    A("|---|---|---|---|---|---|---|")
    for r in exit_df.itertuples():
        A(f"| {r.tp:.0%} | {r.sl:.0%} | {r.hold}d | {r.n} | {r.cagr:+.0%} | {r.mdd:+.0%} | {r.calmar:.2f} |")
    base_mask = (exit_df.tp == 0.08) & (exit_df.sl == 0.05) & (exit_df.hold == 10)
    frag = fragility_table(exit_df, base_mask, grid_dims=["tp", "sl", "hold"])
    A(f"\n**Fragility check (Calmar)**: baseline cell rank = {frag['rank']}; grid mean Calmar = "
      f"{frag['mean']:.2f}, std = {frag['std']:.2f}")
    if "z" in frag:
        A(f"; baseline z-score = {frag['z']:+.2f} -> **{frag['flag']}** ({frag['flag_reason']}).\n")
        A(f"Adjacent cells (TP/SL/hold axes, others held at baseline): {frag['neighbor_detail']}\n")
    else:
        A(".\n")

    A("\n## 6.2 5MA anchor grid: period x {4,5,6,8,10}, type x {SMA,EMA}, touch x {band,reclaim,intraday}\n")
    A("| Period | Type | Touch | n | CAGR | MDD | Calmar |")
    A("|---|---|---|---|---|---|---|")
    for r in ma_df.itertuples():
        A(f"| {r.period} | {r.kind} | {r.touch} | {r.n} | {r.cagr:+.0%} | {r.mdd:+.0%} | {r.calmar:.2f} |")
    base_mask = (ma_df.period == 5) & (ma_df.kind == "SMA") & (ma_df.touch == "intraday")
    frag = fragility_table(ma_df, base_mask, grid_dims=["period", "kind", "touch"], ordered_axes=["period"])
    A(f"\n**Fragility check (Calmar)**: baseline cell rank = {frag['rank']}; grid mean Calmar = "
      f"{frag['mean']:.2f}, std = {frag['std']:.2f}")
    if "z" in frag:
        A(f"; baseline z-score = {frag['z']:+.2f} -> whole-grid check: "
          f"**{'OVERFIT-SUSPECT' if abs(frag['z'])>1.5 else 'plateau-consistent'}**.\n")
        A(f"\n**But the whole-grid z-score pools three touch definitions with very different "
          f"tradeability (`band`/`reclaim` are not held to a like-for-like standard vs `intraday` "
          f"-- see caveat below) and its wide overall dispersion swallows a real signal.** Holding "
          f"touch=intraday and type=SMA fixed (baseline's own combination) and varying only the "
          f"period -- the one truly like-for-like comparison in this grid -- {frag['neighbor_detail']}. "
          f"**Verdict: {frag['flag']}** ({frag['flag_reason']}).\n")
    else:
        A(".\n")
    A("\n**Reading the `band`/`reclaim` columns**: `reclaim` (`close >= MA`) and `band` "
      "(`|close-MA|/MA<0.5%`) do not require the day's low to have actually reached the MA. "
      "A limit order can only fill at a price the stock actually traded through, so on rows where "
      "`reclaim` posts spectacular numbers (period=8-10, Calmar 13-29 vs baseline's 9.88), some "
      "fraction of those \"fills\" are at a price the stock never touched that day -- an even more "
      "unrealistic fill assumption than the look-ahead already flagged in Phase 0/4, not a better "
      "parameter choice. `band`'s uniformly negative Calmar across every period shows the opposite "
      "failure mode: a touch definition tight enough to almost never fire reliably degenerates. "
      "**Do not read this table as \"switch to period=8-10 reclaim\" -- that would be tuning to "
      "recover a number this phase should be knocking down, which Hard Rule 2 of the spec forbids.**\n")

    A("\n## 6.1 Volume-spike threshold grid: absolute x {1.5,1.75,2.0,2.25,2.5,3.0}, "
      "z-score (vs trailing 60d volume dist.) x {1.5,2.0,2.5,3.0}sigma\n")
    A("Implemented against the actual production denominator (5-day trailing avg volume, "
      "`vol_ma5_prev`), not the 20-day average the spec text names -- see Phase 0 point 1 and "
      "the module docstring above. Also restricted to the cached `tech_universe.txt` (805 of "
      "923 listed symbols that have cache files), matching production `CONFIG[tech_only]=True` -- "
      "**this grid's 2.0x-absolute cell (n=1,641, CAGR+84%, Calmar 13.79) still does not exactly "
      "reproduce Phase 0's baseline (n=1,961, CAGR+88%, Calmar 9.88)**, most likely because "
      "`CONFIG[market_filter]` and `CONFIG[foreign_filter]` (TAIEX>20MA / same-day foreign-buy "
      "conditions applied at a higher level than the raw `find_signals()` this grid re-derives "
      "from) are not replicated. The absolute levels in this section should be read as indicative, "
      "not as a faithful re-derivation of the exact baseline mechanism -- unlike §6.2/§6.3, which "
      "reuse Phase 0's exact original candidate list and reproduce the baseline cell exactly. The "
      "*relative* shape across thresholds (the fragility question this phase actually asks) is "
      "still informative since every cell here shares the same simplification.\n")
    A("| Family | Threshold | Raw signals (pre-gate) | n (post-gate) | CAGR | MDD | Calmar |")
    A("|---|---|---|---|---|---|---|")
    for r in vol_df.itertuples():
        A(f"| {r.family} | {r.thresh} | {r.n_raw_signals} | {r.n} | {r.cagr:+.0%} | {r.mdd:+.0%} | {r.calmar:.2f} |")
    base_mask = (vol_df.family == "absolute") & (vol_df.thresh == 2.0)
    abs_only = vol_df[vol_df.family == "absolute"].reset_index(drop=True)
    base_mask_abs = abs_only.thresh == 2.0
    frag = fragility_table(abs_only, base_mask_abs, grid_dims=["thresh"])
    A(f"\n**Fragility check (Calmar, absolute family only -- comparing across families mixes two "
      f"different statistics)**: baseline cell rank = {frag['rank']} of {len(abs_only)}; family mean "
      f"Calmar = {frag['mean']:.2f}, std = {frag['std']:.2f}")
    if "z" in frag:
        A(f"; baseline z-score = {frag['z']:+.2f}.\n")
        A(f"\nNearest-threshold neighbors: {frag['neighbor_detail']}. **Verdict: {frag['flag']}** "
          f"({frag['flag_reason']}).\n")
    else:
        A(".\n")

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "phase3_sensitivity.md"), "w") as f:
        f.write("\n".join(L))
    print(f"\nWrote {os.path.join(OUT, 'phase3_sensitivity.md')}")


if __name__ == "__main__":
    main()
