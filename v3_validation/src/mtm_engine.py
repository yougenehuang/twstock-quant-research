# -*- coding: utf-8 -*-
"""
True daily mark-to-market simulation engine, shared by Phase A onward.

The prior run's daily return series (settled_daily_returns.csv,
daily_portfolio_returns.csv) used `(1+trade_return)**(1/hold_days) - 1` as a
constant per-position daily rate -- a smoothed approximation that reproduces
the correct final trade return but has NO relationship to the stock's actual
day-to-day price path, and therefore cannot correlate correctly with the
market on any given day. This engine replaces that with genuine close-to-close
marking:
  - Entry day: mark from entry_price to that day's close (partial-day fill).
  - Middle days: close[d] / close[d-1] - 1.
  - Exit day: exit_price / close[exit_idx - 1] - 1 (exit_price may be a TP/SL
    trigger level, not the close).
Dollar value of an open position on day d = alloc * prod(1 + r_i) over all
marked days from entry through d. Portfolio daily return is the change in
total equity (open positions + cash) over the previous day's equity.
"""
import numpy as np
import pandas as pd

MAXSLOTS = 6


def trade_daily_path(df, entry_idx, entry_price, exit_idx, exit_price, net_return):
    """Returns list of (row_idx, daily_return) for entry_idx..exit_idx inclusive.

    `net_return` is the already-validated, cost-adjusted total trade return (fees +
    tax baked in, per this codebase's net_return() convention). Raw close-to-close
    price ratios do NOT include that cost adjustment -- compounding them naively
    reproduces the GROSS price move, not the net trade return, and silently
    inflates the whole simulation (verified empirically: every one of 500 sampled
    trades mismatched before this fix). Every day except the exit day uses the
    real price path (needed for genuine MTM/beta); the exit day absorbs both that
    day's real price move AND the one-time transaction cost, calibrated so the
    full path compounds to EXACTLY net_return -- economically reasonable since
    costs are in fact realized at the exit transaction, and it's the only point
    where a single scalar correction can land on the known-correct total without
    distorting the intermediate path."""
    close = df["close"].values
    path = []
    if exit_idx == entry_idx:
        path.append((entry_idx, net_return))
        return path
    path.append((entry_idx, close[entry_idx] / entry_price - 1))
    for d in range(entry_idx + 1, exit_idx):
        path.append((d, close[d] / close[d - 1] - 1))
    pre_exit_product = close[exit_idx - 1] / entry_price  # telescoped product of all prior days
    r_exit = (1 + net_return) / pre_exit_product - 1
    path.append((exit_idx, r_exit))
    return path


def simulate_mtm(trades, get_df, cal_dates_by_idx_fn, maxslots=MAXSLOTS):
    """trades: DataFrame with symbol, entry_date, entry_idx, entry_price, exit_idx,
    exit_price, return_pct (the already-validated, cost-adjusted net trade return --
    see trade_daily_path), turnover (for slot priority). get_df(symbol) -> indicator
    dataframe with a 'date' column (row-indexed the same way entry_idx/exit_idx are).

    Returns a DataFrame indexed by calendar date with columns:
    portfolio_return, n_positions, deployment, equity.
    """
    cal_dates = list(cal_dates_by_idx_fn())
    cal_arr = np.array([d.value for d in cal_dates])

    # Precompute each trade's full daily path, keyed by actual calendar date.
    trade_paths = []  # list of dict(date -> return) per trade, plus turnover/entry_date
    for r in trades.itertuples(index=False):
        df = get_df(r.symbol)
        path = trade_daily_path(df, int(r.entry_idx), float(r.entry_price),
                                 int(r.exit_idx), float(r.exit_price), float(r.return_pct))
        date_path = {}
        for row_idx, ret in path:
            d = pd.Timestamp(df.at[row_idx, "date"]).normalize()
            date_path[d] = ret
        if not date_path:
            continue
        entry_cal_date = pd.Timestamp(r.entry_date).normalize()
        # snap to the first trading day >= entry_date, matching the rest of this codebase's
        # convention (portfolio_v2_v3.simulate etc.) -- an exact-match dict lookup would
        # silently drop trades whose entry_date isn't precisely in the TAIEX calendar.
        fi = np.searchsorted(cal_arr, entry_cal_date.value, side="left")
        if fi >= len(cal_dates):
            continue
        snapped_date = cal_dates[fi]
        trade_paths.append(dict(symbol=r.symbol, entry_date=snapped_date,
                                 turnover=float(r.turnover), path=date_path))

    by_entry = {}
    for tp in trade_paths:
        by_entry.setdefault(tp["entry_date"], []).append(tp)
    cash = 1.0
    pos = []  # each: [alloc, path_dict, entry_cal_date]
    rows = []
    prev_equity = 1.0
    for day in cal_dates:
        # mark existing positions using their actual path for today
        for p in pos:
            r_today = p[1].get(day, 0.0)
            p[0] *= (1 + r_today)
        # expire positions whose path doesn't extend past today (today was their last marked day)
        still_open = []
        for p in pos:
            path_dates = p[1]
            last_date = max(path_dates.keys())
            if day >= last_date:
                cash += p[0]
            else:
                still_open.append(p)
        pos = still_open
        equity = cash + sum(p[0] for p in pos)

        cands = sorted(by_entry.get(day, []), key=lambda x: x["turnover"], reverse=True)
        for tp in cands:
            if len(pos) >= maxslots or cash <= 1e-9:
                break
            alloc_orig = min(cash, equity / maxslots)
            cash -= alloc_orig
            # today's entry-day return has already been "missed" by the mark-above step
            # (position didn't exist yet at the start of today's loop), so apply it now,
            # same as it would be marked at close if it had been open all day.
            r_entry_day = tp["path"].get(day, 0.0)
            pos.append([alloc_orig * (1 + r_entry_day), tp["path"], day])
        equity = cash + sum(p[0] for p in pos)

        port_ret = equity / prev_equity - 1 if prev_equity > 0 else 0.0
        rows.append((day, port_ret, len(pos), len(pos) / maxslots, equity))
        prev_equity = equity

    return pd.DataFrame(rows, columns=["date", "portfolio_return", "n_positions", "deployment", "equity"])
