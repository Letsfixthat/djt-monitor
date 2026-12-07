# BTC15 calibration backtest

Coinbase 1-min data, 48 days, 4464 windows, 41,262 out-of-sample predictions (walk-forward: train 14 days, test the next day).

Target and outcome use Coinbase as a stand-in for the CF Benchmarks index.

**Volatility mix chosen from the data:** past hour 100%, past day 0%, past week 0% (picked on the first 14 days only; log loss by mix: 100%/0%/0% 0.4973, 80%/20%/0% 0.4974, 60%/30%/10% 0.4985, 50%/30%/20% 0.4996, 40%/40%/20% 0.5007, 30%/40%/30% 0.5023).

| Model | Log loss (lower = better) | Brier | vs coin flip |
|---|---|---|---|
| Fair value, no fitting | 0.4812 | 0.1616 | 30.6% better |
| Fair value, calibrated | 0.4813 | 0.1617 | 30.6% better |
| Calibrated + hour/day/week trend | 0.4833 | 0.1625 | 30.3% better |
| Calibrated + classic chart signals | 0.4837 | 0.1627 | 30.2% better |
| Calibrated + trend + chart signals (all in the %) | 0.4813 | 0.1617 | 30.6% better |

**Saved model: Calibrated + trend + chart signals (all in the %)** - trend and chart signals are always weighted into the % (SIGNALS_IN_ODDS=1). On test days they made no measurable difference to accuracy (log loss 0.4813 vs 0.4813 for price & time alone, better on 22/34 test days).

## Do the trend and classic signals help?

Each signal added on its own to the calibrated model and tested on days it wasn't trained on. 'Weight' is fitted on the last 14 days: positive means the classic reading worked, negative means the opposite worked, near zero means no effect.

'Helps' needs a better log loss, better on most test days, and a t-stat of 2.5+ across days (a strict bar because 10 signals are tested at once and some will look good by luck).

| Signal | Classic reading | Active | Weight | Better on test days | Log loss change | t | Verdict |
|---|---|---|---|---|---|---|---|
| Past-hour trend | the move keeps going | 58% | -0.045 | 18/34 | -0.0001 | +0.3 | no measurable effect |
| Past-day trend | the move keeps going | 62% | -0.042 | 16/34 | +0.0008 | -1.4 | no measurable effect |
| Past-week trend | the move keeps going | 66% | -0.050 | 14/34 | +0.0012 | -2.0 | no measurable effect |
| EMA 9/21 crossover (5-min) | fast above slow = bullish | 6% | -0.196 | 14/34 | +0.0005 | -1.1 | no measurable effect |
| MACD 12/26/9 (15-min) | histogram above zero = bullish | 13% | -0.128 | 16/34 | +0.0004 | -1.7 | no measurable effect |
| RSI 14 (15-min) | under 30 oversold = bullish, over 70 overbought = bearish | 9% | -0.063 | 10/34 | +0.0010 | -2.0 | no measurable effect |
| Bollinger Bands 20/2 (15-min) | below lower band = bullish, above upper = bearish | 12% | +0.340 | 20/34 | -0.0000 | +0.0 | no measurable effect |
| 50/200 golden/death cross (1-hour) | golden = bullish, death = bearish | 100% | +0.023 | 9/34 | +0.0006 | -2.1 | no measurable effect |
| Head & shoulders (15-min) | inverse H&S breakout = bullish, H&S breakdown = bearish | 6% | +0.080 | 16/34 | +0.0003 | -1.2 | no measurable effect |
| Bull/bear flag (15-min) | breakout continues the pole's direction | 2% | -0.230 | 13/34 | +0.0003 | -1.4 | no measurable effect |

## How much trend + signals move the % (10 to 4 min left)

Their weights are pulled toward zero as hard as the test days call for: noise gets little say, real effects keep theirs (pull strength chosen: 50000; log loss by strength: 5 0.4849, 50 0.4839, 500 0.4824, 5000 0.4814, 50000 0.4813).

Compared with price & time alone, they moved the % by 0.2 points on average (under 0.4 points 90% of the time). Trend part: 0.1 pts, chart-signal part: 0.0 pts.

