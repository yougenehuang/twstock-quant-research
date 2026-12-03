# Phase 0b: Anomaly Resolution + Execution Variants

## Anomaly resolution (code reading, no backtest)

1. **weak_open (39% of trades)**: not a bug. Explicitly documented as intentional in the *original* `results/make_v3mod_report.py:106,113`: `"弱單隔日開盤出"` / `"弱反彈單仍隔日開盤出（不變）"`. Predates this validation spec.

2. **WR/EV over 1,961 vs CAGR/MDD over the 1,495 filled**: not a Phase 0 artifact. `make_v3mod_report.py:65-72`'s own `evaluate()` computes `wr`/`ev` over the full gate5000 population before the 6-slot sim runs -- this validation reproduced the original convention faithfully. Bonus finding: `make_v3mod_report.py:96` already discloses `"*CAGR 為理想化回測（未計成交率/容量上限），偏樂觀"` -- the original author had already flagged the fill-rate caveat that Phase 4 later quantified.


## Control: 100% fill at ma5[j-1] (isolates the look-ahead PRICE effect alone)

n=1961, CAGR=+143%, MDD=-7%, Calmar=19.47  

Compare to baseline (ma5[j], 100% fill): CAGR=+88%, MDD=-9%, Calmar=9.88. Compare to Scenario C (ma5[j-1], adverse-selection-filtered): CAGR=+15%, MDD=-10%, Calmar=1.57.


**This is the sharpest way to see the adverse-selection story. Correcting only the PRICE (still assuming every order fills) doesn't hurt CAGR -- it *helps*: +88% -> +143%. That's expected: `ma5[j-1]` is a lower reference than `ma5[j]` on a day the stock is rallying into a volume spike, so a limit order priced off yesterday's close is simply a cheaper entry, and buying cheaper with the same exit levels mechanically improves every trade's payoff. The entire +128% pt collapse from +143% down to Scenario C's +15% happens ONLY when fill probability is priced in. In other words: the corrected price isn't a worse entry -- it's a BETTER entry that the market systematically declines to let you have. You only get filled on the days the setup is already failing. That is adverse selection in its purest form, and it's the entire explanation for why the backtest's edge doesn't survive contact with a real order book.**


## Variant 1: strong vs weak decomposition (does weak_open drive the failure?)

Same 2,582-candidate pool, two prices: under ma5[j-1] (realistic), 1987 strong / 595 weak; under ma5[j] (look-ahead), 1542 strong / 1040 weak. The *lower* realistic price makes the 1% confirmation easier to clear (close is measured against a lower bar), so the realistic-price population actually skews MORE toward "strong" than the look-ahead one -- the opposite of what you'd guess if you assumed the realistic price was simply a worse version of the look-ahead one.

| Population | n | CAGR | MDD | Calmar |
|---|---|---|---|---|
| Strong-only, realistically filled | 466 | +20% | -9% | 2.31 |
| Weak-only, realistically filled | 331 | -5% | -22% | -0.20 |

**Verdict**: the Phase 4 failure is not a weak_open artifact -- the strong-only population, which is the actual +8%/-5%/10-day mechanism the spec describes, fails on its own (Calmar 2.31). Excluding weak trades does not rescue the gate.


## Variant 2: reallocation (a) vs fixed allocation (b)

| | n | CAGR | MDD | Calmar |
|---|---|---|---|---|
| (a) Natural reallocation (freed slot -> next candidate) | 797 | +15% | -10% | 1.57 |
| (b) Fixed original allocation (freed slot -> idle cash) | 603 | +13% | -10% | 1.24 |

Of the original 1,495 filled trades, only 603 (40.3%) would still fill under a realistic limit order -- consistent with the ~41% fill rate found across the whole candidate pool. Substitution ((a) vs (b)) changes Calmar by +0.32, not a large effect -- the fill-realism problem is not mainly about idle capital.


## This is the fork in the road: which is the settled baseline?

**(a) Natural reallocation is the economically correct model** and is adopted as the settled baseline going forward. A live strategy's freed capital does not sit idle when an order doesn't fill -- it becomes available for the next qualifying candidate, exactly as the original 6-slot turnover-priority mechanism already behaves. (b) is retained above only as a decomposition, to show substitution isn't doing much of the work: the gap between (a) and (b) is +0.32 Calmar, small next to the ~8-point gap between either realistic variant and the look-ahead baseline's 9.88.

**Settled baseline: n=797, CAGR=+15%, MDD=-10%, Calmar=1.57** (identical to Phase 4 Scenario C, X=0 -- re-derived independently here via a different code path as a cross-check; matches to the decimal).


## Settled baseline vs TAIEX buy-and-hold, same window

| | CAGR | MDD | Calmar |
|---|---|---|---|
| Settled baseline (realistic execution) | +15% | -10% | 1.57 |
| TAIEX buy-and-hold | +23% | -32% | 0.73 |

**The honest answer is CAGR-dependent, and it's worth being precise instead of picking whichever framing is more flattering. On raw CAGR, TAIEX buy-and-hold (+23%) beats the realistic-execution strategy (+15%) outright, for zero operational work -- no scanning, no order management, no 6-slot allocation. That's the sense in which the alpha Phase 1 measured (t=12.07, +87% annualized) doesn't survive contact with execution: it was measured on the look-ahead return series, and the execution-adjusted series underperforms simple buy-and-hold on CAGR alone. But TAIEX's -32% drawdown over this window is far worse than the strategy's -10% -- so on a risk-adjusted (Calmar) basis, 1.57 vs 0.73, the strategy still does more with its drawdown budget than passive indexing. The honest characterization: **this is a downside-protection strategy dressed up as a CAGR strategy.** Whatever is left after execution costs is not "beat the market" alpha -- it's a smoother ride at a lower absolute return, which is a real but very different thing from what the +88%/9.88 headline implied. The re-run Phase 1 attribution below tests whether even that smoother-ride residual is statistically real or just noise.**
