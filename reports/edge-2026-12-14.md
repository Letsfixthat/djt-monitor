# BTC15 edge test vs real contract prices

664 settled KXBTC15M contracts over the last 7 days (0 dropped for target mismatch). Model: z_all. Alert range: 10 to 4 min left. Costs assumed: 2c fee + 1c Robinhood markup per contract.

Coinbase-vs-index gap moved by about $7.7 within a window (used as extra uncertainty).

## Is the model sharper than the market?

On 8,632 minute-by-minute snapshots: model log loss **0.4983**, market (mid price) **0.4941**. Lower is better.
If the market's number is lower, it already knows more than this model.

## Your buy alerts (side BTC is on, odds beat the price)

Realistic: you order ~60 s after the push, only if the price is still at or under the alert's max. Your settings: 75% sure, 4c edge.

| Sure at least | Edge at least | Trades | Model said | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|---|---|
| 60% | 2c | 52 | 78.7% | 67.3% | 66.0c | -0.71c | -0.12 | 37 |
| 60% | 4c | 25 | 79.7% | 64.0% | 63.5c | -1.52c | -0.17 | 16 |
| 60% | 6c | 6 | 78.5% | 50.0% | 58.8c | -10.83c | -0.62 | 12 |
| 70% | 2c | 41 | 83.6% | 73.2% | 70.8c | +0.40c | +0.06 | 26 |
| 70% | 4c | 21 | 82.6% | 71.4% | 65.8c | +3.67c | +0.41 | 12 |
| 70% | 6c | 5 | 79.0% | 60.0% | 58.4c | -0.40c | -0.02 | 9 |
| 75% | 2c | 32 | 86.6% | 84.4% | 75.1c | +7.30c | +1.18 | 18 |
| 75% **(yours)** | 4c | 14 | 86.3% | 78.6% | 70.6c | +5.93c | +0.57 | 10 |
| 75% | 6c | 3 | 83.0% | 100.0% | 71.7c | +26.33c | +5.36 | 6 |
| 80% | 2c | 26 | 88.6% | 88.5% | 76.7c | +9.74c | +1.56 | 16 |
| 80% | 4c | 12 | 88.7% | 75.0% | 74.4c | -1.42c | -0.12 | 4 |
| 80% | 6c | 2 | 86.0% | 100.0% | 76.0c | +22.00c | +5.50 | 3 |
| 85% | 2c | 20 | 92.2% | 90.0% | 79.9c | +8.07c | +1.24 | 9 |
| 85% | 4c | 10 | 92.0% | 80.0% | 76.6c | +1.40c | +0.11 | 2 |
| 85% | 6c | 1 | 90.6% | 100.0% | 80.0c | +18.00c | +0.00 | 2 |

Picking the best-looking row from this table is how people fool themselves: one week is a small sample. Change settings only if a row looks good for several weeks in a row.

## Baseline: buying the side BTC is on at any price

Buy the side BTC is on the first time it reaches the threshold, ~60 s after the push, at whatever the contract costs then.

| Alert at | Trades | Model said | Won | Avg paid | Avg P&L | t-stat |
|---|---|---|---|---|---|---|
| 60% | 661 | 72.6% | 72.9% | 72.5c | -1.63c | -1.00 |
| 65% | 644 | 75.4% | 75.9% | 75.5c | -1.61c | -1.02 |
| 70% | 604 | 78.7% | 79.6% | 79.1c | -1.43c | -0.92 |
| 75% | 544 | 82.8% | 82.5% | 83.2c | -2.64c | -1.72 |
| 80% | 473 | 86.7% | 87.3% | 87.2c | -1.88c | -1.29 |
| 85% | 389 | 90.5% | 90.2% | 90.6c | -2.33c | -1.63 |
| 90% | 323 | 93.8% | 94.1% | 93.7c | -1.54c | -1.21 |

## Mispricing alerts, instant fill at the alert price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 328 | 46.6% | 47.4c | -2.78c | -1.18 | 0 |
| 4c | 177 | 44.1% | 46.7c | -4.66c | -1.45 | 0 |
| 6c | 87 | 40.2% | 43.8c | -5.53c | -1.19 | 0 |
| 8c | 40 | 35.0% | 40.6c | -7.57c | -1.16 | 0 |
| 10c | 14 | 28.6% | 41.6c | -15.00c | -1.50 | 0 |

## Mispricing alerts, realistic: you order ~60 s after the push, limit at the alert's max price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 184 | 39.7% | 40.3c | -2.65c | -0.89 | 144 |
| 4c | 103 | 35.0% | 36.0c | -3.05c | -0.74 | 74 |
| 6c | 44 | 27.3% | 32.6c | -7.33c | -1.36 | 43 |
| 8c | 17 | 35.3% | 29.1c | +4.24c | +0.41 | 23 |
| 10c | 9 | 22.2% | 31.3c | -11.04c | -1.16 | 5 |

## Verdict

**Your buy alerts:** only 14 buy signals in 7 days at your settings - too few to judge

**Mispricing alerts (either side) at 4c:** No edge after costs: -3.0c/contract over 103 realistic trades. Don't trade these alerts with real money.

**Leaning alerts at 75%+: 544 trades, won 83%, paid 83c avg, P&L -2.6c/contract (t=-1.7).**

A t-stat under about 2 means the result is within normal luck. Past windows are not a promise about future ones.
