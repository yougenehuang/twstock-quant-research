# Phase 1b: Return Attribution on the Settled (Realistic-Execution) Series

Requested follow-up to Phase 0b: Phase 1's original alpha/beta regression ran on the look-ahead baseline return series. This reruns it on the settled series (Phase 0b Variant 2a: ma5[j-1] entry price, adverse-selection-filtered fills, natural slot reallocation) to test whether the alpha survives execution.

| | Settled vs TAIEX | Settled vs OTC | Look-ahead baseline vs TAIEX (for reference) |
|---|---|---|---|
| alpha (daily) | +0.00053 | +0.00055 | +0.00249 |
| alpha (annualized) | +14.25% | +14.91% | +87.25% |
| beta | +0.080 | +0.070 | +0.147 |
| t(alpha) | +4.30 | +4.48 | +12.07 |
| t(beta) | +8.33 | +7.80 | +9.13 |
| R^2 | 0.050 | 0.044 | 0.060 |
| n (days) | 1313 | 1313 | 1313 |

## Verdict

**Neither pole of the hypothesis is exactly right. |t(alpha)| = 4.30 >= 2 -- some alpha survives execution, it's not zero. But it's a fraction of what Phase 1 originally measured: annualized alpha drops from +87% (look-ahead) to +14% (settled) -- roughly a 84% haircut -- and t(alpha) drops from 12.07 to 4.30. Both the magnitude and the confidence shrink by a similar amount.**

So: most of the original alpha genuinely *was* in the execution you can't get (roughly 84% of it). What's left (+14% annualized, still statistically real at t=4.30) is small next to the beta itself (0.080) and shows up mainly as *why* Phase 0b's Calmar comparison favored the strategy over buy-and-hold despite trailing it on raw CAGR: TAIEX's higher CAGR over this window is largely a beta/timing effect this regression controls for, and once controlled for, the strategy still clears a small, real, risk-adjusted premium. Call it a genuine but modest edge, concentrated in drawdown reduction rather than raw return -- not "no alpha," and nowhere near the +88% headline either.