| Input | Weight in the % | Typical shift when active |
|---|---|---|
| Past-hour trend | -0.010 | 0.2 pts |
| Past-day trend | -0.002 | 0.0 pts |
| Past-week trend | -0.005 | 0.1 pts |
| EMA 9/21 crossover (5-min) | -0.001 | 0.0 pts |
| MACD 12/26/9 (15-min) | +0.000 | 0.0 pts |
| RSI 14 (15-min) | +0.000 | 0.0 pts |
| Bollinger Bands 20/2 (15-min) | +0.003 | 0.0 pts |
| 50/200 golden/death cross (1-hour) | -0.001 | 0.0 pts |
| Head & shoulders (15-min) | +0.001 | 0.0 pts |
| Bull/bear flag (15-min) | -0.000 | 0.0 pts |

## Reliability (does 70% mean 70%?)

| Predicted | Count | Avg predicted | Actually happened |
|---|---|---|---|
| 0%-10% | 5,631 | 3.2% | 3.3% |
| 10%-20% | 3,345 | 15.1% | 15.0% |
| 20%-30% | 3,976 | 25.1% | 24.1% |
| 30%-40% | 4,830 | 35.2% | 35.7% |
| 40%-50% | 4,989 | 45.0% | 45.4% |
| 50%-60% | 4,740 | 54.9% | 55.9% |
| 60%-70% | 3,911 | 64.9% | 66.6% |
| 70%-80% | 2,994 | 74.8% | 76.1% |
| 80%-90% | 2,519 | 84.9% | 85.9% |
| 90%-100% | 4,327 | 96.8% | 96.6% |

## Leaning alerts (10 to 4 min left)

First moment in each window that the side BTC is on reaches the threshold.

| Alert when a side reaches | Alerts per day | Model said | Actually won |
|---|---|---|---|
| 60% | 92.9 | 73.9% | 74.1% |
| 65% | 90.9 | 76.6% | 77.5% |
| 70% | 86.0 | 79.8% | 80.4% |
| 75% | 79.1 | 83.1% | 84.7% |
| 80% | 71.0 | 86.7% | 87.6% |
| 85% | 60.8 | 90.3% | 90.2% |
| 90% | 49.1 | 93.7% | 93.5% |

### When a signal agrees with the alert, does it win more? (alerts at 75%)

If a signal mattered beyond what the model already counts, 'won' would beat 'model said' when it agrees and fall short when it disagrees.

| Signal | Agrees: alerts / model said / won | Disagrees: alerts / model said / won |
|---|---|---|
| Past-hour trend | 1113 / 84.6% / 85.0% | 439 / 81.5% / 87.7% |
| Past-day trend | 944 / 83.5% / 83.5% | 708 / 82.7% / 86.7% |
| Past-week trend | 1026 / 83.1% / 84.4% | 777 / 83.3% / 85.6% |
| EMA 9/21 crossover (5-min) | 76 / 82.7% / 78.9% | 65 / 82.0% / 86.2% |
| MACD 12/26/9 (15-min) | 167 / 82.6% / 85.6% | 165 / 82.5% / 85.5% |
| RSI 14 (15-min) | 116 / 83.6% / 89.7% | 131 / 84.4% / 82.4% |
| Bollinger Bands 20/2 (15-min) | 159 / 82.7% / 91.2% | 169 / 85.5% / 84.0% |
| 50/200 golden/death cross (1-hour) | 1439 / 83.0% / 84.9% | 1252 / 83.3% / 84.4% |
| Head & shoulders (15-min) | 81 / 82.1% / 80.2% | 89 / 83.3% / 83.1% |
| Bull/bear flag (15-min) | 21 / 83.9% / 81.0% | 19 / 85.3% / 89.5% |

Under ~100 alerts in a cell, differences of a few points are noise.

The daily 50/200 golden/death cross isn't tested here: it flips only a few times a year, so 45 days can't measure it. Alerts show it for context.

Winning often is not the same as profiting: a side with an 80% chance costs about 80c. Run `edge` to see what buying these alerts at real contract prices would have returned.
