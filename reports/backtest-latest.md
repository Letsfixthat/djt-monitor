# BTC15 calibration backtest

Coinbase 1-min data, 47 days, 4464 windows, 40,807 out-of-sample predictions (walk-forward: train 14 days, test the next day).

Target and outcome use Coinbase as a stand-in for the CF Benchmarks index.

**Volatility mix chosen from the data:** past hour 100%, past day 0%, past week 0% (picked on the first 14 days only; log loss by mix: 100%/0%/0% 0.4839, 80%/20%/0% 0.4842, 60%/30%/10% 0.4868, 50%/30%/20% 0.4889, 40%/40%/20% 0.4901, 30%/40%/30% 0.4926).

| Model | Log loss (lower = better) | Brier | vs coin flip |
|---|---|---|---|
| Fair value, no fitting | 0.4850 | 0.1634 | 30.0% better |
| Fair value, calibrated | 0.4848 | 0.1633 | 30.1% better |
| Calibrated + hour/day/week trend | 0.4865 | 0.1640 | 29.8% better |
| Calibrated + classic chart signals (15-min) | 0.4857 | 0.1636 | 29.9% better |
| Calibrated + minute-chart patterns (inside the window) | 0.4841 | 0.1631 | 30.2% better |
| Calibrated + trend + chart signals (all in the %) | 0.4847 | 0.1633 | 30.1% better |

**Saved model: Calibrated + trend + chart signals (all in the %)** - trend and chart signals are always weighted into the % (SIGNALS_IN_ODDS=1). On test days they made no measurable difference to accuracy (log loss 0.4847 vs 0.4848 for price & time alone, better on 25/33 test days).

## Do the trend and classic signals help?

Each signal added on its own to the calibrated model and tested on days it wasn't trained on. 'Weight' is fitted on the last 14 days: positive means the classic reading worked, negative means the opposite worked, near zero means no effect.

'Helps' needs a better log loss, better on most test days, and a t-stat of 2.5+ across days (a strict bar because 17 signals are tested at once and some will look good by luck).

| Signal | Classic reading | Active | Weight | Better on test days | Log loss change | t | Verdict |
|---|---|---|---|---|---|---|---|
| Past-hour trend | the move keeps going | 59% | -0.050 | 17/33 | +0.0001 | -0.2 | no measurable effect |
| Past-day trend | the move keeps going | 62% | +0.059 | 18/33 | +0.0005 | -0.9 | no measurable effect |
| Past-week trend | the move keeps going | 68% | -0.030 | 14/33 | +0.0007 | -1.5 | no measurable effect |
| EMA 9/21 crossover (5-min) | fast above slow = bullish | 6% | -0.117 | 14/33 | +0.0005 | -1.3 | no measurable effect |
| MACD 12/26/9 (15-min) | histogram above zero = bullish | 13% | -0.224 | 17/33 | +0.0003 | -1.3 | no measurable effect |
| RSI 14 (15-min) | under 30 oversold = bullish, over 70 overbought = bearish | 10% | +0.478 | 12/33 | +0.0003 | -0.7 | no measurable effect |
| Bollinger Bands 20/2 (15-min) | below lower band = bullish, above upper = bearish | 12% | +0.339 | 22/33 | -0.0003 | +0.5 | no measurable effect |
| 50/200 golden/death cross (1-hour) | golden = bullish, death = bearish | 100% | +0.089 | 13/33 | +0.0003 | -1.0 | no measurable effect |
| Head & shoulders (15-min) | inverse H&S breakout = bullish, H&S breakdown = bearish | 7% | -0.103 | 15/33 | +0.0001 | -0.7 | no measurable effect |
| Bull/bear flag (15-min) | breakout continues the pole's direction | 2% | -0.054 | 16/33 | +0.0002 | -1.0 | no measurable effect |
| Bull/bear flag (1-min, inside the window) | breakout continues the pole's direction | 2% | -0.237 | 15/33 | +0.0001 | -1.1 | no measurable effect |
| Trendline breakout (1-min) | up through falling highs = bullish, down through rising lows = bearish | 14% | +0.084 | 12/33 | +0.0001 | -0.9 | no measurable effect |
| Falling/rising wedge (1-min) | falling wedge breaks up = bullish, rising wedge breaks down = bearish | 5% | +0.081 | 13/33 | +0.0001 | -1.5 | no measurable effect |
| 30-min range breakout (1-min) | new 30-min high = bullish, new 30-min low = bearish | 17% | -0.251 | 21/33 | -0.0005 | +1.6 | no measurable effect |
| Head & shoulders (1-min) | inverse H&S breakout = bullish, H&S breakdown = bearish | 3% | -0.059 | 12/33 | +0.0001 | -1.3 | no measurable effect |
| 5-min momentum | the last 5 minutes' move keeps going | 57% | -0.029 | 19/33 | -0.0000 | +0.3 | no measurable effect |
| EMA 5/20 crossover (1-min) | fast above slow = bullish | 24% | -0.211 | 20/33 | -0.0011 | +1.1 | no measurable effect |

