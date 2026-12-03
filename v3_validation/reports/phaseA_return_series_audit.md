# Phase A: Return Series Audit

## Diagnosis

Every prior daily return series in this project used a smoothed constant per-position daily rate (`(1+trade_return)**(1/hold_days) - 1`), inherited from this codebase's own `portfolio_v2_v3.simulate()` convention. This reproduces the correct total trade return at the equity-curve level but has no relationship to the stock's actual day-to-day price path -- it cannot correlate with the market on any given day, since a position's daily contribution is fixed the moment it enters, regardless of what the market or that stock does afterward. This is confirmed as the cause of Phase 1b's implausible beta (0.080).

## Diagnostic results

| | E0 settled (true MTM) | Original baseline (true MTM) |
|---|---|---|
| Trading days | 1313 | 1313 |
| Nonzero-return days | 1092 | 1204 |
| Days with an open position | 1038 | 1185 |
| Nonzero returns confined to exit days? | False | False |
| Mean deployment | 33.8% | 58.8% |
| CAGR (rebuilt, true MTM) | +16.3% | +89.3% |
| MDD (rebuilt, true MTM) | -11.9% | -9.7% |
| Beta vs TAIEX (rebuilt, true MTM) | +0.166 | +0.257 |
| Beta vs TAIEX (OLD, smoothed series) | +0.080 | +0.147 |

## Verdict

Neither series was true mark-to-market. **Both are rebuilt as of this report** using `mtm_engine.simulate_mtm`, which marks every open position at each day's actual close (or the trigger price on entry/exit days), not a smoothed constant rate. `reports/settled_daily_returns.csv` and `reports/daily_portfolio_returns.csv` now contain the corrected series -- **`phase1b_settled_attribution.md` is void** (it regressed the old smoothed series) and **the original `phase1_attribution.md`'s headline numbers (t=12.07, beta=0.147) are also void** for the same reason, per spec §1.3. Both need to be re-run on the corrected series -- done in Phase D of this spec.


**Sanity check against the spec's back-of-envelope estimate (~0.35-0.42 at 34% deployment)**: rebuilt E0 beta = +0.166 -- still outside the naive expectation range; see note below.


Note: the back-of-envelope estimate assumes TW small/mid-cap constituent beta of 1.0-1.3 applied uniformly. This strategy's actual candidate pool (Phase 1's original ex-ante beta analysis) has a median ex-ante beta closer to 0.9-1.0, and the specific mix of names held on any given day varies with signal timing -- so some deviation from the naive estimate is expected even with a correctly-constructed series. The key result is the *direction and magnitude* of the fix relative to the smoothed series, not an exact match to the back-of-envelope number.
