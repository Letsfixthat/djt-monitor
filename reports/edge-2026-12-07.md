# BTC15 edge test vs real contract prices

664 settled KXBTC15M contracts over the last 7 days (0 dropped for target mismatch). Model: z_only. Costs assumed: 2c fee + 1c Robinhood markup per contract.

Coinbase-vs-index gap moved by about $11.9 within a window (used as extra uncertainty).

## Is the model sharper than the market?

On 8,632 minute-by-minute snapshots: model log loss **0.4822**, market (mid price) **0.4780**. Lower is better.
If the market's number is lower, it already knows more than this model and any 'edge' the model sees is mostly its own error.

## Paper trades (first alert per window, 1 contract)

**Instant fill at the alert price**

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 472 | 40.7% | 38.6c | +0.04c | +0.02 | 0 |
| 4c | 312 | 36.2% | 33.8c | +0.44c | +0.19 | 0 |
| 6c | 193 | 34.2% | 31.6c | +0.58c | +0.20 | 0 |
| 8c | 115 | 37.4% | 30.5c | +4.88c | +1.26 | 0 |
| 10c | 57 | 33.3% | 29.9c | +1.47c | +0.33 | 0 |

**Realistic: you order ~60 s after the push, limit at the alert's max price**

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 270 | 28.1% | 26.3c | -0.17c | -0.07 | 202 |
| 4c | 178 | 23.0% | 20.7c | +0.32c | +0.12 | 134 |
| 6c | 120 | 16.7% | 16.7c | -2.00c | -0.70 | 73 |
| 8c | 68 | 16.2% | 16.3c | -2.12c | -0.55 | 47 |
| 10c | 39 | 10.3% | 12.3c | -4.00c | -1.20 | 18 |

## Verdict at your 4c setting

Not proven: +0.3c/contract over 178 trades but t=0.1 (could easily be luck). Paper-trade only.

A t-stat under about 2 means the result is within normal luck. Past windows are not a promise about future ones.
