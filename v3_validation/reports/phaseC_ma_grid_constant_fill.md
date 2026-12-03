# Phase C: MA Anchor Grid, Constant Fill Rate (E0), IS/OOS Split

Re-run under E0 (Phase B's winning variant by Calmar -- though it still fails the >=3.0 gate) with the corrected true-MTM engine. Fill rate (participation) reported per cell to confirm the confound the prior grid had (period axis mechanically tied to fill rate) is visible here too, not removed by holding the execution model fixed -- E0's own mechanism inherently makes fill rate vary with period (a longer-period MA sits further from current price, changing both entry level and achievable touch probability). This is expected and consistent with the spec's framing: E0 does not remove the period/fill-rate confound on its own; only E1/E2 (near-100% participation by construction) would. Since E0 is the Phase B winner, this grid is still run under E0 per spec §3.1's instruction, with the confound explicitly flagged rather than hidden.

## Full-window grid

| Period | Type | Fill rate | n (IS/OOS) | CAGR | MDD | Calmar |
|---|---|---|---|---|---|---|
| 4 | SMA | 60.2% | 1192 (586/606) | +21.6% | -15.1% | 1.43 |
| 4 | EMA | 79.4% | 1563 (770/793) | +30.1% | -11.8% | 2.55 |
| 5 | SMA | 41.1% | 797 (375/422) | +16.3% | -11.9% | 1.37 |
| 5 | EMA | 63.1% | 1233 (594/639) | +23.3% | -12.2% | 1.92 |
| 6 | SMA | 34.3% | 664 (312/352) | +13.0% | -12.6% | 1.02 |
| 6 | EMA | 49.4% | 952 (457/495) | +13.7% | -14.2% | 0.97 |
| 8 | SMA | 27.8% | 535 (235/300) | +4.3% | -12.6% | 0.34 |
| 8 | EMA | 36.4% | 698 (327/371) | +7.3% | -12.1% | 0.60 |
| 10 | SMA | 25.4% | 481 (214/267) | -1.8% | -24.9% | -0.07 |
| 10 | EMA | 30.6% | 576 (261/315) | +4.6% | -11.6% | 0.40 |

## IS (2021-01 to 2023-12) grid

| Period | Type | CAGR | MDD | Calmar |
|---|---|---|---|---|
| 4 | SMA | +20.8% | -8.9% | 2.33 |
| 4 | EMA | +21.4% | -11.8% | 1.82 |
| 5 | SMA | +8.1% | -7.7% | 1.05 |
| 5 | EMA | +20.7% | -7.4% | 2.81 |
| 6 | SMA | +7.1% | -10.1% | 0.70 |
| 6 | EMA | +9.7% | -7.4% | 1.30 |
| 8 | SMA | -2.2% | -12.6% | -0.17 |
| 8 | EMA | +3.1% | -12.1% | 0.25 |
| 10 | SMA | -5.7% | -23.1% | -0.25 |
| 10 | EMA | +1.6% | -11.6% | 0.13 |

## OOS (2024-01 onward) grid

| Period | Type | CAGR | MDD | Calmar |
|---|---|---|---|---|
| 4 | SMA | +22.7% | -15.1% | 1.51 |
| 4 | EMA | +41.7% | -9.2% | 4.52 |
| 5 | SMA | +27.5% | -11.9% | 2.31 |
| 5 | EMA | +26.7% | -12.2% | 2.20 |
| 6 | SMA | +20.7% | -12.6% | 1.64 |
| 6 | EMA | +19.0% | -14.2% | 1.33 |
| 8 | SMA | +12.8% | -11.2% | 1.14 |
| 8 | EMA | +12.8% | -9.3% | 1.38 |
| 10 | SMA | +3.4% | -13.5% | 0.25 |
| 10 | EMA | +8.5% | -8.9% | 0.96 |

## Rank correlation and IS-pick / OOS-result

Spearman rank correlation of Calmar across cells, IS vs OOS: **+0.745**

Best cell chosen on IS only: period=5, EMA (IS Calmar=2.81) -> its OOS Calmar = **2.20**


**Gate C: PASS.** Rank correlation (+0.745) suggests cell rankings do persist reasonably well from IS to OOS -- there may be a genuine mechanism-level reason to prefer one period over another, not just noise.


## Explicit note on period=4 EMA (spec §3.3)

Full-window: Calmar=2.55. IS: 1.82. OOS: 4.52. **Not adopted on the strength of any single-window figure** -- per spec instruction, if a faster MA's apparent edge is mainly "sits closer to price, fills more often, eats less adverse selection," the correct fix is the execution model (E1/E2/E3), not the MA parameter, and Phase B already tested those directly (and found them worse, not better, than E0). period=4 EMA's fill rate (79.4%) is materially higher than the incumbent period=5 SMA's, consistent with that mechanism.
