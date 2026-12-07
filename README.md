# BTC15: 15-minute Bitcoin contract alerts

Push alerts to your phone (ntfy) about the **BTC 15 min** contracts in the Robinhood app. You place any trade yourself in Robinhood. Robinhood has no API for event contracts, so this tool never trades.

## The contract

Each BTC 15-minute contract (Kalshi series KXBTC15M, offered in Robinhood) pays $1 if Bitcoin's 60-second average at the end of the window is at or above the target. The target is the same average taken just before the window opened.

## What the model uses

- How far BTC is from the target right now, and how much time is left.
- **Volatility over the past hour, day and week.** The backtest picks the mix that predicted best.
- **Trend over the past hour, day and week.**
- **Classic chart signals:**
  - EMA 9/21 crossover on 5-minute bars
  - MACD 12/26/9, RSI 14 (overbought/oversold), Bollinger Bands 20/2, head & shoulders (and inverse), and bull/bear flags, all on 15-minute bars
  - 50/200 golden/death cross on hourly bars

**The trend and all the signals are weighted into the UP/DOWN %.** The backtest learns each weight from past data and shrinks the weights toward zero as much as the test days call for. Signals that turn out to be noise barely move the %, while real effects keep their full weight. The backtest also tests each signal on its own and reports whether it helped. The daily 50/200 cross isn't in the %, because it flips only a few times a year and 45 days can't measure it, so alerts show it for context.

## Two kinds of alert

**`lean`: which side is winning.** Once per window, inside your alert range (for example 10 to 4 minutes left), it alerts when the side BTC is on reaches `MIN_PROB`, which is 75% by default.

```
BTC 15m: DOWN 81% | 6:52 left
81% chance BTC finishes below target (NO side)
BTC ~$89,234 vs target $89,301.55 (-68), 3:00-3:15 PM PT window
Price & time alone: 78%. Trend +1.0 pts, chart signals +3.4 pts.
Biggest pulls: H&S +1.5, 1h trend +1.0, EMA 9/21 +0.9
Readings: 1h -0.41%, 24h +1.21%, 7d -3.05%, EMA 9/21 bear, MACD -, RSI 41, BB inside, 1h 50/200 golden, H&S breakout
Daily 50/200: death cross, 23 days ago (not in the %, too rare to measure)
Break-even: 79c in Robinhood. Paying more loses on average, even at 81%.
Price now about 81c - over break-even.
```

- **Price & time alone:** the chance from how far BTC is from the target and how much time is left.
- **Trend and chart signals:** how many points they added to or subtracted from that, toward the alert's side. The headline % already includes them.
- **Biggest pulls:** the inputs that moved the % the most this time.

**Break-even** is the most you can pay and still come out ahead on average. If the side has an 81% chance and costs 83¢, you win most of the time but lose money overall.

**`live`: mispricing.** Alerts only when the model's odds beat the contract price by more than fees plus `MIN_EDGE`.

## Setup (from your phone)

1. Put `btc15.py` and `README.md` in the repo root, and save `btc15.yml` as `.github/workflows/btc15.yml`. To replace an existing file, open it, tap the pencil, select all, paste the new contents, and commit.
2. Go to Settings, then Secrets and variables, then Actions:
   - **Secret** `NTFY_TOPIC`: your ntfy topic name.
   - **Variables** (all optional): see Settings below.
3. Go to Actions, open **BTC15 alerts**, tap **Run workflow**, and run each mode in this order:

| Order | Mode | What it does | Time |
|---|---|---|---|
| 1 | `selftest` | Offline checks, plus one test push | ~1 min |
| 2 | `backtest` | 45 days of history: picks the volatility mix, tests the trend and each chart signal, saves `model.json`, and shows how often leaning alerts won | ~4 min |
| 3 | `edge` | Last 7 days of real contracts at their real prices: what buying the alerts would have returned | ~4 min |
| 4 | `lean` | Leaning alert session (default 120 min) | as set |

**Rerun `backtest` after any update to `btc15.py`.** Until you do, alerts say "Model not calibrated".

Reports appear on each run's summary page and in `reports/`. Alerts and results build up in `logs/alerts.csv` and `logs/scorecard.md`.

## Reading the reports

- **Backtest → Leaning alerts table:** for each threshold, how many alerts per day and how often they won. "Model said" and "Actually won" should be close.
- **Backtest → "Do the trend and classic signals help?":** one row per signal.
  - **Active:** how often the signal is giving a reading.
  - **Weight:** positive means the classic reading worked, negative means the opposite worked.
  - **Verdict:** "helps" only when the signal made the odds more accurate on most test days with a t-stat of 2.5 or more.
- **Backtest → "How much trend + signals move the %":** the average shift they caused, and each input's weight. "Saved model" says whether, all together, they made the odds more accurate, made no difference, or made them worse on test days.
- **Backtest → "When a signal agrees with the alert, does it win more?":** if a signal mattered, "won" would beat "model said" when it agrees with the alert and fall short when it disagrees.
- **Edge → Leaning alerts at real prices:** the win rate, average price paid, and profit per contract after fees. A t-stat under about 2 means the result could be luck.

## Settings (repo variables)

| Variable | Default | Meaning |
|---|---|---|
| `MAX_TAU` | `840` | Earliest alert, in seconds left (`600` = 10 min) |
| `MIN_TAU` | `120` | Latest alert, in seconds left (`240` = 4 min) |
| `MIN_PROB` | `0.75` | Lean alerts: how sure the model must be. Higher means fewer alerts. |
| `SIGNALS_IN_ODDS` | `1` | `1` = trend and signals always weighted into the %. `0` = use them only if the backtest finds they help. |
| `MIN_EDGE` | `0.04` | Mispricing alerts: required edge after costs |
| `FEE` | `0.02` | $ per contract, Robinhood commission plus exchange fee. Match your order ticket. |
| `SLIPPAGE` | `0.01` | How much higher Robinhood's price runs than Kalshi's |

Markets don't trade Thursdays midnight-2 AM PT.

## Running cost

- **Private repo:** about 2,000 free Actions minutes a month, so a 2-hour session uses 120.
- **24/7:** make the repo public (free and unlimited Actions; the ntfy topic stays secret) and remove the `#` on the two `schedule` lines. The default scheduled mode is `lean`.

## Honest limits

- Late in a window one side is usually well ahead, so leaning alerts fire in most windows. Their prices already reflect that, and an independent study of 6,298 windows found that buying the leading side lost money after fees at every entry time.
- The model measures BTC on Coinbase, not the official CF Benchmarks index. It corrects for the gap at each window's start.
- Not financial advice. Contracts can go to $0; size them so that's fine.
