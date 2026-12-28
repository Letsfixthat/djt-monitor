# BTC15 edge test vs real contract prices

2848 settled KXBTC15M contracts over the last 30 days (0 dropped for target mismatch). Model: z_all. Alert range: 10 to 4 min left. Costs assumed: 2c fee + 1c Robinhood markup per contract.

Coinbase-vs-index gap moved by about $8.5 within a window (used as extra uncertainty).

## Is the model sharper than the market?

On 37,024 minute-by-minute snapshots: model log loss **0.4849**, market (mid price) **0.4809**. Lower is better.
If the market's number is lower, it already knows more than this model.

## Model + market blend

The model's odds were mixed with the contract's own price (mid of bid and ask), with the weight picked from the data. Each day was scored with a weight fitted on the other 30 days, so the test is out-of-sample. Snapshots used: 22,784 in your alert range.

| Odds from | Log loss (lower = better) |
|---|---|
| Model only | 0.4817 |
| Market price only | 0.4780 |
| Blend: 25% model, 75% market | 0.4774 |

The blend beat the model alone on 22 of 31 days (t=+4.5).

**Adopted, info mode.** Your alerts still fire on the model's rule (same number as before). Each one also shows the blend (25% model + 75% market) and is tagged STRONG when the blend agrees the price is worth it after costs. Tables below use the model's rule.

Your buy alerts (75% sure, 4c edge), realistic fills:

| Alerts | Trades | Odds said | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|---|
| Model's rule (info mode) | 32 | 86.7% | 81.2% | 70.6c | +8.69c | +1.40 | 29 |
| ...tagged STRONG (blend agrees) | 7 | 88.4% | 100.0% | 73.4c | +24.57c | +5.41 | 5 |
| ...not tagged (blend says pricey) | 25 | 86.2% | 76.0% | 69.8c | +4.24c | +0.55 | 24 |
| Blend's rule only (strict mode) | 0 | - | - | - | - | - | 0 |

If STRONG alerts keep doing clearly better than untagged ones over several runs, favor them (or size them a little bigger). Untagged alerts are the ones the market price disagrees with.

## Your buy alerts (side BTC is on, odds beat the price)

Realistic: you order ~60 s after the push, only if the price is still at or under the alert's max. Your settings: 75% sure, 4c edge.

| Sure at least | Edge at least | Trades | Model said | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|---|---|
| 60% | 2c | 128 | 79.8% | 65.6% | 66.5c | -2.91c | -0.75 | 116 |
| 60% | 4c | 52 | 80.2% | 69.2% | 64.9c | +2.33c | +0.40 | 50 |
| 60% | 6c | 18 | 79.4% | 77.8% | 64.4c | +11.39c | +1.32 | 22 |
| 70% | 2c | 103 | 84.3% | 69.9% | 71.4c | -3.48c | -0.84 | 81 |
| 70% | 4c | 44 | 83.3% | 75.0% | 67.2c | +5.75c | +0.99 | 35 |
| 70% | 6c | 15 | 83.1% | 86.7% | 67.1c | +17.53c | +2.70 | 16 |
| 75% | 2c | 86 | 87.2% | 77.9% | 74.9c | +1.03c | +0.24 | 68 |
| 75% **(yours)** | 4c | 32 | 86.7% | 81.2% | 70.6c | +8.69c | +1.40 | 29 |
| 75% | 6c | 12 | 86.4% | 100.0% | 71.3c | +26.67c | +10.91 | 12 |
| 80% | 2c | 64 | 89.0% | 84.4% | 76.2c | +6.15c | +1.40 | 53 |
| 80% | 4c | 24 | 89.4% | 83.3% | 73.0c | +8.33c | +1.26 | 20 |
| 80% | 6c | 7 | 88.0% | 100.0% | 73.0c | +25.00c | +5.56 | 9 |
| 85% | 2c | 45 | 92.1% | 86.7% | 79.3c | +5.34c | +1.07 | 37 |
| 85% | 4c | 17 | 92.8% | 88.2% | 77.8c | +8.41c | +1.01 | 16 |
| 85% | 6c | 5 | 91.6% | 80.0% | 77.2c | +0.80c | +0.04 | 4 |

Picking the best-looking row from this table is how people fool themselves: one week is a small sample. Change settings only if a row looks good for several weeks in a row.

## Which minutes-left range works best?

Your buy rule (75% sure, 4c edge) tried with other alert ranges. 'Any price' buys the leading side at 75%+ whatever it costs: many more trades, so it shows where the market's prices are fairest (closer to zero = fairer, more negative = the market charges more for that time).

