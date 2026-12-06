# BTC15: 15-minute Bitcoin contract alert assistant

Pushes an alert to your phone (ntfy) when a **BTC 15 min** contract in the Robinhood app looks mispriced by more than your fees. You place the trade yourself in Robinhood. Robinhood has no API for event contracts, so this tool never trades.

## What it does

Each BTC 15-minute contract (Kalshi series KXBTC15M, offered in Robinhood) pays $1 if Bitcoin's 60-second average at the end of the window is at or above the target. The target is the same average taken just before the window opened.

The model doesn't guess direction. At the start of a window, nobody can do better than about 50/50. It **prices the contract** from three things:

1. how far BTC is from the target right now
2. how much time is left
3. how volatile BTC is at the moment (the last 30 min, blended with the last 4 hours)

That gives a fair probability. The tool compares it with the live Kalshi price, which is the same market Robinhood routes to, and alerts you only when:

`fair probability - (ask + markup) - fees >= MIN_EDGE`

Example push:

```
BTC 15m: YES (at/above) up to 58c
Model 66% vs ask 55c = edge +8c after fees
BTC ~$91,301 vs target $91,234.56 (+67)
7:20 left in the 3:00-3:15 PM PT window
Pass if Robinhood shows more than 58c.
```

## Setup (from your phone)

1. Create a new GitHub repo. Private is fine for on-demand sessions; see "24/7" below for the other option.
2. Upload `btc15.py` and `README.md` to the repo root (Add file, then Upload files).
3. For the workflow, tap Add file, then Create new file. Name it `.github/workflows/btc15.yml` and paste in the contents of `btc15.yml`.
4. Go to Settings, then Secrets and variables, then Actions:
   - **Secret** `NTFY_TOPIC`: your ntfy topic (the same one as your stock monitor works).
   - Optional **Variables** (Variables tab): `FEE`, `SLIPPAGE`, `MIN_EDGE` (see Settings below).
5. Go to Actions, open **BTC15 alerts**, tap **Run workflow**, and run each mode in this order:

| Order | Mode | What it does | Time |
|---|---|---|---|
| 1 | `selftest` | Offline checks, plus one test push to your phone | ~1 min |
| 2 | `backtest` | Tests whether the odds are honest on 45 days of Coinbase data, then saves `model.json` | ~3 min |
| 3 | `edge` | **The money test:** replays the last 7 days of real settled contracts at their real prices | ~3 min |
| 4 | `live` | Alert session (default 120 min) | as set |

Reports appear on the run's summary page and are saved in `reports/`. Alerts and their results build up in `logs/alerts.csv` and `logs/scorecard.md`.

## Read the edge report before trusting any alert

- **"Is the model sharper than the market?"** If the market's log loss is lower than the model's, the market already knows more, and most "edges" are the model's own errors.
- **The Realistic table** assumes you order about 60 seconds after the push, with a limit at the alert's max price. Use this row, not the instant-fill row.
- **t-stat:** under about 2 means the result could easily be luck.

If the verdict says "No edge after costs", use the alerts as information only. Rerun `edge` every couple of weeks, since markets change.

Even after a good edge report, **paper-trade first**. Let `live` sessions run, don't buy, and watch `logs/scorecard.md` until there are 100+ settled alerts. The scorecard compares the model's average stated odds with how often its alerts actually won.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `FEE` | `0.02` | $ per contract: Robinhood commission plus exchange fee. Check the fee line on your order ticket and set it to match. |
| `SLIPPAGE` | `0.01` | How much higher Robinhood's price runs than Kalshi's ask |
| `MIN_EDGE` | `0.04` | Required edge after costs before an alert fires. Raising it means fewer alerts, each with more margin. |

Built-in guards (edit at the top of `btc15.py` if needed):
- No alerts with under 2 minutes left, or in the first minute of a window.
- One alert per window.
- No alert if the model and market disagree by more than 25 points, since that's usually bad data rather than a real opportunity.
- These markets don't trade Thursdays 3-5 AM ET (midnight-2 AM PT). The tool simply sees no open market then.

## Running cost

- **Private repo:** GitHub's free plan includes about 2,000 Actions minutes a month, so a 2-hour session uses 120. Start sessions when you're free to act on alerts.
- **24/7:** make the repo public (Actions are free and unlimited there; nothing secret is in the code, and the ntfy topic stays a secret). Then remove the `#` on the two `schedule` lines in the workflow. Each run lasts about 6 hours and the next one picks up right after.
- **Alternative:** run `python3 btc15.py live --minutes 350` on any always-on Mac (needs `pip3 install numpy` and `export NTFY_TOPIC=...`).

## Honest limits

- An independent study of 6,298 of these windows found the market already prices them well. Buying the favorite at any minute lost money after fees. Expect few alerts that survive the edge test.
- The model measures BTC on Coinbase, not the official CF Benchmarks index. It corrects for the gap at each window's start, and `edge` measures how much that gap drifts.
- The historical tests use 1-minute snapshots. Real prices move every second, and fast bots trade these markets.
- Nothing here is financial advice. Contracts can go to $0; size them so that's fine.
