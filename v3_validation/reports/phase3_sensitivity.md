# Phase 3: Parameter Sensitivity Surfaces

Purpose is fragility detection, not optimization. Every cell of every grid is reported below (spec Hard Rule 5). Baseline cell in each grid: TP=8%/SL=5%/hold=10d (exit grid), period=5/SMA/intraday-touch (MA anchor grid), 2.0x absolute (vol threshold grid).

## 6.3 Exit grid: TP x {6,8,10,12,15}%, SL x {4,5,6,7}%, hold x {5,10,15}d

| TP | SL | Hold | n | CAGR | MDD | Calmar |
|---|---|---|---|---|---|---|
| 6% | 4% | 5d | 1961 | +77% | -5% | 14.82 |
| 6% | 4% | 10d | 1961 | +68% | -9% | 7.85 |
| 6% | 4% | 15d | 1961 | +66% | -7% | 8.85 |
| 6% | 5% | 5d | 1961 | +77% | -5% | 15.12 |
| 6% | 5% | 10d | 1961 | +67% | -8% | 8.77 |
| 6% | 5% | 15d | 1961 | +61% | -7% | 8.52 |
| 6% | 6% | 5d | 1961 | +78% | -5% | 14.30 |
| 6% | 6% | 10d | 1961 | +68% | -6% | 10.49 |
| 6% | 6% | 15d | 1961 | +59% | -7% | 9.09 |
| 6% | 7% | 5d | 1961 | +78% | -6% | 12.89 |
| 6% | 7% | 10d | 1961 | +66% | -7% | 9.55 |
| 6% | 7% | 15d | 1961 | +60% | -7% | 8.55 |
| 8% | 4% | 5d | 1961 | +100% | -6% | 16.82 |
| 8% | 4% | 10d | 1961 | +89% | -9% | 9.38 |
| 8% | 4% | 15d | 1961 | +81% | -9% | 9.25 |
| 8% | 5% | 5d | 1961 | +100% | -6% | 16.92 |
| 8% | 5% | 10d | 1961 | +88% | -9% | 9.88 |
| 8% | 5% | 15d | 1961 | +76% | -9% | 8.12 |
| 8% | 6% | 5d | 1961 | +100% | -7% | 15.27 |
| 8% | 6% | 10d | 1961 | +91% | -10% | 8.65 |
| 8% | 6% | 15d | 1961 | +74% | -10% | 7.10 |
| 8% | 7% | 5d | 1961 | +101% | -7% | 13.91 |
| 8% | 7% | 10d | 1961 | +89% | -9% | 9.90 |
| 8% | 7% | 15d | 1961 | +74% | -10% | 7.28 |
| 10% | 4% | 5d | 1961 | +116% | -7% | 16.24 |
| 10% | 4% | 10d | 1961 | +98% | -14% | 6.96 |
| 10% | 4% | 15d | 1961 | +86% | -13% | 6.69 |
| 10% | 5% | 5d | 1961 | +117% | -8% | 15.38 |
| 10% | 5% | 10d | 1961 | +96% | -12% | 8.20 |
| 10% | 5% | 15d | 1961 | +81% | -11% | 7.13 |
| 10% | 6% | 5d | 1961 | +116% | -8% | 13.95 |
| 10% | 6% | 10d | 1961 | +94% | -11% | 8.70 |
| 10% | 6% | 15d | 1961 | +78% | -15% | 5.36 |
| 10% | 7% | 5d | 1961 | +114% | -9% | 12.65 |
| 10% | 7% | 10d | 1961 | +94% | -10% | 9.16 |
| 10% | 7% | 15d | 1961 | +77% | -15% | 5.13 |
| 12% | 4% | 5d | 1961 | +124% | -8% | 16.42 |
| 12% | 4% | 10d | 1961 | +97% | -15% | 6.55 |
| 12% | 4% | 15d | 1961 | +86% | -14% | 6.33 |
| 12% | 5% | 5d | 1961 | +124% | -8% | 14.94 |
| 12% | 5% | 10d | 1961 | +92% | -14% | 6.81 |
| 12% | 5% | 15d | 1961 | +83% | -16% | 5.28 |
| 12% | 6% | 5d | 1961 | +122% | -10% | 12.27 |
| 12% | 6% | 10d | 1961 | +89% | -13% | 6.90 |
| 12% | 6% | 15d | 1961 | +75% | -20% | 3.82 |
| 12% | 7% | 5d | 1961 | +118% | -9% | 12.52 |
| 12% | 7% | 10d | 1961 | +91% | -9% | 9.91 |
| 12% | 7% | 15d | 1961 | +72% | -19% | 3.86 |
| 15% | 4% | 5d | 1961 | +120% | -8% | 15.13 |
| 15% | 4% | 10d | 1961 | +92% | -14% | 6.40 |
| 15% | 4% | 15d | 1961 | +93% | -13% | 7.20 |
| 15% | 5% | 5d | 1961 | +121% | -9% | 13.99 |
| 15% | 5% | 10d | 1961 | +84% | -14% | 5.93 |
| 15% | 5% | 15d | 1961 | +81% | -16% | 5.07 |
| 15% | 6% | 5d | 1961 | +120% | -9% | 12.69 |
| 15% | 6% | 10d | 1961 | +85% | -16% | 5.24 |
| 15% | 6% | 15d | 1961 | +77% | -19% | 4.11 |
| 15% | 7% | 5d | 1961 | +115% | -10% | 11.28 |
| 15% | 7% | 10d | 1961 | +89% | -15% | 5.78 |
| 15% | 7% | 15d | 1961 | +71% | -18% | 3.98 |

