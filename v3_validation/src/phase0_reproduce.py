# -*- coding: utf-8 -*-
"""
v3_validation Phase 0: reproduce v3-mod baseline as-is (爆量→T+1觸5MA進→
+8%停利/-5%停損/10天封頂), export canonical trades_baseline.csv +
daily_portfolio_returns.csv per v3_validation_spec.md.

READ-ONLY against existing v3-mod code/cache. Does not modify anything
outside v3_validation/. Reuses (imports, never edits):
  - strategy_lib/twse_volspike_ma_fvg_backtest.py  (add_indicators, net_return, CONFIG)
  - results/slot_capacity_sweep.py                 (apply_slip, slip_rate)
  - results/dynamic_exposure_backtest.py           (load_twii calendar)
  - scorer_validation/v2_trades.parquet            (raw 爆量 candidates, entry_idx/signal_idx)
  - data/finmind_stockinfo.parquet                 (sector snapshot)
  - data/holder_dist_cache.json                    (shares outstanding snapshot, for market cap)

Exit replay logic mirrors scripts/audit_v3mod.py::replay_strong /
results/make_v3mod_report.py exactly (TP=0.08, SL=0.05, HOLD=10,
TP_HAIRCUT=0.003, MINUP=0.01, stop-priority-on-same-day-touch).
"""
import os
import sys
import json

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))          # v3_validation/
TWSTOCK = os.path.dirname(ROOT)                                             # ~/projects/twstock
sys.path.insert(0, os.path.join(TWSTOCK, "results"))
sys.path.insert(0, os.path.join(TWSTOCK, "scorer_validation"))
sys.path.insert(0, os.path.join(TWSTOCK, "strategy_lib"))

from twse_volspike_ma_fvg_backtest import add_indicators, net_return, CONFIG  # noqa: E402
from slot_capacity_sweep import apply_slip                                    # noqa: E402
import dynamic_exposure_backtest as dyn                                       # noqa: E402

CACHE = os.path.join(TWSTOCK, "data", "tw_cache")
CFG = dict(CONFIG)
TP, SL, HAIR, HOLD, MINUP = 0.08, 0.05, 0.003, 10, 0.01
GATE = 5e7
MAXSLOTS = 6
OUT = os.path.join(ROOT, "reports")

SPEC_BASELINE = dict(n=1961, wr=0.556, ev=0.0136, hold=3.2, cagr=0.88, mdd=-0.09, calmar=9.88)
TOL_REL = 0.02  # spec §3: stop if n/WR/CAGR differ by more than 2% relative

_dfcache = {}


def get_df(sym):
    if sym not in _dfcache:
        _dfcache[sym] = add_indicators(
            pd.read_parquet(os.path.join(CACHE, f"{sym}.parquet"))
        ).reset_index(drop=True)
    return _dfcache[sym]


def replay_strong(df, j, ep):
    """強反彈 +8%/-5%/10天封頂。停損優先(保守)，停利腿扣 HAIR 折損。
    Returns (exit_idx, return_pct, hold_days, exit_reason, exit_price)."""
    n = len(df)
    e = min(j + HOLD, n - 1)
    o, hi, lo, cl = df["open"].values, df["high"].values, df["low"].values, df["close"].values
    sp, tg = ep * (1 - SL), ep * (1 + TP)
    for d in range(j + 1, e + 1):
        if lo[d] <= sp:
            fill = min(o[d], sp)
            return d, net_return(ep, fill, CFG), d - j, "sl", fill
        if hi[d] >= tg:
            fill = tg * (1 - HAIR)
            return d, net_return(ep, fill, CFG), d - j, "tp", fill
    return e, net_return(ep, cl[e], CFG), e - j, "time", cl[e]


