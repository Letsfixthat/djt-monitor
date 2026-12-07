# BTC15 edge test vs real contract prices

664 settled KXBTC15M contracts over the last 7 days (0 dropped for target mismatch). Model: z_only. Costs assumed: 2c fee + 1c Robinhood markup per contract.

Coinbase-vs-index gap moved by about $12.0 within a window (used as extra uncertainty).

## Is the model sharper than the market?

On 8,632 minute-by-minute snapshots: model log loss **0.4826**, market (mid price) **0.4784**. Lower is better.
If the market's number is lower, it already knows more than this model and any 'edge' the model sees is mostly its own error.

## Paper trades (first alert per window, 1 contract)

**Instant fill at the alert price**

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 357 | 38.9% | 37.6c | -0.68c | -0.30 | 0 |
| 4c | 205 | 36.1% | 33.7c | +0.36c | +0.12 | 0 |
| 6c | 115 | 32.2% | 31.7c | -1.55c | -0.43 | 0 |
| 8c | 52 | 30.8% | 26.6c | +2.13c | +0.40 | 0 |
| 10c | 28 | 35.7% | 29.7c | +4.01c | +0.57 | 0 |

**Realistic: you order ~60 s after the push, limit at the alert's max price**

| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |
|---|---|---|---|---|---|---|
| 2c | 205 | 25.9% | 26.5c | -2.62c | -0.96 | 152 |
| 4c | 112 | 23.2% | 21.1c | +0.15c | +0.04 | 93 |
| 6c | 69 | 17.4% | 19.4c | -4.04c | -1.07 | 46 |
| 8c | 31 | 16.1% | 13.2c | +0.91c | +0.19 | 21 |
| 10c | 17 | 5.9% | 9.3c | -5.38c | -1.49 | 11 |

## Verdict at your 4c setting

Not proven: +0.1c/contract over 112 trades but t=0.0 (could easily be luck). Paper-trade only.

A t-stat under about 2 means the result is within normal luck. Past windows are not a promise about future ones.
