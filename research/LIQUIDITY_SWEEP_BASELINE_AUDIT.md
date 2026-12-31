# AURUM liquidity-sweep candidate — baseline audit

**Decision: REJECT as an active signal strategy. Keep research-only.**

Instrument: XAU/USD  
Data: Dukascopy historical M15 bid/ask, H1 bid, H4 bid candles  
Bars: 88,002 M15; 26,112 H1; 6,536 H4  
Matched bid/ask M15 closes: 88,001  
Median observed close spread proxy: 0.577 price units

## Candidate rules

- H4 direction: EMA50 versus EMA200, using only completed H4 candles.
- H1 confluence: sweep extreme within 0.5 × M15 ATR(14) of the prior 24 completed H1-bar extreme.
- M15 trigger: breach and close back across the prior 12 M15-bar extreme, with a reversal candle body.
- Entry: next M15 open.
- Stop: 0.15 × ATR(14) beyond the sweep extreme.
- Target: fixed 2.5R.
- Session: 08:00–17:00 London or New York local clock.
- One open position at a time; stop-first if stop and target are both touched in one M15 candle.
- Costs: median close spread proxy plus 0.05 price units slippage per side.

## Reproduced results at 0.05 slippage per side

| Period | Trades | Win rate | Profit factor | Expectancy | Max drawdown |
|---|---:|---:|---:|---:|---:|
| 2024–2026 | 319 | 27.27% | 0.772 | -0.193R | 36.28% |
| 2024–2025 development | 225 | 25.33% | 0.670 | -0.2957R | 36.28% |
| 2026 provisional holdout | 94 | 31.91% | 1.072 | +0.0529R | 8.89% |

The aggregate sample is unprofitable. The development period is clearly unprofitable. The small positive 2026 result is not enough to validate the candidate and is not an untouched holdout because strategy design was informed by the full historical context.

## Slippage sensitivity

| Slippage per side | All-sample PF | All-sample expectancy | All-sample max DD | 2026 PF | 2026 expectancy |
|---:|---:|---:|---:|---:|---:|
| 0.00 | 0.795 | -0.1701R | 34.67% | 1.088 | +0.0639R |
| 0.05 | 0.772 | -0.1930R | 36.28% | 1.072 | +0.0529R |
| 0.10 | 0.751 | -0.2159R | 37.84% | 1.057 | +0.0419R |
| 0.20 | 0.709 | -0.2616R | 41.18% | 1.026 | +0.0199R |

## Decision and limitations

Do **not** connect this candidate to live or paper signal delivery as an approved strategy. It may be retained as a benchmark for future research, but it does not meet the objective of a robust, positive-expectancy system.

The test uses a constant median spread proxy, assumed rather than broker-calibrated slippage, and excludes financing, swap, partial fills, latency and market impact. Dukascopy prices are not Exness execution prices. The illustrative equity curve assumes 0.5% risk per trade and is not broker lot sizing.

Reproduction command used:
`python liquidity_sweep_backtest.py --data data --output reports/reproduced.json --slippage 0.05`

Source data and the runnable research script are retained in the downloaded historical research artifact. This report records the reproducible baseline result; it does not claim live validation.