| Minutes left | Trades | Won | Model said | Avg paid | Avg P&L | t | Missed | Any price: trades / P&L |
|---|---|---|---|---|---|---|---|---|
| 14 to 10 | 40 | 72% | 86% | 71c | -0.70c | -0.1 | 19 | 1200 / -2.25c |
| 12 to 8 | 41 | 78% | 87% | 70c | +6.07c | +1.0 | 28 | 1671 / -1.57c |
| 10 to 6 | 32 | 81% | 87% | 71c | +8.69c | +1.4 | 25 | 1995 / -1.65c |
| 10 to 4 **(yours)** | 32 | 81% | 87% | 71c | +8.69c | +1.4 | 29 | 2390 / -1.83c |
| 8 to 4 | 12 | 83% | 86% | 72c | +9.25c | +0.8 | 27 | 2312 / -2.65c |
| 6 to 2 | 10 | 50% | 87% | 64c | -15.60c | -1.1 | 14 | 2582 / -3.83c |

## Time of day (Pacific), your range (10 to 4 min left)

| Contracts opening | Trades | Won | Model said | Avg paid | Avg P&L | t | Missed | Any price: trades / P&L |
|---|---|---|---|---|---|---|---|---|
| Midnight-6 AM | 2 | 0% | 78% | 60c | -62.00c | -5.2 | 2 | 565 / -3.04c |
| 6 AM-noon | 7 | 71% | 85% | 67c | +2.57c | +0.2 | 8 | 577 / -0.32c |
| Noon-6 PM | 8 | 88% | 91% | 75c | +10.50c | +1.0 | 7 | 619 / -1.99c |
| 6 PM-midnight | 15 | 93% | 86% | 71c | +20.00c | +3.0 | 12 | 629 / -1.96c |

With a week of data most rows hold a few dozen trades or fewer, so gaps of several cents are usually luck. For a fair comparison run the replay with 30 in Days, and only change your range or hours if the same row comes out ahead across several runs.

## Baseline: buying the side BTC is on at any price

Buy the side BTC is on the first time it reaches the threshold, ~60 s after the push, at whatever the contract costs then.

| Alert at | Trades | Model said | Won | Avg paid | Avg P&L | t-stat |
|---|---|---|---|---|---|---|
| 60% | 2827 | 73.4% | 74.8% | 74.5c | -1.60c | -2.08 |
| 65% | 2757 | 76.1% | 77.9% | 77.4c | -1.50c | -2.00 |
| 70% | 2607 | 79.4% | 81.2% | 80.9c | -1.72c | -2.36 |
| 75% | 2390 | 82.8% | 84.6% | 84.4c | -1.83c | -2.60 |
| 80% | 2080 | 86.5% | 88.2% | 88.1c | -1.87c | -2.76 |
| 85% | 1753 | 90.2% | 91.2% | 91.3c | -2.14c | -3.27 |
| 90% | 1424 | 93.8% | 93.9% | 94.3c | -2.41c | -4.05 |

## Mispricing alerts, instant fill at the alert price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 1380 | 39.9% | 40.3c | -2.45c | -2.14 | 0 |
| 4c | 755 | 37.9% | 38.3c | -2.40c | -1.53 | 0 |
| 6c | 372 | 33.3% | 35.1c | -3.80c | -1.79 | 0 |
| 8c | 170 | 34.7% | 34.0c | -1.28c | -0.38 | 0 |
| 10c | 82 | 36.6% | 32.9c | +1.68c | +0.34 | 0 |

## Mispricing alerts, realistic: you order ~60 s after the push, limit at the alert's max price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 793 | 28.8% | 30.3c | -3.51c | -2.57 | 587 |
| 4c | 428 | 27.1% | 27.5c | -2.44c | -1.28 | 327 |
| 6c | 198 | 21.7% | 23.3c | -3.61c | -1.45 | 174 |
| 8c | 85 | 24.7% | 21.4c | +1.28c | +0.32 | 85 |
| 10c | 41 | 29.3% | 22.7c | +4.55c | +0.73 | 41 |

## Verdict

**Your buy alerts:** +8.7c/contract over 32 trades, won 81% - slight edge, not proven yet

**Mispricing alerts (either side) at 4c:** No edge after costs: -2.4c/contract over 428 realistic trades. Don't trade these alerts with real money.

**Leaning alerts at 75%+: 2390 trades, won 85%, paid 84c avg, P&L -1.8c/contract (t=-2.6).**

A t-stat under about 2 means the result is within normal luck. Past windows are not a promise about future ones.