def build_ledger():
    """Reproduce v3-mod as-is: entry price = ma5[j] (current production behavior,
    documented look-ahead flaw carried forward per spec Hard Rule 2 'do not modify
    the baseline' -- Phase 0 reproduces AS-IS, correction belongs to Phase 4)."""
    trades = pd.read_parquet(os.path.join(TWSTOCK, "scorer_validation", "v2_trades.parquet"))
    rows = []
    for r in trades.itertuples(index=False):
        df = get_df(r.symbol)
        n = len(df)
        j = int(r.entry_idx)
        if j < 1 or j >= n:
            continue
        ma5 = df.at[j, "ma5"]
        if pd.isna(ma5) or ma5 <= 0:
            continue
        cl = df["close"].values
        o = df["open"].values
        strong = cl[j] >= ma5 * (1 + MINUP)
        if not strong:
            xidx = min(j + 1, n - 1)
            ret = net_return(ma5, o[xidx], CFG)
            hold = max(1, xidx - j)
            reason = "weak_open"
            exit_price = o[xidx]
            exit_idx = xidx
        else:
            exit_idx, ret, hold, reason, exit_price = replay_strong(df, j, ma5)
            hold = max(1, hold)

        sig = int(r.signal_idx)
        vol = df.at[sig, "volume"]
        vma5 = df.at[sig, "vol_ma5_prev"]
        vol_ratio = float(vol / vma5) if (not pd.isna(vma5) and vma5 > 0) else np.nan

        rows.append(dict(
            symbol=r.symbol,
            entry_date=pd.Timestamp(r.entry_date).normalize(),
            entry_idx=j,
            entry_price=float(ma5),
            exit_date=pd.Timestamp(df.at[exit_idx, "date"]).normalize(),
            exit_price=float(exit_price),
            exit_reason=reason,
            return_pct=float(ret),
            holding_days=int(hold),
            vol_ratio_at_entry=vol_ratio,
            price_vs_5ma_at_entry=float(cl[j] / ma5 - 1),
            turnover=float(df.at[j, "turnover20"]) if not pd.isna(df.at[j, "turnover20"]) else 0.0,
        ))
    return pd.DataFrame(rows)


def simulate_tracked(led, cal):
    """6-slot turnover-priority portfolio, faithfully mirroring portfolio_v2_v3.simulate,
    but additionally records slot_id per filled trade and daily (return, n_positions, cash_pct)."""
    cal_dates = list(cal.index)
    by_entry = {}
    for led_idx, r in led.iterrows():
        ed = pd.Timestamp(r.entry_date).normalize()
        s = [d for d in cal_dates if d >= ed]
        if not s:
            continue
        by_entry.setdefault(s[0], []).append(
            (float(r.turnover), float(r.return_pct), int(r.holding_days), led_idx)
        )

    cash = 1.0
    pos = []  # each: [value, daily_r, days_left, slot_id, led_index]
    daily_rows = []
    slot_assignment = {}  # led_index -> slot_id
    free_slots = list(range(1, MAXSLOTS + 1))

    prev_equity = 1.0
    for day in cal_dates:
        for p in pos:
            p[0] *= (1 + p[1])
            p[2] -= 1
        keep = []
        for p in pos:
            if p[2] <= 0:
                cash += p[0]
                free_slots.append(p[3])
            else:
                keep.append(p)
        pos = keep
        equity = cash + sum(p[0] for p in pos)

        cands = sorted(by_entry.get(day, []), key=lambda x: x[0], reverse=True)
        for tov, nr, hold, led_idx in cands:
            if len(pos) >= MAXSLOTS or cash <= 1e-9:
                break
            alloc = min(cash, equity / MAXSLOTS)
            slot_id = free_slots.pop(0) if free_slots else (len(pos) + 1)
            pos.append([alloc, (1 + nr) ** (1.0 / max(1, hold)) - 1, hold, slot_id, led_idx])
            cash -= alloc
            slot_assignment[led_idx] = slot_id
        equity = cash + sum(p[0] for p in pos)

        port_ret = equity / prev_equity - 1 if prev_equity > 0 else 0.0
        daily_rows.append((day, port_ret, len(pos), cash / equity if equity > 0 else 1.0))
        prev_equity = equity

    daily = pd.DataFrame(daily_rows, columns=["date", "portfolio_return", "n_positions", "cash_pct"])
    return slot_assignment, daily


def metrics_from_daily(daily):
    eq = (1 + daily["portfolio_return"]).cumprod()
    eq.index = daily["date"]
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    mdd = float((eq / eq.cummax() - 1).min())
    calmar = cagr / abs(mdd) if mdd != 0 else float("nan")
    return cagr, mdd, calmar


