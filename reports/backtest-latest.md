# BTC15 calibration backtest

Coinbase 1-min data, 93 days, 8774 windows, 97,305 out-of-sample predictions (walk-forward: train 14 days, test the next day).

Target and outcome use Coinbase as a stand-in for the CF Benchmarks index.

**Volatility mix chosen from the data:** past hour 100%, past day 0%, past week 0% (picked on the first 14 days only; log loss by mix: 100%/0%/0% 0.4925, 80%/20%/0% 0.4950, 60%/30%/10% 0.4961, 50%/30%/20% 0.4973, 40%/40%/20% 0.4993, 30%/40%/30% 0.5012).

| Model | Log loss (lower = better) | Brier | vs coin flip |
|---|---|---|---|
| Fair value, no fitting | 0.4881 | 0.1642 | 29.6% better |
| Fair value, calibrated | 0.4882 | 0.1641 | 29.6% better |
| Calibrated + hour/day/week trend | 0.4894 | 0.1647 | 29.4% better |
| Calibrated + classic chart signals (15-min) | 0.4907 | 0.1651 | 29.2% better |
| Calibrated + minute-chart patterns (inside the window) | 0.4877 | 0.1640 | 29.6% better |
| Calibrated + trend + chart signals (all in the %) | 0.4881 | 0.1641 | 29.6% better |

**Saved model: Calibrated + trend + chart signals (all in the %)** - trend and chart signals are always weighted into the % (SIGNALS_IN_ODDS=1). On test days they made no measurable difference to accuracy (log loss 0.4881 vs 0.4882 for price & time alone, better on 48/79 test days).

## Do the trend and classic signals help?

Each signal added on its own to the calibrated model and tested on days it wasn't trained on. 'Weight' is fitted on the last 14 days: positive means the classic reading worked, negative means the opposite worked, near zero means no effect.

'Helps' needs a better log loss, better on most test days, and a t-stat of 2.5+ across days (a strict bar because 17 signals are tested at once and some will look good by luck).

| Signal | Classic reading | Active | Weight | Better on test days | Log loss change | t | Verdict |
|---|---|---|---|---|---|---|---|
| Past-hour trend | the move keeps going | 58% | -0.042 | 38/79 | +0.0002 | -0.8 | no measurable effect |
| Past-day trend | the move keeps going | 62% | +0.106 | 41/79 | +0.0003 | -0.8 | no measurable effect |
| Past-week trend | the move keeps going | 61% | +0.104 | 38/79 | +0.0005 | -1.6 | no measurable effect |
| EMA 9/21 crossover (5-min) | fast above slow = bullish | 6% | -0.121 | 30/79 | +0.0005 | -2.6 | hurts |
| MACD 12/26/9 (15-min) | histogram above zero = bullish | 13% | -0.160 | 37/79 | +0.0002 | -1.6 | no measurable effect |
| RSI 14 (15-min) | under 30 oversold = bullish, over 70 overbought = bearish | 9% | -0.068 | 31/79 | +0.0006 | -1.8 | no measurable effect |
| Bollinger Bands 20/2 (15-min) | below lower band = bullish, above upper = bearish | 12% | -0.050 | 41/79 | +0.0002 | -0.8 | no measurable effect |
| 50/200 golden/death cross (1-hour) | golden = bullish, death = bearish | 100% | +0.079 | 37/79 | +0.0004 | -1.8 | no measurable effect |
| Head & shoulders (15-min) | inverse H&S breakout = bullish, H&S breakdown = bearish | 6% | -0.172 | 39/79 | +0.0001 | -1.2 | no measurable effect |
| Bull/bear flag (15-min) | breakout continues the pole's direction | 1% | -0.433 | 36/79 | +0.0002 | -1.5 | no measurable effect |
| Bull/bear flag (1-min, inside the window) | breakout continues the pole's direction | 2% | -0.277 | 39/79 | +0.0001 | -1.3 | no measurable effect |
| Trendline breakout (1-min) | up through falling highs = bullish, down through rising lows = bearish | 14% | +0.133 | 34/79 | +0.0000 | +0.5 | no measurable effect |
| Falling/rising wedge (1-min) | falling wedge breaks up = bullish, rising wedge breaks down = bearish | 5% | +0.213 | 33/79 | +0.0001 | -0.1 | no measurable effect |
| 30-min range breakout (1-min) | new 30-min high = bullish, new 30-min low = bearish | 18% | -0.177 | 53/79 | -0.0004 | +2.5 | no measurable effect |
| Head & shoulders (1-min) | inverse H&S breakout = bullish, H&S breakdown = bearish | 3% | -0.010 | 32/79 | +0.0001 | -1.3 | no measurable effect |
| 5-min momentum | the last 5 minutes' move keeps going | 57% | -0.060 | 45/79 | -0.0000 | -0.1 | no measurable effect |
| EMA 5/20 crossover (1-min) | fast above slow = bullish | 24% | -0.318 | 44/79 | -0.0008 | +1.9 | no measurable effect |

