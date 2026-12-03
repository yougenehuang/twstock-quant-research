# Phase 1: Return Attribution (alpha vs beta)

**rf**: no TW T-bill series available in this codebase; rf = 0 used, per spec §4.1 fallback.

**3-factor note**: full SMB/HML construction needs book-to-market data not present in this codebase (`finmind_stockinfo.parquet` has no equity/book-value field). Per spec §4.1's own fallback clause, this run does the minimal version instead: a size-control regression against the OTC index (^TWOII), reported alongside the TAIEX regression. Documented, not silently skipped, per Hard Rule 4.

## 4.1 Portfolio-level regression

| | vs TAIEX | vs OTC (size-control fallback) |
|---|---|---|
| alpha (daily) | +0.00249 | +0.00253 |
| alpha (annualized) | +87.25% | +89.00% |
| beta | +0.147 | +0.136 |
| t(alpha) | +12.07 | +12.26 |
| t(beta) | +9.13 | +9.00 |
| R^2 | 0.060 | 0.058 |
| residual vol (daily) | 0.0075 | 0.0075 |
| n (days) | 1313 | 1313 |

## 4.2 Ex-ante beta of the candidate pool

Candidate (signal-date) trailing-252d beta median: **0.907**

Market-wide (all universe members, same signal dates) beta median: **0.733**

## 4.3 Beta-bucketed performance

| Quintile | Beta range | n | WR | EV | Avg hold | Profit factor |
|---|---|---|---|---|---|---|
| Q1 | -0.51–0.58 | 393 | 46.3% | +0.84% | 3.2d | 1.95 |
| Q2 | 0.58–0.80 | 392 | 53.8% | +1.24% | 3.6d | 1.73 |
| Q3 | 0.80–1.02 | 392 | 58.7% | +1.41% | 3.0d | 1.45 |
| Q4 | 1.02–1.24 | 392 | 56.1% | +1.41% | 3.1d | 1.66 |
| Q5 | 1.24–2.14 | 392 | 63.0% | +1.89% | 3.0d | 1.51 |

## Interpretation gate

|t(alpha)| = 12.07 ≥ 2 — alpha vs TAIEX is statistically distinguishable from zero at conventional significance.