## How much trend + signals move the % (10 to 4 min left)

Their weights are pulled toward zero as hard as the test days call for: noise gets little say, real effects keep theirs (pull strength chosen: 5000; log loss by strength: 5 0.4862, 50 0.4855, 500 0.4847, 5000 0.4847, 50000 0.4848).

Compared with price & time alone, they moved the % by 0.8 points on average (under 1.9 points 90% of the time). Trend part: 0.5 pts, chart-signal part: 0.7 pts.

| Input | Weight in the % | Typical shift when active |
|---|---|---|
| Past-hour trend | -0.041 | 0.6 pts |
| Past-day trend | +0.025 | 0.4 pts |
| Past-week trend | -0.008 | 0.1 pts |
| EMA 9/21 crossover (5-min) | +0.005 | 0.0 pts |
| MACD 12/26/9 (15-min) | +0.003 | 0.0 pts |
| RSI 14 (15-min) | +0.028 | 0.4 pts |
| Bollinger Bands 20/2 (15-min) | +0.030 | 0.4 pts |
| 50/200 golden/death cross (1-hour) | +0.038 | 0.6 pts |
| Head & shoulders (15-min) | -0.000 | 0.0 pts |
| Bull/bear flag (15-min) | -0.004 | 0.1 pts |
| Bull/bear flag (1-min, inside the window) | -0.003 | 0.0 pts |
| Trendline breakout (1-min) | +0.012 | 0.2 pts |
| Falling/rising wedge (1-min) | -0.000 | 0.0 pts |
| 30-min range breakout (1-min) | -0.034 | 0.3 pts |
| Head & shoulders (1-min) | -0.003 | 0.0 pts |
| 5-min momentum | -0.013 | 0.2 pts |
| EMA 5/20 crossover (1-min) | -0.050 | 0.3 pts |

## Minute-chart patterns inside the window (10 to 4 min left)

These are drawn on the 1-minute chart and update every minute, so a flag or trendline that forms and breaks inside a contract window counts. Each row uses the first time in a window that the pattern fired while your alert range was open.

'Price & time said' is the chance the model gave the pattern's direction using price and time alone (no patterns). If the pattern adds real information, 'Actually won' beats it. 'Next 5 min' is how often price kept moving the pattern's way over the next 5 minutes (50% = coin flip).

| Pattern | Times | Price & time said | Actually won | Difference | t | Next 5 min | Verdict |
|---|---|---|---|---|---|---|---|
| Bull flag breakout | 80 | 82.2% | 80.0% | -2.2 pts | -0.5 | 45% | no clear effect |
| Bear flag breakdown | 99 | 87.2% | 86.9% | -0.4 pts | -0.1 | 38% | no clear effect |
| Break up through falling trendline | 661 | 52.8% | 52.6% | -0.1 pts | -0.1 | 49% | no clear effect |
| Break down through rising trendline | 577 | 57.8% | 58.6% | +0.7 pts | +0.4 | 51% | no clear effect |
| Falling wedge breaks up | 283 | 50.2% | 48.8% | -1.4 pts | -0.5 | 54% | no clear effect |
| Rising wedge breaks down | 215 | 54.6% | 55.3% | +0.8 pts | +0.3 | 52% | no clear effect |
| New 30-min high | 571 | 86.4% | 82.8% | -3.6 pts | -2.4 | 45% | no clear effect |
| New 30-min low | 695 | 86.2% | 84.7% | -1.4 pts | -1.1 | 48% | no clear effect |
| Inverse head & shoulders | 73 | 69.4% | 71.2% | +1.8 pts | +0.4 | 52% | no clear effect |
| Head & shoulders top | 112 | 71.3% | 66.1% | -5.2 pts | -1.2 | 43% | no clear effect |

