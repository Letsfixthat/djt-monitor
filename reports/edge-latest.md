# BTC15 edge test vs real contract prices

664 settled KXBTC15M contracts over the last 7 days (0 dropped for target mismatch). Model: z_all. Alert range: 10 to 4 min left. Costs assumed: 2c fee + 1c Robinhood markup per contract.

Coinbase-vs-index gap moved by about $12.2 within a window (used as extra uncertainty).

## Is the model sharper than the market?

On 8,632 minute-by-minute snapshots: model log loss **0.4757**, market (mid price) **0.4730**. Lower is better.
If the market's number is lower, it already knows more than this model.

## Your buy alerts (side BTC is on, odds beat the price)

Realistic: you order ~60 s after the push, only if the price is still at or under the alert's max. Your settings: 75% sure, 4c edge.

| Sure at least | Edge at least | Trades | Model said | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|---|---|
| 60% | 2c | 45 | 76.1% | 66.7% | 60.5c | +4.18c | +0.62 | 55 |
| 60% | 4c | 17 | 75.8% | 64.7% | 57.0c | +5.71c | +0.48 | 30 |
| 60% | 6c | 11 | 72.2% | 72.7% | 54.3c | +16.45c | +1.22 | 14 |
| 70% | 2c | 32 | 81.9% | 65.6% | 64.7c | -1.06c | -0.13 | 50 |
| 70% | 4c | 14 | 81.4% | 64.3% | 61.9c | +0.43c | +0.03 | 24 |
| 70% | 6c | 6 | 79.3% | 83.3% | 59.5c | +21.83c | +1.16 | 12 |
| 75% | 2c | 25 | 84.4% | 76.0% | 68.3c | +5.68c | +0.74 | 47 |
| 75% **(yours)** | 4c | 12 | 83.1% | 58.3% | 66.5c | -10.17c | -0.72 | 20 |
| 75% | 6c | 4 | 83.1% | 75.0% | 68.0c | +5.00c | +0.21 | 13 |
| 80% | 2c | 28 | 87.4% | 78.6% | 73.5c | +3.10c | +0.39 | 36 |
| 80% | 4c | 10 | 86.8% | 60.0% | 69.7c | -11.70c | -0.71 | 15 |
| 80% | 6c | 4 | 86.0% | 75.0% | 68.8c | +4.25c | +0.16 | 9 |
| 85% | 2c | 23 | 89.8% | 73.9% | 76.3c | -4.36c | -0.46 | 32 |
| 85% | 4c | 8 | 89.0% | 62.5% | 72.0c | -11.50c | -0.67 | 11 |
| 85% | 6c | 3 | 90.6% | 100.0% | 74.0c | +24.00c | +4.22 | 7 |

Picking the best-looking row from this table is how people fool themselves: one week is a small sample. Change settings only if a row looks good for several weeks in a row.

## Baseline: buying the side BTC is on at any price

Buy the side BTC is on the first time it reaches the threshold, ~60 s after the push, at whatever the contract costs then.

| Alert at | Trades | Model said | Won | Avg paid | Avg P&L | t-stat |
|---|---|---|---|---|---|---|
| 60% | 663 | 74.7% | 73.6% | 75.6c | -4.01c | -2.53 |
| 65% | 651 | 76.7% | 76.8% | 78.0c | -3.20c | -2.05 |
| 70% | 621 | 79.7% | 79.7% | 81.2c | -3.47c | -2.27 |
| 75% | 575 | 82.9% | 85.0% | 85.4c | -2.32c | -1.63 |
| 80% | 504 | 86.7% | 88.5% | 89.2c | -2.66c | -1.95 |
| 85% | 431 | 90.3% | 91.2% | 91.9c | -2.71c | -2.05 |
| 90% | 350 | 93.8% | 94.6% | 94.7c | -2.13c | -1.97 |

## Mispricing alerts, instant fill at the alert price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 338 | 42.3% | 38.9c | +1.44c | +0.62 | 0 |
| 4c | 191 | 37.2% | 33.5c | +1.63c | +0.53 | 0 |
| 6c | 100 | 36.0% | 30.8c | +3.18c | +0.80 | 0 |
| 8c | 45 | 33.3% | 27.7c | +3.63c | +0.58 | 0 |
| 10c | 17 | 47.1% | 28.7c | +16.41c | +1.64 | 0 |

## Mispricing alerts, realistic: you order ~60 s after the push, limit at the alert's max price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 192 | 26.6% | 26.8c | -2.22c | -0.81 | 146 |
| 4c | 109 | 24.8% | 21.5c | +1.24c | +0.33 | 82 |
| 6c | 58 | 22.4% | 19.1c | +1.27c | +0.29 | 42 |
| 8c | 26 | 7.7% | 12.8c | -7.14c | -1.78 | 19 |
| 10c | 10 | 20.0% | 15.3c | +2.73c | +0.30 | 7 |

## Verdict

**Your buy alerts:** only 12 buy signals in 7 days at your settings - too few to judge

**Mispricing alerts (either side) at 4c:** Not proven: +1.2c/contract over 109 trades but t=0.3 (could easily be luck). Paper-trade only.

**Leaning alerts at 75%+: 575 trades, won 85%, paid 85c avg, P&L -2.3c/contract (t=-1.6).**

A t-stat under about 2 means the result is within normal luck. Past windows are not a promise about future ones.
