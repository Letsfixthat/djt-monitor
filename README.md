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
- **Minute-chart patterns, updated every minute inside the window:**
  - bull/bear flags (a 5-15 min pole, then a 3-30 min flag, then a breakout)
  - trendline breakouts (up through a line of falling highs, or down through a line of rising lows)
  - falling/rising wedges
  - 30-minute range breakouts (new 30-min high or low)
  - head & shoulders (and inverse)
  - 5-minute momentum and an EMA 5/20 crossover

**Alerts and the blend (info mode, the default).** Alerts fire on the model's rule, so you get as many as before. When the replay has saved a blend, each alert also shows it (`BUY YES (up) up to 79c | 85% | blend 80% | ends 3:15 PM`). If the blend also says the price is worth it after costs, the alert starts with **STRONG** and arrives at top priority (5). Regular BUYs arrive at priority 4. Set the repo variable `MARKET_BLEND` to `strict` to get only blend-confirmed alerts (rare), or `off` to ignore the blend. This needs `MARKET_BLEND: ${{ vars.MARKET_BLEND }}` in the workflow's env block; without it, info mode is used.

**Model + market blend.** The replay tests whether mixing in the contract's own price (mid of bid and ask) makes the odds more accurate, scoring each day with a weight fitted on the other days. If it clearly helps (t of 2+), the weight is saved to `model.json`, and live alerts use the blended % and a matching "up to" price. Rerunning `backtest` keeps the weight. Rerun the replay (30 days) every couple of weeks to refit it.

**The trend and all the signals are weighted into the UP/DOWN %.** The backtest learns each weight from past data and shrinks the weights toward zero as much as the test days call for. Signals that turn out to be noise barely move the %, while real effects keep their full weight. The backtest also tests each signal on its own and reports whether it helped. The daily 50/200 cross isn't in the %, because it flips only a few times a year and 45 days can't measure it, so alerts show it for context.

## The alert

One line, only when it's worth placing the trade:

```
BUY NO (down) up to 79c | 83% | ends 3:15 PM
```

- **When it fires:** inside your alert range (for example 10 to 4 minutes left), BTC is leaning one way with at least `MIN_PROB` chance of finishing there, trend and signals included, and the contract price is at least `MIN_EDGE` below those odds after fees. At most one per window.
- **What to do:** open the BTC 15-min contract that ends at that time. Buy that side only if Robinhood's price is at or under the "up to" price. If it's higher, skip it. The edge is gone.
- **Mode `live`** sends the same one-line alert for mispricing on either side, including the underdog.

**BUY - PENDING heads-up.** At least 30 seconds before each BUY, you get a one-line `BUY - PENDING | NO (down) | 83% | ends 3:15 PM | wait for confirm`. Do nothing yet. If the same side still qualifies 30 seconds later, the BUY alert follows. If it stops tracking, you get `BUY - CANCELED` and skip that window. The replay (`7day_market_replay`) tests the same two-step rule, but re-checks one minute later because it only has one-minute prices.

Session start, end and test results are one-line pushes too.

## Setup (from your phone)

1. Put `btc15.py` and `README.md` in the repo root, and save `btc15.yml` as `.github/workflows/btc15.yml`. To replace an existing file, open it, tap the pencil, select all, paste the new contents, and commit.
2. Go to Settings, then Secrets and variables, then Actions:
   - **Secret** `NTFY_TOPIC`: your ntfy topic name.
   - **Variables** (all optional): see Settings below.
3. Go to Actions, open **BTC15 alerts**, tap **Run workflow**, and run each mode in this order:

| Order | Mode | What it does | Time |
|---|---|---|---|
| 1 | `selftest` | Offline checks, plus one test push | ~1 min |
| 2 | `backtest` | 45 days of history (type 90 in Days for a stronger test of the patterns): picks the volatility mix, tests the trend and each chart signal, saves `model.json`, and shows how often leaning alerts won | ~4 min |
| 3 | `7day_market_replay` | Last 7 days of real contracts at their real prices: what buying the alerts would have returned | ~4 min |
| 4 | `moderate` | Buy-alert session (default 120 min) | as set |

**Rerun `backtest` after any update to `btc15.py`.** Until you do, alerts say "Model not calibrated".

Reports appear on each run's summary page and in `reports/`. Alerts and results build up in `logs/alerts.csv` and `logs/scorecard.md`.

## Reading the reports

- **Backtest → Leaning alerts table:** for each threshold, how many alerts per day and how often they won. "Model said" and "Actually won" should be close.
- **Backtest → "Do the trend and classic signals help?":** one row per signal.
  - **Active:** how often the signal is giving a reading.
  - **Weight:** positive means the classic reading worked, negative means the opposite worked.
  - **Verdict:** "helps" only when the signal made the odds more accurate on most test days with a t-stat of 2.5 or more.
- **Backtest → "How much trend + signals move the %":** the average shift they caused, and each input's weight. "Saved model" says whether, all together, they made the odds more accurate, made no difference, or made them worse on test days.
- **Replay → "Model + market blend":** log loss for the model alone, the market price alone, and the blend. "Adopted" means live alerts now use it. The small table compares your buy alerts with and without the blend.
- **Replay → "Which minutes-left range works best?" and "Time of day":** your buy rule tried with other alert ranges (14-10, 12-8, 10-6, 10-4, 8-4, 6-2 minutes left) and in four blocks of the day, without changing your settings. Run the replay with 30 in Days for a fair comparison, and change your range or hours only if the same row wins across several runs.
- **Backtest → "Minute-chart patterns inside the window":** one row per pattern and direction, using the first time it fired in each window while your alert range was open. "Price & time said" is the chance the model gave that direction without patterns. "Actually won" beating it means the pattern adds real information. "Next 5 min" is how often price kept moving that way. "Beats the odds" needs 30+ cases and a t of 2.5 or more.
- **Backtest → "When a signal agrees with the alert, does it win more?":** if a signal mattered, "won" would beat "model said" when it agrees with the alert and fall short when it disagrees.
- **Edge → Your buy alerts:** for your settings (marked "yours") and nearby ones, it shows the number of trades, win rate, average price paid, and profit per contract after fees, assuming you order about a minute after the push. A t-stat under about 2 means the result could be luck. Don't chase the best-looking row from a single week.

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

## Weekly tune-up (automatic)

`btc15-tuneup.yml` (a second workflow in `.github/workflows/`) runs every Sunday at 2:17 PM Pacific (3:17 PM in daylight time): `backtest` on 90 days, then `7day_market_replay` on 30 days, in that order. You get the usual two pushes, plus a warning push if a step fails. It uses about 30 minutes a week, which fits a private repo's free minutes. To run it now, open Actions, tap **BTC15 weekly tune-up**, then **Run workflow**. To pause it, open the workflow's ••• menu and choose **Disable workflow**.
