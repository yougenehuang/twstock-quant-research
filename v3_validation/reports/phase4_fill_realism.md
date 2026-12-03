# Phase 4: Fill Realism (three-gate, gate 1)

**Interpretation note**: spec §7.1's "50%"/"30%" fill labels for Scenarios C/D are read as approximate anchors, not exact targets -- the adverse-selection mechanism is deterministic (did the price actually reach the limit), so it produces whatever fill rate the data gives it at a given X, not a dial-able percentage. See module docstring for full reasoning. Entry price for B/C/D uses `ma5[j-1]` (the no-look-ahead price a real limit order could reference), not the baseline's `ma5[j]` (see Phase 0 point 4).

## Scenario A: 100% fill (baseline, control)

n=1961, CAGR=+88%, MDD=-9%, Calmar=9.88

## Scenario B: 50% fill, random (20 seeds)

CAGR mean=+80% (P5=+72%, P95=+88%)  
MDD mean=-6% (P5=-9%, P95=-4%)  
Calmar mean=13.30, n~982

## Scenario C: adverse selection (the honest one)

| X (min undershoot required) | Fill rate | n | CAGR | MDD | Calmar |
|---|---|---|---|---|---|
| 0.00% | 41.1% | 797 | +15% | -10% | 1.57 |
| 0.25% | 30.7% | 600 | +10% | -10% | 0.99 |
| 0.50% | 23.6% | 459 | +8% | -10% | 0.81 |

Corroborates the pre-existing 2026-06-21 audit's independent finding (~41% fill rate, Calmar 1.57 on the realistic-fill subset) via a different code path.


## Scenario D: adverse selection calibrated to ~30% fill

Calibrated X = 0.281% -> fill_rate=29.8%, n=581, CAGR=+9%, MDD=-9%, Calmar=0.99

## 7.2 Fill rate by market cap decile (X=0)

| Decile (1=smallest) | Fill rate |
|---|---|
| 1 | 35.5% |
| 2 | 35.7% |
| 3 | 33.7% |
| 4 | 39.1% |
| 5 | 38.8% |
| 6 | 39.1% |
| 7 | 47.3% |
| 8 | 39.9% |
| 9 | 47.3% |
| 10 | 54.7% |

當沖比 bucket fill rate: deferred, same reason as Phase 2 §5.3 (needs historical TWSE day-trade data not cached in this codebase as a time series -- see phase2_splits.md).

## 7.2 P&L attribution to unfilled trades (X=0)

82.8% of the baseline's total (unweighted) trade-level P&L came from trades that would NOT have filled under a realistic limit order.

## Gate verdict

**Scenario C @ X=0 Calmar 1.57 < 3.0 -- FAILS the Phase 4 gate.** Per spec §7 / Milestone Order, this strategy does not pass to live capital regardless of what Phase 5 would find, and per Milestone Order step 5, Phase 5 should not run.
