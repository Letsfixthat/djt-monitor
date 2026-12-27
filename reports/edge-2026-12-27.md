# BTC15 edge test vs real contract prices

2848 settled KXBTC15M contracts over the last 30 days (0 dropped for target mismatch). Model: z_all. Alert range: 10 to 4 min left. Costs assumed: 2c fee + 1c Robinhood markup per contract.

Coinbase-vs-index gap moved by about $8.4 within a window (used as extra uncertainty).

## Is the model sharper than the market?

On 37,024 minute-by-minute snapshots: model log loss **0.4870**, market (mid price) **0.4831**. Lower is better.
If the market's number is lower, it already knows more than this model.

## Model + market blend

The model's odds were mixed with the contract's own price (mid of bid and ask), with the weight picked from the data. Each day was scored with a weight fitted on the other 30 days, so the test is out-of-sample. Snapshots used: 22,784 in your alert range.

| Odds from | Log loss (lower = better) |
|---|---|
| Model only | 0.4840 |
| Market price only | 0.4805 |
| Blend: 25% model, 75% market | 0.4799 |

The blend beat the model alone on 22 of 31 days (t=+4.4).

**Adopted, info mode.** Your alerts still fire on the model's rule (same number as before). Each one also shows the blend (25% model + 75% market) and is tagged STRONG when the blend agrees the price is worth it after costs. Tables below use the model's rule.

Your buy alerts (75% sure, 4c edge), realistic fills:

| Alerts | Trades | Odds said | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|---|
| Model's rule (info mode) | 33 | 86.5% | 81.8% | 71.0c | +8.85c | +1.47 | 31 |
| ...tagged STRONG (blend agrees) | 9 | 89.9% | 100.0% | 74.6c | +23.44c | +6.59 | 6 |
| ...not tagged (blend says pricey) | 24 | 85.2% | 75.0% | 69.6c | +3.37c | +0.42 | 25 |
| Blend's rule only (strict mode) | 0 | - | - | - | - | - | 0 |

If STRONG alerts keep doing clearly better than untagged ones over several runs, favor them (or size them a little bigger). Untagged alerts are the ones the market price disagrees with.

## Your buy alerts (side BTC is on, odds beat the price)

Realistic: you order ~60 s after the push, only if the price is still at or under the alert's max. Your settings: 75% sure, 4c edge.

| Sure at least | Edge at least | Trades | Model said | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|---|---|
| 60% | 2c | 132 | 80.2% | 65.9% | 67.1c | -3.22c | -0.85 | 118 |
| 60% | 4c | 53 | 80.6% | 67.9% | 65.5c | +0.45c | +0.08 | 54 |
| 60% | 6c | 19 | 79.3% | 78.9% | 64.4c | +12.58c | +1.53 | 21 |
| 70% | 2c | 108 | 84.3% | 70.4% | 71.8c | -3.40c | -0.85 | 81 |
| 70% | 4c | 46 | 83.0% | 73.9% | 67.6c | +4.35c | +0.75 | 37 |
| 70% | 6c | 16 | 82.4% | 87.5% | 65.7c | +19.81c | +3.18 | 16 |
| 75% | 2c | 89 | 87.2% | 78.7% | 75.2c | +1.47c | +0.35 | 70 |
| 75% **(yours)** | 4c | 33 | 86.5% | 81.8% | 71.0c | +8.85c | +1.47 | 31 |
| 75% | 6c | 13 | 85.3% | 100.0% | 69.2c | +28.77c | +13.41 | 12 |
| 80% | 2c | 67 | 89.2% | 85.1% | 76.8c | +6.23c | +1.48 | 57 |
| 80% | 4c | 24 | 90.0% | 87.5% | 75.3c | +10.21c | +1.68 | 22 |
| 80% | 6c | 8 | 88.1% | 100.0% | 71.6c | +26.37c | +6.53 | 8 |
| 85% | 2c | 49 | 92.3% | 85.7% | 80.1c | +3.58c | +0.73 | 39 |
| 85% | 4c | 18 | 93.2% | 88.9% | 79.3c | +7.61c | +0.98 | 18 |
| 85% | 6c | 6 | 91.6% | 83.3% | 75.0c | +6.33c | +0.33 | 4 |

Picking the best-looking row from this table is how people fool themselves: one week is a small sample. Change settings only if a row looks good for several weeks in a row.

## Which minutes-left range works best?

Your buy rule (75% sure, 4c edge) tried with other alert ranges. 'Any price' buys the leading side at 75%+ whatever it costs: many more trades, so it shows where the market's prices are fairest (closer to zero = fairer, more negative = the market charges more for that time).