**Fragility check (Calmar)**: baseline cell rank = 24 of 60; grid mean Calmar = 9.65, std = 3.81
; baseline z-score = +0.06 -> **plateau-consistent** (neither trigger hit).

Adjacent cells (TP/SL/hold axes, others held at baseline): tp=0.06 (prev): Calmar 8.77 (-11% vs baseline); tp=0.1 (next): Calmar 8.20 (-17% vs baseline); sl=0.04 (prev): Calmar 9.38 (-5% vs baseline); sl=0.06 (next): Calmar 8.65 (-12% vs baseline); hold=5 (prev): Calmar 16.92 (+71% vs baseline); hold=15 (next): Calmar 8.12 (-18% vs baseline)


## 6.2 5MA anchor grid: period x {4,5,6,8,10}, type x {SMA,EMA}, touch x {band,reclaim,intraday}

| Period | Type | Touch | n | CAGR | MDD | Calmar |
|---|---|---|---|---|---|---|
| 4 | SMA | band | 546 | -10% | -44% | -0.23 |
| 4 | SMA | reclaim | 1621 | +67% | -16% | 4.33 |
| 4 | SMA | intraday | 1581 | +64% | -16% | 4.08 |
| 4 | EMA | band | 684 | -12% | -51% | -0.24 |
| 4 | EMA | reclaim | 1631 | +42% | -15% | 2.85 |
| 4 | EMA | intraday | 1625 | +42% | -15% | 2.80 |
| 5 | SMA | band | 415 | -6% | -28% | -0.21 |
| 5 | SMA | reclaim | 1961 | +88% | -9% | 9.88 |
| 5 | SMA | intraday | 1961 | +88% | -9% | 9.88 |
| 5 | EMA | band | 501 | -9% | -40% | -0.22 |
| 5 | EMA | reclaim | 1790 | +64% | -14% | 4.66 |
| 5 | EMA | intraday | 1712 | +62% | -14% | 4.52 |
| 6 | SMA | band | 238 | -4% | -20% | -0.20 |
| 6 | SMA | reclaim | 1916 | +126% | -9% | 13.22 |
| 6 | SMA | intraday | 1115 | +47% | -6% | 7.48 |
| 6 | EMA | band | 348 | -7% | -31% | -0.21 |
| 6 | EMA | reclaim | 1849 | +91% | -10% | 9.47 |
| 6 | EMA | intraday | 1515 | +76% | -9% | 8.90 |
| 8 | SMA | band | 155 | -3% | -14% | -0.18 |
| 8 | SMA | reclaim | 1867 | +173% | -7% | 23.08 |
| 8 | SMA | intraday | 669 | +26% | -8% | 3.34 |
| 8 | EMA | band | 195 | -4% | -18% | -0.19 |
| 8 | EMA | reclaim | 1858 | +117% | -9% | 13.42 |
| 8 | EMA | intraday | 1021 | +47% | -7% | 6.99 |
| 10 | SMA | band | 112 | -3% | -13% | -0.19 |
| 10 | SMA | reclaim | 1843 | +227% | -8% | 28.75 |
| 10 | SMA | intraday | 484 | +16% | -6% | 2.76 |
| 10 | EMA | band | 153 | -3% | -14% | -0.20 |
| 10 | EMA | reclaim | 1837 | +178% | -6% | 28.05 |
| 10 | EMA | intraday | 714 | +34% | -9% | 3.97 |

