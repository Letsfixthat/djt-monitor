# BTC15 edge test vs real contract prices

2840 settled KXBTC15M contracts over the last 30 days (0 dropped for target mismatch). Model: z_all. Alert range: 10 to 4 min left. Costs assumed: 2c fee + 1c Robinhood markup per contract.

Coinbase-vs-index gap moved by about $8.9 within a window (used as extra uncertainty).

## Is the model sharper than the market?

On 36,920 minute-by-minute snapshots: model log loss **0.4856**, market (mid price) **0.4815**. Lower is better.
If the market's number is lower, it already knows more than this model.

## Model + market blend

The model's odds were mixed with the contract's own price (mid of bid and ask), with the weight picked from the data. Each day was scored with a weight fitted on the other 30 days, so the test is out-of-sample. Snapshots used: 22,720 in your alert range.

| Odds from | Log loss (lower = better) |
|---|---|
| Model only | 0.4837 |
| Market price only | 0.4801 |
| Blend: 25% model, 75% market | 0.4796 |

The blend beat the model alone on 21 of 31 days (t=+4.0).

**Adopted, info mode.** Your alerts still fire on the model's rule (same number as before). Each one also shows the blend (25% model + 75% market) and is tagged STRONG when the blend agrees the price is worth it after costs. Tables below use the model's rule.

Your buy alerts (75% sure, 4c edge), realistic fills:

| Alerts | Trades | Odds said | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|---|
| Model's rule (info mode) | 34 | 86.3% | 79.4% | 70.7c | +6.68c | +1.04 | 31 |
| ...tagged STRONG (blend agrees) | 9 | 87.7% | 88.9% | 72.3c | +14.56c | +1.20 | 5 |
| ...not tagged (blend says pricey) | 25 | 85.8% | 76.0% | 70.2c | +3.84c | +0.50 | 26 |
| Blend's rule only (strict mode) | 0 | - | - | - | - | - | 0 |

If STRONG alerts keep doing clearly better than untagged ones over several runs, favor them (or size them a little bigger). Untagged alerts are the ones the market price disagrees with.

## Your buy alerts (side BTC is on, odds beat the price)

Realistic: you order ~60 s after the push, only if the price is still at or under the alert's max. Your settings: 75% sure, 4c edge.

| Sure at least | Edge at least | Trades | Model said | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|---|---|
| 60% | 2c | 133 | 80.0% | 66.2% | 66.5c | -2.35c | -0.61 | 116 |
| 60% | 4c | 53 | 80.2% | 66.0% | 64.8c | -0.77c | -0.13 | 52 |
| 60% | 6c | 21 | 79.8% | 71.4% | 64.6c | +4.86c | +0.53 | 20 |
| 70% | 2c | 110 | 84.1% | 70.0% | 71.3c | -3.29c | -0.80 | 79 |
| 70% | 4c | 46 | 82.7% | 71.7% | 67.2c | +2.54c | +0.42 | 37 |
| 70% | 6c | 18 | 82.9% | 77.8% | 66.9c | +8.89c | +1.03 | 16 |
| 75% | 2c | 89 | 87.1% | 76.4% | 74.7c | -0.27c | -0.06 | 69 |
| 75% **(yours)** | 4c | 34 | 86.3% | 79.4% | 70.7c | +6.68c | +1.04 | 31 |
| 75% | 6c | 14 | 86.3% | 92.9% | 71.3c | +19.57c | +2.46 | 12 |
| 80% | 2c | 67 | 89.2% | 83.6% | 76.9c | +4.63c | +1.04 | 56 |
| 80% | 4c | 25 | 89.6% | 84.0% | 74.8c | +7.20c | +1.04 | 22 |
| 80% | 6c | 9 | 89.2% | 88.9% | 74.6c | +12.33c | +1.02 | 8 |
| 85% | 2c | 49 | 92.2% | 81.6% | 79.6c | -0.01c | -0.00 | 42 |
| 85% | 4c | 18 | 93.0% | 83.3% | 78.6c | +2.72c | +0.30 | 18 |
| 85% | 6c | 7 | 92.6% | 71.4% | 78.3c | -8.86c | -0.45 | 4 |

Picking the best-looking row from this table is how people fool themselves: one week is a small sample. Change settings only if a row looks good for several weeks in a row.

## Which minutes-left range works best?

Your buy rule (75% sure, 4c edge) tried with other alert ranges. 'Any price' buys the leading side at 75%+ whatever it costs: many more trades, so it shows where the market's prices are fairest (closer to zero = fairer, more negative = the market charges more for that time).