'Beats the odds' needs 30+ cases and t of 2.5+. With 10 rows, one will often look good at t near 2 by luck, so a single borderline row isn't proof. A pattern can also win often simply because price is already well past the target; that's why the comparison is against 'Price & time said', not 50%.

## Reliability (does 70% mean 70%?)

| Predicted | Count | Avg predicted | Actually happened |
|---|---|---|---|
| 0%-10% | 5,233 | 3.1% | 3.6% |
| 10%-20% | 3,123 | 15.1% | 14.8% |
| 20%-30% | 3,831 | 25.1% | 24.5% |
| 30%-40% | 4,734 | 35.2% | 34.2% |
| 40%-50% | 4,996 | 45.0% | 44.7% |
| 50%-60% | 4,861 | 54.8% | 54.5% |
| 60%-70% | 3,864 | 64.8% | 66.0% |
| 70%-80% | 3,136 | 74.8% | 74.4% |
| 80%-90% | 2,539 | 84.9% | 85.6% |
| 90%-100% | 4,490 | 96.8% | 96.9% |

## Leaning alerts (10 to 4 min left)

First moment in each window that the side BTC is on reaches the threshold.

| Alert when a side reaches | Alerts per day | Model said | Actually won |
|---|---|---|---|
| 60% | 94.7 | 74.0% | 74.1% |
| 65% | 92.6 | 76.7% | 77.4% |
| 70% | 88.5 | 79.7% | 80.0% |
| 75% | 81.5 | 83.1% | 83.6% |
| 80% | 71.7 | 86.8% | 87.4% |
| 85% | 61.2 | 90.3% | 90.1% |
| 90% | 49.3 | 93.8% | 93.6% |

### When a signal agrees with the alert, does it win more? (alerts at 75%)

If a signal mattered beyond what the model already counts, 'won' would beat 'model said' when it agrees and fall short when it disagrees.

| Signal | Agrees: alerts / model said / won | Disagrees: alerts / model said / won |
|---|---|---|
| Past-hour trend | 1139 / 84.6% / 84.5% | 467 / 81.5% / 85.0% |
| Past-day trend | 941 / 83.3% / 83.0% | 713 / 82.9% / 85.7% |
| Past-week trend | 1015 / 83.1% / 84.6% | 838 / 83.3% / 83.8% |
| EMA 9/21 crossover (5-min) | 92 / 83.1% / 75.0% | 72 / 82.2% / 76.4% |
| MACD 12/26/9 (15-min) | 164 / 83.0% / 79.3% | 162 / 82.2% / 79.6% |
| RSI 14 (15-min) | 137 / 83.0% / 88.3% | 128 / 84.1% / 78.1% |
| Bollinger Bands 20/2 (15-min) | 173 / 82.6% / 87.9% | 163 / 85.1% / 82.2% |
| 50/200 golden/death cross (1-hour) | 1409 / 83.0% / 84.4% | 1280 / 83.3% / 82.8% |
| Head & shoulders (15-min) | 94 / 82.0% / 79.8% | 95 / 83.0% / 83.2% |
| Bull/bear flag (15-min) | 23 / 84.0% / 73.9% | 19 / 85.4% / 89.5% |
| Bull/bear flag (1-min, inside the window) | 82 / 84.7% / 82.9% | 1 / 77.9% / 0.0% |
| Trendline breakout (1-min) | 284 / 81.9% / 87.7% | 56 / 81.0% / 71.4% |
| Falling/rising wedge (1-min) | 109 / 81.9% / 84.4% | 23 / 82.0% / 65.2% |
| 30-min range breakout (1-min) | 686 / 86.8% / 85.7% | 2 / 81.4% / 100.0% |
| Head & shoulders (1-min) | 91 / 83.8% / 84.6% | 10 / 84.7% / 100.0% |
| 5-min momentum | 2249 / 83.8% / 84.3% | 13 / 77.7% / 84.6% |
| EMA 5/20 crossover (1-min) | 700 / 87.5% / 85.3% | 20 / 80.8% / 80.0% |

Under ~100 alerts in a cell, differences of a few points are noise.

The daily 50/200 golden/death cross isn't tested here: it flips only a few times a year, so 45 days can't measure it. Alerts show it for context.

Winning often is not the same as profiting: a side with an 80% chance costs about 80c. Run `7day_market_replay` to see what buying these alerts at real contract prices would have returned.
