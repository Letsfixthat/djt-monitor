# BTC15 edge test vs real contract prices

2848 settled KXBTC15M contracts over the last 30 days (0 dropped for target mismatch). Model: z_all. Alert range: 10 to 4 min left. Costs assumed: 2c fee + 1c Robinhood markup per contract.

Coinbase-vs-index gap moved by about $9.7 within a window (used as extra uncertainty).

## Is the model sharper than the market?

On 37,024 minute-by-minute snapshots: model log loss **0.4843**, market (mid price) **0.4815**. Lower is better.
If the market's number is lower, it already knows more than this model.

## Model + market blend

The model's odds were mixed with the contract's own price (mid of bid and ask), with the weight picked from the data. Each day was scored with a weight fitted on the other 30 days, so the test is out-of-sample. Snapshots used: 22,784 in your alert range.

| Odds from | Log loss (lower = better) |
|---|---|
| Model only | 0.4818 |
| Market price only | 0.4801 |
| Blend: 35% model, 65% market | 0.4790 |

The blend beat the model alone on 22 of 31 days (t=+2.5).

**Adopted.** Live alerts now use 35% model + 65% market for the % and the 'up to' price. Every table below uses the blended odds (out-of-sample).

Your buy alerts (75% sure, 4c edge), realistic fills:

| Odds used | Trades | Odds said | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|---|
| Model only | 38 | 86.2% | 76.3% | 71.1c | +3.26c | +0.48 | 32 |
| Model + market | 0 | - | - | - | - | - | 0 |

## Your buy alerts (side BTC is on, odds beat the price)

Realistic: you order ~60 s after the push, only if the price is still at or under the alert's max. Your settings: 75% sure, 4c edge.

| Sure at least | Edge at least | Trades | Model said | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|---|---|
| 60% | 2c | 4 | 78.2% | 75.0% | 61.3c | +11.75c | +0.56 | 4 |
| 60% | 4c | 0 | - | - | - | - | - | 0 |
| 60% | 6c | 0 | - | - | - | - | - | 0 |
| 70% | 2c | 2 | 85.2% | 100.0% | 70.5c | +27.50c | +2.04 | 3 |
| 70% | 4c | 0 | - | - | - | - | - | 0 |
| 70% | 6c | 0 | - | - | - | - | - | 0 |
| 75% | 2c | 2 | 85.2% | 100.0% | 70.5c | +27.50c | +2.04 | 3 |
| 75% **(yours)** | 4c | 0 | - | - | - | - | - | 0 |
| 75% | 6c | 0 | - | - | - | - | - | 0 |
| 80% | 2c | 2 | 85.2% | 100.0% | 70.5c | +27.50c | +2.04 | 2 |
| 80% | 4c | 0 | - | - | - | - | - | 0 |
| 80% | 6c | 0 | - | - | - | - | - | 0 |
| 85% | 2c | 1 | 88.7% | 100.0% | 84.0c | +14.00c | +0.00 | 2 |
| 85% | 4c | 0 | - | - | - | - | - | 0 |
| 85% | 6c | 0 | - | - | - | - | - | 0 |

Picking the best-looking row from this table is how people fool themselves: one week is a small sample. Change settings only if a row looks good for several weeks in a row.

## Which minutes-left range works best?

Your buy rule (75% sure, 4c edge) tried with other alert ranges. 'Any price' buys the leading side at 75%+ whatever it costs: many more trades, so it shows where the market's prices are fairest (closer to zero = fairer, more negative = the market charges more for that time).

| Minutes left | Trades | Won | Model said | Avg paid | Avg P&L | t | Missed | Any price: trades / P&L |
|---|---|---|---|---|---|---|---|---|
| 14 to 10 | 0 | - | - | - | - | - | 0 | 1261 / -4.11c |
| 12 to 8 | 0 | - | - | - | - | - | 0 | 1760 / -2.55c |
| 10 to 6 | 0 | - | - | - | - | - | 0 | 2106 / -2.37c |
| 10 to 4 **(yours)** | 0 | - | - | - | - | - | 0 | 2482 / -2.26c |
| 8 to 4 | 0 | - | - | - | - | - | 0 | 2410 / -2.34c |
| 6 to 2 | 0 | - | - | - | - | - | 1 | 2682 / -3.76c |

## Time of day (Pacific), your range (10 to 4 min left)

| Contracts opening | Trades | Won | Model said | Avg paid | Avg P&L | t | Missed | Any price: trades / P&L |
|---|---|---|---|---|---|---|---|---|
| Midnight-6 AM | 0 | - | - | - | - | - | 0 | 596 / -5.35c |
| 6 AM-noon | 0 | - | - | - | - | - | 0 | 628 / +0.81c |
| Noon-6 PM | 0 | - | - | - | - | - | 0 | 621 / -3.55c |
| 6 PM-midnight | 0 | - | - | - | - | - | 0 | 637 / -1.13c |

With a week of data most rows hold a few dozen trades or fewer, so gaps of several cents are usually luck. For a fair comparison run the replay with 30 in Days, and only change your range or hours if the same row comes out ahead across several runs.

## Baseline: buying the side BTC is on at any price

Buy the side BTC is on the first time it reaches the threshold, ~60 s after the push, at whatever the contract costs then.

| Alert at | Trades | Model said | Won | Avg paid | Avg P&L | t-stat |
|---|---|---|---|---|---|---|
| 60% | 2840 | 73.7% | 73.7% | 75.0c | -3.33c | -4.33 |
| 65% | 2796 | 76.3% | 76.5% | 77.8c | -3.31c | -4.39 |
| 70% | 2684 | 79.5% | 80.3% | 81.2c | -2.90c | -4.00 |
| 75% | 2482 | 82.8% | 84.2% | 84.5c | -2.26c | -3.23 |
| 80% | 2228 | 86.2% | 87.1% | 87.9c | -2.80c | -4.14 |
| 85% | 1909 | 89.8% | 90.7% | 91.5c | -2.73c | -4.31 |
| 90% | 1508 | 93.4% | 93.8% | 94.8c | -3.03c | -5.15 |

## Mispricing alerts, instant fill at the alert price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 38 | 55.3% | 51.6c | +1.63c | +0.25 | 0 |
| 4c | 13 | 61.5% | 55.2c | +4.31c | +0.38 | 0 |
| 6c | 6 | 83.3% | 52.7c | +28.67c | +1.66 | 0 |
| 8c | 1 | 100.0% | 34.0c | +64.00c | +0.00 | 0 |
| 10c | 0 | - | - | - | - | 0 |

## Mispricing alerts, realistic: you order ~60 s after the push, limit at the alert's max price

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 15 | 33.3% | 37.5c | -6.15c | -0.62 | 23 |
| 4c | 6 | 50.0% | 38.5c | +9.47c | +0.53 | 7 |
| 6c | 2 | 50.0% | 51.5c | -3.50c | -0.10 | 4 |
| 8c | 0 | - | - | - | - | 1 |
| 10c | 0 | - | - | - | - | 0 |

## Verdict

**Your buy alerts:** only 0 buy signals in 30 days at your settings - too few to judge

**Mispricing alerts (either side) at 4c:** Too few signals (6) at your 4c setting to judge. Run 7day_market_replay with more days.

**Leaning alerts at 75%+: 2482 trades, won 84%, paid 84c avg, P&L -2.3c/contract (t=-3.2).**

A t-stat under about 2 means the result is within normal luck. Past windows are not a promise about future ones.
