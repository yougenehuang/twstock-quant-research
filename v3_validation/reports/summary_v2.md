# v3-mod Execution Resolution — Summary v2

**Supersedes `summary.md`.** That run adopted the resting-limit execution model (E0) early and let Phases 1b/3b inherit an unverified return series — the same shape of mistake as the original `ma5[j]` look-ahead problem it was trying to fix. This run tested E0 against three alternative execution models with no early adoption, and separately found and fixed a second, more basic bug: **the daily return series feeding every regression in this project was never true daily mark-to-market.**

| Question | Answer |
|---|---|
| Was the settled return series correctly constructed? | **No.** Every prior daily series (Phase 0's baseline, Phase 0b's "settled" series) used a smoothed constant per-position daily rate, not real close-to-close marks — confirmed as the cause of Phase 1b's implausible beta (0.080). Rebuilt using true MTM; a first rebuild attempt had its own bug (missing the cost/slippage adjustment, inflating CAGR to +190%), caught by a per-trade compounding unit test before being trusted. `phase1_attribution.md` and `phase1b_settled_attribution.md` are both void. |
| Which execution model wins, and by how much? | **E0 (resting limit)**, and not close. Calmar: E0 1.37, E3 (limit+fallback) 0.37, E1/E2 (close-based entry) −0.2 to −0.3 across every band/penalty tested. Buying at or above the 5MA at the close is a substantially worse selection than getting a pullback discount via a resting limit. |
| Does the adverse-selection thesis hold (E3 vs E0)? | **No — refuted, cleanly.** E3 forces exactly the trades E0 misses, at a worse price. It does not beat E0 (0.37 vs 1.37). The fallback-only subset has EV −0.88%, WR 16.8%: the trades a resting limit misses were not secretly good: they were the worse half of the candidate pool all along. |
| Does any variant clear Calmar 3.0? | **No.** Best is E0 at 1.37. **Gate B fails.** |
| Does the MA period matter once fill rate is constant? | Partially, and it doesn't change the conclusion. Rank correlation of Calmar between IS (2021-2023) and OOS (2024-present) is +0.745 — cell rankings do persist, so period isn't pure noise. But no cell clears 3.0 reliably across both windows, and per spec §3.3, a faster MA's apparent edge is consistent with "sits closer to price, fills more often" — exactly what E1/E2 tested directly and found *worse*, not better, than E0. Incumbent period=5 SMA is not displaced. |
| Does alpha survive on a verified series? | **Yes, marginally.** t(α) = 2.41 vs TAIEX (gate: ≥2), annualized ≈ +13.4%, β = 0.166. A real, small, statistically-just-significant edge remains after every correction in this and the prior spec — but Gate B already stops the strategy from proceeding regardless. |

## Gate summary

| Gate | Threshold | Result |
|---|---|---|
| A | Return series is true daily mark-to-market | **PASS** (after rebuild — see `phaseA_return_series_audit.md`) |
| B | Best execution variant clears Calmar ≥ 3.0 | **FAIL** (best = E0, 1.37) |
| C | IS/OOS cell rankings correlate | **PASS** (Spearman +0.745) |
| D | Alpha t-stat ≥ 2 on the verified series | **PASS** (t = 2.41) |

**Overall: NO-GO.** Per spec §6, Gate B failing alone is sufficient to stop the strategy from proceeding to live capital, independent of C and D passing. Phase 5 (GP/A conditioning, accrual exclusion, short×ownership) remains gated behind all four and does not run.

## What actually survived four rounds of scrutiny

Across this spec and the prior one, the following turned out to be real, not artifacts:
- **A genuine, small, statistically real alpha** (t=2.41, ~13% annualized) exists even after every correction found so far — look-ahead price, unrealistic fill assumption, and now the MTM-series bug.
- **The core mechanism is parameter-robust.** Exit grid, volume-threshold grid, and (with the caveat above) the MA-period grid are all reasonable plateaus, not curve-fit spikes, once priced correctly.
- **The adverse-selection thesis about *why* the headline number was inflated is confirmed**, and confirmed a second way in this spec: E3's fallback-only subset independently shows the missed trades were bad (not merely unlucky), corroborating Phase 0b's earlier price-decomposition finding from a completely different angle.

## What turned out to be wrong or overstated in the prior run

- **Beta was measured on a broken series** (0.080, mechanically implausible) — the true-MTM figure is 0.166, still below the naive 0.35-0.42 back-of-envelope estimate but directionally corrected and now defensible given the candidate pool's actual ex-ante beta profile.
- **MDD was understated everywhere.** True-MTM E0: −11.9% (vs the smoothed series's −10%). Block bootstrap P95 on the verified E0 series: **−20.1%**, materially worse than the prior (already-revised-down-once) figure of −13.1%.
- **Sector concentration risk was overstated as a positive finding.** On E0's true deployment (~34%), only 4.1% of days show ≥3-of-6 slots in one sector (down from the prior estimate of 9.8%, itself computed on the look-ahead series), and the max-2-per-sector cap now slightly *hurts* Calmar (1.37→1.21) rather than helping — there just isn't enough concentration at this deployment level for the cap to matter.
- **The "downside protection strategy" framing from the prior summary doesn't fully hold up.** With E0's own regime split now computed on the corrected series: EV is thin and inconsistent across Bull (+0.52%)/Bear (+1.06%)/Choppy (+0.18%) — not the clean defensive pattern the smoothed-series numbers suggested.

## Deliverables produced (this spec)

```
v3_validation/reports/
├── summary_v2.md                          (this file)
├── phaseA_return_series_audit.md          MTM diagnosis + rebuild, old vs new comparison
├── phaseB_execution_variants.md           E0-E3, band/slippage sweeps, fallback subset
├── phaseC_ma_grid_constant_fill.md        10 cells x IS/OOS, rank correlation
├── phaseD_attribution_regime_settled.md   attribution, regime, concentration, bootstrap on E0
├── settled_daily_returns.csv              corrected E0 series (was smoothed; now true MTM)
├── daily_portfolio_returns.csv            corrected look-ahead baseline series (also was smoothed)
├── *_smoothed_DEPRECATED.csv              the old broken series, kept for the side-by-side
├── execution_daily_returns_{E0,E1,E2,E3}.csv  per variant, true MTM
├── execution_trades_{E0,E1,E2,E3}.csv     per variant
├── figures_phaseC_ma_grid.csv             full/IS/OOS grid, all 10 cells
└── mtm_engine.py (src/)                   shared true-MTM simulator, verified via unit test
```

## Void / superseded from the prior run

- `phase1_attribution.md` — void (smoothed series; original look-ahead price)
- `phase1b_settled_attribution.md` — void (smoothed series)
- `phase3b_ma_grid_settled.md` — superseded by `phaseC_ma_grid_constant_fill.md` (smoothed series; no IS/OOS split)
- `phase0b_anomalies_variants.md` — the anomaly resolution (weak_open, WR/EV population convention) and the E0-vs-100%-fill-at-ma5[j-1] decomposition still stand (those didn't depend on daily-series construction); the settled-baseline CAGR/MDD/Calmar figures it reports are superseded by this spec's Phase A/B numbers
- `summary.md` — superseded by this file
