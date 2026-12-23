# Taiwan Equity Quant Research

I built a Taiwan stock strategy that backtested at about 88% a year. I didn't trust the number, so I audited it. With orders that could really have filled, it earned about 15 to 16% a year, and I shut it down under rules I wrote before the final audit.

**中文摘要：** 這個台股策略的初版回測年化報酬約 88%。我逐項稽核後找到四個重大問題，換成實際可成交的條件後，年化報酬降到約 15% 至 16%，最後依事先寫好的規則停用。

![Growth of 1 from January 2021 to June 2026: the original backtest reaches 31.7x, the version with realistic fills reaches 2.3x](docs/equity_curve.png)

## Results

| | CAGR | Max drawdown | CAGR / drawdown |
|---|---|---|---|
| Original backtest | 88% | 9% | 9.88 |
| Realistic fills | 15% | 10% | 1.57 |
| Realistic fills, true daily mark-to-market | 16% | 12% | 1.37 |
| TAIEX buy and hold, same period | 23% | 32% | 0.73 |

The bar to continue was a CAGR / drawdown ratio of 3.0. The strategy missed it, and it also returned less than simply holding the index.

## The strategy

Buy a stock after a volume spike, when it pulls back to its 5-day moving average. The backtest produced 1,961 trades in 709 stocks between 2021 and 2026. About 73% of those trades were in electronics and semiconductor sectors, including 313 trades in 106 semiconductor stocks.

## The four problems

1. **Look-ahead price.** Entries used the same day's 5-day average, which isn't known until the close.
2. **Unrealistic fills.** The backtest assumed every order filled. A limit order at the prior day's average filled on only 41% of trades, and 82.8% of the original profit came from trades that would not have filled.
3. **Smoothed returns.** Daily returns were spread evenly over each holding period instead of using real closing prices, which understated risk.
4. **Unadjusted prices.** Prices were not adjusted for dividends, so ex-dividend days showed false losses. The size of this effect is still unknown, so treat every figure here as approximate.

As the entry, fill and return problems were corrected, the t-statistic on alpha fell from 12.07 to 4.30 to 2.41. The fourth problem triggered the stop rule in [`audit/verdict_rule.md`](audit/verdict_rule.md).

## How I checked it

- Rewrote the portfolio engine independently. The two versions agree to 5.55e-16 on every day of the test period.
- Tested both engines on 10 cases worked out by hand. All 10 pass.
- Compared several ways of placing the order. None cleared the bar.

## What I took from it

- Check whether orders can fill before studying the signal.
- Write the stop rule before seeing the result.
- Adjust prices for dividends before the first backtest, not after the last one.

## What's in this repo

| Path | Contents |
|---|---|
| [`audit/`](audit) | Independent engine, test cases, stop rule and [final verdict](audit/FINAL_VERDICT.md) (Chinese) |
| [`v3_validation/src/`](v3_validation/src) | Validation code and the mark-to-market engine |
| [`v3_validation/reports/`](v3_validation/reports) | Reports, trade lists and daily returns. Start with [`summary_v2.md`](v3_validation/reports/summary_v2.md) |
| [`scripts/plot_equity.py`](scripts/plot_equity.py) | Rebuilds the chart above |

**Not included:** the price database, data download, signal scanner and the Telegram bot used for paper trading are private. The validation scripts need that database, but the tests and the chart run without it.

```bash
pip install -r requirements.txt
python audit/test_mtm_synthetic.py
python scripts/plot_equity.py
```

## Next

- A dividend-adjusted price layer
- A cross-sectional factor model that ranks stocks, using price patterns as inputs instead of triggers

Research and paper trading only. Not investment advice.