## How much trend + signals move the % (10 to 4 min left)

Their weights are pulled toward zero as hard as the test days call for: noise gets little say, real effects keep theirs (pull strength chosen: 5000; log loss by strength: 5 0.4910, 50 0.4899, 500 0.4885, 5000 0.4881, 50000 0.4882).

Compared with price & time alone, they moved the % by 0.7 points on average (under 1.7 points 90% of the time). Trend part: 0.3 pts, chart-signal part: 0.5 pts.

| Input | Weight in the % | Typical shift when active |
|---|---|---|
| Past-hour trend | -0.031 | 0.5 pts |
| Past-day trend | +0.009 | 0.2 pts |
| Past-week trend | +0.005 | 0.1 pts |
| EMA 9/21 crossover (5-min) | +0.007 | 0.1 pts |
| MACD 12/26/9 (15-min) | +0.008 | 0.1 pts |
| RSI 14 (15-min) | +0.008 | 0.1 pts |
| Bollinger Bands 20/2 (15-min) | +0.007 | 0.1 pts |
| 50/200 golden/death cross (1-hour) | +0.019 | 0.3 pts |
| Head & shoulders (15-min) | +0.005 | 0.1 pts |
| Bull/bear flag (15-min) | -0.005 | 0.1 pts |
| Bull/bear flag (1-min, inside the window) | +0.008 | 0.1 pts |
| Trendline breakout (1-min) | +0.019 | 0.4 pts |
| Falling/rising wedge (1-min) | -0.004 | 0.1 pts |
| 30-min range breakout (1-min) | -0.048 | 0.5 pts |
| Head & shoulders (1-min) | -0.008 | 0.1 pts |
| 5-min momentum | -0.015 | 0.2 pts |
| EMA 5/20 crossover (1-min) | -0.068 | 0.4 pts |

## Minute-chart patterns inside the window (10 to 4 min left)

These are drawn on the 1-minute chart and update every minute, so a flag or trendline that forms and breaks inside a contract window counts. Each row uses the first time in a window that the pattern fired while your alert range was open.

'Price & time said' is the chance the model gave the pattern's direction using price and time alone (no patterns). If the pattern adds real information, 'Actually won' beats it. 'Next 5 min' is how often price kept moving the pattern's way over the next 5 minutes (50% = coin flip).

| Pattern | Times | Price & time said | Actually won | Difference | t | Next 5 min | Verdict |
|---|---|---|---|---|---|---|---|
| Bull flag breakout | 196 | 83.0% | 84.7% | +1.7 pts | +0.7 | 49% | no clear effect |
| Bear flag breakdown | 207 | 86.5% | 85.5% | -1.0 pts | -0.4 | 44% | no clear effect |
| Break up through falling trendline | 1510 | 53.9% | 54.4% | +0.4 pts | +0.4 | 48% | no clear effect |
| Break down through rising trendline | 1450 | 57.1% | 60.1% | +3.0 pts | +2.6 | 52% | beats the odds |
| Falling wedge breaks up | 604 | 51.0% | 50.8% | -0.2 pts | -0.1 | 50% | no clear effect |
| Rising wedge breaks down | 558 | 53.2% | 55.0% | +1.8 pts | +1.0 | 49% | no clear effect |
| New 30-min high | 1476 | 84.5% | 81.3% | -3.2 pts | -3.4 | 43% | worse than the odds |
| New 30-min low | 1657 | 85.3% | 84.2% | -1.1 pts | -1.3 | 47% | no clear effect |
| Inverse head & shoulders | 183 | 70.0% | 71.6% | +1.6 pts | +0.5 | 46% | no clear effect |
| Head & shoulders top | 244 | 70.6% | 64.3% | -6.3 pts | -2.2 | 43% | no clear effect |

