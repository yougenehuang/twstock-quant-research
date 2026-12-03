# Phase 0: Reproduce the Baseline — Result

**Verdict: PASS.** All three tolerance checks (spec §3) are within 2% relative.

| Metric | Spec | Reproduced | Rel. diff |
|---|---|---|---|
| n | 1,961 | 1,961 | 0.00% |
| WR | 55.6% | 55.58% | 0.03% |
| CAGR | 88% | 87.7% | 0.33% |
| MDD | −9% | −9% | — (not in tolerance gate, matches) |
| Calmar | 9.88 | 9.88 | — |
| Avg hold | 3.2d | 3.2d | — |

Independently corroborates `reports/v3mod_audit_20260621.md` (pre-existing audit outside this
project), which found the same numbers by a slightly different code path.

Outputs: `reports/trades_baseline.csv` (1,961 rows), `reports/daily_portfolio_returns.csv`
(1,313 trading days, 2021-01-04 to 2026-06-05).

## Deviations from the spec's own description (documented per Hard Rule 4, not silently altered)

1. **Volume-spike denominator is 5-day, not 20-day.** Spec §1 states "vol > 2.0 × 20MA vol."
   The actual production signal (`strategy_lib/twse_volspike_ma_fvg_backtest.py::find_signals`)
   compares against `vol_ma5_prev` (trailing 5-day average volume, shifted to exclude the signal
   day itself) — not a 20-day average. `vol_ratio_at_entry` in `trades_baseline.csv` is computed
   against this actual 5-day denominator, since that's what really drove trade selection. A 20MA
   version was not substituted in, to avoid silently changing what a "vol_ratio" column means
   relative to the mechanism that actually generated the trades.

2. **A fourth exit path exists that the spec's exit table doesn't mention.** Spec §1 describes
   the exit as "+8% TP / −5% SL / 10-day time cap." In the actual code, a trade only enters that
   three-way race if the entry-day close confirms strength (`close[j] ≥ entry_price × 1.01`). If
   it doesn't confirm ("weak rebound"), the trade instead exits at the next day's open — a fourth,
   distinct exit path. This is **not a small edge case**: 764 of 1,961 trades (39%) are `weak_open`
   exits, holding a median of 1 day. `exit_reason` in the trade log therefore has four values
   (`tp` 694 / `sl` 279 / `time` 224 / `weak_open` 764), not three. The reported avg hold of 3.2
   days is a blend dominated by these 1-day weak exits; the "true" +8/−5/10-day mechanism only
   governs 61% of trades.

3. **n=1,961 is the liquidity-gated candidate count, not the count of trades that actually
   received portfolio capital.** Of the 1,961 candidates passing `gate5000` (turnover ≥ NT$50M),
   only **1,495 (76%) ever occupied one of the 6 portfolio slots** — 466 were crowded out on days
   when more qualifying signals appeared than slots were free. The spec's headline WR/EV/avg-hold
   are trade-level statistics computed over the full 1,961-candidate pool (slot-blind), while
   CAGR/MDD/Calmar come from the capital-constrained 6-slot simulation (slot-aware). This is not
   an inconsistency in the reproduction — it mirrors how the original v3-mod report computes these
   numbers — but it means **the win rate and EV describe more opportunities than the strategy ever
   actually capitalized on.** `trades_baseline.csv` carries a `filled` boolean and `slot_id`
   (NaN when not filled) so downstream phases can distinguish the two populations. Phase 2's
   sector/correlation audit and Phase 3's parameter sweeps should decide explicitly which
   population they're conditioning on.

4. **Known look-ahead in entry price, carried forward as-is per Hard Rule 2.** Per the pre-existing
   audit, `entry_price = ma5[j]` uses the entry day's own close (not `ma5[j-1]`, which is what a
   real limit order could actually reference intraday). Phase 0's job is to reproduce the baseline
   as reported, not fix it — this flaw is preserved intentionally here and is squarely in scope for
   **Phase 4** (fill realism), where the pre-existing audit already found that only 41% of these
   trades would have their low actually touch a real, tradeable limit at `ma5[j-1]`, and the
   realistic-fill subset's Calmar (1.57) falls well short of the Phase 4 gate (≥3.0).

## What's ready for Phase 1/2

`trades_baseline.csv` and `daily_portfolio_returns.csv` are in place with all spec-required
columns (ticker, entry/exit date/price, exit_reason, return_pct, holding_days, slot_id, sector,
market_cap_at_entry, vol_ratio_at_entry, price_vs_5ma_at_entry), plus `filled` for the population
question raised in point 3 above. Sector match 100%, market cap match 99.9% (1 symbol missing
from the shares snapshot).