**Fragility check (Calmar)**: baseline cell rank = 6 of 30; grid mean Calmar = 6.35, std = 8.07
; baseline z-score = +0.44 -> whole-grid check: **plateau-consistent**.


**But the whole-grid z-score pools three touch definitions with very different tradeability (`band`/`reclaim` are not held to a like-for-like standard vs `intraday` -- see caveat below) and its wide overall dispersion swallows a real signal.** Holding touch=intraday and type=SMA fixed (baseline's own combination) and varying only the period -- the one truly like-for-like comparison in this grid -- period=4 (prev): Calmar 4.08 (-59% vs baseline); period=6 (next): Calmar 7.48 (-24% vs baseline). **Verdict: OVERFIT-SUSPECT** (neighbor drop 59%>30%).


**Reading the `band`/`reclaim` columns**: `reclaim` (`close >= MA`) and `band` (`|close-MA|/MA<0.5%`) do not require the day's low to have actually reached the MA. A limit order can only fill at a price the stock actually traded through, so on rows where `reclaim` posts spectacular numbers (period=8-10, Calmar 13-29 vs baseline's 9.88), some fraction of those "fills" are at a price the stock never touched that day -- an even more unrealistic fill assumption than the look-ahead already flagged in Phase 0/4, not a better parameter choice. `band`'s uniformly negative Calmar across every period shows the opposite failure mode: a touch definition tight enough to almost never fire reliably degenerates. **Do not read this table as "switch to period=8-10 reclaim" -- that would be tuning to recover a number this phase should be knocking down, which Hard Rule 2 of the spec forbids.**


## 6.1 Volume-spike threshold grid: absolute x {1.5,1.75,2.0,2.25,2.5,3.0}, z-score (vs trailing 60d volume dist.) x {1.5,2.0,2.5,3.0}sigma

Implemented against the actual production denominator (5-day trailing avg volume, `vol_ma5_prev`), not the 20-day average the spec text names -- see Phase 0 point 1 and the module docstring above. Also restricted to the cached `tech_universe.txt` (805 of 923 listed symbols that have cache files), matching production `CONFIG[tech_only]=True` -- **this grid's 2.0x-absolute cell (n=1,641, CAGR+84%, Calmar 13.79) still does not exactly reproduce Phase 0's baseline (n=1,961, CAGR+88%, Calmar 9.88)**, most likely because `CONFIG[market_filter]` and `CONFIG[foreign_filter]` (TAIEX>20MA / same-day foreign-buy conditions applied at a higher level than the raw `find_signals()` this grid re-derives from) are not replicated. The absolute levels in this section should be read as indicative, not as a faithful re-derivation of the exact baseline mechanism -- unlike §6.2/§6.3, which reuse Phase 0's exact original candidate list and reproduce the baseline cell exactly. The *relative* shape across thresholds (the fragility question this phase actually asks) is still informative since every cell here shares the same simplification.

| Family | Threshold | Raw signals (pre-gate) | n (post-gate) | CAGR | MDD | Calmar |
|---|---|---|---|---|---|---|
| absolute | 1.5 | 25005 | 2027 | +99% | -8% | 12.90 |
| absolute | 1.75 | 23738 | 1845 | +92% | -7% | 13.35 |
| absolute | 2.0 | 21884 | 1641 | +84% | -6% | 13.79 |
| absolute | 2.25 | 19866 | 1430 | +79% | -6% | 13.57 |
| absolute | 2.5 | 17841 | 1223 | +66% | -6% | 11.56 |
| absolute | 3.0 | 14276 | 885 | +52% | -5% | 10.51 |
| zscore | 1.5 | 18424 | 1445 | +82% | -7% | 11.04 |
| zscore | 2.0 | 16627 | 1283 | +74% | -6% | 12.17 |
| zscore | 2.5 | 14897 | 1109 | +66% | -7% | 10.10 |
| zscore | 3.0 | 13280 | 979 | +55% | -6% | 8.90 |

**Fragility check (Calmar, absolute family only -- comparing across families mixes two different statistics)**: baseline cell rank = 1 of 6 of 6; family mean Calmar = 12.61, std = 1.30
; baseline z-score = +0.90.


Nearest-threshold neighbors: thresh=1.75 (prev): Calmar 13.35 (-3% vs baseline); thresh=2.25 (next): Calmar 13.57 (-2% vs baseline). **Verdict: plateau-consistent** (neither trigger hit).