| Minutes left | Trades | Won | Model said | Avg paid | Avg P&L | t | Missed | Any price: trades / P&L |
|---|---|---|---|---|---|---|---|---|
| 14 to 10 | 38 | 74% | 87% | 72c | +0.03c | +0.0 | 21 | 1200 / -2.16c |
| 12 to 8 | 41 | 78% | 87% | 71c | +5.10c | +0.9 | 29 | 1674 / -1.75c |
| 10 to 6 | 34 | 79% | 86% | 71c | +6.68c | +1.0 | 25 | 1993 / -1.72c |
| 10 to 4 **(yours)** | 34 | 79% | 86% | 71c | +6.68c | +1.0 | 31 | 2388 / -1.87c |
| 8 to 4 | 16 | 81% | 87% | 73c | +5.87c | +0.6 | 29 | 2307 / -2.61c |
| 6 to 2 | 12 | 58% | 87% | 63c | -6.75c | -0.5 | 15 | 2574 / -3.65c |

## Time of day (Pacific), your range (10 to 4 min left)

| Contracts opening | Trades | Won | Model said | Avg paid | Avg P&L | t | Missed | Any price: trades / P&L |
|---|---|---|---|---|---|---|---|---|
| Midnight-6 AM | 2 | 0% | 78% | 60c | -62.00c | -5.2 | 1 | 557 / -2.45c |
| 6 AM-noon | 9 | 67% | 86% | 69c | -4.33c | -0.3 | 8 | 590 / -1.04c |
| Noon-6 PM | 9 | 89% | 90% | 76c | +10.89c | +1.1 | 9 | 614 / -2.63c |
| 6 PM-midnight | 14 | 93% | 85% | 70c | +20.86c | +2.9 | 13 | 627 / -1.38c |

With a week of data most rows hold a few dozen trades or fewer, so gaps of several cents are usually luck. For a fair comparison run the replay with 30 in Days, and only change your range or hours if the same row comes out ahead across several runs.

## Baseline: buying the side BTC is on at any price

Buy the side BTC is on the first time it reaches the threshold, ~60 s after the push, at whatever the contract costs then.

| Alert at | Trades | Model said | Won | Avg paid | Avg P&L | t-stat |
|---|---|---|---|---|---|---|
| 60% | 2818 | 73.4% | 74.7% | 74.4c | -1.73c | -2.24 |
| 65% | 2749 | 76.1% | 77.8% | 77.4c | -1.57c | -2.08 |
| 70% | 2602 | 79.4% | 81.1% | 80.8c | -1.71c | -2.34 |
| 75% | 2388 | 82.8% | 84.6% | 84.5c | -1.87c | -2.65 |
| 80% | 2081 | 86.5% | 88.2% | 88.1c | -1.91c | -2.81 |
| 85% | 1753 | 90.2% | 90.8% | 91.2c | -2.35c | -3.54 |
| 90% | 1422 | 93.8% | 93.7% | 94.2c | -2.55c | -4.19 |

## Mispricing alerts, instant fill at the alert price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 1363 | 40.4% | 40.6c | -2.13c | -1.84 | 0 |
| 4c | 739 | 38.3% | 38.7c | -2.38c | -1.51 | 0 |
| 6c | 358 | 33.5% | 35.3c | -3.79c | -1.73 | 0 |
| 8c | 166 | 35.5% | 35.0c | -1.49c | -0.44 | 0 |
| 10c | 78 | 34.6% | 34.2c | -1.59c | -0.33 | 0 |

## Mispricing alerts, realistic: you order ~60 s after the push, limit at the alert's max price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 786 | 30.0% | 30.6c | -2.55c | -1.83 | 577 |
| 4c | 419 | 28.4% | 28.0c | -1.61c | -0.83 | 320 |
| 6c | 190 | 22.1% | 23.3c | -3.22c | -1.26 | 168 |
| 8c | 87 | 26.4% | 22.6c | +1.81c | +0.43 | 79 |
| 10c | 41 | 26.8% | 23.1c | +1.77c | +0.28 | 37 |

## Verdict

**Your buy alerts:** +6.7c/contract over 34 trades, won 79% - slight edge, not proven yet

**Mispricing alerts (either side) at 4c:** No edge after costs: -1.6c/contract over 419 realistic trades. Don't trade these alerts with real money.

**Leaning alerts at 75%+: 2388 trades, won 85%, paid 84c avg, P&L -1.9c/contract (t=-2.7).**

A t-stat under about 2 means the result is within normal luck. Past windows are not a promise about future ones.
