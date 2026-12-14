# BTC15 calibration backtest

Coinbase 1-min data, 93 days, 8784 windows, 97,747 out-of-sample predictions (walk-forward: train 14 days, test the next day).

Target and outcome use Coinbase as a stand-in for the CF Benchmarks index.

**Volatility mix chosen from the data:** past hour 100%, past day 0%, past week 0% (picked on the first 14 days only; log loss by mix: 100%/0%/0% 0.4898, 80%/20%/0% 0.4900, 60%/30%/10% 0.4913, 50%/30%/20% 0.4923, 40%/40%/20% 0.4939, 30%/40%/30% 0.4958).

| Model | Log loss (lower = better) | Brier | vs coin flip |
|---|---|---|---|
| Fair value, no fitting | 0.4882 | 0.1640 | 29.6% better |
| Fair value, calibrated | 0.4884 | 0.1641 | 29.5% better |
| Calibrated + hour/day/week trend | 0.4901 | 0.1648 | 29.3% better |
| Calibrated + classic chart signals (15-min) | 0.4906 | 0.1650 | 29.2% better |
| Calibrated + minute-chart patterns (inside the window) | 0.4879 | 0.1639 | 29.6% better |
| Calibrated + trend + chart signals (all in the %) | 0.4884 | 0.1640 | 29.5% better |

**Saved model: Calibrated + trend + chart signals (all in the %)** - trend and chart signals are always weighted into the % (SIGNALS_IN_ODDS=1). On test days they made no measurable difference to accuracy (log loss 0.4884 vs 0.4884 for price & time alone, better on 48/79 test days).

## Do the trend and classic signals help?

Each signal added on its own to the calibrated model and tested on days it wasn't trained on. 'Weight' is fitted on the last 14 days: positive means the classic reading worked, negative means the opposite worked, near zero means no effect.

'Helps' needs a better log loss, better on most test days, and a t-stat of 2.5+ across days (a strict bar because 17 signals are tested at once and some will look good by luck).

| Signal | Classic reading | Active | Weight | Better on test days | Log loss change | t | Verdict |
|---|---|---|---|---|---|---|---|
| Past-hour trend | the move keeps going | 57% | -0.047 | 35/79 | +0.0002 | -0.5 | no measurable effect |
| Past-day trend | the move keeps going | 60% | +0.055 | 38/79 | +0.0005 | -1.8 | no measurable effect |
| Past-week trend | the move keeps going | 61% | +0.053 | 39/79 | +0.0006 | -2.0 | no measurable effect |
| EMA 9/21 crossover (5-min) | fast above slow = bullish | 5% | -0.025 | 30/79 | +0.0004 | -2.2 | no measurable effect |
| MACD 12/26/9 (15-min) | histogram above zero = bullish | 13% | -0.072 | 35/79 | +0.0002 | -1.8 | no measurable effect |
| RSI 14 (15-min) | under 30 oversold = bullish, over 70 overbought = bearish | 9% | +0.225 | 27/79 | +0.0005 | -1.7 | no measurable effect |
| Bollinger Bands 20/2 (15-min) | below lower band = bullish, above upper = bearish | 12% | +0.266 | 41/79 | +0.0001 | -0.0 | no measurable effect |
| 50/200 golden/death cross (1-hour) | golden = bullish, death = bearish | 100% | +0.080 | 35/79 | +0.0004 | -1.7 | no measurable effect |
| Head & shoulders (15-min) | inverse H&S breakout = bullish, H&S breakdown = bearish | 6% | -0.052 | 35/79 | +0.0003 | -1.9 | no measurable effect |
| Bull/bear flag (15-min) | breakout continues the pole's direction | 1% | +0.010 | 36/79 | +0.0002 | -2.0 | no measurable effect |
| Bull/bear flag (1-min, inside the window) | breakout continues the pole's direction | 2% | -0.028 | 36/79 | +0.0001 | -1.5 | no measurable effect |
| Trendline breakout (1-min) | up through falling highs = bullish, down through rising lows = bearish | 13% | +0.019 | 35/79 | +0.0000 | -0.8 | no measurable effect |
| Falling/rising wedge (1-min) | falling wedge breaks up = bullish, rising wedge breaks down = bearish | 5% | +0.013 | 31/79 | +0.0001 | -1.4 | no measurable effect |
| 30-min range breakout (1-min) | new 30-min high = bullish, new 30-min low = bearish | 18% | -0.303 | 53/79 | -0.0004 | +2.7 | helps (opposite of classic reading) |
| Head & shoulders (1-min) | inverse H&S breakout = bullish, H&S breakdown = bearish | 3% | -0.150 | 29/79 | +0.0001 | -1.6 | no measurable effect |
| 5-min momentum | the last 5 minutes' move keeps going | 58% | -0.044 | 46/79 | -0.0000 | +0.2 | no measurable effect |
| EMA 5/20 crossover (1-min) | fast above slow = bullish | 24% | -0.291 | 46/79 | -0.0008 | +1.9 | no measurable effect |

