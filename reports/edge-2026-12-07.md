# BTC15 edge test vs real contract prices

664 settled KXBTC15M contracts over the last 7 days (0 dropped for target mismatch). Model: z_all. Alert range: 10 to 4 min left. Costs assumed: 2c fee + 1c Robinhood markup per contract.

Coinbase-vs-index gap moved by about $12.2 within a window (used as extra uncertainty).

## Is the model sharper than the market?

On 8,632 minute-by-minute snapshots: model log loss **0.4785**, market (mid price) **0.4762**. Lower is better.
If the market's number is lower, it already knows more than this model.

## Leaning alerts at real prices

Buy the side BTC is on the first time it reaches the threshold, ~60 s after the push, at whatever the contract costs then.

| Alert at | Trades | Model said | Won | Avg paid | Avg P&L | t-stat |
|---|---|---|---|---|---|---|
| 60% | 663 | 74.7% | 73.3% | 75.6c | -4.29c | -2.69 |
| 65% | 651 | 76.7% | 76.5% | 78.0c | -3.51c | -2.24 |
| 70% | 621 | 79.7% | 79.4% | 81.2c | -3.81c | -2.48 |
| 75% | 575 | 82.9% | 84.7% | 85.4c | -2.68c | -1.87 |
| 80% | 503 | 86.7% | 88.3% | 89.2c | -2.91c | -2.10 |
| 85% | 430 | 90.3% | 90.9% | 91.9c | -2.93c | -2.18 |
| 90% | 349 | 93.8% | 94.3% | 94.6c | -2.36c | -2.13 |

## Mispricing alerts, instant fill at the alert price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 338 | 42.3% | 38.9c | +1.40c | +0.60 | 0 |
| 4c | 190 | 37.4% | 33.7c | +1.70c | +0.54 | 0 |
| 6c | 100 | 36.0% | 30.8c | +3.18c | +0.80 | 0 |
| 8c | 45 | 33.3% | 27.7c | +3.63c | +0.58 | 0 |
| 10c | 17 | 47.1% | 28.7c | +16.41c | +1.64 | 0 |

## Mispricing alerts, realistic: you order ~60 s after the push, limit at the alert's max price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 192 | 26.6% | 26.8c | -2.22c | -0.81 | 146 |
| 4c | 108 | 25.0% | 21.7c | +1.31c | +0.35 | 82 |
| 6c | 58 | 22.4% | 19.1c | +1.27c | +0.29 | 42 |
| 8c | 26 | 7.7% | 12.8c | -7.14c | -1.78 | 19 |
| 10c | 10 | 20.0% | 15.3c | +2.73c | +0.30 | 7 |

## Verdict

**Mispricing alerts at 4c:** Not proven: +1.3c/contract over 108 trades but t=0.3 (could easily be luck). Paper-trade only.

**Leaning alerts at 75%+: 575 trades, won 85%, paid 85c avg, P&L -2.7c/contract (t=-1.9).**

A t-stat under about 2 means the result is within normal luck. Past windows are not a promise about future ones.
