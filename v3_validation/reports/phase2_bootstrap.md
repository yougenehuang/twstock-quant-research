# Phase 2.4: Bootstrap Confidence Intervals

1,000-iteration resample of the daily portfolio return series (not the trade log directly, since CAGR/MDD are path-dependent portfolio quantities). Naive = i.i.d. daily resample. Block = 20-day block bootstrap to preserve autocorrelation.

| | P5 | P50 | P95 |
|---|---|---|---|
| CAGR (naive) | +76% | +92% | +110% |
| CAGR (block) | +68% | +92% | +120% |
| MaxDD (naive) | -7% | -5% | -4% |
| MaxDD (block) | -13% | -9% | -7% |

**Naive and block MDD P95 differ by 3.0% pts — trust the block version (-7%), it accounts for autocorrelated drawdown clusters the naive resample destroys.**