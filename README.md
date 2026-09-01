# Market Monitor

Signal notifier for **DJT, F, STLA**, read against **SPY** as a market reference. Runs on GitHub Actions for free and pushes to your phone through ntfy. Built for both share buying and long puts/calls weeks-to-months out.

## Your day, Pacific time

| When | Mode | What you get |
|---|---|---|
| ~5:50 AM | **PRE-MARKET** | One combined briefing: each ticker's pre-market move, state, active signals (overnight ones marked NEW), IV read, and the market regime |
| 6:30–8:00 AM, every 15 min | **EARLY** | Breakout scan. Gaps, opening-range breaks, support/resistance crosses, volume surges. Direction explicit. Priority-5 push (punches through Do Not Disturb) |
| 8:00 AM–1:00 PM, every 30 min | **REGULAR** | Full scan, per-ticker push only when something new fires |
| 1:00–2:00 PM | **CLOSE** | Processes the completed daily bar |

The script reads the Eastern clock to pick its mode, so the schedule survives daylight saving without an edit.

## What it watches

**For a share buyer**

- Trend: 50/200-day state, golden/death crosses
- Breakouts: gaps vs ATR, 30-minute opening range, support/resistance crosses during the session
- Support/resistance from swing pivots, with touch counts and distance
- Relative strength vs SPY at 5, 20 and 60 days, beta-adjusted so a market-wide move doesn't read as stock news
- 52-week range position, RSI, RSI divergence
- Short interest and squeeze-risk score (thresholds per ticker; 5% short means nothing on DJT and a lot on Ford)
- Coverage-volume spikes from GDELT

**For a long-option buyer**

- IV/RV ratio: is premium cheap or rich versus how much the stock actually moves
- IV rank: builds one reading per day in `state.json`; reported immediately, not alerted on until 30 days exist
- Expected move at ~30 and ~90 DTE on every premium alert
- Resistance inside the expected move: a call struck beyond it needs a break, not drift
- IV crush risk: earnings inside 90 days with premium already bid up
- Term structure: front IV well above back means an event is priced near-term
- Cheap premium + coil = the long-premium setup; rich premium + coil = the trap

**Market context on everything.** SPY sets a regime (RISK-ON / NEUTRAL / RISK-OFF / STRESS) and the beta used to strip market moves out of each name. A 7% drop with the market down 6% at beta 1.15 fires nothing. The same drop on a flat tape fires an ALERT.

## Install fresh

Files, exactly these names:

```
signals.py
requirements.txt
README.md
.github/workflows/monitor.yml
```

1. In the repo, delete the old `djt_signals.py`, `signals.py`, `SETUP.md`, and `state.json` (its format changed).
2. Repo root → **Add file → Upload files** → pick `signals.py`, `requirements.txt`, `README.md` → commit.
3. Open the `.github/workflows` folder → **Add file → Upload files** → pick `monitor.yml` → commit. Uploading over an existing name replaces it.

On iPhone: tap each file card in Claude → share icon → **Save to Files**, then pick them from Files in GitHub's upload dialog. Uploading preserves the bytes exactly, so smart-punctuation corruption is no longer a risk.

**Secret** (Settings → Secrets and variables → Actions → Secrets): `DJT_WEBHOOK_URL` = `https://ntfy.sh/your-topic`. The topic name is your only password; make it unguessable.

**Permissions** (Settings → Actions → General → Workflow permissions): Read and write.

## Test it

Actions → Market Monitor → **Run workflow**. Tick **force_notify**, set **mode** to `PREMARKET` to see the briefing format, or `EARLY` to see what a breakout scan does right now. Priority-5 pushes vibrate even in silent mode.

Then open `state.json` and check `errors` under each ticker. `[]` means every data source worked. Anything listed there is a family that's silently not contributing.

## Tuning

Everything lives in `CONFIG` and `TICKERS` at the top of `signals.py`.

- Too noisy in the early window: raise `gap_atr_mult` (0.75 → 1.0) or `intraday_vol_confirm` (1.2 → 1.5)
- Too many premium alerts: tighten `iv_cheap_ratio` (0.90 → 0.80) and `iv_rich_ratio` (1.30 → 1.50)
- Want earnings alerts on DJT: `"track_earnings": True` in its block
- Add a ticker: copy a block in `TICKERS`, set its `news_query` and overrides. Each ticker adds ~30 s per run.

Cron is UTC; the windows are wide on purpose. If you ever want fewer runs, thin the early-session cron first.

## Troubleshooting

**Every run fails, no Run workflow button.** `monitor.yml` isn't parsing. Open the failed run for the red "Invalid workflow file" banner. Re-upload the file.

**Runs succeed, no pushes.** Open a run → `scan` → **Run signal scan** → find `[notify]`. It says one of: `no DJT_WEBHOOK_URL set` (secret missing/misnamed), `nothing new - staying quiet` (correct, use force_notify), or `FAILED:` with a reason.

**No pre-market briefing.** It sends once per day; check `last_premarket_date` in `state.json`. Cron on the free tier lands 5–15 min late, so "5:50" can mean 6:05. If it landed after 6:30, that run became an EARLY scan instead — the second pre-market cron slot exists for exactly this.

**`options/iv` in errors.** Options data is Yahoo-only. Stooq has no chains, so if Yahoo blocks the runner, IV goes dark while prices, levels, trend and news keep working on the fallback.

**`intraday` in errors before ~6:35 AM.** Normal — no bars for today yet.

**`earnings` in errors for STLA.** Expected often. Stellantis reports on a European half-year calendar and Yahoo's coverage is thin. Best-effort, never fatal.

**Scheduled runs stopped after weeks.** GitHub disables schedules after 60 days without repo activity. The state commits should prevent it; if not, the Actions tab shows a re-enable banner.

## Honest limits

These are positioning, momentum and premium-cost signals. They tell you something is happening and roughly what it costs to bet on it. They don't tell you it works.

The squeeze-risk score says a violent move is set up without saying which way. Cheap premium means cheap relative to recent movement, not that the move comes. Pre-market prints are thin and can reverse on the open. IV is sampled at the ATM strike on two expiries, not a full surface, so skew is invisible. DJT halts and gaps overnight; a signal at 3:30 PM can be irrelevant by 6:30 AM.

Size for the case where you're right on direction and still lose.