## How much trend + signals move the % (10 to 4 min left)

Their weights are pulled toward zero as hard as the test days call for: noise gets little say, real effects keep theirs (pull strength chosen: 50000; log loss by strength: 5 0.4918, 50 0.4907, 500 0.4892, 5000 0.4884, 50000 0.4884).

Compared with price & time alone, they moved the % by 0.2 points on average (under 0.5 points 90% of the time). Trend part: 0.1 pts, chart-signal part: 0.1 pts.

| Input | Weight in the % | Typical shift when active |
|---|---|---|
| Past-hour trend | -0.013 | 0.2 pts |
| Past-day trend | -0.003 | 0.0 pts |
| Past-week trend | +0.001 | 0.0 pts |
| EMA 9/21 crossover (5-min) | -0.001 | 0.0 pts |
| MACD 12/26/9 (15-min) | +0.000 | 0.0 pts |
| RSI 14 (15-min) | +0.001 | 0.0 pts |
| Bollinger Bands 20/2 (15-min) | +0.002 | 0.0 pts |
| 50/200 golden/death cross (1-hour) | +0.002 | 0.0 pts |
| Head & shoulders (15-min) | -0.000 | 0.0 pts |
| Bull/bear flag (15-min) | -0.000 | 0.0 pts |
| Bull/bear flag (1-min, inside the window) | +0.000 | 0.0 pts |
| Trendline breakout (1-min) | +0.002 | 0.0 pts |
| Falling/rising wedge (1-min) | -0.001 | 0.0 pts |
| 30-min range breakout (1-min) | -0.009 | 0.1 pts |
| Head & shoulders (1-min) | -0.001 | 0.0 pts |
| 5-min momentum | -0.004 | 0.1 pts |
| EMA 5/20 crossover (1-min) | -0.010 | 0.1 pts |

## Minute-chart patterns inside the window (10 to 4 min left)

These are drawn on the 1-minute chart and update every minute, so a flag or trendline that forms and breaks inside a contract window counts. Each row uses the first time in a window that the pattern fired while your alert range was open.

'Price & time said' is the chance the model gave the pattern's direction using price and time alone (no patterns). If the pattern adds real information, 'Actually won' beats it. 'Next 5 min' is how often price kept moving the pattern's way over the next 5 minutes (50% = coin flip).

| Pattern | Times | Price & time said | Actually won | Difference | t | Next 5 min | Verdict |
|---|---|---|---|---|---|---|---|
| Bull flag breakout | 213 | 82.6% | 84.0% | +1.5 pts | +0.6 | 48% | no clear effect |
| Bear flag breakdown | 200 | 85.3% | 82.0% | -3.3 pts | -1.4 | 46% | no clear effect |
| Break up through falling trendline | 1470 | 54.0% | 53.5% | -0.5 pts | -0.4 | 47% | no clear effect |
| Break down through rising trendline | 1420 | 57.3% | 60.5% | +3.2 pts | +2.8 | 52% | beats the odds |
| Falling wedge breaks up | 586 | 50.8% | 50.3% | -0.5 pts | -0.3 | 51% | no clear effect |
| Rising wedge breaks down | 561 | 53.3% | 54.2% | +0.9 pts | +0.5 | 48% | no clear effect |
| New 30-min high | 1539 | 83.9% | 80.4% | -3.4 pts | -3.7 | 44% | worse than the odds |
| New 30-min low | 1721 | 85.1% | 83.8% | -1.3 pts | -1.5 | 47% | no clear effect |
| Inverse head & shoulders | 183 | 68.9% | 68.3% | -0.6 pts | -0.2 | 46% | no clear effect |
| Head & shoulders top | 244 | 71.6% | 66.4% | -5.2 pts | -1.9 | 45% | no clear effect |

