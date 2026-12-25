# BTC15 calibration backtest

Coinbase 1-min data, 92 days, 8774 windows, 96,850 out-of-sample predictions (walk-forward: train 14 days, test the next day).

Target and outcome use Coinbase as a stand-in for the CF Benchmarks index.

**Volatility mix chosen from the data:** past hour 100%, past day 0%, past week 0% (picked on the first 14 days only; log loss by mix: 100%/0%/0% 0.4905, 80%/20%/0% 0.4920, 60%/30%/10% 0.4935, 50%/30%/20% 0.4951, 40%/40%/20% 0.4967, 30%/40%/30% 0.4989).

| Model | Log loss (lower = better) | Brier | vs coin flip |
|---|---|---|---|
| Fair value, no fitting | 0.4879 | 0.1641 | 29.6% better |
| Fair value, calibrated | 0.4879 | 0.1641 | 29.6% better |
| Calibrated + hour/day/week trend | 0.4890 | 0.1646 | 29.4% better |
| Calibrated + classic chart signals (15-min) | 0.4901 | 0.1650 | 29.3% better |
| Calibrated + minute-chart patterns (inside the window) | 0.4874 | 0.1639 | 29.7% better |
| Calibrated + trend + chart signals (all in the %) | 0.4877 | 0.1640 | 29.6% better |

**Saved model: Calibrated + trend + chart signals (all in the %)** - trend and chart signals are always weighted into the % (SIGNALS_IN_ODDS=1). On test days they made no measurable difference to accuracy (log loss 0.4877 vs 0.4879 for price & time alone, better on 48/78 test days).

## Do the trend and classic signals help?

Each signal added on its own to the calibrated model and tested on days it wasn't trained on. 'Weight' is fitted on the last 14 days: positive means the classic reading worked, negative means the opposite worked, near zero means no effect.

'Helps' needs a better log loss, better on most test days, and a t-stat of 2.5+ across days (a strict bar because 17 signals are tested at once and some will look good by luck).

| Signal | Classic reading | Active | Weight | Better on test days | Log loss change | t | Verdict |
|---|---|---|---|---|---|---|---|
| Past-hour trend | the move keeps going | 58% | -0.004 | 36/78 | +0.0002 | -0.7 | no measurable effect |
| Past-day trend | the move keeps going | 62% | +0.165 | 41/78 | +0.0002 | -0.5 | no measurable effect |
| Past-week trend | the move keeps going | 61% | +0.225 | 38/78 | +0.0004 | -1.1 | no measurable effect |
| EMA 9/21 crossover (5-min) | fast above slow = bullish | 6% | +0.013 | 31/78 | +0.0005 | -2.3 | no measurable effect |
| MACD 12/26/9 (15-min) | histogram above zero = bullish | 13% | -0.192 | 36/78 | +0.0002 | -1.3 | no measurable effect |
| RSI 14 (15-min) | under 30 oversold = bullish, over 70 overbought = bearish | 9% | +0.048 | 29/78 | +0.0007 | -1.8 | no measurable effect |
| Bollinger Bands 20/2 (15-min) | below lower band = bullish, above upper = bearish | 12% | +0.068 | 40/78 | +0.0002 | -0.8 | no measurable effect |
| 50/200 golden/death cross (1-hour) | golden = bullish, death = bearish | 100% | +0.133 | 36/78 | +0.0004 | -1.4 | no measurable effect |
| Head & shoulders (15-min) | inverse H&S breakout = bullish, H&S breakdown = bearish | 6% | -0.026 | 38/78 | +0.0001 | -1.2 | no measurable effect |
| Bull/bear flag (15-min) | breakout continues the pole's direction | 1% | -0.629 | 36/78 | +0.0001 | -1.3 | no measurable effect |
| Bull/bear flag (1-min, inside the window) | breakout continues the pole's direction | 2% | -0.109 | 37/78 | +0.0001 | -1.2 | no measurable effect |
| Trendline breakout (1-min) | up through falling highs = bullish, down through rising lows = bearish | 13% | +0.057 | 33/78 | +0.0000 | -0.4 | no measurable effect |
| Falling/rising wedge (1-min) | falling wedge breaks up = bullish, rising wedge breaks down = bearish | 5% | +0.020 | 31/78 | +0.0001 | -1.1 | no measurable effect |
| 30-min range breakout (1-min) | new 30-min high = bullish, new 30-min low = bearish | 18% | -0.047 | 51/78 | -0.0003 | +2.3 | no measurable effect |
| Head & shoulders (1-min) | inverse H&S breakout = bullish, H&S breakdown = bearish | 3% | -0.025 | 31/78 | +0.0001 | -1.5 | no measurable effect |
| 5-min momentum | the last 5 minutes' move keeps going | 57% | -0.082 | 47/78 | -0.0000 | +0.7 | no measurable effect |
| EMA 5/20 crossover (1-min) | fast above slow = bullish | 24% | -0.120 | 43/78 | -0.0008 | +1.7 | no measurable effect |

