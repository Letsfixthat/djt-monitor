# BTC15 calibration backtest

Coinbase 1-min data, 47 days, 4464 windows, 41,041 out-of-sample predictions (walk-forward: train 14 days, test the next day).

Target and outcome use Coinbase as a stand-in for the CF Benchmarks index.

**Volatility mix chosen from the data:** past hour 100%, past day 0%, past week 0% (picked on the first 14 days only; log loss by mix: 100%/0%/0% 0.4834, 80%/20%/0% 0.4854, 60%/30%/10% 0.4894, 50%/30%/20% 0.4925, 40%/40%/20% 0.4941, 30%/40%/30% 0.4973).

| Model | Log loss (lower = better) | Brier | vs coin flip |
|---|---|---|---|
| Fair value, no fitting | 0.4868 | 0.1640 | 29.8% better |
| Fair value, calibrated | 0.4868 | 0.1640 | 29.8% better |
| Calibrated + hour/day/week trend | 0.4890 | 0.1649 | 29.5% better |
| Calibrated + classic chart signals | 0.4886 | 0.1647 | 29.5% better |
| Calibrated + trend + chart signals (all in the %) | 0.4869 | 0.1640 | 29.8% better |

**Saved model: Calibrated + trend + chart signals (all in the %)** - trend and chart signals are always weighted into the % (SIGNALS_IN_ODDS=1). On test days they made no measurable difference to accuracy (log loss 0.4869 vs 0.4868 for price & time alone, better on 19/33 test days).

## Do the trend and classic signals help?

Each signal added on its own to the calibrated model and tested on days it wasn't trained on. 'Weight' is fitted on the last 14 days: positive means the classic reading worked, negative means the opposite worked, near zero means no effect.

'Helps' needs a better log loss, better on most test days, and a t-stat of 2.5+ across days (a strict bar because 10 signals are tested at once and some will look good by luck).

| Signal | Classic reading | Active | Weight | Better on test days | Log loss change | t | Verdict |
|---|---|---|---|---|---|---|---|
| Past-hour trend | the move keeps going | 58% | -0.025 | 16/33 | +0.0001 | -0.2 | no measurable effect |
| Past-day trend | the move keeps going | 62% | +0.064 | 15/33 | +0.0009 | -1.5 | no measurable effect |
| Past-week trend | the move keeps going | 75% | +0.066 | 15/33 | +0.0010 | -1.8 | no measurable effect |
| EMA 9/21 crossover (5-min) | fast above slow = bullish | 6% | +0.034 | 13/33 | +0.0005 | -1.3 | no measurable effect |
| MACD 12/26/9 (15-min) | histogram above zero = bullish | 13% | -0.043 | 15/33 | +0.0004 | -1.6 | no measurable effect |
| RSI 14 (15-min) | under 30 oversold = bullish, over 70 overbought = bearish | 10% | +0.204 | 11/33 | +0.0008 | -1.4 | no measurable effect |
| Bollinger Bands 20/2 (15-min) | below lower band = bullish, above upper = bearish | 12% | +0.250 | 21/33 | -0.0001 | +0.3 | no measurable effect |
| 50/200 golden/death cross (1-hour) | golden = bullish, death = bearish | 100% | +0.093 | 13/33 | +0.0003 | -1.0 | no measurable effect |
| Head & shoulders (15-min) | inverse H&S breakout = bullish, H&S breakdown = bearish | 8% | -0.083 | 12/33 | +0.0002 | -1.0 | no measurable effect |
| Bull/bear flag (15-min) | breakout continues the pole's direction | 2% | -0.234 | 14/33 | +0.0002 | -1.1 | no measurable effect |

## How much trend + signals move the % (10 to 4 min left)

Their weights are pulled toward zero as hard as the test days call for: noise gets little say, real effects keep theirs (pull strength chosen: 50000; log loss by strength: 5 0.4900, 50 0.4892, 500 0.4879, 5000 0.4870, 50000 0.4869).

Compared with price & time alone, they moved the % by 0.2 points on average (under 0.4 points 90% of the time). Trend part: 0.1 pts, chart-signal part: 0.1 pts.