| Minutes left | Trades | Won | Model said | Avg paid | Avg P&L | t | Missed | Any price: trades / P&L |
|---|---|---|---|---|---|---|---|---|
| 14 to 10 | 41 | 73% | 86% | 71c | -0.27c | -0.0 | 19 | 1194 / -2.17c |
| 12 to 8 | 42 | 79% | 87% | 71c | +5.88c | +1.0 | 29 | 1666 / -1.54c |
| 10 to 6 | 33 | 82% | 87% | 71c | +8.85c | +1.5 | 26 | 1990 / -1.63c |
| 10 to 4 **(yours)** | 33 | 82% | 87% | 71c | +8.85c | +1.5 | 31 | 2382 / -1.80c |
| 8 to 4 | 14 | 86% | 88% | 74c | +9.79c | +1.0 | 29 | 2301 / -2.77c |
| 6 to 2 | 12 | 58% | 88% | 65c | -8.67c | -0.7 | 14 | 2576 / -3.89c |

## Time of day (Pacific), your range (10 to 4 min left)

| Contracts opening | Trades | Won | Model said | Avg paid | Avg P&L | t | Missed | Any price: trades / P&L |
|---|---|---|---|---|---|---|---|---|
| Midnight-6 AM | 2 | 0% | 78% | 60c | -62.00c | -5.2 | 2 | 565 / -3.05c |
| 6 AM-noon | 7 | 71% | 85% | 67c | +2.57c | +0.2 | 8 | 578 / -0.32c |
| Noon-6 PM | 9 | 89% | 90% | 76c | +10.89c | +1.1 | 9 | 613 / -2.05c |
| 6 PM-midnight | 15 | 93% | 86% | 71c | +20.00c | +3.0 | 12 | 626 / -1.81c |

With a week of data most rows hold a few dozen trades or fewer, so gaps of several cents are usually luck. For a fair comparison run the replay with 30 in Days, and only change your range or hours if the same row comes out ahead across several runs.

## Baseline: buying the side BTC is on at any price

Buy the side BTC is on the first time it reaches the threshold, ~60 s after the push, at whatever the contract costs then.

| Alert at | Trades | Model said | Won | Avg paid | Avg P&L | t-stat |
|---|---|---|---|---|---|---|
| 60% | 2826 | 73.4% | 74.7% | 74.4c | -1.67c | -2.17 |
| 65% | 2757 | 76.1% | 77.7% | 77.3c | -1.60c | -2.12 |
| 70% | 2602 | 79.4% | 81.2% | 80.9c | -1.74c | -2.37 |
| 75% | 2382 | 82.8% | 84.6% | 84.4c | -1.80c | -2.56 |
| 80% | 2072 | 86.5% | 88.1% | 88.0c | -1.91c | -2.79 |
| 85% | 1743 | 90.3% | 90.9% | 91.2c | -2.30c | -3.46 |
| 90% | 1418 | 93.8% | 93.8% | 94.3c | -2.48c | -4.12 |

## Mispricing alerts, instant fill at the alert price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 1379 | 40.3% | 40.5c | -2.21c | -1.92 | 0 |
| 4c | 757 | 38.7% | 38.9c | -2.17c | -1.38 | 0 |
| 6c | 367 | 33.5% | 35.5c | -3.97c | -1.84 | 0 |
| 8c | 171 | 36.8% | 35.1c | -0.28c | -0.08 | 0 |
| 10c | 82 | 37.8% | 33.7c | +2.07c | +0.42 | 0 |

## Mispricing alerts, realistic: you order ~60 s after the push, limit at the alert's max price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 785 | 29.3% | 30.7c | -3.40c | -2.47 | 594 |
| 4c | 426 | 28.4% | 28.2c | -1.84c | -0.95 | 331 |
| 6c | 196 | 21.9% | 23.9c | -3.99c | -1.56 | 171 |
| 8c | 82 | 26.8% | 22.8c | +2.01c | +0.48 | 89 |
| 10c | 40 | 27.5% | 22.5c | +2.99c | +0.49 | 42 |

## Verdict

**Your buy alerts:** +8.8c/contract over 33 trades, won 82% - slight edge, not proven yet

**Mispricing alerts (either side) at 4c:** No edge after costs: -1.8c/contract over 426 realistic trades. Don't trade these alerts with real money.

**Leaning alerts at 75%+: 2382 trades, won 85%, paid 84c avg, P&L -1.8c/contract (t=-2.6).**

A t-stat under about 2 means the result is within normal luck. Past windows are not a promise about future ones.
