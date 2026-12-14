# BTC15 edge test vs real contract prices

2848 settled KXBTC15M contracts over the last 30 days (0 dropped for target mismatch). Model: z_all. Alert range: 10 to 4 min left. Costs assumed: 2c fee + 1c Robinhood markup per contract.

Coinbase-vs-index gap moved by about $9.7 within a window (used as extra uncertainty).

## Is the model sharper than the market?

On 37,024 minute-by-minute snapshots: model log loss **0.4842**, market (mid price) **0.4815**. Lower is better.
If the market's number is lower, it already knows more than this model.

## Your buy alerts (side BTC is on, odds beat the price)

Realistic: you order ~60 s after the push, only if the price is still at or under the alert's max. Your settings: 75% sure, 4c edge.

| Sure at least | Edge at least | Trades | Model said | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|---|---|
| 60% | 2c | 137 | 80.8% | 69.3% | 67.6c | -0.24c | -0.06 | 121 |
| 60% | 4c | 59 | 80.9% | 69.5% | 65.0c | +2.46c | +0.42 | 45 |
| 60% | 6c | 17 | 80.6% | 70.6% | 63.6c | +5.00c | +0.46 | 21 |
| 70% | 2c | 108 | 85.3% | 70.4% | 71.8c | -3.45c | -0.83 | 94 |
| 70% | 4c | 50 | 83.8% | 70.0% | 67.7c | +0.30c | +0.05 | 36 |
| 70% | 6c | 15 | 82.9% | 66.7% | 63.7c | +1.00c | +0.09 | 16 |
| 75% | 2c | 92 | 87.4% | 78.3% | 74.9c | +1.36c | +0.32 | 75 |
| 75% **(yours)** | 4c | 38 | 86.2% | 76.3% | 71.1c | +3.26c | +0.48 | 32 |
| 75% | 6c | 11 | 86.2% | 90.9% | 70.2c | +18.73c | +1.85 | 12 |
| 80% | 2c | 72 | 88.9% | 83.3% | 76.4c | +4.94c | +1.11 | 70 |
| 80% | 4c | 30 | 88.7% | 80.0% | 74.2c | +3.83c | +0.52 | 23 |
| 80% | 6c | 9 | 88.3% | 88.9% | 72.8c | +14.11c | +1.15 | 6 |
| 85% | 2c | 52 | 92.3% | 78.8% | 79.8c | -3.00c | -0.54 | 47 |
| 85% | 4c | 20 | 92.3% | 70.0% | 76.4c | -8.40c | -0.81 | 16 |
| 85% | 6c | 5 | 92.5% | 80.0% | 76.2c | +1.80c | +0.09 | 4 |

Picking the best-looking row from this table is how people fool themselves: one week is a small sample. Change settings only if a row looks good for several weeks in a row.

## Which minutes-left range works best?

Your buy rule (75% sure, 4c edge) tried with other alert ranges. 'Any price' buys the leading side at 75%+ whatever it costs: many more trades, so it shows where the market's prices are fairest (closer to zero = fairer, more negative = the market charges more for that time).

| Minutes left | Trades | Won | Model said | Avg paid | Avg P&L | t | Missed | Any price: trades / P&L |
|---|---|---|---|---|---|---|---|---|
| 14 to 10 | 35 | 74% | 86% | 71c | +1.49c | +0.2 | 25 | 1254 / -4.28c |
| 12 to 8 | 42 | 81% | 87% | 72c | +6.60c | +1.2 | 30 | 1703 / -2.34c |
| 10 to 6 | 34 | 76% | 86% | 71c | +3.65c | +0.5 | 26 | 2019 / -2.29c |
| 10 to 4 **(yours)** | 38 | 76% | 86% | 71c | +3.26c | +0.5 | 32 | 2399 / -2.28c |
| 8 to 4 | 19 | 79% | 87% | 74c | +3.42c | +0.4 | 29 | 2307 / -2.71c |
| 6 to 2 | 14 | 57% | 86% | 63c | -8.15c | -0.7 | 13 | 2597 / -3.71c |

## Time of day (Pacific), your range (10 to 4 min left)

| Contracts opening | Trades | Won | Model said | Avg paid | Avg P&L | t | Missed | Any price: trades / P&L |
|---|---|---|---|---|---|---|---|---|
| Midnight-6 AM | 4 | 25% | 84% | 66c | -43.25c | -1.7 | 3 | 575 / -5.34c |
| 6 AM-noon | 6 | 67% | 87% | 69c | -4.67c | -0.2 | 7 | 596 / -0.03c |
| Noon-6 PM | 13 | 85% | 88% | 74c | +8.46c | +0.9 | 10 | 615 / -3.31c |
| 6 PM-midnight | 15 | 87% | 85% | 70c | +14.33c | +1.6 | 12 | 613 / -0.58c |

With a week of data most rows hold a few dozen trades or fewer, so gaps of several cents are usually luck. For a fair comparison run the replay with 30 in Days, and only change your range or hours if the same row comes out ahead across several runs.

## Baseline: buying the side BTC is on at any price

Buy the side BTC is on the first time it reaches the threshold, ~60 s after the push, at whatever the contract costs then.

| Alert at | Trades | Model said | Won | Avg paid | Avg P&L | t-stat |
|---|---|---|---|---|---|---|
| 60% | 2834 | 73.7% | 74.1% | 75.2c | -3.09c | -4.02 |
| 65% | 2773 | 76.3% | 77.5% | 77.9c | -2.44c | -3.27 |
| 70% | 2626 | 79.5% | 80.7% | 81.2c | -2.50c | -3.42 |
| 75% | 2399 | 83.0% | 84.6% | 84.9c | -2.28c | -3.25 |
| 80% | 2131 | 86.7% | 87.8% | 88.3c | -2.52c | -3.72 |
| 85% | 1791 | 90.3% | 90.4% | 91.4c | -2.96c | -4.44 |
| 90% | 1428 | 93.9% | 94.0% | 94.4c | -2.38c | -4.02 |

## Mispricing alerts, instant fill at the alert price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 1397 | 42.1% | 40.9c | -0.86c | -0.74 | 0 |
| 4c | 761 | 37.8% | 37.1c | -1.25c | -0.80 | 0 |
| 6c | 373 | 36.7% | 34.4c | +0.35c | +0.16 | 0 |
| 8c | 178 | 37.6% | 33.7c | +1.96c | +0.59 | 0 |
| 10c | 80 | 38.8% | 34.5c | +2.23c | +0.47 | 0 |

## Mispricing alerts, realistic: you order ~60 s after the push, limit at the alert's max price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 793 | 29.9% | 30.0c | -2.12c | -1.53 | 604 |
| 4c | 454 | 28.6% | 26.6c | -0.01c | -0.00 | 307 |
| 6c | 203 | 22.2% | 23.1c | -2.94c | -1.20 | 170 |
| 8c | 101 | 25.7% | 22.8c | +0.90c | +0.24 | 77 |
| 10c | 43 | 27.9% | 22.4c | +3.53c | +0.60 | 37 |

## Verdict

**Your buy alerts:** +3.3c/contract over 38 trades, won 76% - slight edge, not proven yet

**Mispricing alerts (either side) at 4c:** No edge after costs: -0.0c/contract over 454 realistic trades. Don't trade these alerts with real money.

**Leaning alerts at 75%+: 2399 trades, won 85%, paid 85c avg, P&L -2.3c/contract (t=-3.3).**

A t-stat under about 2 means the result is within normal luck. Past windows are not a promise about future ones.
