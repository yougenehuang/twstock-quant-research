# v3-mod Validation & Factor-Conditioning — Summary

**Verdict: NO-GO for the headline number, but not zero. Under settled realistic execution (ma5[j-1] entry, natural fill/no-fill, natural slot reallocation), the strategy settles at ~+15% CAGR / −10% MDD / Calmar 1.57 — a large haircut from the +88%/9.88 headline, still failing the Phase 4 gate (≥3.0). Re-running Phase 1's attribution on that settled series shows a real but much smaller alpha survives (t=4.30, ~+14% annualized, vs the original t=12.07/+87%) — roughly 84% of the original alpha was in the execution you can't get, but not all of it. The Phase 3 5MA-period "spike" fully disappears under settled execution (confirmed artifact of look-ahead, not curve-fitting) — see Addendum. Phase 5 was not run, per the spec's own milestone order (gated on Phases 1/3/4; Phase 4 failed).**

| Phase | Question | Answer | Effect on headline |
|---|---|---|---|
| 0 | Does the baseline reproduce? | Yes, exactly (n=1,961, WR 55.6%, CAGR 87.7%, MDD −9%, Calmar 9.88 — all within 2% tolerance). But 39% of trades exit via an undocumented 4th path (next-day open, not the stated TP/SL/time race), and only 76% of the 1,961 candidates ever held actual portfolio capital. Both resolved by code reading in the Addendum — neither is a bug; both are documented in the original `make_v3mod_report.py`. | None yet — reproduction only. See `phase0_notes.md`, `phase0b_anomalies_variants.md`. |
| 1 | Is it alpha or beta? | **Alpha on the look-ahead series (t=12.07); real but much smaller alpha on the settled series (t=4.30, ~+14% annualized).** Not a leveraged market bet either way (β stays low: 0.147 → 0.080). | Gate **PASS** on both series, but magnitude drops ~84% once execution is settled. See Addendum. |
| 2 | Does it survive regime and concentration? | Yes. EV positive across Bull/Bear/Choppy (Bear is 36.6% of the sample, not thin). Sector concentration is mild (9.8% of days ≥3/6 in one sector); a max-2-per-sector cap slightly *improves* Calmar (9.88→10.36). Bootstrap block-MDD P95 = **−13.1%** vs sample's −9%. | CAGR delta from sector cap: −5pts (83% vs 88%). MDD delta: +1pt (−8% vs −9%). Tail risk is worse than the headline suggests. |
| 3 | Is it a plateau or a spike? | **Resolved by the Addendum: it was a look-ahead artifact.** The original look-ahead grid flagged period=5 as a 59%-above-neighbor spike (OVERFIT-SUSPECT). Re-run under settled execution, the spike vanishes entirely (period=4 Calmar 1.62 vs period=5's 1.57 — a 3% difference, well inside noise) and the grid becomes **plateau-consistent**. Exit grid and volume-threshold grid were already plateaus under the original methodology. | Gate **PASS**, corrected — the whole mechanism is parameter-robust once execution is priced in correctly. |
| 4 | Does it survive realistic fills? | **No.** A real limit order can only reference `ma5[j-1]` (known at prior close), not `ma5[j]` (baseline's look-ahead price). Under that realistic price, only 41% of trades actually get filled (price never reached the limit on the other 59%). On the realistic-fill subset: CAGR +15%, MDD −10%, **Calmar 1.57** — independently corroborated to the decimal twice: once by a pre-existing 2026-06-21 audit, once by this validation's own Phase 0b re-derivation via a different code path. **82.8% of the baseline's total P&L comes from trades that wouldn't have filled.** | Gate **FAIL** (required Calmar ≥3.0, got 1.57). |
| 5 | Do the factors add anything? | **Not run** — gated on Phases 1/3/4, and Phase 4 failed. | N/A |

## Addendum: anomaly resolution, execution-settled re-runs (post-initial-summary follow-up)

**Anomalies resolved (code reading, no new backtest)**: both Phase 0 findings turned out to be pre-existing, documented behavior in the original `make_v3mod_report.py`, not artifacts of this validation. (1) weak_open is explicitly flagged at line 113: `"弱反彈單仍隔日開盤出（不變）"`. (2) WR/EV-over-full-candidate-pool is exactly how the original `evaluate()` (lines 65-72) computes those stats — and line 96 already discloses `"*CAGR 為理想化回測（未計成交率/容量上限），偏樂觀"`, meaning the original author had already flagged the fill-rate caveat Phase 4 later quantified. Full detail in `phase0b_anomalies_variants.md`.

**Execution variants, settled**: isolating the look-ahead PRICE effect alone (100% fill at `ma5[j-1]`, no adverse selection) actually *improves* CAGR to +143% — a cheaper entry mechanically pays off better if you could always get it. The entire collapse to +15% happens only once fill probability is priced in. This is adverse selection in its cleanest form: you only get filled when the setup is already failing. Strong-only trades (the actual +8/-5/10-day mechanism) fail the Phase 4 gate on their own (Calmar 2.31) — weak_open isn't hiding the failure. Natural slot reallocation vs. leaving freed capital idle changes Calmar by only +0.32 — substitution isn't doing much work either.

**Settled baseline vs. TAIEX buy-and-hold, same window**: TAIEX (+23% CAGR, −32% MDD) beats the settled strategy (+15% CAGR, −10% MDD) on raw return, but the strategy's Calmar (1.57) still beats TAIEX's (~0.72) — this reads as a downside-protection strategy, not a CAGR strategy. The re-run Phase 1 attribution confirms this precisely: alpha survives execution (t=4.30) but at ~16% of its original magnitude (+14% vs +87% annualized) — most, not all, of the original alpha was in unfillable trades. Full detail in `phase1b_settled_attribution.md`, `phase3b_ma_grid_settled.md`.

## What this means in plain terms

The headline "+88% CAGR, Calmar 9.88" describes a portfolio that mostly buys stocks at prices they never actually traded at. The strategy's *selection logic* is sound — it identifies real alpha (Phase 1), the exit mechanics are robust to parameter choice (Phase 3's exit/volume grids), and it isn't secretly a beta bet or a sector-concentration accident (Phase 2). But the specific execution assumption — a limit order fills at the exact 5MA level essentially every time — is false for 59% of trades, and those unfillable trades are exactly the ones generating most of the return (the ones that "fill" at the look-ahead price are disproportionately the ones price never actually retraced to, i.e. the ones that were about to run away upward). This is adverse selection in its textbook form: the trades you can actually get are systematically the worse half.

**A realistic implementation of this exact strategy should expect roughly CAGR +15% and Calmar ~1.6, not +88%/9.88** — and even that number carries the tail-risk caveat from Phase 2 (block-bootstrap MDD P95 of −13% to −14%, not the sample's −9%) and the Phase 3 caveat that the 5-day MA choice specifically may be overfit.

## What would need to be true to revisit this

1. A live paper-trading run measuring the *actual* fill rate against a real limit order at `ma5[j-1]` — if it comes in meaningfully above ~41%, the Phase 4 verdict should be revisited with real data instead of a historical replay assumption.
2. Re-running the Phase 3 5MA-anchor grid with a wider period range and out-of-sample split, to see whether period=5's edge is genuinely a local optimum or an artifact of this particular 2021–2026 sample.
3. If either of the above changes the picture, Phase 5 (GP/A conditioning, accrual exclusion, short×ownership interaction) becomes worth running — it was designed but never executed here.

## Deferred, not run (documented, not silently dropped)

- **§5.3 splits** (券資比, 千張大戶%, 當沖比): this codebase only caches current snapshots of these series, not history. Building them needs a genuine new data-acquisition step (TWSE bulk daily pulls across ~1,300 trading days) — see `phase2_splits.md`.
- **Phase 6** (short-side mirror): optional/diagnostic per spec, not run given Phase 4 already answers the "is this the setup or the tape" question in the negative direction (the fill-realism problem is a setup/mechanism issue, not a regime issue).
- **3-factor SMB/HML** (Phase 1): full construction needs book-to-market data not present in this codebase; ran the spec's own fallback (OTC-index size control) instead — see `phase1_attribution.md`.

## Deliverables produced

```
v3_validation/reports/
├── summary.md                    (this file)
├── phase0_notes.md               reproduction + 4 documented deviations from spec text
├── trades_baseline.csv           1,961 rows, all spec columns + filled/slot_id
├── daily_portfolio_returns.csv   1,313 trading days
├── phase1_attribution.md         alpha/beta regression, ex-ante beta quintiles
├── phase2_regime.md              regime + vol-tercile split
├── phase2_concentration.md       sector audit + 2-per-sector counterfactual
├── phase2_splits.md              mktcap decile + vol-multiple bucket (partial; 3 splits deferred)
├── phase2_bootstrap.md           naive + block bootstrap CIs
├── phase3_sensitivity.md         3 grids (look-ahead pricing), fragility flags, neighbor-cell analysis
├── phase4_fill_realism.md        scenarios A-D, fill rate by decile, P&L attribution
├── phase0b_anomalies_variants.md anomaly resolution + execution variants, settled baseline
├── settled_daily_returns.csv     daily returns, settled (realistic) execution series
├── settled_trades.csv            trade log, settled (realistic) execution series
├── phase1b_settled_attribution.md alpha/beta regression re-run on the settled series
└── phase3b_ma_grid_settled.md    5MA anchor grid re-run under settled execution (period x type, 10 cells)
```

`factor_gpa.md` and `phase5_conditioning.md` were not produced (Phase 5 not run). `phase6_short_mirror.md` was not produced (optional, not run).