## How much trend + signals move the % (10 to 4 min left)

Their weights are pulled toward zero as hard as the test days call for: noise gets little say, real effects keep theirs (pull strength chosen: 5000; log loss by strength: 5 0.4906, 50 0.4895, 500 0.4881, 5000 0.4877, 50000 0.4879).

Compared with price & time alone, they moved the % by 0.7 points on average (under 1.7 points 90% of the time). Trend part: 0.3 pts, chart-signal part: 0.5 pts.

| Input | Weight in the % | Typical shift when active |
|---|---|---|
| Past-hour trend | -0.032 | 0.5 pts |
| Past-day trend | +0.007 | 0.1 pts |
| Past-week trend | +0.006 | 0.1 pts |
| EMA 9/21 crossover (5-min) | +0.008 | 0.1 pts |
| MACD 12/26/9 (15-min) | +0.004 | 0.1 pts |
| RSI 14 (15-min) | +0.009 | 0.1 pts |
| Bollinger Bands 20/2 (15-min) | +0.008 | 0.1 pts |
| 50/200 golden/death cross (1-hour) | +0.020 | 0.3 pts |
| Head & shoulders (15-min) | +0.000 | 0.0 pts |
| Bull/bear flag (15-min) | -0.005 | 0.1 pts |
| Bull/bear flag (1-min, inside the window) | +0.006 | 0.1 pts |
| Trendline breakout (1-min) | +0.018 | 0.3 pts |
| Falling/rising wedge (1-min) | -0.004 | 0.1 pts |
| 30-min range breakout (1-min) | -0.047 | 0.5 pts |
| Head & shoulders (1-min) | -0.006 | 0.1 pts |
| 5-min momentum | -0.018 | 0.2 pts |
| EMA 5/20 crossover (1-min) | -0.065 | 0.4 pts |

## Minute-chart patterns inside the window (10 to 4 min left)

These are drawn on the 1-minute chart and update every minute, so a flag or trendline that forms and breaks inside a contract window counts. Each row uses the first time in a window that the pattern fired while your alert range was open.

'Price & time said' is the chance the model gave the pattern's direction using price and time alone (no patterns). If the pattern adds real information, 'Actually won' beats it. 'Next 5 min' is how often price kept moving the pattern's way over the next 5 minutes (50% = coin flip).

| Pattern | Times | Price & time said | Actually won | Difference | t | Next 5 min | Verdict |
|---|---|---|---|---|---|---|---|
| Bull flag breakout | 194 | 82.5% | 84.5% | +2.0 pts | +0.8 | 50% | no clear effect |
| Bear flag breakdown | 195 | 86.1% | 85.6% | -0.5 pts | -0.2 | 46% | no clear effect |
| Break up through falling trendline | 1497 | 53.8% | 54.1% | +0.3 pts | +0.2 | 48% | no clear effect |
| Break down through rising trendline | 1442 | 57.2% | 60.2% | +3.0 pts | +2.6 | 52% | beats the odds |
| Falling wedge breaks up | 605 | 50.7% | 50.1% | -0.7 pts | -0.4 | 50% | no clear effect |
| Rising wedge breaks down | 558 | 53.5% | 54.7% | +1.2 pts | +0.6 | 49% | no clear effect |
| New 30-min high | 1463 | 84.3% | 81.3% | -3.0 pts | -3.2 | 44% | worse than the odds |
| New 30-min low | 1666 | 85.1% | 84.0% | -1.1 pts | -1.3 | 47% | no clear effect |
| Inverse head & shoulders | 182 | 69.7% | 70.9% | +1.1 pts | +0.4 | 47% | no clear effect |
| Head & shoulders top | 245 | 70.9% | 64.9% | -6.0 pts | -2.1 | 44% | no clear effect |