'Beats the odds' needs 30+ cases and t of 2.5+. With 10 rows, one will often look good at t near 2 by luck, so a single borderline row isn't proof. A pattern can also win often simply because price is already well past the target; that's why the comparison is against 'Price & time said', not 50%.

## Reliability (does 70% mean 70%?)

| Predicted | Count | Avg predicted | Actually happened |
|---|---|---|---|
| 0%-10% | 12,094 | 3.2% | 3.6% |
| 10%-20% | 7,376 | 15.1% | 15.1% |
| 20%-30% | 8,915 | 25.1% | 24.3% |
| 30%-40% | 10,901 | 35.2% | 34.3% |
| 40%-50% | 12,121 | 45.0% | 44.5% |
| 50%-60% | 11,773 | 54.9% | 54.4% |
| 60%-70% | 9,758 | 64.8% | 65.4% |
| 70%-80% | 7,497 | 74.8% | 76.0% |
| 80%-90% | 6,356 | 84.9% | 86.3% |
| 90%-100% | 10,514 | 96.8% | 96.5% |

## Leaning alerts (10 to 4 min left)

First moment in each window that the side BTC is on reaches the threshold.

| Alert when a side reaches | Alerts per day | Model said | Actually won |
|---|---|---|---|
| 60% | 94.3 | 73.8% | 74.3% |
| 65% | 91.9 | 76.5% | 77.1% |
| 70% | 87.4 | 79.7% | 80.0% |
| 75% | 80.3 | 83.0% | 83.5% |
| 80% | 70.7 | 86.7% | 87.2% |
| 85% | 60.3 | 90.2% | 90.0% |
| 90% | 48.6 | 93.8% | 93.4% |

### When a signal agrees with the alert, does it win more? (alerts at 75%)

If a signal mattered beyond what the model already counts, 'won' would beat 'model said' when it agrees and fall short when it disagrees.

| Signal | Agrees: alerts / model said / won | Disagrees: alerts / model said / won |
|---|---|---|
| Past-hour trend | 2602 / 84.4% / 84.5% | 1051 / 81.3% / 84.0% |
| Past-day trend | 2222 / 83.3% / 83.3% | 1757 / 82.8% / 83.5% |
| Past-week trend | 2157 / 83.1% / 84.1% | 1768 / 83.1% / 83.5% |
| EMA 9/21 crossover (5-min) | 191 / 83.0% / 80.6% | 158 / 82.3% / 82.3% |
| MACD 12/26/9 (15-min) | 399 / 82.8% / 84.0% | 398 / 82.2% / 81.4% |
| RSI 14 (15-min) | 302 / 82.9% / 85.4% | 287 / 83.7% / 80.5% |
| Bollinger Bands 20/2 (15-min) | 399 / 82.6% / 85.7% | 363 / 85.2% / 84.0% |
| 50/200 golden/death cross (1-hour) | 3306 / 83.0% / 83.9% | 3040 / 83.1% / 82.9% |
| Head & shoulders (15-min) | 177 / 82.8% / 82.5% | 182 / 82.9% / 84.1% |
| Bull/bear flag (15-min) | 43 / 82.1% / 74.4% | 33 / 83.7% / 90.9% |
| Bull/bear flag (1-min, inside the window) | 180 / 84.7% / 83.9% | 1 / 77.7% / 0.0% |
| Trendline breakout (1-min) | 733 / 81.6% / 85.7% | 126 / 81.5% / 75.4% |
| Falling/rising wedge (1-min) | 246 / 81.8% / 84.1% | 59 / 82.0% / 72.9% |
| 30-min range breakout (1-min) | 1717 / 86.2% / 84.7% | 9 / 81.5% / 88.9% |
| Head & shoulders (1-min) | 218 / 83.5% / 82.6% | 22 / 84.2% / 95.5% |
| 5-min momentum | 5291 / 83.7% / 83.7% | 23 / 77.9% / 78.3% |
| EMA 5/20 crossover (1-min) | 1650 / 87.3% / 84.9% | 44 / 80.9% / 77.3% |

Under ~100 alerts in a cell, differences of a few points are noise.

The daily 50/200 golden/death cross isn't tested here: it flips only a few times a year, so 45 days can't measure it. Alerts show it for context.

Winning often is not the same as profiting: a side with an 80% chance costs about 80c. Run `7day_market_replay` to see what buying these alerts at real contract prices would have returned.