'Beats the odds' needs 30+ cases and t of 2.5+. With 10 rows, one will often look good at t near 2 by luck, so a single borderline row isn't proof. A pattern can also win often simply because price is already well past the target; that's why the comparison is against 'Price & time said', not 50%.

## Reliability (does 70% mean 70%?)

| Predicted | Count | Avg predicted | Actually happened |
|---|---|---|---|
| 0%-10% | 12,220 | 3.3% | 3.8% |
| 10%-20% | 7,549 | 15.1% | 15.0% |
| 20%-30% | 9,016 | 25.2% | 24.2% |
| 30%-40% | 10,914 | 35.2% | 35.1% |
| 40%-50% | 12,257 | 45.1% | 44.6% |
| 50%-60% | 11,791 | 54.9% | 54.9% |
| 60%-70% | 9,530 | 64.9% | 65.4% |
| 70%-80% | 7,525 | 74.8% | 75.9% |
| 80%-90% | 6,370 | 84.9% | 86.7% |
| 90%-100% | 10,575 | 96.8% | 96.6% |

## Leaning alerts (10 to 4 min left)

First moment in each window that the side BTC is on reaches the threshold.

| Alert when a side reaches | Alerts per day | Model said | Actually won |
|---|---|---|---|
| 60% | 94.6 | 74.0% | 74.2% |
| 65% | 92.4 | 76.6% | 76.9% |
| 70% | 87.7 | 79.7% | 79.9% |
| 75% | 80.8 | 83.0% | 83.4% |
| 80% | 71.4 | 86.6% | 86.8% |
| 85% | 60.6 | 90.2% | 89.7% |
| 90% | 48.9 | 93.8% | 93.2% |

### When a signal agrees with the alert, does it win more? (alerts at 75%)

If a signal mattered beyond what the model already counts, 'won' would beat 'model said' when it agrees and fall short when it disagrees.

| Signal | Agrees: alerts / model said / won | Disagrees: alerts / model said / won |
|---|---|---|
| Past-hour trend | 2646 / 84.3% / 83.9% | 1007 / 81.4% / 85.6% |
| Past-day trend | 2159 / 83.3% / 82.1% | 1710 / 82.6% / 84.5% |
| Past-week trend | 2110 / 83.1% / 83.8% | 1774 / 83.0% / 83.9% |
| EMA 9/21 crossover (5-min) | 185 / 82.3% / 78.4% | 149 / 81.8% / 82.6% |
| MACD 12/26/9 (15-min) | 400 / 82.5% / 83.8% | 390 / 82.0% / 82.6% |
| RSI 14 (15-min) | 288 / 82.7% / 87.8% | 287 / 83.5% / 79.1% |
| Bollinger Bands 20/2 (15-min) | 379 / 82.7% / 88.7% | 386 / 84.8% / 83.4% |
| 50/200 golden/death cross (1-hour) | 3305 / 83.0% / 83.6% | 3075 / 83.0% / 83.1% |
| Head & shoulders (15-min) | 184 / 82.8% / 82.6% | 183 / 83.1% / 85.2% |
| Bull/bear flag (15-min) | 46 / 81.8% / 73.9% | 36 / 82.1% / 88.9% |
| Bull/bear flag (1-min, inside the window) | 185 / 84.0% / 82.2% | 1 / 76.0% / 0.0% |
| Trendline breakout (1-min) | 711 / 81.7% / 85.7% | 123 / 81.5% / 73.2% |
| Falling/rising wedge (1-min) | 239 / 81.9% / 83.3% | 58 / 81.6% / 70.7% |
| 30-min range breakout (1-min) | 1818 / 86.0% / 83.6% | 9 / 79.7% / 77.8% |
| Head & shoulders (1-min) | 212 / 84.0% / 83.5% | 24 / 84.2% / 95.8% |
| 5-min momentum | 5373 / 83.7% / 83.7% | 25 / 78.2% / 72.0% |
| EMA 5/20 crossover (1-min) | 1676 / 87.2% / 83.9% | 43 / 81.0% / 76.7% |

Under ~100 alerts in a cell, differences of a few points are noise.

The daily 50/200 golden/death cross isn't tested here: it flips only a few times a year, so 45 days can't measure it. Alerts show it for context.

Winning often is not the same as profiting: a side with an 80% chance costs about 80c. Run `7day_market_replay` to see what buying these alerts at real contract prices would have returned.
