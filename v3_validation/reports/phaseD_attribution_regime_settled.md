# Phase D: Attribution, Regime, Concentration, Bootstrap on E0 (Winning Series)

Everything here supersedes the equivalent sections of the original `summary.md` (which used the smoothed daily-return approximation and, for the original Phase 1, the look-ahead `ma5[j]` price) and `phase1b_settled_attribution.md` (void per Phase A).

## D.1 Attribution

| | vs TAIEX | vs OTC |
|---|---|---|
| alpha (daily) | +0.00050 | +0.00051 |
| alpha (annualized) | +13.41% | +13.82% |
| beta | +0.166 | +0.190 |
| t(alpha) | +2.41 | +2.53 |
| t(beta) | +10.25 | +12.79 |
| R^2 | 0.074 | 0.111 |

For reference, prior (now-void) figures: original Phase 1 (look-ahead price, smoothed series): t(alpha)=12.07, beta=0.147. Phase 1b (E0 price, smoothed series): t(alpha)=4.30, beta=0.080. This run (E0 price, true MTM): t(alpha)=2.41, beta=+0.166.


## D.2 Regime split

| Regime | n | WR | EV | Calendar days | % of sample |
|---|---|---|---|---|---|
| Bull | 480 | 48.3% | +0.52% | 647 | 49.3% |
| Bear | 200 | 49.0% | +1.06% | 481 | 36.6% |
| Choppy | 112 | 42.9% | +0.18% | 185 | 14.1% |

## D.3 Sector concentration (true MTM)

| | Baseline | Max-2-per-sector | Delta |
|---|---|---|---|
| CAGR | +16.3% | +14.5% | -1.9% pts |
| MDD | -11.9% | -11.9% | +0.0% pts |
| Calmar | 1.37 | 1.21 | -0.16 |

Days with >=3 of up-to-6 slots in one sector: 43/1038 (4.1%); >=4: 13; >=5: 0.


At E0's ~34% deployment, this checks the spec's concern that concentration risk might rise at higher deployment relative to the original ~34% figure computed on the look-ahead series -- deployment here is already at that same level (E0 IS the realistic-deployment series), so this is a direct, not a hypothetical, read.


## D.4 Block bootstrap (1000x, block=20)

| | P5 | P50 | P95 |
|---|---|---|---|
| CAGR | +7.0% | +16.0% | +26.1% |
| MDD | -20.1% | -12.3% | -8.1% |

For reference, the original (look-ahead, smoothed-series) bootstrap found MDD P95 of -13.1%. This run's P95 (-8.1%) is the figure to trust going forward.


## Gate D

**|t(alpha)| = 2.41 >= 2 -- PASS.** There is a measured, statistically real edge on the verified series to condition factors onto, if Phase 5 were to run. (It remains gated behind Gate B, which failed -- see summary_v2.md.)
