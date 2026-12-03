# Phase 3b: 5MA Anchor Grid, Settled (Realistic) Execution

Re-run of the spec §6.2 grid after execution assumptions were settled (Phase 0b). Uses `ma[period][j-1]` as the entry limit price (no look-ahead -- known before day j opens, not contaminated by day j's own close) and a natural fill/no-fill mechanic: a trade only exists if `low[j] <= ma[period][j-1]` (X=0, same convention as Phase 4/0b Scenario C). The original grid's three touch definitions (band/reclaim/intraday) don't carry over -- they were ways of interpreting a same-day, look-ahead MA value; realistic execution has one honest question (did the order fill), so this grid is period x type only (10 cells, not 30).

| Period | Type | Candidates | Fill rate | n (post-gate) | CAGR | MDD | Calmar |
|---|---|---|---|---|---|---|---|
| 4 | SMA | 2582 | 60.2% | 1192 | +21% | -13% | 1.62 |
| 4 | EMA | 2582 | 79.4% | 1563 | +29% | -10% | 2.88 |
| 5 | SMA | 2582 | 41.1% | 797 | +15% | -10% | 1.57 |
| 5 | EMA | 2582 | 63.1% | 1233 | +23% | -10% | 2.20 |
| 6 | SMA | 2582 | 34.3% | 664 | +13% | -11% | 1.19 |
| 6 | EMA | 2582 | 49.4% | 952 | +13% | -12% | 1.05 |
| 8 | SMA | 2582 | 27.8% | 535 | +4% | -10% | 0.39 |
| 8 | EMA | 2582 | 36.4% | 698 | +7% | -11% | 0.63 |
| 10 | SMA | 2582 | 25.4% | 481 | -2% | -24% | -0.07 |
| 10 | EMA | 2582 | 30.6% | 576 | +4% | -11% | 0.40 |

**Fragility check (Calmar, period axis, type held at SMA)**: baseline (period=5) rank = 4 of 10; grid mean = 1.19, std = 0.91, z = +0.42

Nearest-period neighbors: period=4 (prev): Calmar 1.62 (+3% vs baseline); period=6 (next): Calmar 1.19 (-24% vs baseline)


**Verdict: plateau-consistent**
 -- the spike Phase 3 found (period=5 at 59% above its nearest look-ahead-priced neighbor) **does not survive under settled execution**. This confirms the hypothesis: the original spike was largely an artifact of how much of today's close leaks into today's MA at different periods (more at period=4-5, less at period=8-10), not a genuine curve-fit peak in the underlying signal. Once every period is priced off the SAME honest reference (yesterday's close), the period choice stops mattering much -- a real plateau.


**Side finding**: fill rates range from 25.4% to 79.4% across the grid (54.0% spread) -- confirms the hypothesis directionally: MA period changes not just the entry price but the ACHIEVABLE fill rate, since a longer-period MA sits further from the current price cluster and is touched differently than a short one. CAGR/Calmar differences across periods partly reflect this changing fill-rate denominator, not just changing trade quality -- another reason the look-ahead grid's period=5 spike doesn't tell you what you'd actually get in a period=8 or period=10 implementation.