def load_sector_map():
    info = pd.read_parquet(os.path.join(TWSTOCK, "data", "finmind_stockinfo.parquet"))
    return info.drop_duplicates("stock_id").set_index("stock_id")["industry_category"].to_dict()


def load_shares_map():
    d = json.load(open(os.path.join(TWSTOCK, "data", "holder_dist_cache.json")))
    return d.get("shares", {})


def main():
    print("Building ledger from scorer_validation/v2_trades.parquet (read-only)...")
    led = build_ledger()
    led = apply_slip(led)
    base = led[led.turnover >= GATE].copy().reset_index(drop=True)

    n = len(base)
    wr = float((base.return_pct > 0).mean())
    ev = float(base.return_pct.mean())
    avg_hold = float(base.holding_days.mean())

    print(f"Gate5000 candidate pool: n={n}, WR={wr:.1%}, EV={ev:+.2%}, avg_hold={avg_hold:.1f}d")

    cal = dyn.load_twii()
    slot_assignment, daily = simulate_tracked(base, cal)
    cagr, mdd, calmar = metrics_from_daily(daily)
    print(f"Portfolio (real 6-slot): CAGR={cagr:+.0%}, MaxDD={mdd:+.0%}, Calmar={calmar:.2f}")

    filled_mask = base.index.isin(slot_assignment.keys())
    n_filled = int(filled_mask.sum())
    print(f"Filled (actually took a slot) vs candidate pool: {n_filled} / {n}")

    # --- Phase 0 tolerance check (spec §3) ---
    def rel_diff(a, b):
        return abs(a - b) / abs(b) if b != 0 else float("nan")

    checks = dict(
        n=(n, SPEC_BASELINE["n"], rel_diff(n, SPEC_BASELINE["n"])),
        wr=(wr, SPEC_BASELINE["wr"], rel_diff(wr, SPEC_BASELINE["wr"])),
        cagr=(cagr, SPEC_BASELINE["cagr"], rel_diff(cagr, SPEC_BASELINE["cagr"])),
    )
    fail = [k for k, (_, _, d) in checks.items() if d > TOL_REL]
    print("\n=== Phase 0 tolerance check (spec §3, 2% relative) ===")
    for k, (got, want, d) in checks.items():
        flag = "FAIL" if d > TOL_REL else "PASS"
        print(f"  {k}: got={got}, spec={want}, rel_diff={d:.2%} [{flag}]")
    if fail:
        print(f"\nSTOP: {fail} exceed 2% relative tolerance. Per spec §3, downstream phases are meaningless "
              f"until this reconciles. Not writing trades_baseline.csv.")
        return False

    # --- enrich + export trades_baseline.csv ---
    sector_map = load_sector_map()
    shares_map = load_shares_map()

    base["sector"] = base["symbol"].map(sector_map)
    base["market_cap_at_entry"] = [
        float(shares_map[s]) * p if s in shares_map else np.nan
        for s, p in zip(base["symbol"], base["entry_price"])
    ]
    base["slot_id"] = [slot_assignment.get(i, np.nan) for i in base.index]
    base["filled"] = filled_mask

    out_cols = ["symbol", "entry_date", "entry_price", "exit_date", "exit_price", "exit_reason",
                "return_pct", "holding_days", "slot_id", "filled", "sector", "market_cap_at_entry",
                "vol_ratio_at_entry", "price_vs_5ma_at_entry", "turnover"]
    os.makedirs(OUT, exist_ok=True)
    base[out_cols].rename(columns={"symbol": "ticker"}).to_csv(
        os.path.join(OUT, "trades_baseline.csv"), index=False)
    daily.to_csv(os.path.join(OUT, "daily_portfolio_returns.csv"), index=False)

    print(f"\nWrote {os.path.join(OUT, 'trades_baseline.csv')} ({len(base)} rows)")
    print(f"Wrote {os.path.join(OUT, 'daily_portfolio_returns.csv')} ({len(daily)} rows)")
    print(f"\nexit_reason breakdown:\n{base.exit_reason.value_counts()}")
    print(f"\nsector coverage: {base.sector.notna().mean():.1%} matched")
    print(f"market_cap coverage: {base.market_cap_at_entry.notna().mean():.1%} matched")
    return True


if __name__ == "__main__":
    ok = main()
    sys.exit(0 if ok else 1)
