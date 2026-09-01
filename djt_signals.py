#!/usr/bin/env python3
"""
DJT Signal Monitor
==================
Tracks Trump Media & Technology Group (DJT) for four signal families:

  1. VOLATILITY COMPRESSION  - Bollinger/Keltner squeeze + BBW percentile rank
  2. VOLUME / PRICE DIVERGENCE - relative volume spikes, churn, effort-vs-result
  3. SHORT INTEREST          - short % of float, days-to-cover, squeeze-risk score
  4. NEWS CATALYST           - GDELT article-volume z-score vs trailing baseline

Designed to run unattended on GitHub Actions (free tier) and push alerts to an
iPhone. No paid data feeds. No options flow (deliberately excluded).

Outputs:
  - state.json  : full current readings + fired signals (also the polling target
                  for a native iOS Shortcuts automation)
  - webhook POST: fires only on NEW signals (deduplicated against last run)

Author: built for Mark's DJT monitor
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone, timedelta
from typing import Any

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# CONFIG - tune these thresholds to taste
# ---------------------------------------------------------------------------

TICKER = "DJT"

CONFIG = {
    # --- Volatility compression ---
    "bb_period": 20,
    "bb_stdev": 2.0,
    "kc_period": 20,
    "kc_atr_mult": 1.5,
    "bbw_lookback": 126,        # ~6 months of trading days for percentile rank
    "coil_percentile": 15.0,    # BBW below this percentile = coiled
    "release_percentile": 40.0, # BBW back above this = expansion underway

    # --- Volume / price ---
    "vol_avg_period": 20,
    "rvol_spike": 2.5,          # relative volume multiple that counts as a spike
    "rvol_extreme": 4.0,
    "churn_return_max": 1.5,    # % move; big volume + small move = churn
    "divergence_lookback": 10,  # bars used for effort-vs-result comparison

    # --- Short interest ---
    "si_float_high": 15.0,      # short % of float considered high
    "si_float_extreme": 25.0,
    "dtc_high": 3.0,            # days-to-cover considered high
    "dtc_extreme": 5.0,

    # --- News ---
    "news_baseline_days": 7,
    "news_z_threshold": 2.0,    # z-score of 24h article volume vs baseline
    "news_query": '("Trump Media" OR "Truth Social" OR "DJT stock")',

    # --- General ---
    "history_days": 400,        # price history to pull
}

STATE_FILE = os.environ.get("DJT_STATE_FILE", "state.json")
WEBHOOK_URL = os.environ.get("DJT_WEBHOOK_URL", "").strip()

# GitHub Actions always defines these env vars, handing over an empty string when
# the underlying secret/variable is unset. So `.get(key, default)` never fires its
# default here - the empty string has to be caught explicitly.
WEBHOOK_STYLE = os.environ.get("DJT_WEBHOOK_STYLE", "").strip().lower() or "ntfy"
FORCE_NOTIFY = os.environ.get("DJT_FORCE_NOTIFY", "").strip().lower() in (
    "1", "true", "yes", "on",
)


# ---------------------------------------------------------------------------
# PURE MATH  (no network - unit-testable)
# ---------------------------------------------------------------------------

def true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    prev_close = close.shift(1)
    ranges = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1)
    return ranges.max(axis=1)


def atr(high, low, close, period: int) -> pd.Series:
    return true_range(high, low, close).ewm(alpha=1 / period, adjust=False).mean()


def bollinger(close: pd.Series, period: int, stdev: float):
    mid = close.rolling(period).mean()
    sd = close.rolling(period).std(ddof=0)
    return mid - stdev * sd, mid, mid + stdev * sd


def keltner(high, low, close, period: int, mult: float):
    mid = close.ewm(span=period, adjust=False).mean()
    rng = atr(high, low, close, period)
    return mid - mult * rng, mid, mid + mult * rng


def bandwidth(lower: pd.Series, mid: pd.Series, upper: pd.Series) -> pd.Series:
    """Bollinger Band Width, normalized by the midline."""
    return (upper - lower) / mid.replace(0, np.nan) * 100.0


def percentile_rank(series: pd.Series, lookback: int) -> pd.Series:
    """Rolling percentile rank (0-100) of each value within its trailing window."""
    def _rank(window: np.ndarray) -> float:
        current = window[-1]
        if np.isnan(current):
            return np.nan
        valid = window[~np.isnan(window)]
        if len(valid) < 2:
            return np.nan
        return (valid < current).sum() / len(valid) * 100.0

    return series.rolling(lookback, min_periods=20).apply(_rank, raw=True)


def zscore(series: pd.Series, period: int) -> pd.Series:
    mean = series.rolling(period).mean()
    sd = series.rolling(period).std(ddof=0)
    return (series - mean) / sd.replace(0, np.nan)


# ---------------------------------------------------------------------------
# SIGNAL CONTAINERS
# ---------------------------------------------------------------------------

@dataclass
class Signal:
    key: str            # stable id, used for dedup
    family: str         # VOLATILITY | VOLUME | SHORT | NEWS
    level: str          # INFO | WATCH | ALERT
    headline: str
    detail: str
    value: float | None = None


@dataclass
class Report:
    ticker: str = TICKER
    generated_at: str = ""
    price: float | None = None
    change_pct: float | None = None
    readings: dict[str, Any] = field(default_factory=dict)
    signals: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# DATA FETCH  (network - each wrapped so one failure can't kill the run)
# ---------------------------------------------------------------------------

NEEDED_COLS = ["Open", "High", "Low", "Close", "Volume"]


def _validate_bars(df: pd.DataFrame, source: str) -> pd.DataFrame:
    if df is None or df.empty:
        raise RuntimeError(f"{source} returned no rows")

    # yfinance occasionally hands back a MultiIndex; flatten defensively.
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df = df.rename(columns=str.title)
    missing = [c for c in NEEDED_COLS if c not in df.columns]
    if missing:
        raise RuntimeError(f"{source} missing columns: {missing}")

    df = df[NEEDED_COLS].dropna(subset=["Close"]).sort_index()
    if len(df) < 30:
        raise RuntimeError(f"{source} gave only {len(df)} usable bars; need >= 30")
    return df


def _fetch_yahoo(days: int) -> pd.DataFrame:
    import yfinance as yf

    tk = yf.Ticker(TICKER)
    df = tk.history(period=f"{days}d", interval="1d", auto_adjust=False)
    return _validate_bars(df, "yahoo")


def _fetch_stooq() -> pd.DataFrame:
    """
    Fallback daily OHLCV from Stooq: free, no key, and - crucially - it does not
    block datacenter IP ranges the way Yahoo does. Returns full available history.
    """
    import io
    import urllib.request

    url = f"https://stooq.com/q/d/l/?s={TICKER.lower()}.us&i=d"
    req = urllib.request.Request(url, headers={"User-Agent": "djt-monitor/1.0"})
    with urllib.request.urlopen(req, timeout=45) as resp:
        text = resp.read().decode("utf-8", errors="replace")

    if "Date" not in text[:200]:
        raise RuntimeError("stooq returned an unexpected payload (rate limited?)")

    df = pd.read_csv(io.StringIO(text), parse_dates=["Date"]).set_index("Date")
    return _validate_bars(df, "stooq")


def fetch_prices(days: int) -> pd.DataFrame:
    """
    Daily OHLCV with retries and a fallback source.

    Yahoo rate-limits and increasingly blocks cloud/datacenter IPs, which is
    exactly what a GitHub Actions runner looks like. So: retry Yahoo a few times
    with backoff, then fall back to Stooq rather than failing the whole run.
    """
    import time

    last_err: Exception | None = None

    for attempt in range(1, 4):
        try:
            df = _fetch_yahoo(days)
            print(f"[data] yahoo ok ({len(df)} bars, attempt {attempt})")
            return df
        except Exception as exc:
            last_err = exc
            print(f"[data] yahoo attempt {attempt} failed: {exc}")
            if attempt < 3:
                time.sleep(attempt * 5)  # 5s, then 10s

    print("[data] yahoo exhausted, falling back to stooq")
    try:
        df = _fetch_stooq()
        print(f"[data] stooq ok ({len(df)} bars)")
        return df
    except Exception as exc:
        raise RuntimeError(
            f"all price sources failed - yahoo: {last_err} | stooq: {exc}"
        ) from exc


def fetch_short_interest() -> dict:
    """
    Short interest via yfinance (sourced from the exchange/FINRA feed).
    Updates on FINRA's bi-monthly settlement cadence, not daily - that is a
    property of the data, not a bug in the script.
    """
    import yfinance as yf

    tk = yf.Ticker(TICKER)
    info = {}
    for getter in ("get_info", "info"):
        try:
            raw = getattr(tk, getter)
            info = raw() if callable(raw) else raw
            if info:
                break
        except Exception:
            continue

    if not info:
        raise RuntimeError("could not retrieve ticker info for short data")

    def num(key):
        v = info.get(key)
        return float(v) if isinstance(v, (int, float)) else None

    pct = num("shortPercentOfFloat")
    if pct is not None and pct <= 1.0:
        pct *= 100.0  # yfinance returns a fraction; normalize to percent

    return {
        "shares_short": num("sharesShort"),
        "shares_short_prior": num("sharesShortPriorMonth"),
        "short_pct_float": pct,
        "days_to_cover": num("shortRatio"),
        "float_shares": num("floatShares"),
        "as_of": info.get("dateShortInterest"),
    }


def fetch_news_volume(query: str, baseline_days: int) -> dict:
    """
    GDELT DOC 2.0 - free, no API key. We use the volume timeline, which returns
    the share of worldwide coverage matching the query, binned over time.
    """
    import urllib.parse
    import urllib.request

    params = {
        "query": query,
        "mode": "timelinevolinfo",
        "format": "json",
        "timespan": f"{baseline_days + 1}d",
    }
    url = "https://api.gdeltproject.org/api/v2/doc/doc?" + urllib.parse.urlencode(params)

    req = urllib.request.Request(url, headers={"User-Agent": "djt-monitor/1.0"})
    with urllib.request.urlopen(req, timeout=45) as resp:
        payload = json.loads(resp.read().decode("utf-8", errors="replace"))

    timeline = payload.get("timeline") or []
    if not timeline:
        raise RuntimeError("GDELT returned an empty timeline")

    points = timeline[0].get("data") or []
    values = [float(p.get("value", 0.0)) for p in points if p.get("value") is not None]
    if len(values) < 8:
        raise RuntimeError(f"GDELT timeline too short ({len(values)} points)")

    series = pd.Series(values)
    # Last ~24h of bins vs everything before it
    bins_per_day = max(1, len(values) // (baseline_days + 1))
    recent = series.iloc[-bins_per_day:]
    baseline = series.iloc[:-bins_per_day]

    mean, sd = baseline.mean(), baseline.std(ddof=0)
    z = float((recent.mean() - mean) / sd) if sd and sd > 0 else 0.0

    headlines = []
    for art in (payload.get("articles") or [])[:5]:
        title = (art.get("title") or "").strip()
        if title:
            headlines.append(title)

    return {
        "recent_volume": float(recent.mean()),
        "baseline_volume": float(mean),
        "zscore": z,
        "headlines": headlines,
    }


# ---------------------------------------------------------------------------
# SIGNAL EVALUATION
# ---------------------------------------------------------------------------

def evaluate_volatility(df: pd.DataFrame, cfg: dict) -> tuple[dict, list[Signal]]:
    c, h, l = df["Close"], df["High"], df["Low"]

    bb_lo, bb_mid, bb_hi = bollinger(c, cfg["bb_period"], cfg["bb_stdev"])
    kc_lo, _, kc_hi = keltner(h, l, c, cfg["kc_period"], cfg["kc_atr_mult"])

    bbw = bandwidth(bb_lo, bb_mid, bb_hi)
    bbw_pct = percentile_rank(bbw, cfg["bbw_lookback"])

    # TTM-style squeeze: Bollinger Bands wholly inside the Keltner Channel
    squeeze = (bb_lo > kc_lo) & (bb_hi < kc_hi)

    # Momentum for directional bias on release
    mom = c - ((h.rolling(20).max() + l.rolling(20).min()) / 2 + c.rolling(20).mean()) / 2

    cur_bbw = float(bbw.iloc[-1]) if not pd.isna(bbw.iloc[-1]) else None
    cur_pct = float(bbw_pct.iloc[-1]) if not pd.isna(bbw_pct.iloc[-1]) else None
    cur_sq = bool(squeeze.iloc[-1])
    prev_sq = bool(squeeze.iloc[-2]) if len(squeeze) > 1 else False
    cur_mom = float(mom.iloc[-1]) if not pd.isna(mom.iloc[-1]) else 0.0

    # How many consecutive bars the squeeze has been on
    days_in_squeeze = 0
    for v in reversed(squeeze.tolist()):
        if v:
            days_in_squeeze += 1
        else:
            break

    readings = {
        "bbw": cur_bbw,
        "bbw_percentile": cur_pct,
        "squeeze_on": cur_sq,
        "days_in_squeeze": days_in_squeeze,
        "momentum": cur_mom,
        "atr_pct": float(atr(h, l, c, 14).iloc[-1] / c.iloc[-1] * 100.0),
    }

    sigs: list[Signal] = []
    direction = "UP" if cur_mom > 0 else "DOWN"

    if cur_sq and cur_pct is not None and cur_pct <= cfg["coil_percentile"]:
        level = "ALERT" if days_in_squeeze >= 5 else "WATCH"
        sigs.append(Signal(
            key=f"vol_coil_{direction}",
            family="VOLATILITY",
            level=level,
            headline=f"COILED - {days_in_squeeze}d squeeze, BBW at {cur_pct:.0f}th pct",
            detail=(f"Bollinger inside Keltner for {days_in_squeeze} sessions. "
                    f"Band width in the {cur_pct:.0f}th percentile of the last 6 months. "
                    f"Momentum leans {direction}."),
            value=cur_pct,
        ))

    if prev_sq and not cur_sq:
        sigs.append(Signal(
            key=f"vol_release_{direction}",
            family="VOLATILITY",
            level="ALERT",
            headline=f"RELEASE {direction} - squeeze just fired",
            detail=(f"Squeeze released after {days_in_squeeze or 'several'} sessions. "
                    f"Momentum direction: {direction}. Expansion typically runs "
                    f"several bars once it starts."),
            value=cur_mom,
        ))

    return readings, sigs


def evaluate_volume(df: pd.DataFrame, cfg: dict) -> tuple[dict, list[Signal]]:
    c, v = df["Close"], df["Volume"]

    avg_vol = v.rolling(cfg["vol_avg_period"]).mean()
    rvol = v / avg_vol.replace(0, np.nan)
    vol_z = zscore(v, cfg["vol_avg_period"])
    ret_pct = c.pct_change() * 100.0

    cur_rvol = float(rvol.iloc[-1]) if not pd.isna(rvol.iloc[-1]) else None
    cur_ret = float(ret_pct.iloc[-1]) if not pd.isna(ret_pct.iloc[-1]) else 0.0
    cur_z = float(vol_z.iloc[-1]) if not pd.isna(vol_z.iloc[-1]) else 0.0

    # Effort vs result: cumulative volume rising while net price goes nowhere
    n = cfg["divergence_lookback"]
    recent_ret = float((c.iloc[-1] / c.iloc[-n] - 1) * 100.0) if len(c) > n else 0.0
    recent_rvol = float(rvol.iloc[-n:].mean()) if not rvol.iloc[-n:].isna().all() else 1.0

    readings = {
        "volume": int(v.iloc[-1]),
        "avg_volume_20d": int(avg_vol.iloc[-1]) if not pd.isna(avg_vol.iloc[-1]) else None,
        "rvol": cur_rvol,
        "volume_zscore": cur_z,
        "return_pct": cur_ret,
        "return_10d_pct": recent_ret,
        "avg_rvol_10d": recent_rvol,
    }

    sigs: list[Signal] = []
    if cur_rvol is not None:
        if cur_rvol >= cfg["rvol_extreme"]:
            sigs.append(Signal(
                key="vol_spike_extreme",
                family="VOLUME",
                level="ALERT",
                headline=f"EXTREME VOLUME - {cur_rvol:.1f}x normal",
                detail=(f"{int(v.iloc[-1]):,} shares vs a 20-day average of "
                        f"{int(avg_vol.iloc[-1]):,}. Price moved {cur_ret:+.1f}%."),
                value=cur_rvol,
            ))
        elif cur_rvol >= cfg["rvol_spike"]:
            sigs.append(Signal(
                key="vol_spike",
                family="VOLUME",
                level="WATCH",
                headline=f"Volume spike - {cur_rvol:.1f}x normal",
                detail=f"Elevated participation. Price moved {cur_ret:+.1f}% on the session.",
                value=cur_rvol,
            ))

        # Churn: heavy volume, price going nowhere = absorption / battle
        if cur_rvol >= cfg["rvol_spike"] and abs(cur_ret) <= cfg["churn_return_max"]:
            sigs.append(Signal(
                key="vol_churn",
                family="VOLUME",
                level="WATCH",
                headline="CHURN - heavy volume, flat price",
                detail=(f"{cur_rvol:.1f}x volume produced only a {cur_ret:+.1f}% move. "
                        f"Effort without result usually means one side is absorbing "
                        f"the other. Watch which way it resolves."),
                value=cur_rvol,
            ))

    # Sustained accumulation/distribution divergence
    if recent_rvol >= 1.5 and abs(recent_ret) <= 3.0:
        sigs.append(Signal(
            key="vol_divergence",
            family="VOLUME",
            level="WATCH",
            headline="DIVERGENCE - sustained volume, no net move",
            detail=(f"Average volume over {n} sessions ran {recent_rvol:.1f}x normal "
                    f"while price netted {recent_ret:+.1f}%. Often precedes a "
                    f"directional resolution."),
            value=recent_rvol,
        ))

    return readings, sigs


def evaluate_short(si: dict, df: pd.DataFrame, cfg: dict) -> tuple[dict, list[Signal]]:
    pct = si.get("short_pct_float")
    dtc = si.get("days_to_cover")
    now, prior = si.get("shares_short"), si.get("shares_short_prior")

    change_pct = None
    if now and prior and prior > 0:
        change_pct = (now / prior - 1) * 100.0

    # 0-100 squeeze-risk score: crowding + exit difficulty + upward pressure
    score = 0.0
    if pct is not None:
        score += min(pct / cfg["si_float_extreme"], 1.0) * 45
    if dtc is not None:
        score += min(dtc / cfg["dtc_extreme"], 1.0) * 35

    c = df["Close"]
    ma20 = c.rolling(20).mean()
    above_ma = bool(c.iloc[-1] > ma20.iloc[-1]) if not pd.isna(ma20.iloc[-1]) else False
    if above_ma:
        score += 20  # shorts under pressure only matters if price is rising

    readings = {**si, "shares_short_change_pct": change_pct,
                "above_20d_ma": above_ma, "squeeze_risk_score": round(score, 1)}

    sigs: list[Signal] = []
    if pct is not None and pct >= cfg["si_float_extreme"]:
        sigs.append(Signal(
            key="short_extreme",
            family="SHORT",
            level="ALERT",
            headline=f"EXTREME SHORT INTEREST - {pct:.1f}% of float",
            detail=(f"Days to cover: {dtc:.1f}. " if dtc else "") +
                   f"Squeeze-risk score {score:.0f}/100. "
                   f"Price is {'above' if above_ma else 'below'} its 20-day average.",
            value=pct,
        ))
    elif pct is not None and pct >= cfg["si_float_high"]:
        sigs.append(Signal(
            key="short_high",
            family="SHORT",
            level="WATCH",
            headline=f"Elevated short interest - {pct:.1f}% of float",
            detail=(f"Days to cover: {dtc:.1f}. " if dtc else "") +
                   f"Squeeze-risk score {score:.0f}/100.",
            value=pct,
        ))

    if score >= 70 and above_ma:
        sigs.append(Signal(
            key="short_squeeze_setup",
            family="SHORT",
            level="ALERT",
            headline=f"SQUEEZE SETUP - risk score {score:.0f}/100",
            detail=("Crowded short book, slow exit, and price trending above the "
                    "20-day average. This is the configuration that produces "
                    "violent upside gaps."),
            value=score,
        ))

    if change_pct is not None and abs(change_pct) >= 20:
        direction = "piled in" if change_pct > 0 else "covered"
        sigs.append(Signal(
            key="short_shift",
            family="SHORT",
            level="INFO",
            headline=f"Short book shifted {change_pct:+.0f}%",
            detail=f"Shorts {direction} versus the prior report.",
            value=change_pct,
        ))

    return readings, sigs


def evaluate_news(news: dict, cfg: dict) -> tuple[dict, list[Signal]]:
    z = news.get("zscore", 0.0)
    readings = dict(news)

    sigs: list[Signal] = []
    if z >= cfg["news_z_threshold"]:
        level = "ALERT" if z >= cfg["news_z_threshold"] * 1.75 else "WATCH"
        top = news.get("headlines") or []
        detail = (f"Coverage volume is {z:.1f} standard deviations above its "
                  f"{cfg['news_baseline_days']}-day baseline.")
        if top:
            detail += " Leading story: " + top[0][:140]
        sigs.append(Signal(
            key="news_spike",
            family="NEWS",
            level=level,
            headline=f"NEWS SURGE - coverage {z:.1f}σ above baseline",
            detail=detail,
            value=z,
        ))

    return readings, sigs


def composite_state(signals: list[Signal], readings: dict) -> str:
    """One-line summary of what the whole board is saying."""
    fams = {s.family for s in signals if s.level in ("ALERT", "WATCH")}
    alerts = [s for s in signals if s.level == "ALERT"]

    if not fams:
        return "QUIET - no active signals"
    if len(fams) >= 3:
        return "CONVERGENCE - multiple independent signals firing"
    if any(s.family == "VOLATILITY" and "release" in s.key for s in alerts):
        return "EXPANSION - volatility released"
    if "SHORT" in fams and "VOLUME" in fams:
        return "SQUEEZE PRESSURE - short crowding plus volume"
    if "VOLATILITY" in fams:
        return "COILED - compression building"
    return "ACTIVE - " + ", ".join(sorted(fams))


# ---------------------------------------------------------------------------
# NOTIFICATION
# ---------------------------------------------------------------------------

def build_message(report: Report, state: str, new_signals: list[Signal]) -> tuple[str, str]:
    price = f"${report.price:,.2f}" if report.price else "n/a"
    chg = f"{report.change_pct:+.2f}%" if report.change_pct is not None else ""
    title = f"DJT {price} {chg} — {state}"

    lines = []
    for s in sorted(new_signals, key=lambda x: {"ALERT": 0, "WATCH": 1, "INFO": 2}[x.level]):
        marker = {"ALERT": "!!", "WATCH": "*", "INFO": "-"}[s.level]
        lines.append(f"{marker} {s.headline}\n   {s.detail}")

    return title, "\n\n".join(lines) if lines else "No new signals."


def send_notification(title: str, body: str) -> bool:
    """
    Posts to whatever endpoint is configured.
      ntfy    -> DJT_WEBHOOK_URL = https://ntfy.sh/your-secret-topic
      generic -> any URL that accepts a JSON body (Pushcut, Pushover, Make, etc.)
    """
    if not WEBHOOK_URL:
        print("[notify] no DJT_WEBHOOK_URL set - skipping push")
        return False

    import urllib.request

    try:
        if WEBHOOK_STYLE == "ntfy":
            req = urllib.request.Request(
                WEBHOOK_URL,
                data=body.encode("utf-8"),
                headers={
                    "Title": title.encode("ascii", "ignore").decode(),
                    "Priority": "high",
                    "Tags": "chart_with_upwards_trend",
                },
                method="POST",
            )
        else:
            payload = json.dumps({"title": title, "text": body, "message": body})
            req = urllib.request.Request(
                WEBHOOK_URL,
                data=payload.encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )

        with urllib.request.urlopen(req, timeout=30) as resp:
            print(f"[notify] sent, status {resp.status}")
            return True
    except Exception as exc:
        print(f"[notify] FAILED: {exc}")
        return False


# ---------------------------------------------------------------------------
# STATE / DEDUP
# ---------------------------------------------------------------------------

def load_previous_keys() -> set[str]:
    try:
        with open(STATE_FILE) as fh:
            prev = json.load(fh)
        return {s["key"] for s in prev.get("signals", [])}
    except Exception:
        return set()


def save_state(report: Report, state: str) -> None:
    payload = asdict(report)
    payload["composite_state"] = state
    with open(STATE_FILE, "w") as fh:
        json.dump(payload, fh, indent=2, default=str)
    print(f"[state] wrote {STATE_FILE}")


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main() -> int:
    cfg = CONFIG
    report = Report(generated_at=datetime.now(timezone.utc).isoformat())
    all_signals: list[Signal] = []

    # --- prices (required; everything technical depends on it) ---
    df = None
    try:
        df = fetch_prices(cfg["history_days"])
        report.price = float(df["Close"].iloc[-1])
        if len(df) > 1:
            prev = float(df["Close"].iloc[-2])
            report.change_pct = (report.price / prev - 1) * 100.0
        print(f"[data] {len(df)} bars, last close {report.price:.2f}")
    except Exception as exc:
        report.errors.append(f"prices: {exc}")
        print(f"[data] PRICE FETCH FAILED: {exc}", file=sys.stderr)

    if df is not None:
        try:
            r, s = evaluate_volatility(df, cfg)
            report.readings["volatility"] = r
            all_signals += s
        except Exception as exc:
            report.errors.append(f"volatility: {exc}")
            traceback.print_exc()

        try:
            r, s = evaluate_volume(df, cfg)
            report.readings["volume"] = r
            all_signals += s
        except Exception as exc:
            report.errors.append(f"volume: {exc}")
            traceback.print_exc()

        try:
            si = fetch_short_interest()
            r, s = evaluate_short(si, df, cfg)
            report.readings["short_interest"] = r
            all_signals += s
        except Exception as exc:
            report.errors.append(f"short interest: {exc}")
            print(f"[data] short interest unavailable: {exc}", file=sys.stderr)

    try:
        news = fetch_news_volume(cfg["news_query"], cfg["news_baseline_days"])
        r, s = evaluate_news(news, cfg)
        report.readings["news"] = r
        all_signals += s
    except Exception as exc:
        report.errors.append(f"news: {exc}")
        print(f"[data] news unavailable: {exc}", file=sys.stderr)

    state = composite_state(all_signals, report.readings)
    report.signals = [asdict(s) for s in all_signals]

    # --- dedup against last run ---
    previous = load_previous_keys()
    new_signals = [s for s in all_signals if s.key not in previous]

    print(f"[eval] state={state} | {len(all_signals)} active, {len(new_signals)} new")
    for s in all_signals:
        flag = "NEW" if s.key not in previous else "   "
        print(f"  {flag} [{s.level:5}] {s.family:10} {s.headline}")

    if new_signals or FORCE_NOTIFY:
        to_send = new_signals or all_signals
        title, body = build_message(report, state, to_send)
        send_notification(title, body)
    else:
        print("[notify] nothing new - staying quiet")

    save_state(report, state)

    if report.errors:
        print(f"[warn] {len(report.errors)} subsystem(s) failed: {report.errors}")

    # Only hard-fail if we got literally nothing useful
    return 1 if (df is None and "news" not in report.readings) else 0


if __name__ == "__main__":
    sys.exit(main())
