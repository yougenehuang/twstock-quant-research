# twstock: Taiwan Equity Quant Research

A Python research system for building, backtesting and auditing systematic trading strategies on the full Taiwan stock market (TWSE and TPEx). Research and paper trading only.

## Highlights

- End-to-end pipeline: market data ingestion, signal generation, backtesting, attribution and paper trading (Fubon Neo API, Telegram signal bot)
- Built a true mark-to-market portfolio simulator (`v3_validation/src/mtm_engine.py`) and verified it against an independent rewrite (`audit/mtm_engine_ref.py`): max difference 5.55e-16 across full history, 10 of 10 hand-computed test cases pass
- Ran a pre-registered, multi-gate validation and killed the flagship strategy when it failed

## Tech Stack

Python, pandas, NumPy, SQLite, Fubon Neo API, Telegram Bot API, macOS launchd

## Case Study: v3-mod (Volume Spike, Pullback to 5MA)

**Setup.** Buy stocks that print a volume spike, then pull back to the 5-day moving average. Full-market universe.

**Initial backtest.** 1,961 trades, 55.6% win rate, about 88% CAGR, about 9% max drawdown.

**What the audit found.** Pass/fail gates were written before testing (`audit/verdict_rule.md`), then each assumption was checked:

1. **Look-ahead bias in entry price.** Entries used the same-day 5MA. A realistic limit order at the prior day's 5MA filled on only 41% of trades, and 82.8% of the original profit came from trades that could not have filled. Realistic CAGR fell to about 15%.
2. **Smoothed return series.** Daily returns used a constant per-position rate instead of true close-to-close marking. With a verified mark-to-market engine, Calmar came in at 1.37, failing the 3.0 gate.
3. **Alpha decay.** The alpha t-stat fell from 12.07 to 4.30 to 2.41 as each correction was applied.
4. **Unadjusted prices.** Prices were not adjusted for dividends, so ex-dividend days booked phantom losses. This fourth material bug triggered the pre-committed kill rule.

**Verdict: Killed.** The strategy did not survive realistic execution and data checks.

**Lessons**
- Fill realism matters more than signal quality
- Write stop rules before seeing results
- Verify the engine independently before trusting any metric

## Repository Layout

| Path | Contents |
|---|---|
| `v3_validation/src/` | Validation phases (reproduce, attribution, regime, sensitivity, fill realism, execution variants) and the MTM engine |
| `v3_validation/reports/` | Phase reports, `summary.md`, `summary_v2.md`, trade and return CSVs |
| `audit/` | Independent engine rewrite, synthetic test suite, pre-registered kill rule, final verdict |

Some reports are written in Traditional Chinese.

## Run the Tests

```bash
pip install -r requirements.txt
python audit/test_mtm_synthetic.py
```

The validation phase scripts need the private price database, which is not included.

## Current Work

- Moving from pattern-based triggers to a cross-sectional factor model, with patterns and indicators as features
- Building a dividend-adjusted price layer and a cross-sectional research harness

## Disclaimer

Research and paper trading only. Not investment advice.