'Beats the odds' needs 30+ cases and t of 2.5+. With 10 rows, one will often look good at t near 2 by luck, so a single borderline row isn't proof. A pattern can also win often simply because price is already well past the target; that's why the comparison is against 'Price & time said', not 50%.

## Reliability (does 70% mean 70%?)

| Predicted | Count | Avg predicted | Actually happened |
|---|---|---|---|
| 0%-10% | 12,008 | 3.2% | 3.6% |
| 10%-20% | 7,341 | 15.1% | 15.0% |
| 20%-30% | 8,890 | 25.2% | 24.4% |
| 30%-40% | 10,838 | 35.2% | 34.4% |
| 40%-50% | 12,213 | 45.1% | 44.4% |
| 50%-60% | 11,698 | 54.9% | 54.7% |
| 60%-70% | 9,661 | 64.8% | 65.4% |
| 70%-80% | 7,463 | 74.8% | 76.0% |
| 80%-90% | 6,306 | 84.9% | 86.5% |
| 90%-100% | 10,432 | 96.8% | 96.8% |

## Leaning alerts (10 to 4 min left)

First moment in each window that the side BTC is on reaches the threshold.

| Alert when a side reaches | Alerts per day | Model said | Actually won |
|---|---|---|---|
| 60% | 95.1 | 73.8% | 74.3% |
| 65% | 92.6 | 76.5% | 77.1% |
| 70% | 87.9 | 79.6% | 80.0% |
| 75% | 80.9 | 83.0% | 83.4% |
| 80% | 71.3 | 86.7% | 87.2% |
| 85% | 60.8 | 90.2% | 90.0% |
| 90% | 48.9 | 93.8% | 93.4% |

### When a signal agrees with the alert, does it win more? (alerts at 75%)

If a signal mattered beyond what the model already counts, 'won' would beat 'model said' when it agrees and fall short when it disagrees.

| Signal | Agrees: alerts / model said / won | Disagrees: alerts / model said / won |
|---|---|---|
| Past-hour trend | 2588 / 84.4% / 84.5% | 1047 / 81.4% / 84.4% |
| Past-day trend | 2194 / 83.3% / 83.1% | 1742 / 82.9% / 83.8% |
| Past-week trend | 2129 / 83.1% / 84.1% | 1762 / 83.1% / 83.4% |
| EMA 9/21 crossover (5-min) | 189 / 82.9% / 80.4% | 153 / 82.3% / 81.7% |
| MACD 12/26/9 (15-min) | 383 / 82.7% / 83.6% | 382 / 82.2% / 81.7% |
| RSI 14 (15-min) | 297 / 82.7% / 85.9% | 286 / 83.7% / 80.4% |
| Bollinger Bands 20/2 (15-min) | 391 / 82.6% / 85.9% | 356 / 85.2% / 83.7% |
| 50/200 golden/death cross (1-hour) | 3278 / 83.0% / 84.0% | 3029 / 83.0% / 82.9% |
| Head & shoulders (15-min) | 177 / 82.8% / 82.5% | 182 / 82.9% / 84.1% |
| Bull/bear flag (15-min) | 41 / 82.3% / 73.2% | 32 / 83.5% / 90.6% |
| Bull/bear flag (1-min, inside the window) | 172 / 84.5% / 84.3% | 1 / 77.7% / 0.0% |
| Trendline breakout (1-min) | 730 / 81.6% / 85.5% | 125 / 81.5% / 74.4% |
| Falling/rising wedge (1-min) | 245 / 82.0% / 83.3% | 60 / 82.0% / 71.7% |
| 30-min range breakout (1-min) | 1716 / 86.1% / 84.7% | 10 / 80.8% / 80.0% |
| Head & shoulders (1-min) | 216 / 83.7% / 82.4% | 23 / 83.8% / 95.7% |
| 5-min momentum | 5273 / 83.7% / 83.8% | 24 / 77.9% / 79.2% |
| EMA 5/20 crossover (1-min) | 1633 / 87.2% / 85.0% | 43 / 80.9% / 79.1% |

Under ~100 alerts in a cell, differences of a few points are noise.

The daily 50/200 golden/death cross isn't tested here: it flips only a few times a year, so 45 days can't measure it. Alerts show it for context.

Winning often is not the same as profiting: a side with an 80% chance costs about 80c. Run `7day_market_replay` to see what buying these alerts at real contract prices would have returned.
