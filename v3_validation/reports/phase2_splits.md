# Phase 2.3: Existing-Log Splits

**Status: partial.** Market cap decile and actual volume multiple use data already carried in `trades_baseline.csv`. 券資比 (margin/short ratio), 千張大戶 % , and 當沖比 all require *historical* time series (TWSE daily bulk margin-trading / day-trade files, TDCC weekly holder-distribution history) that this codebase only caches as a **current snapshot**, not history — building them is a separate, larger data-acquisition step (see `phase2_splits_pending.md`), not run in this pass. Documented per Hard Rule 4, not silently dropped.

## Market cap decile at entry

| Decile | n | WR | EV |
|---|---|---|---|
| 1 | 150 | 65.3% | +2.40% |
| 2 | 149 | 57.0% | +1.33% |
| 3 | 149 | 57.7% | +1.11% |
| 4 | 150 | 62.0% | +1.77% |
| 5 | 149 | 59.1% | +1.38% |
| 6 | 149 | 49.0% | +1.06% |
| 7 | 150 | 52.7% | +1.28% |
| 8 | 149 | 52.3% | +1.15% |
| 9 | 149 | 59.7% | +1.55% |
| 10 | 150 | 44.7% | +0.68% |

## Actual volume multiple at signal (vs 5-day trailing avg volume — see Phase 0 point 1 on why this isn't the 20MA the spec text describes)

| Bucket | n | WR | EV |
|---|---|---|---|
| 2.0-2.5x | 411 | 53.5% | +1.32% |
| 2.5-3x | 295 | 53.6% | +1.23% |
| 3-5x | 530 | 57.7% | +1.41% |
| >5x | 259 | 59.1% | +1.54% |