| Input | Weight in the % | Typical shift when active |
|---|---|---|
| Past-hour trend | -0.010 | 0.2 pts |
| Past-day trend | +0.000 | 0.0 pts |
| Past-week trend | +0.002 | 0.0 pts |
| EMA 9/21 crossover (5-min) | -0.001 | 0.0 pts |
| MACD 12/26/9 (15-min) | -0.000 | 0.0 pts |
| RSI 14 (15-min) | +0.004 | 0.1 pts |
| Bollinger Bands 20/2 (15-min) | +0.004 | 0.1 pts |
| 50/200 golden/death cross (1-hour) | +0.008 | 0.1 pts |
| Head & shoulders (15-min) | -0.000 | 0.0 pts |
| Bull/bear flag (15-min) | -0.000 | 0.0 pts |

## Reliability (does 70% mean 70%?)

| Predicted | Count | Avg predicted | Actually happened |
|---|---|---|---|
| 0%-10% | 5,375 | 3.2% | 3.5% |
| 10%-20% | 3,212 | 15.2% | 15.6% |
| 20%-30% | 3,936 | 25.2% | 24.8% |
| 30%-40% | 4,886 | 35.2% | 35.3% |
| 40%-50% | 5,037 | 45.0% | 45.9% |
| 50%-60% | 4,838 | 54.8% | 55.6% |
| 60%-70% | 3,892 | 64.9% | 65.8% |
| 70%-80% | 3,030 | 74.8% | 75.2% |
| 80%-90% | 2,480 | 84.9% | 86.1% |
| 90%-100% | 4,355 | 96.8% | 96.9% |

## Leaning alerts (10 to 4 min left)

First moment in each window that the side BTC is on reaches the threshold.

| Alert when a side reaches | Alerts per day | Model said | Actually won |
|---|---|---|---|
| 60% | 95.2 | 73.8% | 73.5% |
| 65% | 93.3 | 76.5% | 77.2% |
| 70% | 88.5 | 79.7% | 80.0% |
| 75% | 81.2 | 83.1% | 84.0% |
| 80% | 72.1 | 86.8% | 87.4% |
| 85% | 61.5 | 90.3% | 90.2% |
| 90% | 49.7 | 93.8% | 93.5% |

### When a signal agrees with the alert, does it win more? (alerts at 75%)

If a signal mattered beyond what the model already counts, 'won' would beat 'model said' when it agrees and fall short when it disagrees.

| Signal | Agrees: alerts / model said / won | Disagrees: alerts / model said / won |
|---|---|---|
| Past-hour trend | 1117 / 84.7% / 84.2% | 437 / 81.4% / 87.2% |
| Past-day trend | 969 / 83.3% / 82.9% | 688 / 82.8% / 87.2% |
| Past-week trend | 1131 / 83.0% / 84.6% | 893 / 83.3% / 84.2% |
| EMA 9/21 crossover (5-min) | 86 / 83.0% / 73.3% | 69 / 82.0% / 82.6% |
| MACD 12/26/9 (15-min) | 173 / 82.7% / 81.5% | 163 / 82.5% / 83.4% |
| RSI 14 (15-min) | 137 / 83.1% / 91.2% | 139 / 84.0% / 79.1% |
| Bollinger Bands 20/2 (15-min) | 163 / 82.7% / 90.2% | 170 / 85.1% / 81.8% |
| 50/200 golden/death cross (1-hour) | 1433 / 83.0% / 84.6% | 1247 / 83.2% / 83.2% |
| Head & shoulders (15-min) | 106 / 82.4% / 79.2% | 105 / 82.7% / 82.9% |
| Bull/bear flag (15-min) | 24 / 83.2% / 75.0% | 21 / 83.8% / 90.5% |

Under ~100 alerts in a cell, differences of a few points are noise.

The daily 50/200 golden/death cross isn't tested here: it flips only a few times a year, so 45 days can't measure it. Alerts show it for context.

Winning often is not the same as profiting: a side with an 80% chance costs about 80c. Run `edge` to see what buying these alerts at real contract prices would have returned.
