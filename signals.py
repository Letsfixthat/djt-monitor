#!/usr/bin/env python3
"""
Multi-Ticker Signal Monitor
===========================
Watches DJT, F and STLA for five signal families, each read in the context of
broad market conditions:

  1. VOLATILITY   - Bollinger/Keltner squeeze + band-width percentile rank
  2. VOLUME       - relative volume spikes, churn, effort-vs-result divergence
  3. RELATIVE     - beta-adjusted idiosyncratic move (is it the stock, or the tape?)
  4. SHORT        - short % of float, days-to-cover, squeeze-risk score
  5. EARNINGS     - proximity warning (F and STLA only)
  6. NEWS         - GDELT coverage-volume z-score vs a 7-day baseline

SPY is fetched as a market reference, never alerted on. It supplies the regime
(risk-on / neutral / risk-off / stress) and the beta used to strip market moves
out of each name, so a selloff that is really just the market moving does not
generate three separate alerts.

Runs unattended on GitHub Actions. No paid data feeds. One push per ticker.
"""

from __future__ import annotations

import json
import os
import sys
import time
import traceback
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------

MARKET_SYMBOL = "SPY"   # reference only - never generates its own alerts

# Each ticker gets the base CONFIG below plus its own overrides. Thresholds that
# suit a meme-adjacent name are wrong for a legacy automaker, so short interest
# and volume in particular are tuned per ticker.
TICKERS = {
    "DJT": {
        "name": "Trump Media",
        "news_query": '("Trump Media" OR "Truth Social" OR "DJT stock")',
        # Downside-only. Bullish signals are dropped, squeeze signals become
        # risk warnings, and nothing is pushed until the bearish score crosses
        # the threshold or a hard catalyst (insider sale, dilution, breakdown)
        # lands. Set to "neutral" to restore two-sided alerts.
        "bias": "bearish",
        "cik": "0001849635",       # SEC registrant id for EDGAR filings
        "track_earnings": True,    # results are a recurring downside catalyst here
        "overrides": {
            "bear_push_score": 40,     # WATCH push at this score
            "bear_alert_score": 60,    # ALERT push (priority 5) at this score
            "si_float_high": 15.0,
            "si_float_extreme": 25.0,
            "dtc_high": 3.0,
            "dtc_extreme": 5.0,
        },
    },
    "F": {
        "name": "Ford",
        "news_query": '("Ford Motor" OR "Ford stock" OR "Ford recall")',
        "track_earnings": True,
        "overrides": {
            # Ford's float is enormous - 15% short would be unheard of.
            "si_float_high": 4.0,
            "si_float_extreme": 8.0,
            "dtc_high": 2.5,
            "dtc_extreme": 4.0,
            "rvol_spike": 2.0,     # steadier tape, so a smaller spike matters
        },
    },
    "STLA": {
        "name": "Stellantis",
        "news_query": '("Stellantis" OR "Chrysler" OR "Jeep sales")',
        "track_earnings": True,
        "overrides": {
            "si_float_high": 4.0,
            "si_float_extreme": 8.0,
            "dtc_high": 2.5,
            "dtc_extreme": 4.0,
            "rvol_spike": 2.0,
        },
    },
}

CONFIG = {
    # --- Volatility compression ---
    "bb_period": 20,
    "bb_stdev": 2.0,
    "kc_period": 20,
    "kc_atr_mult": 1.5,
    "bbw_lookback": 126,
    "coil_percentile": 15.0,
    "release_percentile": 40.0,

    # --- Volume / price ---
    "vol_avg_period": 20,
    "rvol_spike": 2.5,
    "rvol_extreme": 4.0,
    "churn_return_max": 1.5,
    "divergence_lookback": 10,

    # --- Relative / market-adjusted ---
    "beta_period": 60,          # lookback for rolling beta vs SPY
    "idio_lookback": 5,         # days of residual return to accumulate
    "idio_z_threshold": 2.0,    # z-score that counts as a real idiosyncratic move
    "idio_explained_max": 1.0,  # below this, a move is just market beta

    # --- Short interest ---
    "si_float_high": 15.0,
    "si_float_extreme": 25.0,
    "dtc_high": 3.0,
    "dtc_extreme": 5.0,

    # --- Options / implied volatility ---
    # DTE buckets to sample. Two chains per ticker keeps Yahoo request volume
    # sane while still giving a term-structure read.
    "iv_target_dtes": [30, 90],
    "iv_cheap_ratio": 0.90,     # IV/RV below this = options cheap vs actual movement
    "iv_rich_ratio": 1.30,      # above this = paying up for the move
    "iv_rank_cheap": 25.0,      # percentile within stored IV history
    "iv_rank_rich": 75.0,
    "iv_history_max": 252,      # ~1 trading year of daily IV readings
    "iv_rank_min_days": 30,     # below this, rank is reported but not alerted on
    "term_backwardation": 1.10, # front IV / back IV above this = event priced in

    # --- Earnings (framed for premium holders) ---
    "earnings_watch_days": 7,
    "earnings_alert_days": 2,
    "earnings_horizon_days": 90,   # flag earnings falling inside a long position
    "earnings_crush_rank": 60.0,   # IV rank above which crush risk is called out

    # --- Price levels / RSI ---
    "pivot_left": 5,            # bars either side that define a confirmed swing
    "pivot_right": 5,
    "level_tolerance_pct": 1.5, # pivots within this % collapse into one level
    "level_min_touches": 2,     # a level needs at least this many touches
    "level_near_pct": 3.5,      # "approaching" distance
    "level_lookback": 252,      # bars searched for pivots
    "rsi_period": 14,
    "rsi_overbought": 70.0,
    "rsi_oversold": 30.0,
    "range_52w_extreme": 5.0,   # within this % of the 52w high/low
    "divergence_pivot_span": 10, # wider swings for divergence than for levels

    # --- Intraday / session modes ---
    "or_minutes": 30,            # opening range length
    "orb_max_elapsed_min": 120,  # opening-range breaks only matter early
    "gap_atr_mult": 0.75,        # gap size vs daily ATR% that counts
    "premarket_atr_mult": 0.75,  # pre-market move vs daily ATR% worth flagging
    "intraday_vol_surge": 2.0,   # cumulative volume vs expected-by-now
    "intraday_vol_confirm": 1.2, # volume needed to upgrade a break to ALERT
    "intraday_market_explained": 0.6,  # residual/expected below this = market-wide

    # --- Bearish-bias scoring (applies to tickers with bias: bearish) ---
    "bear_push_score": 40,
    "bear_alert_score": 60,
    "edgar_lookback_days": 45,
    "edgar_max_form4": 8,        # Form 4 documents parsed per run (each is a request)
    "insider_sale_min_usd": 250_000,
    "tone_baseline_days": 14,
    "tone_negative_shift": 1.5,  # GDELT tone points below baseline that count
    "obv_lookback": 20,
    "down_volume_dominance": 1.3,
    "pc_ratio_high": 1.2,        # put/call volume ratio considered heavy
    "put_skew_steep": 1.15,      # OTM put IV / OTM call IV
    "skew_otm_pct": 10.0,        # how far OTM to sample skew

    # --- Longer horizons (weeks-to-months positions) ---
    "long_lookbacks": [20, 60],
    "trend_fast_ma": 50,
    "trend_slow_ma": 200,

    # --- News ---
    "news_baseline_days": 7,
    "news_z_threshold": 2.0,

    # --- Market regime ---
    "regime_vol_period": 20,
    "regime_vol_lookback": 252,
    "regime_stress_vol_pct": 85.0,
    "regime_stress_drawdown": -10.0,
    "regime_riskoff_drawdown": -5.0,

    # --- General ---
    "history_days": 400,
    "fetch_pause_sec": 2,       # spacing between tickers to stay under rate limits
}


def config_for(ticker: str) -> dict:
    """Base config with this ticker's overrides applied."""
    cfg = dict(CONFIG)
    cfg.update(TICKERS.get(ticker, {}).get("overrides", {}))
    return cfg


STATE_FILE = os.environ.get("DJT_STATE_FILE", "state.json")
WEBHOOK_URL = os.environ.get("DJT_WEBHOOK_URL", "").strip()

# GitHub Actions always defines these env vars, handing over an empty string when
# the underlying secret/input is unset - so .get()'s default never fires and the
# empty string has to be caught explicitly.
WEBHOOK_STYLE = os.environ.get("DJT_WEBHOOK_STYLE", "").strip().lower() or "ntfy"
FORCE_NOTIFY = os.environ.get("DJT_FORCE_NOTIFY", "").strip().lower() in (
    "1", "true", "yes", "on",
)


# ---------------------------------------------------------------------------
# PURE MATH (no network - unit-testable)
# ---------------------------------------------------------------------------

def true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    prev_close = close.shift(1)
    return pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)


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


def beta_residual(stock_ret: pd.Series, mkt_ret: pd.Series, period: int):
    """
    Rolling beta of a stock against the market, plus the residual return series.

    The residual is what is left after stripping out the move the market alone
    would explain. That is the part actually worth alerting on.
    """
    aligned = pd.concat([stock_ret, mkt_ret], axis=1).dropna()
    if len(aligned) < period:
        empty = pd.Series(dtype=float)
        return empty, empty
    s, m = aligned.iloc[:, 0], aligned.iloc[:, 1]
    cov = s.rolling(period).cov(m)
    var = m.rolling(period).var()
    beta = cov / var.replace(0, np.nan)
    return beta, s - beta * m


def rsi(close: pd.Series, period: int) -> pd.Series:
    """Wilder's RSI, using the smoothed (EWM) averages he specified."""
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    out = 100.0 - (100.0 / (1.0 + rs))
    # avg_loss of zero means no down moves in the window: RSI is 100, not undefined.
    return out.fillna(100.0)


def find_pivots(high: pd.Series, low: pd.Series, left: int, right: int):
    """
    Fractal swing points: a bar is a pivot high when its high is the maximum of
    the window spanning `left` bars before and `right` bars after.

    The final `right` bars can never be confirmed pivots - that is not a gap,
    it is what confirmation means. A level is only real once price has moved
    away from it.
    """
    h, l = high.to_numpy(), low.to_numpy()
    n = len(h)
    ph_idx, ph_val, pl_idx, pl_val = [], [], [], []
    for i in range(left, n - right):
        win_h = h[i - left:i + right + 1]
        win_l = l[i - left:i + right + 1]
        if h[i] == win_h.max():
            # A flat top spans several bars that all tie for the max; keep the
            # first so one swing is one pivot.
            if not (ph_idx and ph_idx[-1] == i - 1 and ph_val[-1] == float(h[i])):
                ph_idx.append(i)
                ph_val.append(float(h[i]))
        if l[i] == win_l.min():
            if not (pl_idx and pl_idx[-1] == i - 1 and pl_val[-1] == float(l[i])):
                pl_idx.append(i)
                pl_val.append(float(l[i]))
    return (ph_idx, ph_val), (pl_idx, pl_val)


def cluster_levels(idxs: list[int], vals: list[float], tolerance_pct: float,
                   total_bars: int) -> list[dict]:
    """
    Collapse nearby pivots into price levels.

    Several rejections at roughly the same price is what makes a level matter,
    so touches are counted and recency is tracked - a level last tested a year
    ago carries less weight than one tested last month.
    """
    if not vals:
        return []
    order = sorted(range(len(vals)), key=lambda k: vals[k])
    clusters: list[list[int]] = [[order[0]]]
    for k in order[1:]:
        ref = float(np.mean([vals[j] for j in clusters[-1]]))
        if ref > 0 and abs(vals[k] - ref) / ref * 100.0 <= tolerance_pct:
            clusters[-1].append(k)
        else:
            clusters.append([k])

    out = []
    for c in clusters:
        last = max(idxs[j] for j in c)
        out.append({
            "price": float(np.mean([vals[j] for j in c])),
            "touches": len(c),
            "bars_since_touch": int(total_bars - 1 - last),
        })
    return sorted(out, key=lambda d: d["price"])


# ---------------------------------------------------------------------------
# CONTAINERS
# ---------------------------------------------------------------------------

@dataclass
class Signal:
    key: str
    family: str        # VOLATILITY | VOLUME | RELATIVE | SHORT | EARNINGS | NEWS
    level: str         # INFO | WATCH | ALERT
    headline: str
    detail: str
    value: float | None = None


@dataclass
class Report:
    ticker: str = ""
    name: str = ""
    generated_at: str = ""
    price: float | None = None
    change_pct: float | None = None
    readings: dict[str, Any] = field(default_factory=dict)
    signals: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# DATA FETCH
# ---------------------------------------------------------------------------

NEEDED_COLS = ["Open", "High", "Low", "Close", "Volume"]


def _validate_bars(df: pd.DataFrame, source: str) -> pd.DataFrame:
    if df is None or df.empty:
        raise RuntimeError(f"{source} returned no rows")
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


def _fetch_yahoo(ticker: str, days: int) -> pd.DataFrame:
    import yfinance as yf
    df = yf.Ticker(ticker).history(period=f"{days}d", interval="1d", auto_adjust=False)
    return _validate_bars(df, f"yahoo/{ticker}")


def _fetch_stooq(ticker: str) -> pd.DataFrame:
    """
    Fallback daily OHLCV from Stooq: free, no key, and it does not block the
    datacenter IP ranges that Yahoo increasingly rejects.
    """
    import io
    import urllib.request

    url = f"https://stooq.com/q/d/l/?s={ticker.lower()}.us&i=d"
    req = urllib.request.Request(url, headers={"User-Agent": "signal-monitor/1.0"})
    with urllib.request.urlopen(req, timeout=45) as resp:
        text = resp.read().decode("utf-8", errors="replace")
    if "Date" not in text[:200]:
        raise RuntimeError(f"stooq/{ticker} unexpected payload (rate limited?)")
    df = pd.read_csv(io.StringIO(text), parse_dates=["Date"]).set_index("Date")
    return _validate_bars(df, f"stooq/{ticker}")


def fetch_prices(ticker: str, days: int) -> pd.DataFrame:
    """Yahoo with retries, then Stooq. A GitHub runner looks like a datacenter
    IP to Yahoo, so the fallback matters more here than it would locally."""
    last_err: Exception | None = None
    for attempt in range(1, 4):
        try:
            df = _fetch_yahoo(ticker, days)
            print(f"[data] {ticker}: yahoo ok ({len(df)} bars, attempt {attempt})")
            return df
        except Exception as exc:
            last_err = exc
            print(f"[data] {ticker}: yahoo attempt {attempt} failed: {exc}")
            if attempt < 3:
                time.sleep(attempt * 5)
    try:
        df = _fetch_stooq(ticker)
        print(f"[data] {ticker}: stooq fallback ok ({len(df)} bars)")
        return df
    except Exception as exc:
        raise RuntimeError(
            f"{ticker}: all price sources failed - yahoo: {last_err} | stooq: {exc}"
        ) from exc


def fetch_short_interest(ticker: str) -> dict:
    """Short interest via yfinance. Updates on FINRA's bi-monthly settlement
    cadence, not daily - that is the data, not a bug."""
    import yfinance as yf

    tk = yf.Ticker(ticker)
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
        raise RuntimeError("could not retrieve ticker info")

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


def fetch_earnings(ticker: str) -> dict:
    """
    Next scheduled earnings date. Yahoo's coverage is inconsistent for foreign
    issuers - Stellantis reports on a European half-year calendar rather than
    US-style quarters - so this is treated as best-effort, never required.
    """
    import yfinance as yf

    tk = yf.Ticker(ticker)
    now = pd.Timestamp.now(tz="UTC")
    candidates: list[pd.Timestamp] = []

    try:
        df = tk.get_earnings_dates(limit=12)
        if df is not None and not df.empty:
            for ts in df.index:
                ts = pd.Timestamp(ts)
                ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
                candidates.append(ts)
    except Exception:
        pass

    if not candidates:
        try:
            cal = tk.calendar
            raw = cal.get("Earnings Date") if isinstance(cal, dict) else None
            for d in (raw if isinstance(raw, (list, tuple)) else [raw]):
                if d is None:
                    continue
                ts = pd.Timestamp(d)
                ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
                candidates.append(ts)
        except Exception:
            pass

    future = sorted(t for t in candidates if t >= now)
    if not future:
        raise RuntimeError("no upcoming earnings date published")

    nxt = future[0]
    return {
        "next_earnings": nxt.isoformat(),
        "days_until": int((nxt - now).total_seconds() // 86400),
    }


def _atm_iv(calls, puts, spot: float) -> float | None:
    """Average of the at-the-money call and put implied vols."""
    def nearest(df):
        if df is None or df.empty or "strike" not in df.columns:
            return None
        if "impliedVolatility" not in df.columns:
            return None
        d = df.dropna(subset=["impliedVolatility", "strike"])
        # Yahoo returns placeholder IVs near zero on illiquid strikes.
        d = d[(d["impliedVolatility"] > 0.01) & (d["impliedVolatility"] < 5.0)]
        if d.empty:
            return None
        row = d.iloc[(d["strike"] - spot).abs().argmin()]
        return float(row["impliedVolatility"])

    vals = [v for v in (nearest(calls), nearest(puts)) if v is not None]
    return float(np.mean(vals)) if vals else None


def _positioning(calls, puts, spot: float, cfg: dict) -> dict:
    """Put/call ratios and put skew from one chain - how the options crowd is leaning."""
    out: dict = {}
    try:
        cv = float(calls["volume"].fillna(0).sum()) if "volume" in calls else 0.0
        pv = float(puts["volume"].fillna(0).sum()) if "volume" in puts else 0.0
        co = float(calls["openInterest"].fillna(0).sum()) if "openInterest" in calls else 0.0
        po = float(puts["openInterest"].fillna(0).sum()) if "openInterest" in puts else 0.0
        out["put_call_volume"] = (pv / cv) if cv > 0 else None
        out["put_call_oi"] = (po / co) if co > 0 else None
        out["put_volume"], out["call_volume"] = pv, cv
    except Exception:
        pass
    try:
        k = cfg["skew_otm_pct"] / 100.0
        def iv_at(df, target):
            d = df.dropna(subset=["impliedVolatility", "strike"])
            d = d[(d["impliedVolatility"] > 0.01) & (d["impliedVolatility"] < 5.0)]
            if d.empty:
                return None
            return float(d.iloc[(d["strike"] - target).abs().argmin()]["impliedVolatility"])
        p_iv, c_iv = iv_at(puts, spot * (1 - k)), iv_at(calls, spot * (1 + k))
        out["otm_put_iv"], out["otm_call_iv"] = p_iv, c_iv
        out["put_skew"] = (p_iv / c_iv) if (p_iv and c_iv) else None
        out["atm_put_iv"] = iv_at(puts, spot)
    except Exception:
        pass
    return out


def fetch_option_iv(ticker: str, spot: float, cfg: dict) -> dict:
    """
    At-the-money implied volatility at roughly the requested DTEs.

    Options data is Yahoo-only - Stooq publishes no chains - so unlike prices
    this has no fallback. When it fails the IV signals go dark and everything
    else carries on.
    """
    import yfinance as yf

    tk = yf.Ticker(ticker)
    expiries = list(getattr(tk, "options", []) or [])
    if not expiries:
        raise RuntimeError("no option expiries published")

    today = pd.Timestamp.now().normalize()
    dated = []
    for e in expiries:
        try:
            d = (pd.Timestamp(e) - today).days
        except Exception:
            continue
        if d >= 5:                      # skip near-expiry noise
            dated.append((e, d))
    if not dated:
        raise RuntimeError("no expiries beyond 5 days out")

    out: dict = {}
    for target in cfg["iv_target_dtes"]:
        expiry, dte = min(dated, key=lambda x: abs(x[1] - target))
        try:
            chain = tk.option_chain(expiry)
            iv = _atm_iv(chain.calls, chain.puts, spot)
            if target == cfg["iv_target_dtes"][0]:
                out.update(_positioning(chain.calls, chain.puts, spot, cfg))
        except Exception as exc:
            print(f"[{ticker}] chain {expiry} failed: {exc}")
            iv = None
        out[f"iv_{target}d"] = iv
        out[f"dte_{target}d"] = dte
        out[f"expiry_{target}d"] = expiry
        if iv is not None:
            # 1-sigma move the market is pricing over the life of that contract
            out[f"expected_move_{target}d_pct"] = float(
                iv * np.sqrt(dte / 365.0) * 100.0)
        time.sleep(1)

    if all(out.get(f"iv_{t}d") is None for t in cfg["iv_target_dtes"]):
        raise RuntimeError("no usable implied vol on any sampled expiry")
    return out


SEC_UA = os.environ.get("DJT_SEC_UA", "").strip() or "market-monitor research@example.com"


def _sec_get(url: str, timeout: int = 40) -> str:
    """SEC requires a descriptive User-Agent and rate-limits at 10 req/s."""
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": SEC_UA,
                                               "Accept": "application/json,text/xml,*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_form4(xml: str) -> dict:
    """
    Pull open-market activity out of a Form 4. Only transaction code S counts
    as a sale - F (tax withholding), G (gift) and D (to issuer) are dispositions
    that say nothing about the insider's view. P is an open-market purchase.
    """
    import re
    owner = re.search(r"<rptOwnerName>(.*?)</rptOwnerName>", xml, re.S)
    owner = owner.group(1).strip() if owner else "unknown"
    role = ""
    for tag, label in (("isDirector", "director"), ("isOfficer", "officer"),
                       ("isTenPercentOwner", "10% owner")):
        m = re.search(rf"<{tag}>\s*(1|true)\s*</{tag}>", xml, re.I)
        if m:
            role = label
            break

    sold = bought = sold_usd = 0.0
    for t in re.findall(r"<nonDerivativeTransaction>(.*?)</nonDerivativeTransaction>", xml, re.S):
        code = re.search(r"<transactionCode>\s*(\w)\s*</transactionCode>", t)
        sh = re.search(r"<transactionShares>\s*<value>\s*([\d.]+)", t)
        px = re.search(r"<transactionPricePerShare>\s*<value>\s*([\d.]+)", t)
        if not (code and sh):
            continue
        n = float(sh.group(1))
        p = float(px.group(1)) if px else 0.0
        if code.group(1) == "S":
            sold += n
            sold_usd += n * p
        elif code.group(1) == "P":
            bought += n
    return {"owner": owner, "role": role, "sold": sold, "bought": bought,
            "sold_usd": sold_usd}


def fetch_edgar_filings(cik: str, cfg: dict) -> dict:
    """
    Recent SEC filings for a registrant, bucketed by what they mean for the
    share count and for insider conviction. Free, no key, and it is the one
    source here that leads price rather than following it.
    """
    import json as _json

    data = _json.loads(_sec_get(f"https://data.sec.gov/submissions/CIK{cik}.json"))
    recent = data.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    dates = recent.get("filingDate", [])
    accs = recent.get("accessionNumber", [])
    docs = recent.get("primaryDocument", [])
    items = recent.get("items", [""] * len(forms))
    if not forms:
        raise RuntimeError("EDGAR returned no filings")

    cutoff = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=cfg["edgar_lookback_days"])
              ).strftime("%Y-%m-%d")
    cik_int = str(int(cik))
    out = {"form4": [], "registrations": [], "dilution_8k": [], "results_8k": [],
           "departures_8k": [], "other_8k": [], "as_of": dates[0] if dates else None}

    for i, form in enumerate(forms):
        d = dates[i]
        if d < cutoff:
            break  # sorted newest-first
        entry = {"form": form, "date": d, "accession": accs[i], "doc": docs[i]}
        f = form.upper()
        if f in ("4", "4/A"):
            out["form4"].append(entry)
        elif f.startswith(("S-1", "S-3", "424B", "F-1", "F-3")):
            out["registrations"].append(entry)
        elif f.startswith("8-K"):
            it = (items[i] or "") if i < len(items) else ""
            entry["items"] = it
            if "3.02" in it:
                out["dilution_8k"].append(entry)
            elif "2.02" in it:
                out["results_8k"].append(entry)
            elif "5.02" in it:
                out["departures_8k"].append(entry)
            else:
                out["other_8k"].append(entry)

    # Parse the most recent Form 4s for actual open-market sales.
    parsed = []
    for e in out["form4"][:cfg["edgar_max_form4"]]:
        try:
            acc = e["accession"].replace("-", "")
            xml = _sec_get(f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc}/{e['doc']}")
            p = parse_form4(xml)
            p["date"] = e["date"]
            parsed.append(p)
        except Exception as exc:
            print(f"[edgar] form4 {e['accession']} unreadable: {exc}")
        time.sleep(0.15)
    out["form4_parsed"] = parsed
    out["insider_sold_usd"] = sum(p["sold_usd"] for p in parsed)
    out["insider_sold_shares"] = sum(p["sold"] for p in parsed)
    out["insider_bought_shares"] = sum(p["bought"] for p in parsed)
    return out


def fetch_gdelt_tone(query: str, baseline_days: int) -> dict:
    """
    Average tone of coverage over time from GDELT. Volume says people are
    talking; tone says whether what they are saying is hostile.
    """
    import urllib.parse
    import urllib.request

    params = {"query": query, "mode": "timelinetone", "format": "json",
              "timespan": f"{baseline_days + 1}d"}
    url = "https://api.gdeltproject.org/api/v2/doc/doc?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "signal-monitor/1.0"})
    with urllib.request.urlopen(req, timeout=45) as resp:
        payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    tl = payload.get("timeline") or []
    if not tl:
        raise RuntimeError("GDELT tone timeline empty")
    vals = [float(p.get("value")) for p in (tl[0].get("data") or []) if p.get("value") is not None]
    if len(vals) < 8:
        raise RuntimeError("GDELT tone timeline too short")
    ser = pd.Series(vals)
    per_day = max(1, len(vals) // (baseline_days + 1))
    recent, base = ser.iloc[-per_day * 2:], ser.iloc[:-per_day * 2]
    return {"recent_tone": float(recent.mean()), "baseline_tone": float(base.mean()),
            "tone_shift": float(recent.mean() - base.mean()),
            "baseline_sd": float(base.std(ddof=0))}


def fetch_news_volume(query: str, baseline_days: int) -> dict:
    """GDELT DOC 2.0 - free, no API key. Uses the coverage-volume timeline."""
    import urllib.parse
    import urllib.request

    params = {
        "query": query,
        "mode": "timelinevolinfo",
        "format": "json",
        "timespan": f"{baseline_days + 1}d",
    }
    url = "https://api.gdeltproject.org/api/v2/doc/doc?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "signal-monitor/1.0"})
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
    bins_per_day = max(1, len(values) // (baseline_days + 1))
    recent, baseline = series.iloc[-bins_per_day:], series.iloc[:-bins_per_day]
    mean, sd = baseline.mean(), baseline.std(ddof=0)
    z = float((recent.mean() - mean) / sd) if sd and sd > 0 else 0.0

    headlines = [
        (a.get("title") or "").strip()
        for a in (payload.get("articles") or [])[:5]
        if (a.get("title") or "").strip()
    ]
    return {
        "recent_volume": float(recent.mean()),
        "baseline_volume": float(mean),
        "zscore": z,
        "headlines": headlines,
    }


# ---------------------------------------------------------------------------
# MARKET REGIME
# ---------------------------------------------------------------------------

def evaluate_market(df: pd.DataFrame, cfg: dict) -> dict:
    """
    Classify broad market conditions from SPY. This is context, not an alert -
    the same signal on a single name means something different in a stressed
    tape than in a quiet uptrend.
    """
    c = df["Close"]
    ma200 = c.rolling(200).mean()
    above_200 = bool(c.iloc[-1] > ma200.iloc[-1]) if not pd.isna(ma200.iloc[-1]) else None

    drawdown = float((c.iloc[-1] / c.rolling(60).max().iloc[-1] - 1) * 100.0)
    rv = c.pct_change().rolling(cfg["regime_vol_period"]).std() * np.sqrt(252) * 100.0
    rv_pct_series = percentile_rank(rv, cfg["regime_vol_lookback"])
    rv_now = float(rv.iloc[-1]) if not pd.isna(rv.iloc[-1]) else None
    rv_pct = float(rv_pct_series.iloc[-1]) if not pd.isna(rv_pct_series.iloc[-1]) else None

    ret5 = float((c.iloc[-1] / c.iloc[-6] - 1) * 100.0) if len(c) > 6 else 0.0
    ret20 = float((c.iloc[-1] / c.iloc[-21] - 1) * 100.0) if len(c) > 21 else 0.0

    stressed = (rv_pct is not None and rv_pct >= cfg["regime_stress_vol_pct"]) or \
               drawdown <= cfg["regime_stress_drawdown"]
    risk_off = drawdown <= cfg["regime_riskoff_drawdown"] or above_200 is False

    if stressed:
        regime = "STRESS"
    elif risk_off:
        regime = "RISK-OFF"
    elif above_200 and (rv_pct is None or rv_pct < 50):
        regime = "RISK-ON"
    else:
        regime = "NEUTRAL"

    return {
        "symbol": MARKET_SYMBOL,
        "price": float(c.iloc[-1]),
        "above_200d_ma": above_200,
        "drawdown_from_60d_high_pct": drawdown,
        "realized_vol_pct": rv_now,
        "realized_vol_percentile": rv_pct,
        "return_5d_pct": ret5,
        "return_20d_pct": ret20,
        "regime": regime,
    }


# ---------------------------------------------------------------------------
# SIGNAL EVALUATION
# ---------------------------------------------------------------------------

def evaluate_relative(df: pd.DataFrame, mkt: pd.DataFrame, cfg: dict):
    """
    Strip out the portion of a move the market explains, and judge what is left.

    A 4% drop when SPY fell 3.5% and beta is 1.2 is an expected move, not news.
    The residual is the idiosyncratic part, z-scored against its own history.
    """
    s_ret = df["Close"].pct_change()
    m_ret = mkt["Close"].pct_change()
    beta, resid = beta_residual(s_ret, m_ret, cfg["beta_period"])

    if beta.empty or resid.dropna().empty:
        return {"available": False}, []

    n = cfg["idio_lookback"]
    idio_window = resid.rolling(n).sum()
    idio_z_series = zscore(idio_window, cfg["beta_period"])

    cur_beta = float(beta.iloc[-1]) if not pd.isna(beta.iloc[-1]) else None
    idio_ret = float(idio_window.iloc[-1] * 100.0) if not pd.isna(idio_window.iloc[-1]) else None
    idio_z = float(idio_z_series.iloc[-1]) if not pd.isna(idio_z_series.iloc[-1]) else None

    # Actual vs market-explained move over the same window
    actual = float((df["Close"].iloc[-1] / df["Close"].iloc[-n - 1] - 1) * 100.0) \
        if len(df) > n else 0.0
    mkt_move = float((mkt["Close"].iloc[-1] / mkt["Close"].iloc[-n - 1] - 1) * 100.0) \
        if len(mkt) > n else 0.0
    explained = (cur_beta * mkt_move) if cur_beta is not None else None

    readings = {
        "available": True,
        "beta": cur_beta,
        "actual_move_pct": actual,
        "market_move_pct": mkt_move,
        "explained_by_market_pct": explained,
        "idiosyncratic_move_pct": idio_ret,
        "idiosyncratic_zscore": idio_z,
    }

    sigs: list[Signal] = []

    # Short horizon (swing) plus longer horizons that match the life of a
    # weeks-to-months option. A 5-day divergence can be noise; a 60-day one is
    # a different animal and gets its own signal.
    horizons = [(cfg["idio_lookback"], "short")] + \
               [(h, "long") for h in cfg["long_lookbacks"]]

    for win, kind in horizons:
        if len(resid.dropna()) <= win + cfg["beta_period"]:
            continue
        w_sum = resid.rolling(win).sum()
        w_z_series = zscore(w_sum, cfg["beta_period"])
        w_ret = float(w_sum.iloc[-1] * 100.0) if not pd.isna(w_sum.iloc[-1]) else None
        w_z = float(w_z_series.iloc[-1]) if not pd.isna(w_z_series.iloc[-1]) else None
        if w_ret is None or w_z is None:
            continue

        readings[f"idio_{win}d_pct"] = w_ret
        readings[f"idio_{win}d_zscore"] = w_z

        if abs(w_z) < cfg["idio_z_threshold"]:
            continue

        up = w_z > 0
        w_actual = float((df["Close"].iloc[-1] / df["Close"].iloc[-win - 1] - 1) * 100.0)
        w_mkt = float((mkt["Close"].iloc[-1] / mkt["Close"].iloc[-win - 1] - 1) * 100.0)
        w_expl = cur_beta * w_mkt if cur_beta is not None else 0.0

        tail = (" Sustained divergence over this horizon is the kind that tends to "
                "persist rather than mean-revert within a week." if kind == "long" else
                " Something name-specific is happening.")

        sigs.append(Signal(
            key=f"rel_idio_{win}d_{'up' if up else 'down'}",
            family="RELATIVE",
            level="ALERT" if abs(w_z) >= cfg["idio_z_threshold"] * 1.5 else "WATCH",
            headline=(f"{'OUTPERFORMING' if up else 'UNDERPERFORMING'} the market by "
                      f"{abs(w_ret):.1f}% over {win}d"),
            detail=(f"Stock {w_actual:+.1f}% vs market {w_mkt:+.1f}% across {win} "
                    f"sessions. At beta {cur_beta:.2f}, about {w_expl:+.1f}% was "
                    f"market-driven, leaving {w_ret:+.1f}% unexplained ({w_z:+.1f}σ)."
                    + tail),
            value=w_z,
        ))
    return readings, sigs


def _market_driven(rel: dict, cfg: dict) -> bool:
    """True when a move is adequately explained by market beta alone."""
    z = rel.get("idiosyncratic_zscore")
    return rel.get("available") and z is not None and abs(z) < cfg["idio_explained_max"]


def evaluate_volatility(df: pd.DataFrame, cfg: dict, regime: dict) -> tuple[dict, list[Signal]]:
    c, h, l = df["Close"], df["High"], df["Low"]
    bb_lo, bb_mid, bb_hi = bollinger(c, cfg["bb_period"], cfg["bb_stdev"])
    kc_lo, _, kc_hi = keltner(h, l, c, cfg["kc_period"], cfg["kc_atr_mult"])
    bbw = bandwidth(bb_lo, bb_mid, bb_hi)
    bbw_pct = percentile_rank(bbw, cfg["bbw_lookback"])
    squeeze = (bb_lo > kc_lo) & (bb_hi < kc_hi)
    mom = c - ((h.rolling(20).max() + l.rolling(20).min()) / 2 + c.rolling(20).mean()) / 2

    cur_pct = float(bbw_pct.iloc[-1]) if not pd.isna(bbw_pct.iloc[-1]) else None
    cur_sq = bool(squeeze.iloc[-1])
    prev_sq = bool(squeeze.iloc[-2]) if len(squeeze) > 1 else False
    cur_mom = float(mom.iloc[-1]) if not pd.isna(mom.iloc[-1]) else 0.0

    days_in_squeeze = 0
    for v in reversed(squeeze.tolist()):
        if v:
            days_in_squeeze += 1
        else:
            break

    readings = {
        "bbw": float(bbw.iloc[-1]) if not pd.isna(bbw.iloc[-1]) else None,
        "bbw_percentile": cur_pct,
        "squeeze_on": cur_sq,
        "days_in_squeeze": days_in_squeeze,
        "momentum": cur_mom,
        "atr_pct": float(atr(h, l, c, 14).iloc[-1] / c.iloc[-1] * 100.0),
    }

    sigs: list[Signal] = []
    direction = "UP" if cur_mom > 0 else "DOWN"
    reg = regime.get("regime", "UNKNOWN")

    if cur_sq and cur_pct is not None and cur_pct <= cfg["coil_percentile"]:
        note = ""
        if reg in ("STRESS", "RISK-OFF"):
            note = (f" Note: the broad tape is {reg}, so compression here may reflect "
                    f"market-wide hesitation rather than anything name-specific.")
        sigs.append(Signal(
            key=f"vol_coil_{direction}",
            family="VOLATILITY",
            level="ALERT" if days_in_squeeze >= 5 else "WATCH",
            headline=f"COILED - {days_in_squeeze}d squeeze, BBW at {cur_pct:.0f}th pct",
            detail=(f"Bollinger inside Keltner for {days_in_squeeze} sessions, band width "
                    f"in the {cur_pct:.0f}th percentile of the last 6 months. Momentum "
                    f"leans {direction}. Market regime: {reg}.{note}"),
            value=cur_pct,
        ))

    if prev_sq and not cur_sq:
        sigs.append(Signal(
            key=f"vol_release_{direction}",
            family="VOLATILITY",
            level="ALERT",
            headline=f"RELEASE {direction} - squeeze just fired",
            detail=(f"Squeeze released after {days_in_squeeze or 'several'} sessions. "
                    f"Momentum direction: {direction}. Market regime: {reg}."),
            value=cur_mom,
        ))
    return readings, sigs


def evaluate_volume(df: pd.DataFrame, cfg: dict, rel: dict) -> tuple[dict, list[Signal]]:
    c, v = df["Close"], df["Volume"]
    avg_vol = v.rolling(cfg["vol_avg_period"]).mean()
    rvol = v / avg_vol.replace(0, np.nan)
    ret_pct = c.pct_change() * 100.0

    cur_rvol = float(rvol.iloc[-1]) if not pd.isna(rvol.iloc[-1]) else None
    cur_ret = float(ret_pct.iloc[-1]) if not pd.isna(ret_pct.iloc[-1]) else 0.0
    n = cfg["divergence_lookback"]
    recent_ret = float((c.iloc[-1] / c.iloc[-n] - 1) * 100.0) if len(c) > n else 0.0
    recent_rvol = float(rvol.iloc[-n:].mean()) if not rvol.iloc[-n:].isna().all() else 1.0

    readings = {
        "volume": int(v.iloc[-1]),
        "avg_volume_20d": int(avg_vol.iloc[-1]) if not pd.isna(avg_vol.iloc[-1]) else None,
        "rvol": cur_rvol,
        "volume_zscore": float(zscore(v, cfg["vol_avg_period"]).iloc[-1])
        if not pd.isna(zscore(v, cfg["vol_avg_period"]).iloc[-1]) else 0.0,
        "return_pct": cur_ret,
        "return_10d_pct": recent_ret,
        "avg_rvol_10d": recent_rvol,
    }

    # A big move that market beta already explains is not news. Downgrade it.
    beta_explained = _market_driven(rel, cfg)
    suffix = ""
    if beta_explained:
        suffix = (" The price move is in line with what the market explains, so treat "
                  "this as participation rather than a name-specific development.")

    sigs: list[Signal] = []
    if cur_rvol is not None:
        if cur_rvol >= cfg["rvol_extreme"]:
            sigs.append(Signal(
                key="vol_spike_extreme",
                family="VOLUME",
                level="WATCH" if beta_explained else "ALERT",
                headline=f"EXTREME VOLUME - {cur_rvol:.1f}x normal",
                detail=(f"{int(v.iloc[-1]):,} shares vs a 20-day average of "
                        f"{int(avg_vol.iloc[-1]):,}. Price moved {cur_ret:+.1f}%.{suffix}"),
                value=cur_rvol,
            ))
        elif cur_rvol >= cfg["rvol_spike"]:
            sigs.append(Signal(
                key="vol_spike",
                family="VOLUME",
                level="INFO" if beta_explained else "WATCH",
                headline=f"Volume spike - {cur_rvol:.1f}x normal",
                detail=f"Price moved {cur_ret:+.1f}% on the session.{suffix}",
                value=cur_rvol,
            ))

        if cur_rvol >= cfg["rvol_spike"] and abs(cur_ret) <= cfg["churn_return_max"]:
            sigs.append(Signal(
                key="vol_churn",
                family="VOLUME",
                level="WATCH",
                headline="CHURN - heavy volume, flat price",
                detail=(f"{cur_rvol:.1f}x volume produced only a {cur_ret:+.1f}% move. "
                        f"Effort without result usually means one side is absorbing the "
                        f"other. Watch which way it resolves."),
                value=cur_rvol,
            ))

    if recent_rvol >= 1.5 and abs(recent_ret) <= 3.0:
        sigs.append(Signal(
            key="vol_divergence",
            family="VOLUME",
            level="WATCH",
            headline="DIVERGENCE - sustained volume, no net move",
            detail=(f"Average volume over {n} sessions ran {recent_rvol:.1f}x normal while "
                    f"price netted {recent_ret:+.1f}%. Often precedes a resolution."),
            value=recent_rvol,
        ))
    return readings, sigs


def iv_rank(history: list[float], current: float) -> float | None:
    """Percentile of the current IV within stored history."""
    if not history or len(history) < 2 or current is None:
        return None
    arr = np.asarray([h for h in history if h is not None], dtype=float)
    if arr.size < 2:
        return None
    return float((arr < current).sum() / arr.size * 100.0)


def evaluate_options(iv_data: dict, df: pd.DataFrame, history: list[float],
                     cfg: dict, vol_readings: dict,
                     earnings: dict | None) -> tuple[dict, list[Signal]]:
    """
    Judge whether premium is cheap or rich - the question that actually decides
    a long option trade.

    Realized vol says how much the stock has been moving. Implied vol says what
    you are charged to bet it keeps moving. A coil predicts expansion; it says
    nothing about whether expansion is already in the price. This reads both.
    """
    spot = float(df["Close"].iloc[-1])
    rv = float(df["Close"].pct_change().rolling(cfg["vol_avg_period"]).std().iloc[-1]
               * np.sqrt(252))
    iv30 = iv_data.get("iv_30d")
    iv90 = iv_data.get("iv_90d")
    front = iv30 if iv30 is not None else iv90

    ratio = (front / rv) if (front is not None and rv and rv > 0) else None
    rank = iv_rank(history, front)
    rank_days = len([h for h in history if h is not None])
    rank_usable = rank is not None and rank_days >= cfg["iv_rank_min_days"]
    term = (iv30 / iv90) if (iv30 and iv90) else None

    readings = {
        **iv_data,
        "realized_vol": rv,
        "realized_vol_pct": rv * 100.0,
        "iv_rv_ratio": ratio,
        "iv_rank": rank,
        "iv_rank_days_history": rank_days,
        "iv_rank_usable": rank_usable,
        "term_structure": term,
        "spot": spot,
    }

    sigs: list[Signal] = []
    if front is None:
        return readings, sigs

    coiled = bool(vol_readings.get("squeeze_on")) and \
        (vol_readings.get("bbw_percentile") or 100) <= cfg["coil_percentile"]

    em = []
    for t in cfg["iv_target_dtes"]:
        mv = iv_data.get(f"expected_move_{t}d_pct")
        if mv is not None:
            em.append(f"±{mv:.1f}% over {iv_data.get(f'dte_{t}d')}d")
    em_txt = " Market is pricing " + ", ".join(em) + "." if em else ""

    # Two independent measures of the same question, and they can legitimately
    # disagree: IV/RV compares premium to how much the stock is ACTUALLY moving
    # now, IV rank compares it to its OWN past. Firing "cheap" and "rich" at once
    # would be nonsense, so a conflict is resolved into one signal that explains
    # the split - which is usually more informative than either verdict alone.
    cheap_ratio = ratio is not None and ratio < cfg["iv_cheap_ratio"]
    rich_ratio = ratio is not None and ratio > cfg["iv_rich_ratio"]
    cheap_rank = bool(rank_usable and rank < cfg["iv_rank_cheap"])
    rich_rank = bool(rank_usable and rank > cfg["iv_rank_rich"])

    conflict = (cheap_ratio and rich_rank) or (rich_ratio and cheap_rank)
    cheap = (cheap_ratio or cheap_rank) and not conflict
    rich = (rich_ratio or rich_rank) and not conflict

    rank_txt = f" IV rank {rank:.0f} ({rank_days}d history)." if rank_usable else \
        (f" IV rank {rank:.0f} but only {rank_days}d of history - not yet reliable."
         if rank is not None else "")
    ratio_txt = f" (ratio {ratio:.2f})." if ratio is not None else "."

    if conflict:
        if cheap_ratio:
            # Realized vol has run ahead of implied - options lag actual movement.
            read = ("Realized volatility has expanded faster than implied. Options are "
                    "historically expensive but still cheap against how much this is "
                    "moving right now, which favours a buyer if the movement persists.")
        else:
            # Stock has gone quiet but premium has not fully deflated.
            read = ("The stock has gone quiet while premium has not fully deflated. "
                    "Options are historically cheap but rich against current movement - "
                    "you need a return to normal movement just to break even.")
        sigs.append(Signal(
            key="prem_mixed",
            family="OPTIONS",
            level="WATCH",
            headline=f"MIXED PREMIUM SIGNAL - IV/RV {ratio:.2f}, rank {rank:.0f}",
            detail=(f"ATM IV {front*100:.0f}% vs realized {rv*100:.0f}%{ratio_txt}"
                    + rank_txt + " " + read + em_txt),
            value=ratio))

    elif cheap:
        sigs.append(Signal(
            key="prem_cheap_coil" if coiled else "prem_cheap",
            family="OPTIONS",
            level="ALERT" if coiled else "WATCH",
            headline=("CHEAP PREMIUM INTO A COIL" if coiled else
                      f"Cheap premium - IV/RV {ratio:.2f}" if ratio else "Cheap premium"),
            detail=(f"ATM IV {front*100:.0f}% vs realized {rv*100:.0f}%{ratio_txt}"
                    + rank_txt
                    + (" Volatility is compressed and options are not pricing the "
                       "expansion - the setup long premium wants." if coiled else
                       " Options look inexpensive relative to how much this has "
                       "actually been moving.")
                    + em_txt),
            value=ratio))

    elif rich:
        trap = (" You are also seeing a squeeze signal, but the expansion is already "
                "priced. Getting direction right may not be enough to profit."
                if coiled else "")
        sigs.append(Signal(
            key="prem_rich",
            family="OPTIONS",
            level="WATCH",
            headline=f"RICH PREMIUM - IV/RV {ratio:.2f}" if ratio else "Rich premium",
            detail=(f"ATM IV {front*100:.0f}% vs realized {rv*100:.0f}%{ratio_txt}"
                    + rank_txt
                    + " You are paying up for movement." + trap + em_txt),
            value=ratio))

    if term is not None and term > cfg["term_backwardation"]:
        sigs.append(Signal(
            key="iv_backwardation",
            family="OPTIONS",
            level="WATCH",
            headline=f"IV BACKWARDATION - front {term:.2f}x back",
            detail=(f"30d IV ({iv30*100:.0f}%) is well above 90d ({iv90*100:.0f}%). "
                    f"The market is pricing a near-term event. Longer-dated contracts "
                    f"are relatively cheaper and dodge the post-event collapse."),
            value=term))

    # IV crush risk: a known catalyst inside the position, with premium already bid
    if earnings and earnings.get("days_until") is not None:
        d = earnings["days_until"]
        elevated = (rank_usable and rank >= cfg["earnings_crush_rank"]) or \
                   (ratio is not None and ratio > 1.2)
        if d <= cfg["earnings_horizon_days"] and elevated:
            sigs.append(Signal(
                key="iv_crush_risk",
                family="OPTIONS",
                level="ALERT" if d <= 21 else "WATCH",
                headline=f"IV CRUSH RISK - earnings in {d}d with premium bid up",
                detail=(f"Earnings land in {d} days and IV is already elevated"
                        + (f" (rank {rank:.0f})" if rank_usable else "")
                        + f". Buying this ramp and holding through the report is the "
                          f"classic long-premium loss: the move happens, IV collapses, "
                          f"and the two cancel. Either exit before the print or size "
                          f"for the crush."),
                value=float(d)))

    return readings, sigs


def evaluate_trend(df: pd.DataFrame, cfg: dict) -> tuple[dict, list[Signal]]:
    """Longer-horizon trend state - the timeframe a weeks-to-months option lives on."""
    c = df["Close"]
    fast = c.rolling(cfg["trend_fast_ma"]).mean()
    slow = c.rolling(cfg["trend_slow_ma"]).mean()

    f_now = float(fast.iloc[-1]) if not pd.isna(fast.iloc[-1]) else None
    s_now = float(slow.iloc[-1]) if not pd.isna(slow.iloc[-1]) else None
    px = float(c.iloc[-1])

    above_fast = px > f_now if f_now else None
    above_slow = px > s_now if s_now else None
    golden = (f_now > s_now) if (f_now and s_now) else None

    # Did the fast/slow relationship flip recently?
    cross = None
    if f_now and s_now and len(fast.dropna()) > 6 and len(slow.dropna()) > 6:
        prev = fast.iloc[-6] > slow.iloc[-6]
        if bool(prev) != bool(golden):
            cross = "GOLDEN" if golden else "DEATH"

    state = "UNKNOWN"
    if above_slow is not None and golden is not None:
        if above_slow and golden:
            state = "UPTREND"
        elif not above_slow and not golden:
            state = "DOWNTREND"
        else:
            state = "TRANSITIONAL"

    readings = {
        "price": px, "ma_fast": f_now, "ma_slow": s_now,
        "above_fast_ma": above_fast, "above_slow_ma": above_slow,
        "golden_cross": golden, "recent_cross": cross, "trend_state": state,
    }

    sigs: list[Signal] = []
    if cross:
        sigs.append(Signal(
            key=f"trend_{cross.lower()}_cross",
            family="TREND",
            level="ALERT",
            headline=f"{cross} CROSS - {cfg['trend_fast_ma']}d crossed "
                     f"{'above' if cross == 'GOLDEN' else 'below'} "
                     f"{cfg['trend_slow_ma']}d",
            detail=(f"Trend state is now {state}. On a weeks-to-months horizon this is "
                    f"the kind of regime change that outlives a single session."),
            value=None))
    return readings, sigs


def evaluate_structure(df: pd.DataFrame, cfg: dict,
                       iv_readings: dict | None) -> tuple[dict, list[Signal]]:
    """
    Price structure: swing-pivot support/resistance, 52-week positioning, RSI and
    RSI divergence.

    For a long-option buyer the levels matter most for strike selection. Knowing
    a move is coming is only half of it - if resistance sits inside the move the
    market is pricing, a strike beyond it needs a breakout, not just drift.
    """
    look = min(cfg["level_lookback"], len(df))
    win = df.iloc[-look:]
    h, l, c = win["High"], win["Low"], win["Close"]
    spot = float(c.iloc[-1])
    atr_now = float(atr(win["High"], win["Low"], win["Close"], 14).iloc[-1])

    (ph_i, ph_v), (pl_i, pl_v) = find_pivots(h, l, cfg["pivot_left"], cfg["pivot_right"])

    # Old highs become support and old lows become resistance once price crosses
    # them, so all pivots feed one pool and position decides the role.
    all_i, all_v = ph_i + pl_i, ph_v + pl_v
    levels = [lv for lv in cluster_levels(all_i, all_v, cfg["level_tolerance_pct"], len(win))
              if lv["touches"] >= cfg["level_min_touches"]]

    above = [lv for lv in levels if lv["price"] > spot * 1.001]
    below = [lv for lv in levels if lv["price"] < spot * 0.999]
    resistance = min(above, key=lambda d: d["price"]) if above else None
    support = max(below, key=lambda d: d["price"]) if below else None

    def dist(lv):
        if not lv:
            return None
        pct = (lv["price"] / spot - 1) * 100.0
        return {"price": lv["price"], "touches": lv["touches"],
                "bars_since_touch": lv["bars_since_touch"],
                "distance_pct": pct,
                "distance_atr": (lv["price"] - spot) / atr_now if atr_now else None}

    hi52 = float(win["High"].iloc[-min(252, len(win)):].max())
    lo52 = float(win["Low"].iloc[-min(252, len(win)):].min())
    rng_pos = (spot - lo52) / (hi52 - lo52) * 100.0 if hi52 > lo52 else None

    rsi_series = rsi(win["Close"], cfg["rsi_period"])
    rsi_now = float(rsi_series.iloc[-1]) if not pd.isna(rsi_series.iloc[-1]) else None

    readings = {
        "spot": spot,
        "resistance": dist(resistance),
        "support": dist(support),
        "levels_found": len(levels),
        # Nearest levels either side, for the intraday scan to detect crosses.
        "levels": [{"price": round(lv["price"], 2), "touches": lv["touches"]}
                   for lv in sorted(levels, key=lambda d: abs(d["price"] - spot))[:8]],
        "high_52w": hi52, "low_52w": lo52,
        "range_position_pct": rng_pos,
        "pct_from_52w_high": (spot / hi52 - 1) * 100.0 if hi52 else None,
        "pct_from_52w_low": (spot / lo52 - 1) * 100.0 if lo52 else None,
        "rsi": rsi_now,
    }

    sigs: list[Signal] = []

    # --- Levels vs the move the options market is pricing (strike selection) ---
    exp_move = None
    exp_dte = None
    if iv_readings:
        for t in cfg["iv_target_dtes"]:
            mv = iv_readings.get(f"expected_move_{t}d_pct")
            if mv is not None:
                exp_move, exp_dte = mv, iv_readings.get(f"dte_{t}d")
                break

    r = readings["resistance"]
    sup = readings["support"]

    if r and exp_move and r["distance_pct"] < exp_move:
        sigs.append(Signal(
            key="level_caps_upside",
            family="LEVELS",
            level="WATCH",
            headline=f"RESISTANCE INSIDE EXPECTED MOVE - ${r['price']:.2f} "
                     f"({r['distance_pct']:+.1f}%)",
            detail=(f"The market prices ±{exp_move:.1f}% over {exp_dte}d, but resistance "
                    f"sits only {r['distance_pct']:+.1f}% away with {r['touches']} touches "
                    f"(last tested {r['bars_since_touch']} bars ago). A call struck beyond "
                    f"that level needs a genuine break, not just drift."),
            value=r["distance_pct"]))

    if sup and exp_move and abs(sup["distance_pct"]) < exp_move:
        sigs.append(Signal(
            key="level_caps_downside",
            family="LEVELS",
            level="INFO",
            headline=f"SUPPORT INSIDE EXPECTED MOVE - ${sup['price']:.2f} "
                     f"({sup['distance_pct']:+.1f}%)",
            detail=(f"Support {abs(sup['distance_pct']):.1f}% below with "
                    f"{sup['touches']} touches. Puts struck under it require a break."),
            value=sup["distance_pct"]))

    if r and r["distance_pct"] <= cfg["level_near_pct"]:
        sigs.append(Signal(
            key="level_near_resistance", family="LEVELS", level="WATCH",
            headline=f"APPROACHING RESISTANCE - ${r['price']:.2f} "
                     f"({r['distance_pct']:+.1f}%)",
            detail=(f"{r['touches']} touches, last tested {r['bars_since_touch']} bars "
                    f"ago, {r['distance_atr']:.1f} ATR away."),
            value=r["distance_pct"]))

    if sup and abs(sup["distance_pct"]) <= cfg["level_near_pct"]:
        sigs.append(Signal(
            key="level_near_support", family="LEVELS", level="WATCH",
            headline=f"APPROACHING SUPPORT - ${sup['price']:.2f} "
                     f"({sup['distance_pct']:+.1f}%)",
            detail=(f"{sup['touches']} touches, last tested "
                    f"{sup['bars_since_touch']} bars ago."),
            value=sup["distance_pct"]))

    # --- 52-week extremes ---
    if readings["pct_from_52w_high"] is not None and \
            abs(readings["pct_from_52w_high"]) <= cfg["range_52w_extreme"]:
        sigs.append(Signal(
            key="range_near_52w_high", family="LEVELS", level="WATCH",
            headline=f"NEAR 52-WEEK HIGH - {readings['pct_from_52w_high']:+.1f}%",
            detail=(f"${spot:.2f} against a 52w range of ${lo52:.2f}-${hi52:.2f} "
                    f"({rng_pos:.0f}th percentile of the range)."),
            value=readings["pct_from_52w_high"]))
    elif readings["pct_from_52w_low"] is not None and \
            readings["pct_from_52w_low"] <= cfg["range_52w_extreme"]:
        sigs.append(Signal(
            key="range_near_52w_low", family="LEVELS", level="WATCH",
            headline=f"NEAR 52-WEEK LOW - {readings['pct_from_52w_low']:+.1f}% off the low",
            detail=(f"${spot:.2f} against a 52w range of ${lo52:.2f}-${hi52:.2f} "
                    f"({rng_pos:.0f}th percentile of the range)."),
            value=readings["pct_from_52w_low"]))

    # --- RSI level and divergence ---
    if rsi_now is not None:
        if rsi_now >= cfg["rsi_overbought"]:
            sigs.append(Signal(
                key="rsi_overbought", family="MOMENTUM", level="INFO",
                headline=f"RSI {rsi_now:.0f} - overbought",
                detail="Stretched on a 14-day basis. On its own this is context, "
                       "not a reversal signal - strong trends stay overbought.",
                value=rsi_now))
        elif rsi_now <= cfg["rsi_oversold"]:
            sigs.append(Signal(
                key="rsi_oversold", family="MOMENTUM", level="INFO",
                headline=f"RSI {rsi_now:.0f} - oversold",
                detail="Stretched on a 14-day basis. Context, not a reversal signal.",
                value=rsi_now))

        # Divergence compares the last two MAJOR swings, so it uses a wider pivot
        # window than level detection - otherwise minor wiggles near the most
        # recent high get compared to each other and the real swing is missed.
        span = cfg["divergence_pivot_span"]
        (dh_i, dh_v), (dl_i, dl_v) = find_pivots(h, l, span, span)

        def diverge(idxs, vals, want_higher_price):
            if len(idxs) < 2:
                return None
            (i1, v1), (i2, v2) = (idxs[-2], vals[-2]), (idxs[-1], vals[-1])
            if i2 - i1 < span:
                return None
            r1, r2 = float(rsi_series.iloc[i1]), float(rsi_series.iloc[i2])
            if pd.isna(r1) or pd.isna(r2):
                return None
            if want_higher_price and v2 > v1 and r2 < r1:
                return (v1, v2, r1, r2)      # higher high in price, lower high in RSI
            if not want_higher_price and v2 < v1 and r2 > r1:
                return (v1, v2, r1, r2)      # lower low in price, higher low in RSI
            return None

        bear = diverge(dh_i, dh_v, True)
        bull = diverge(dl_i, dl_v, False)

        if bear:
            v1, v2, r1, r2 = bear
            sigs.append(Signal(
                key="rsi_bearish_divergence", family="MOMENTUM", level="WATCH",
                headline="BEARISH RSI DIVERGENCE",
                detail=(f"Price made a higher high (${v1:.2f} to ${v2:.2f}) while RSI made "
                        f"a lower high ({r1:.0f} to {r2:.0f}). Momentum is not confirming "
                        f"the advance. Divergences can persist for weeks - treat as a "
                        f"weakening signal, not a timing trigger."),
                value=r2 - r1))
        if bull:
            v1, v2, r1, r2 = bull
            sigs.append(Signal(
                key="rsi_bullish_divergence", family="MOMENTUM", level="WATCH",
                headline="BULLISH RSI DIVERGENCE",
                detail=(f"Price made a lower low (${v1:.2f} to ${v2:.2f}) while RSI made a "
                        f"higher low ({r1:.0f} to {r2:.0f}). Selling pressure is easing."),
                value=r2 - r1))

    return readings, sigs


def evaluate_bearish_technicals(df: pd.DataFrame, cfg: dict,
                                structure: dict | None) -> tuple[dict, list[Signal]]:
    """
    Distribution and structural weakness - the technical fingerprints that tend
    to precede declines rather than follow them.
    """
    c, v, h, l = df["Close"], df["Volume"], df["High"], df["Low"]
    n = cfg["obv_lookback"]
    ret = c.pct_change()

    # On-balance volume: is money leaving while price holds up?
    obv = (np.sign(ret.fillna(0)) * v).cumsum()
    avg_v = float(v.iloc[-n:].mean())
    obv_delta = float(obv.iloc[-1] - obv.iloc[-n - 1]) if len(obv) > n else 0.0
    obv_norm = obv_delta / (avg_v * n) if avg_v else 0.0           # -1..1-ish
    px_delta = float((c.iloc[-1] / c.iloc[-n - 1] - 1) * 100.0) if len(c) > n else 0.0

    # Down-day volume vs up-day volume
    dn_v = float(v[ret < 0].iloc[-n:].sum())
    up_v = float(v[ret > 0].iloc[-n:].sum())
    dv_ratio = (dn_v / up_v) if up_v > 0 else None

    # Lower highs / lower lows from confirmed swings
    (ph_i, ph_v), (pl_i, pl_v) = find_pivots(h, l, cfg["pivot_left"], cfg["pivot_right"])
    # Each step down must be at least 2% or it is noise, not structure.
    lh = len(ph_v) >= 2 and ph_v[-1] < ph_v[-2] * 0.98
    ll = len(pl_v) >= 2 and pl_v[-1] < pl_v[-2] * 0.98

    # Failed breakout: pushed through a level recently, closed back under it
    failed = None
    last = float(c.iloc[-1])
    for lv in (structure or {}).get("levels") or []:
        p = lv["price"]
        if p <= last:
            continue
        recent_hi = float(h.iloc[-7:].max())
        if recent_hi > p * 1.002 and last < p:
            failed = {"price": p, "touches": lv["touches"], "high": recent_hi}
            break

    # Moving-average stack and slopes
    ma20, ma50, ma200 = c.rolling(20).mean(), c.rolling(50).mean(), c.rolling(200).mean()
    def slope(ma, k=5):
        return float(ma.iloc[-1] / ma.iloc[-1 - k] - 1) * 100.0 if len(ma.dropna()) > k else 0.0
    below = [bool(last < ma.iloc[-1]) for ma in (ma20, ma50, ma200) if not pd.isna(ma.iloc[-1])]
    s20, s50 = slope(ma20), slope(ma50)

    readings = {
        "obv_norm_change": obv_norm, "price_change_pct": px_delta,
        "down_up_volume_ratio": dv_ratio,
        "lower_highs": bool(lh), "lower_lows": bool(ll),
        "failed_breakout": failed,
        "below_ma_count": sum(below), "ma20_slope_pct": s20, "ma50_slope_pct": s50,
    }

    sigs: list[Signal] = []
    if obv_norm <= -0.15 and px_delta >= -2.0:
        sigs.append(Signal(
            key="bear_distribution", family="BEARISH", level="WATCH",
            headline="DISTRIBUTION - volume leaving while price holds",
            detail=(f"On-balance volume fell the equivalent of {abs(obv_norm)*100:.0f}% of "
                    f"{n} days' turnover while price netted {px_delta:+.1f}%. Sellers are "
                    f"being absorbed for now; that usually resolves lower."),
            value=obv_norm))
    if dv_ratio is not None and dv_ratio >= cfg["down_volume_dominance"]:
        sigs.append(Signal(
            key="bear_down_volume", family="BEARISH", level="INFO",
            headline=f"Down-day volume {dv_ratio:.1f}x up-day volume",
            detail=f"Over {n} sessions, conviction sits on the down days.",
            value=dv_ratio))
    if lh and ll:
        sigs.append(Signal(
            key="bear_lower_highs_lows", family="BEARISH", level="ALERT",
            headline="LOWER HIGHS + LOWER LOWS",
            detail=(f"Last swing highs ${ph_v[-2]:.2f} -> ${ph_v[-1]:.2f}, swing lows "
                    f"${pl_v[-2]:.2f} -> ${pl_v[-1]:.2f}. Textbook downtrend structure."),
            value=None))
    if failed:
        sigs.append(Signal(
            key="bear_failed_breakout", family="BEARISH", level="ALERT",
            headline=f"FAILED BREAKOUT at ${failed['price']:.2f}",
            detail=(f"Pushed to ${failed['high']:.2f} through a {failed['touches']}-touch "
                    f"level and closed back below it at ${last:.2f}. Trapped buyers above "
                    f"become supply."),
            value=failed["price"]))
    if len(below) == 3 and all(below) and s20 < 0 and s50 < 0:
        sigs.append(Signal(
            key="bear_ma_stack", family="BEARISH", level="WATCH",
            headline="Below 20/50/200-day, all sloping down",
            detail=f"20d slope {s20:+.1f}%, 50d slope {s50:+.1f}% over 5 sessions.",
            value=s20))
    return readings, sigs


def evaluate_filings(fil: dict, cfg: dict) -> tuple[dict, list[Signal]]:
    """SEC filings as signals: insider conviction and share-count pressure."""
    sigs: list[Signal] = []
    parsed = fil.get("form4_parsed", [])
    sold_usd = fil.get("insider_sold_usd", 0.0)
    bought = fil.get("insider_bought_shares", 0.0)

    if sold_usd >= cfg["insider_sale_min_usd"]:
        sellers = sorted((p for p in parsed if p["sold"] > 0), key=lambda p: -p["sold_usd"])
        who = "; ".join(f"{p['owner']}{' (' + p['role'] + ')' if p['role'] else ''} "
                        f"${p['sold_usd']/1e6:.1f}M on {p['date']}" for p in sellers[:3])
        sigs.append(Signal(
            key="filing_insider_selling", family="FILINGS", level="ALERT",
            headline=f"INSIDER SELLING - ${sold_usd/1e6:.1f}M in open-market sales",
            detail=(f"Form 4 sales in the last {cfg['edgar_lookback_days']} days: {who}. "
                    f"Tax-withholding and gifts excluded - these are code S sales."),
            value=sold_usd))
    if bought > 0 and sold_usd < cfg["insider_sale_min_usd"]:
        sigs.append(Signal(
            key="filing_insider_buying", family="FILINGS", level="INFO",
            headline=f"Insider buying - {bought:,.0f} shares",
            detail="Open-market purchases on Form 4. Cuts against a bearish read.",
            value=bought))

    for e in fil.get("dilution_8k", [])[:1]:
        sigs.append(Signal(
            key="filing_dilution", family="FILINGS", level="ALERT",
            headline=f"DILUTION - 8-K Item 3.02 filed {e['date']}",
            detail=("Unregistered sale of equity securities reported. New shares coming "
                    "into a name that trades on float dynamics."),
            value=None))
    regs = fil.get("registrations", [])
    if regs:
        e = regs[0]
        sigs.append(Signal(
            key="filing_registration_overhang", family="FILINGS", level="WATCH",
            headline=f"RESALE REGISTRATION - {e['form']} filed {e['date']}",
            detail=(f"{len(regs)} registration/prospectus filing(s) in the window. Shares "
                    f"being registered for resale are shares that can be sold."),
            value=len(regs)))
    for e in fil.get("departures_8k", [])[:1]:
        sigs.append(Signal(
            key="filing_departure", family="FILINGS", level="WATCH",
            headline=f"OFFICER/DIRECTOR CHANGE - 8-K 5.02 filed {e['date']}",
            detail="Departure or appointment of a principal officer or director.",
            value=None))
    for e in fil.get("results_8k", [])[:1]:
        sigs.append(Signal(
            key="filing_results", family="FILINGS", level="INFO",
            headline=f"Results 8-K filed {e['date']}",
            detail="Earnings release on file. Check the reaction against the levels.",
            value=None))

    readings = {k: v for k, v in fil.items() if k not in ("form4",)}
    readings["form4_count"] = len(fil.get("form4", []))
    return readings, sigs


def evaluate_tone(tone: dict, news: dict | None, cfg: dict) -> tuple[dict, list[Signal]]:
    """Hostile coverage, not just loud coverage."""
    shift = tone.get("tone_shift", 0.0)
    sd = tone.get("baseline_sd") or 0.0
    sigs: list[Signal] = []
    if shift <= -cfg["tone_negative_shift"]:
        z = (shift / sd) if sd > 0 else None
        loud = bool(news and news.get("zscore", 0) >= cfg["news_z_threshold"])
        sigs.append(Signal(
            key="tone_negative", family="NEWS", level="ALERT" if loud else "WATCH",
            headline=f"NEGATIVE NEWS TONE - {shift:+.1f} vs baseline"
                     + (" on surging volume" if loud else ""),
            detail=(f"Average coverage tone {tone['recent_tone']:+.1f} against a "
                    f"{cfg['tone_baseline_days']}-day baseline of {tone['baseline_tone']:+.1f}"
                    + (f" ({z:+.1f}σ)" if z is not None else "") + "."
                    + (" Coverage volume is also spiking - hostile AND loud." if loud else "")),
            value=shift))
    return dict(tone), sigs


def evaluate_positioning(iv_data: dict, cfg: dict) -> tuple[dict, list[Signal]]:
    """How the options crowd is leaning. Heavy puts can be conviction or hedging -
    the skew read helps separate them."""
    pc = iv_data.get("put_call_volume")
    pco = iv_data.get("put_call_oi")
    skew = iv_data.get("put_skew")
    readings = {"put_call_volume": pc, "put_call_oi": pco, "put_skew": skew,
                "otm_put_iv": iv_data.get("otm_put_iv"), "otm_call_iv": iv_data.get("otm_call_iv")}
    sigs: list[Signal] = []
    if pc is not None and pc >= cfg["pc_ratio_high"]:
        sigs.append(Signal(
            key="pos_put_heavy", family="OPTIONS", level="WATCH",
            headline=f"PUT-HEAVY FLOW - P/C volume {pc:.2f}",
            detail=(f"Put volume {iv_data.get('put_volume', 0):,.0f} vs call volume "
                    f"{iv_data.get('call_volume', 0):,.0f} on the front chain"
                    + (f"; P/C open interest {pco:.2f}" if pco else "") + ". Either "
                    f"bearish conviction or holders hedging - both mean downside is on minds."),
            value=pc))
    if skew is not None and skew >= cfg["put_skew_steep"]:
        sigs.append(Signal(
            key="pos_put_skew", family="OPTIONS", level="WATCH",
            headline=f"STEEP PUT SKEW - {skew:.2f}x",
            detail=(f"{cfg['skew_otm_pct']:.0f}% OTM put IV {iv_data.get('otm_put_iv', 0)*100:.0f}% "
                    f"vs OTM call IV {iv_data.get('otm_call_iv', 0)*100:.0f}%. The market is "
                    f"paying up for downside protection. For a put buyer this also means "
                    f"OTM puts are the expensive side of the chain - consider closer strikes."),
            value=skew))
    return readings, sigs


def evaluate_short(si: dict, df: pd.DataFrame, cfg: dict) -> tuple[dict, list[Signal]]:
    pct, dtc = si.get("short_pct_float"), si.get("days_to_cover")
    now, prior = si.get("shares_short"), si.get("shares_short_prior")
    change_pct = (now / prior - 1) * 100.0 if now and prior and prior > 0 else None

    score = 0.0
    if pct is not None:
        score += min(pct / cfg["si_float_extreme"], 1.0) * 45
    if dtc is not None:
        score += min(dtc / cfg["dtc_extreme"], 1.0) * 35
    ma20 = df["Close"].rolling(20).mean()
    above_ma = bool(df["Close"].iloc[-1] > ma20.iloc[-1]) if not pd.isna(ma20.iloc[-1]) else False
    if above_ma:
        score += 20  # crowded shorts only matter once price is rising

    readings = {**si, "shares_short_change_pct": change_pct,
                "above_20d_ma": above_ma, "squeeze_risk_score": round(score, 1)}

    sigs: list[Signal] = []
    if pct is not None and pct >= cfg["si_float_extreme"]:
        sigs.append(Signal(
            key="short_extreme", family="SHORT", level="ALERT",
            headline=f"EXTREME SHORT INTEREST - {pct:.1f}% of float",
            detail=(f"Days to cover: {dtc:.1f}. " if dtc else "") +
                   f"Squeeze-risk score {score:.0f}/100.",
            value=pct))
    elif pct is not None and pct >= cfg["si_float_high"]:
        sigs.append(Signal(
            key="short_high", family="SHORT", level="WATCH",
            headline=f"Elevated short interest - {pct:.1f}% of float",
            detail=(f"Days to cover: {dtc:.1f}. " if dtc else "") +
                   f"Squeeze-risk score {score:.0f}/100.",
            value=pct))

    if score >= 70 and above_ma:
        sigs.append(Signal(
            key="short_squeeze_setup", family="SHORT", level="ALERT",
            headline=f"SQUEEZE SETUP - risk score {score:.0f}/100",
            detail=("Crowded short book, slow exit, and price trending above the 20-day "
                    "average. This is the configuration that produces violent upside gaps."),
            value=score))

    if change_pct is not None and abs(change_pct) >= 20:
        sigs.append(Signal(
            key="short_shift", family="SHORT", level="INFO",
            headline=f"Short book shifted {change_pct:+.0f}%",
            detail=f"Shorts {'piled in' if change_pct > 0 else 'covered'} versus the prior report.",
            value=change_pct))
    return readings, sigs


def evaluate_earnings(earn: dict, cfg: dict, vol_readings: dict) -> tuple[dict, list[Signal]]:
    days = earn.get("days_until")
    readings = dict(earn)
    sigs: list[Signal] = []
    if days is None or days > cfg["earnings_watch_days"]:
        return readings, sigs

    coiled = vol_readings.get("squeeze_on") and \
        (vol_readings.get("bbw_percentile") or 100) <= cfg["coil_percentile"]
    note = ""
    if coiled:
        note = (" The stock is also in a volatility squeeze - compression ahead of a known "
                "catalyst is expected, so read the coil as anticipation rather than as an "
                "independent signal.")

    sigs.append(Signal(
        key="earnings_near",
        family="EARNINGS",
        level="ALERT" if days <= cfg["earnings_alert_days"] else "WATCH",
        headline=f"EARNINGS IN {days}d" if days > 0 else "EARNINGS TODAY",
        detail=(f"Next report: {earn.get('next_earnings', 'unknown')[:10]}. Implied "
                f"volatility typically drops sharply afterwards.{note}"),
        value=float(days),
    ))
    return readings, sigs


def evaluate_news(news: dict, cfg: dict) -> tuple[dict, list[Signal]]:
    z = news.get("zscore", 0.0)
    sigs: list[Signal] = []
    if z >= cfg["news_z_threshold"]:
        top = news.get("headlines") or []
        detail = (f"Coverage volume is {z:.1f} standard deviations above its "
                  f"{cfg['news_baseline_days']}-day baseline.")
        if top:
            detail += " Leading story: " + top[0][:140]
        sigs.append(Signal(
            key="news_spike", family="NEWS",
            level="ALERT" if z >= cfg["news_z_threshold"] * 1.75 else "WATCH",
            headline=f"NEWS SURGE - coverage {z:.1f}σ above baseline",
            detail=detail, value=z))
    return dict(news), sigs


def composite_state(signals: list[Signal]) -> str:
    fams = {s.family for s in signals if s.level in ("ALERT", "WATCH")}
    alerts = [s for s in signals if s.level == "ALERT"]
    keys = {s.key for s in signals}
    if not fams:
        return "QUIET - no active signals"
    for s_ in signals:
        if s_.family == "INTRADAY" and s_.level == "ALERT":
            if "up" in s_.key or "resistance" in s_.headline.lower():
                return "BREAKOUT UP - session move in progress"
            if "down" in s_.key or "support" in s_.headline.lower():
                return "BREAKOUT DOWN - session move in progress"
    # Premium cost decides the trade, so it leads when present.
    if "prem_cheap_coil" in keys:
        return "CHEAP PREMIUM + COIL - long option setup"
    if "iv_crush_risk" in keys:
        return "IV CRUSH RISK - catalyst inside the position"
    if "prem_cheap" in keys and "level_caps_upside" in keys:
        return "CHEAP PREMIUM but RESISTANCE OVERHEAD - mind the strike"
    if "prem_rich" in keys and "VOLATILITY" in fams:
        return "EXPANSION PRICED IN - premium already rich"
    if len(fams) >= 3:
        return "CONVERGENCE - multiple independent signals firing"
    if any(s.family == "VOLATILITY" and "release" in s.key for s in alerts):
        return "EXPANSION - volatility released"
    if "RELATIVE" in fams and "NEWS" in fams:
        return "IDIOSYNCRATIC - name-specific move with news"
    if "SHORT" in fams and "VOLUME" in fams:
        return "SQUEEZE PRESSURE - short crowding plus volume"
    if "EARNINGS" in fams:
        return "CATALYST AHEAD - earnings approaching"
    if "VOLATILITY" in fams:
        return "COILED - compression building"
    return "ACTIVE - " + ", ".join(sorted(fams))


# ---------------------------------------------------------------------------
# SESSION MODE + INTRADAY
# ---------------------------------------------------------------------------

ET = "America/New_York"


def market_mode(now: pd.Timestamp | None = None) -> str:
    """
    Decide what kind of scan this is from the Eastern clock, so the cron never
    needs a daylight-saving edit. Windows (ET):
      07:00-09:29 PREMARKET   briefing before the open (6:30 Pacific)
      09:30-11:00 EARLY       breakout scan, most volatile stretch
      11:01-16:00 REGULAR     normal cadence
      16:01-17:00 CLOSE       after-close summary
      otherwise   SKIP
    """
    now = (now or pd.Timestamp.now(tz="UTC")).tz_convert(ET)
    if now.weekday() >= 5:
        return "SKIP"
    hm = now.hour * 100 + now.minute
    if 700 <= hm < 930:
        return "PREMARKET"
    if 930 <= hm <= 1100:
        return "EARLY"
    if 1100 < hm <= 1600:
        return "REGULAR"
    if 1600 < hm <= 1700:
        return "CLOSE"
    return "SKIP"


def fetch_intraday(ticker: str) -> pd.DataFrame:
    """Five-minute bars for today (and yesterday), including pre/post market."""
    import yfinance as yf
    df = yf.Ticker(ticker).history(period="2d", interval="5m", prepost=True,
                                   auto_adjust=False)
    if df is None or df.empty:
        raise RuntimeError("no intraday bars")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.rename(columns=str.title)
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    df.index = df.index.tz_convert(ET)
    return df[NEEDED_COLS].dropna(subset=["Close"])


def expected_volume_fraction(elapsed_min: float) -> float:
    """Rough share of a normal day's volume done by this many minutes in. The
    intraday curve is U-shaped: heavy open, quiet lunch, heavy close."""
    m = max(0.0, min(elapsed_min, 390.0))
    if m <= 30:
        return 0.15 * m / 30
    if m <= 60:
        return 0.15 + 0.10 * (m - 30) / 30
    if m <= 90:
        return 0.25 + 0.07 * (m - 60) / 30
    if m <= 120:
        return 0.32 + 0.06 * (m - 90) / 30
    return 0.38 + 0.62 * (m - 120) / 270


def _prior_session(daily: pd.DataFrame, today: pd.Timestamp) -> pd.DataFrame:
    """Daily bars strictly before today - yfinance appends today's partial bar
    during the session and it must not count as the prior close."""
    idx = daily.index
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_convert(ET).tz_localize(None)
    return daily[idx.normalize() < today.tz_localize(None).normalize()]


def evaluate_intraday(intra: pd.DataFrame, daily: pd.DataFrame, cfg: dict,
                      structure: dict | None, rel: dict | None,
                      spy_move_pct: float | None, mode: str,
                      now: pd.Timestamp | None = None) -> tuple[dict, list[Signal]]:
    """
    Session-level breakout detection - the "outbreak in either direction" scan.

    Everything is measured against the prior close and the daily ATR so a 2%
    move on DJT and a 2% move on Ford are judged by what is normal for each.
    Keys carry the date so they can fire fresh every session.
    """
    now = (now or pd.Timestamp.now(tz="UTC")).tz_convert(ET)
    today = now.normalize()
    dstr = today.strftime("%Y-%m-%d")

    prior = _prior_session(daily, today)
    if len(prior) < 20:
        raise RuntimeError("not enough completed daily bars")
    prior_close = float(prior["Close"].iloc[-1])
    atr_pct = float(atr(prior["High"], prior["Low"], prior["Close"], 14).iloc[-1]
                    / prior_close * 100.0)
    avg_daily_vol = float(prior["Volume"].iloc[-20:].mean())

    # Only bars at or before "now". Live data already satisfies this, but the
    # function must not depend on it - a replay or a stale feed would otherwise
    # let afternoon bars leak into a pre-market read.
    td = intra[(intra.index >= today) & (intra.index <= now)]
    if td.empty:
        raise RuntimeError("no bars for today yet")
    mins = td.index.hour * 60 + td.index.minute
    pre = td[mins < 570]                    # before 09:30
    rth = td[(mins >= 570) & (mins < 960)]  # 09:30-16:00

    readings: dict = {"date": dstr, "prior_close": prior_close, "atr_pct": atr_pct}
    sigs: list[Signal] = []

    # ---- pre-market read (available in every mode) ----
    if not pre.empty:
        pm_last = float(pre["Close"].iloc[-1])
        pm_chg = (pm_last / prior_close - 1) * 100.0
        readings.update({"premarket_last": pm_last, "premarket_change_pct": pm_chg})
        if rth.empty and abs(pm_chg) >= cfg["premarket_atr_mult"] * atr_pct:
            d = "UP" if pm_chg > 0 else "DOWN"
            sigs.append(Signal(
                key=f"premarket_move_{d.lower()}_{dstr}", family="INTRADAY", level="WATCH",
                headline=f"PRE-MARKET {d} {pm_chg:+.1f}%",
                detail=(f"Trading at ${pm_last:.2f} before the open against a prior close "
                        f"of ${prior_close:.2f}. That is {abs(pm_chg)/atr_pct:.1f}x a normal "
                        f"day's range. Pre-market prints are thin - confirm on the open."),
                value=pm_chg))

    if rth.empty:
        return readings, sigs

    # ---- session so far ----
    open_px = float(rth["Open"].iloc[0])
    last = float(rth["Close"].iloc[-1])
    hi, lo = float(rth["High"].max()), float(rth["Low"].min())
    session_open = today + pd.Timedelta(hours=9, minutes=30)
    # Data-elapsed drives the volume expectation (volume seen vs volume expected
    # by the last bar we actually have). Clock-elapsed drives the "is it still
    # early?" gate, so a lagging feed cannot make 1:30pm look like 10am.
    elapsed = (rth.index[-1] - session_open).total_seconds() / 60.0 + 5.0
    elapsed_clock = max(elapsed, (now - session_open).total_seconds() / 60.0)
    gap_pct = (open_px / prior_close - 1) * 100.0
    move_pct = (last / prior_close - 1) * 100.0
    from_open_pct = (last / open_px - 1) * 100.0
    cum_vol = float(rth["Volume"].sum())
    exp_frac = expected_volume_fraction(elapsed)
    ivol = cum_vol / (avg_daily_vol * exp_frac) if avg_daily_vol and exp_frac > 0 else None

    # Is this just the market moving? Compare to beta x SPY.
    beta = (rel or {}).get("beta")
    market_driven = False
    explained = None
    if spy_move_pct is not None and beta is not None:
        explained = beta * spy_move_pct
        resid = move_pct - explained
        if abs(explained) > 0.3 and abs(resid) < cfg["intraday_market_explained"] * abs(explained):
            market_driven = True

    readings.update({
        "open": open_px, "last": last, "session_high": hi, "session_low": lo,
        "elapsed_min": round(elapsed), "elapsed_clock_min": round(elapsed_clock),
        "gap_pct": gap_pct, "move_pct": move_pct,
        "from_open_pct": from_open_pct, "move_vs_atr": move_pct / atr_pct if atr_pct else None,
        "cum_volume": int(cum_vol), "intraday_rvol": ivol,
        "spy_move_pct": spy_move_pct, "explained_by_market_pct": explained,
        "market_driven": market_driven,
    })

    vol_ok = ivol is not None and ivol >= cfg["intraday_vol_confirm"]
    vol_txt = f" Volume {ivol:.1f}x what is normal by this point." if ivol else ""
    mkt_txt = (f" SPY is {spy_move_pct:+.1f}% - at beta {beta:.2f} that explains "
               f"{explained:+.1f}% of it, so this is largely the market moving."
               if market_driven else "")

    def lvl(base: str) -> str:
        if market_driven:
            return "INFO"
        return "ALERT" if vol_ok else "WATCH"

    # ---- gap ----
    if abs(gap_pct) >= cfg["gap_atr_mult"] * atr_pct:
        d = "UP" if gap_pct > 0 else "DOWN"
        sigs.append(Signal(
            key=f"gap_{d.lower()}_{dstr}", family="INTRADAY", level=lvl("gap"),
            headline=f"GAP {d} {gap_pct:+.1f}% at the open",
            detail=(f"Opened ${open_px:.2f} vs prior close ${prior_close:.2f}, "
                    f"{abs(gap_pct)/atr_pct:.1f}x a normal daily range. Now ${last:.2f} "
                    f"({from_open_pct:+.1f}% from the open - "
                    f"{'gap holding' if np.sign(from_open_pct) == np.sign(gap_pct) or abs(from_open_pct) < 0.3 else 'gap fading'})."
                    + vol_txt + mkt_txt),
            value=gap_pct))

    # ---- opening-range breakout ----
    or_bars = rth[(rth.index.hour * 60 + rth.index.minute) < 570 + cfg["or_minutes"]]
    if elapsed > cfg["or_minutes"] and elapsed_clock <= cfg["orb_max_elapsed_min"] \
            and len(or_bars) >= 3:
        or_hi, or_lo = float(or_bars["High"].max()), float(or_bars["Low"].min())
        readings.update({"or_high": or_hi, "or_low": or_lo})
        if last > or_hi:
            sigs.append(Signal(
                key=f"orb_break_up_{dstr}", family="INTRADAY", level=lvl("orb"),
                headline=f"BREAKOUT UP - above {cfg['or_minutes']}-min range ${or_hi:.2f}",
                detail=(f"${last:.2f}, {move_pct:+.1f}% on the day "
                        f"({move_pct/atr_pct:+.1f}x ATR)." + vol_txt + mkt_txt),
                value=move_pct))
        elif last < or_lo:
            sigs.append(Signal(
                key=f"orb_break_down_{dstr}", family="INTRADAY", level=lvl("orb"),
                headline=f"BREAKDOWN - below {cfg['or_minutes']}-min range ${or_lo:.2f}",
                detail=(f"${last:.2f}, {move_pct:+.1f}% on the day "
                        f"({move_pct/atr_pct:+.1f}x ATR)." + vol_txt + mkt_txt),
                value=move_pct))

    # ---- daily support/resistance crossed today ----
    levels = (structure or {}).get("levels") or []
    up = [lv for lv in levels if prior_close < lv["price"] <= last]
    dn = [lv for lv in levels if last <= lv["price"] < prior_close]
    if up:
        lv = max(up, key=lambda d: d["price"])
        sigs.append(Signal(
            key=f"level_break_up_{dstr}", family="INTRADAY",
            level="INFO" if market_driven else "ALERT",
            headline=f"BROKE RESISTANCE ${lv['price']:.2f} ({lv['touches']} touches)",
            detail=(f"Trading ${last:.2f} through a level that held {lv['touches']} times. "
                    f"{move_pct:+.1f}% on the day." + vol_txt + mkt_txt),
            value=move_pct))
    if dn:
        lv = min(dn, key=lambda d: d["price"])
        sigs.append(Signal(
            key=f"level_break_down_{dstr}", family="INTRADAY",
            level="INFO" if market_driven else "ALERT",
            headline=f"BROKE SUPPORT ${lv['price']:.2f} ({lv['touches']} touches)",
            detail=(f"Trading ${last:.2f} through a level that held {lv['touches']} times. "
                    f"{move_pct:+.1f}% on the day." + vol_txt + mkt_txt),
            value=move_pct))

    # ---- raw volume surge ----
    if ivol is not None and ivol >= cfg["intraday_vol_surge"]:
        sigs.append(Signal(
            key=f"intraday_vol_surge_{dstr}", family="INTRADAY", level="WATCH",
            headline=f"VOLUME SURGE - {ivol:.1f}x normal for this point in the day",
            detail=(f"{int(cum_vol):,} shares in {elapsed:.0f} minutes. "
                    f"Price {move_pct:+.1f}%." + mkt_txt),
            value=ivol))

    return readings, sigs


# ---------------------------------------------------------------------------
# DIRECTIONAL BIAS + BEARISH SCORE
# ---------------------------------------------------------------------------

# Signals that only make sense for an upside thesis. Dropped under a bearish bias.
_BULL_EXACT = {"vol_release_UP", "trend_golden_cross", "rsi_bullish_divergence",
               "range_near_52w_high", "level_caps_upside"}
_BULL_PREFIX = ("rel_idio_5d_up", "rel_idio_20d_up", "rel_idio_60d_up",
                "orb_break_up", "gap_up", "level_break_up", "premarket_move_up")

# Hard catalysts push even when the composite score is below the threshold.
HARD_BEARISH = ("filing_insider_selling", "filing_dilution", "trend_death_cross",
                "vol_release_DOWN", "level_break_down", "orb_break_down",
                "bear_failed_breakout", "bear_lower_highs_lows")

BEAR_WEIGHTS = {
    # catalysts and structure
    "filing_insider_selling": 18, "filing_dilution": 18,
    "filing_registration_overhang": 10, "filing_departure": 6,
    "trend_death_cross": 15, "vol_release_DOWN": 12,
    "level_break_down": 12, "orb_break_down": 10, "gap_down": 8, "premarket_move_down": 6,
    "bear_lower_highs_lows": 10, "bear_failed_breakout": 10, "bear_distribution": 8,
    "bear_down_volume": 5, "bear_ma_stack": 8,
    "rel_idio_5d_down": 6, "rel_idio_20d_down": 9, "rel_idio_60d_down": 12,
    "rsi_bearish_divergence": 8, "range_near_52w_low": 4,
    "tone_negative": 8, "news_spike": 4,
    "pos_put_heavy": 5, "pos_put_skew": 5,
    "earnings_near": 6, "vol_coil_DOWN": 4, "vol_coil_UP": 2, "level_caps_downside": 0,
    # working against the thesis
    "bear_risk_squeeze": -15, "bear_risk_crowded": -6, "bear_risk_bounce": -5,
    "filing_insider_buying": -10, "prem_rich": -4,
}


def _base_key(key: str) -> str:
    """Strip a trailing _YYYY-MM-DD from intraday keys. Anchored so that keys
    like rel_idio_20d_down are left alone."""
    import re
    return re.sub(r"_\d{4}-\d{2}-\d{2}$", "", key)


def apply_bias(signals: list[Signal], bias: str) -> list[Signal]:
    """
    Under a bearish bias: drop upside-only signals and turn the ones that cut
    against a short thesis into explicit risk warnings. A crowded short on DJT
    is not confirmation for a put buyer - it is the fuel for the squeeze that
    wipes them out, and the alert should say so.
    """
    if bias != "bearish":
        return signals
    out: list[Signal] = []
    for x in signals:
        k = x.key
        if k in _BULL_EXACT or k.startswith(_BULL_PREFIX):
            continue
        if k == "short_squeeze_setup":
            out.append(Signal(
                key="bear_risk_squeeze", family="RISK", level="WATCH",
                headline=f"SQUEEZE RISK AGAINST PUTS - score {x.value:.0f}/100",
                detail=("Crowded short book, slow exit, price above the 20-day. This is "
                        "the configuration that produces violent upside gaps. Size puts "
                        "for the possibility, or wait for the squeeze to exhaust."),
                value=x.value))
        elif k in ("short_extreme", "short_high"):
            out.append(Signal(
                key="bear_risk_crowded", family="RISK", level="INFO",
                headline=f"Crowded short - {x.value:.1f}% of float",
                detail=("Puts profit on the same move the shorts want, but crowding "
                        "raises bounce violence. A small negative catalyst may already be "
                        "priced by the short book."),
                value=x.value))
        elif k == "rsi_oversold":
            out.append(Signal(
                key="bear_risk_bounce", family="RISK", level="INFO",
                headline=f"Bounce risk - RSI {x.value:.0f}",
                detail="Oversold on a 14-day basis. Entries here chase; bounces are common.",
                value=x.value))
        else:
            out.append(x)
    return out


def bearish_score(signals: list[Signal], readings: dict, regime: dict,
                  cfg: dict) -> tuple[float, list[tuple[str, int]], list[tuple[str, int]]]:
    """0-100 composite of downside conditions, with the contributors and the
    offsets listed so the number is auditable rather than magic."""
    contrib: list[tuple[str, int]] = []
    seen_base: set[str] = set()
    for x in signals:
        b = _base_key(x.key)
        if b in seen_base:
            continue
        w = BEAR_WEIGHTS.get(b)
        if w:
            contrib.append((x.headline, w))
            seen_base.add(b)

    tr = (readings.get("trend") or {}).get("trend_state")
    if tr == "DOWNTREND":
        contrib.append(("Trend state DOWNTREND", 8))
    elif tr == "TRANSITIONAL":
        contrib.append(("Trend state TRANSITIONAL", 3))
    if (readings.get("trend") or {}).get("above_slow_ma") is False:
        contrib.append(("Below 200-day", 4))
    reg = regime.get("regime")
    if reg in ("STRESS", "RISK-OFF"):
        contrib.append((f"Market regime {reg}", 5))
    elif reg == "RISK-ON":
        contrib.append(("Market regime RISK-ON", -3))

    pos = [c for c in contrib if c[1] > 0]
    neg = [c for c in contrib if c[1] < 0]
    raw = sum(w for _, w in contrib)
    score = float(max(0.0, min(100.0, raw)))
    pos.sort(key=lambda c: -c[1])
    neg.sort(key=lambda c: c[1])
    return score, pos, neg


def score_signal(score: float, pos: list, neg: list, cfg: dict) -> Signal | None:
    """The score itself as a signal, keyed by tier so a tier fires once."""
    if score >= cfg["bear_alert_score"]:
        tier, level = "ALERT", "ALERT"
    elif score >= cfg["bear_push_score"]:
        tier, level = "WATCH", "WATCH"
    else:
        return None
    top = "; ".join(f"{h} (+{w})" for h, w in pos[:4])
    risk = "; ".join(f"{h} ({w})" for h, w in neg[:2])
    return Signal(
        key=f"bear_tier_{tier}", family="BEARISH", level=level,
        headline=f"BEARISH SCORE {score:.0f}/100",
        detail=f"Driven by: {top}." + (f" Working against it: {risk}." if risk else ""),
        value=score)


def bearish_gate(signals: list[Signal], new: list[Signal], score: float | None,
                 prev_score: float | None, cfg: dict) -> tuple[bool, list[Signal], str, str]:
    """
    Decide whether a bearish-bias ticker pushes this run.

    Fires on: a NEW hard catalyst at any score; or score at/above the push bar
    with something new to say (tier newly reached, score jumped >= 10, or any
    other new bearish signal). Otherwise silent. Returns (fire, batch,
    priority, reason).
    """
    hard_new = [x for x in new if _base_key(x.key) in HARD_BEARISH]
    tier_new = any(x.key.startswith("bear_tier_") for x in new)
    jumped = prev_score is not None and score is not None and score - prev_score >= 10
    above = score is not None and score >= cfg["bear_push_score"]
    other_new = any(not x.key.startswith("bear_tier_") for x in new)

    if hard_new:
        reason = "hard catalyst"
    elif above and (tier_new or jumped or other_new):
        reason = "tier reached" if tier_new else "score jumped" if jumped else "new signal above bar"
    else:
        return False, [], "3", "below bar or nothing new"

    tier_sigs = [x for x in signals if x.key.startswith("bear_tier_")]
    batch = tier_sigs + [x for x in new if not x.key.startswith("bear_tier_")]
    pr = "5" if ((score or 0) >= cfg["bear_alert_score"] or hard_new) else "4"
    return True, batch, pr, reason


# ---------------------------------------------------------------------------
# NOTIFICATION
# ---------------------------------------------------------------------------

def build_message(report: Report, state: str, regime: dict,
                  new_signals: list[Signal]) -> tuple[str, str]:
    price = f"${report.price:,.2f}" if report.price else "n/a"
    chg = f"{report.change_pct:+.2f}%" if report.change_pct is not None else ""
    title = f"{report.ticker} {price} {chg} — {state}"

    lines = []
    for s in sorted(new_signals, key=lambda x: {"ALERT": 0, "WATCH": 1, "INFO": 2}[x.level]):
        marker = {"ALERT": "!!", "WATCH": "*", "INFO": "-"}[s.level]
        lines.append(f"{marker} {s.headline}\n   {s.detail}")

    reg = regime.get("regime")
    if reg:
        lines.append(f"[Market: {reg} | SPY {regime.get('return_5d_pct', 0):+.1f}% 5d]")
    return title, "\n\n".join(lines) if lines else "No new signals."


def push_priority(signals: list[Signal], mode: str) -> str:
    """ntfy priority: 5 punches through Do Not Disturb, 3 is a normal ping."""
    keys = [x.key for x in signals]
    breakout = any(k.startswith(("orb_break", "level_break", "gap_")) for k in keys)
    if breakout and any(x.level == "ALERT" for x in signals):
        return "5"
    if mode == "PREMARKET" or any(x.level == "ALERT" for x in signals):
        return "4"
    return "3"


def send_notification(title: str, body: str, priority: str = "4") -> bool:
    if not WEBHOOK_URL:
        print("[notify] no DJT_WEBHOOK_URL set - skipping push")
        return False
    import urllib.request
    try:
        if WEBHOOK_STYLE == "ntfy":
            req = urllib.request.Request(
                WEBHOOK_URL, data=body.encode("utf-8"),
                headers={"Title": title.encode("ascii", "ignore").decode(),
                         "Priority": priority, "Tags": "chart_with_upwards_trend"},
                method="POST")
        else:
            payload = json.dumps({"title": title, "text": body, "message": body})
            req = urllib.request.Request(
                WEBHOOK_URL, data=payload.encode("utf-8"),
                headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=30) as resp:
            print(f"[notify] sent, status {resp.status}")
            return True
    except Exception as exc:
        print(f"[notify] FAILED: {exc}")
        return False


def build_premarket_digest(rows: list[tuple[Report, str, list[Signal], set[str]]],
                           regime: dict, spy_pm: float | None) -> tuple[str, str]:
    """
    One combined briefing before the open: where each name stands, what moved
    pre-market, what fired overnight, and the tape it is all happening in.
    """
    today = pd.Timestamp.now(tz=ET).strftime("%a %b %d")
    reg = regime.get("regime", "unknown")
    spy_txt = f" | SPY pre-mkt {spy_pm:+.1f}%" if spy_pm is not None else ""
    title = f"PRE-MARKET {today} | {reg}{spy_txt}"

    order = {"ALERT": 0, "WATCH": 1, "INFO": 2}
    parts = []
    for report, state, signals, new_keys in rows:
        intr = report.readings.get("intraday") or {}
        pm = intr.get("premarket_change_pct")
        px = intr.get("premarket_last") or report.price
        pm_txt = f"pre-mkt {pm:+.1f}%" if pm is not None else "no pre-mkt print"
        head = f"{report.ticker} ${px:,.2f} ({pm_txt})\n{state}" if px else \
               f"{report.ticker} — {state}"
        lines = [head]
        for x in sorted(signals, key=lambda z: order[z.level])[:4]:
            tag = "NEW " if x.key in new_keys else ""
            mark = {"ALERT": "!!", "WATCH": "*", "INFO": "-"}[x.level]
            lines.append(f"  {mark} {tag}{x.headline}")
        bs = report.readings.get("bearish_score")
        if bs:
            lines.append(f"  ▼ bearish {bs['score']:.0f}/100: "
                         + ", ".join(h.split(" - ")[0] for h, _ in bs["drivers"][:3]))
        opt = report.readings.get("options") or {}
        if opt.get("iv_rv_ratio"):
            lines.append(f"  IV/RV {opt['iv_rv_ratio']:.2f}"
                         + (f", rank {opt['iv_rank']:.0f}" if opt.get("iv_rank_usable") else ""))
        parts.append("\n".join(lines))

    m = regime
    if m:
        parts.append(f"[Market {reg}: SPY {m.get('return_5d_pct', 0):+.1f}% 5d, "
                     f"{m.get('drawdown_from_60d_high_pct', 0):+.1f}% off 60d high]")
    return title, "\n\n".join(parts)


# ---------------------------------------------------------------------------
# STATE / DEDUP
# ---------------------------------------------------------------------------

def load_state() -> dict:
    try:
        with open(STATE_FILE) as fh:
            return json.load(fh)
    except Exception:
        return {}


def previous_keys(prev: dict, ticker: str) -> set[str]:
    try:
        return {s["key"] for s in prev["tickers"][ticker]["signals"]}
    except Exception:
        return set()


def save_state(payload: dict) -> None:
    with open(STATE_FILE, "w") as fh:
        json.dump(payload, fh, indent=2, default=str)
    print(f"[state] wrote {STATE_FILE}")


# ---------------------------------------------------------------------------
# PER-TICKER SCAN
# ---------------------------------------------------------------------------

def scan_ticker(ticker: str, meta: dict, mkt_df: pd.DataFrame | None,
                regime: dict, iv_history: list, mode: str = "REGULAR",
                spy_move_pct: float | None = None) -> tuple[Report, list[Signal]]:
    cfg = config_for(ticker)
    report = Report(ticker=ticker, name=meta.get("name", ticker),
                    generated_at=datetime.now(timezone.utc).isoformat())
    signals: list[Signal] = []

    try:
        df = fetch_prices(ticker, cfg["history_days"])
        report.price = float(df["Close"].iloc[-1])
        if len(df) > 1:
            report.change_pct = (report.price / float(df["Close"].iloc[-2]) - 1) * 100.0
    except Exception as exc:
        report.errors.append(f"prices: {exc}")
        print(f"[{ticker}] PRICE FETCH FAILED: {exc}", file=sys.stderr)
        return report, signals

    # Relative first - volatility and volume both use its market-driven verdict.
    rel: dict = {"available": False}
    if mkt_df is not None:
        try:
            rel, s = evaluate_relative(df, mkt_df, cfg)
            report.readings["relative"] = rel
            signals += s
        except Exception as exc:
            report.errors.append(f"relative: {exc}")
            traceback.print_exc()

    vol_readings: dict = {}
    try:
        vol_readings, s = evaluate_volatility(df, cfg, regime)
        report.readings["volatility"] = vol_readings
        signals += s
    except Exception as exc:
        report.errors.append(f"volatility: {exc}")
        traceback.print_exc()

    try:
        r, s = evaluate_volume(df, cfg, rel)
        report.readings["volume"] = r
        signals += s
    except Exception as exc:
        report.errors.append(f"volume: {exc}")
        traceback.print_exc()

    try:
        r, s = evaluate_short(fetch_short_interest(ticker), df, cfg)
        report.readings["short_interest"] = r
        signals += s
    except Exception as exc:
        report.errors.append(f"short interest: {exc}")
        print(f"[{ticker}] short interest unavailable: {exc}", file=sys.stderr)

    try:
        r, s = evaluate_trend(df, cfg)
        report.readings["trend"] = r
        signals += s
    except Exception as exc:
        report.errors.append(f"trend: {exc}")
        traceback.print_exc()

    # Earnings resolves before options, because IV crush risk depends on it.
    earn_data: dict | None = None
    if meta.get("track_earnings"):
        try:
            earn_data = fetch_earnings(ticker)
            r, s = evaluate_earnings(earn_data, cfg, vol_readings)
            report.readings["earnings"] = r
            signals += s
        except Exception as exc:
            report.errors.append(f"earnings: {exc}")
            print(f"[{ticker}] earnings unavailable: {exc}", file=sys.stderr)

    # Implied volatility - the premium-cost read. Yahoo-only, so it can go dark
    # while every other family keeps working off the Stooq fallback.
    try:
        iv_data = fetch_option_iv(ticker, float(df["Close"].iloc[-1]), cfg)
        r, s = evaluate_options(iv_data, df, iv_history, cfg, vol_readings, earn_data)
        report.readings["options"] = r
        signals += s
    except Exception as exc:
        report.errors.append(f"options/iv: {exc}")
        print(f"[{ticker}] implied vol unavailable: {exc}", file=sys.stderr)

    # Structure runs after options so it can compare levels to the expected move.
    try:
        r, s = evaluate_structure(df, cfg, report.readings.get("options"))
        report.readings["structure"] = r
        signals += s
    except Exception as exc:
        report.errors.append(f"structure: {exc}")
        traceback.print_exc()

    # Distribution / structural weakness, and how the options crowd leans.
    try:
        r, s = evaluate_bearish_technicals(df, cfg, report.readings.get("structure"))
        report.readings["bearish_technicals"] = r
        signals += s
    except Exception as exc:
        report.errors.append(f"bearish technicals: {exc}")
        traceback.print_exc()
    if report.readings.get("options"):
        try:
            r, s = evaluate_positioning(report.readings["options"], cfg)
            report.readings["positioning"] = r
            signals += s
        except Exception as exc:
            report.errors.append(f"positioning: {exc}")

    # SEC filings - only for tickers with a registrant id configured.
    if meta.get("cik"):
        try:
            r, s = evaluate_filings(fetch_edgar_filings(meta["cik"], cfg), cfg)
            report.readings["filings"] = r
            signals += s
        except Exception as exc:
            report.errors.append(f"filings: {exc}")
            print(f"[{ticker}] EDGAR unavailable: {exc}", file=sys.stderr)

    # Session scan: gaps, opening-range breaks, level crosses. Skipped after close.
    if mode in ("PREMARKET", "EARLY", "REGULAR"):
        try:
            intra = fetch_intraday(ticker)
            r, s = evaluate_intraday(intra, df, cfg, report.readings.get("structure"),
                                     report.readings.get("relative"), spy_move_pct, mode)
            report.readings["intraday"] = r
            signals += s
            if r.get("last") is not None:
                # Live price beats the daily bar's close while the session is open.
                report.price = r["last"]
                report.change_pct = r.get("move_pct")
            elif r.get("premarket_last") is not None:
                report.readings["intraday"]["note"] = "pre-market print"
        except Exception as exc:
            report.errors.append(f"intraday: {exc}")
            print(f"[{ticker}] intraday unavailable: {exc}", file=sys.stderr)

    try:
        r, s = evaluate_news(fetch_news_volume(meta["news_query"],
                                               cfg["news_baseline_days"]), cfg)
        report.readings["news"] = r
        signals += s
    except Exception as exc:
        report.errors.append(f"news: {exc}")
        print(f"[{ticker}] news unavailable: {exc}", file=sys.stderr)

    try:
        r, s = evaluate_tone(fetch_gdelt_tone(meta["news_query"], cfg["tone_baseline_days"]),
                             report.readings.get("news"), cfg)
        report.readings["tone"] = r
        signals += s
    except Exception as exc:
        report.errors.append(f"tone: {exc}")
        print(f"[{ticker}] tone unavailable: {exc}", file=sys.stderr)

    report.signals = [asdict(s) for s in signals]
    return report, signals


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main() -> int:
    env_mode = os.environ.get("DJT_MODE", "").strip().upper()
    mode = env_mode if env_mode and env_mode != "AUTO" else market_mode()
    if mode == "SKIP":
        mode = "REGULAR"   # manual/push runs outside hours still do a full scan
    print(f"[mode] {mode}  ({pd.Timestamp.now(tz=ET).strftime('%a %H:%M ET')})")

    prev = load_state()
    regime: dict = {}
    mkt_df: pd.DataFrame | None = None
    spy_move: float | None = None
    spy_pm: float | None = None

    try:
        mkt_df = fetch_prices(MARKET_SYMBOL, CONFIG["history_days"])
        regime = evaluate_market(mkt_df, CONFIG)
        print(f"[market] {regime['regime']} | SPY {regime['price']:.2f} "
              f"| 5d {regime['return_5d_pct']:+.1f}%")
    except Exception as exc:
        print(f"[market] reference unavailable, continuing: {exc}", file=sys.stderr)

    if mkt_df is not None and mode in ("PREMARKET", "EARLY", "REGULAR"):
        try:
            r, _ = evaluate_intraday(fetch_intraday(MARKET_SYMBOL), mkt_df, CONFIG,
                                     None, None, None, mode)
            spy_move = r.get("move_pct")
            spy_pm = r.get("premarket_change_pct")
            print(f"[market] SPY session {spy_move if spy_move is not None else 'n/a'} "
                  f"| pre-mkt {spy_pm if spy_pm is not None else 'n/a'}")
        except Exception as exc:
            print(f"[market] SPY intraday unavailable: {exc}", file=sys.stderr)

    iv_history_all: dict = prev.get("iv_history", {}) or {}
    today_str = pd.Timestamp.now(tz=ET).strftime("%Y-%m-%d")
    out: dict = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "market": {**regime, "spy_session_move_pct": spy_move,
                   "spy_premarket_pct": spy_pm},
        "tickers": {},
        "iv_history": iv_history_all,
        "last_premarket_date": prev.get("last_premarket_date"),
    }
    digest_rows = []
    any_ok = False

    for i, (ticker, meta) in enumerate(TICKERS.items()):
        if i:
            time.sleep(CONFIG["fetch_pause_sec"])
        print(f"\n===== {ticker} ({meta.get('name')}) =====")

        raw_hist = iv_history_all.get(ticker, [])
        report, signals = scan_ticker(ticker, meta, mkt_df, regime,
                                      [e.get("iv") for e in raw_hist], mode, spy_move)
        cfg_t = config_for(ticker)
        bias = meta.get("bias", "neutral")
        score = None
        if bias == "bearish":
            signals = apply_bias(signals, bias)
            score, pos_c, neg_c = bearish_score(signals, report.readings, regime, cfg_t)
            ssig = score_signal(score, pos_c, neg_c, cfg_t)
            if ssig:
                signals.insert(0, ssig)
            report.readings["bearish_score"] = {"score": score, "drivers": pos_c[:6],
                                                "offsets": neg_c[:4]}
            report.signals = [asdict(x) for x in signals]
        state = (f"BEARISH {score:.0f}/100 - " + composite_state(signals).split(" - ")[0]
                 if score is not None else composite_state(signals))
        seen = previous_keys(prev, ticker)
        new = [x for x in signals if x.key not in seen]

        print(f"[{ticker}] {state} | {len(signals)} active, {len(new)} new")
        for x in signals:
            print(f"   {'NEW' if x.key not in seen else '   '} "
                  f"[{x.level:5}] {x.family:10} {x.headline}")

        # Bearish-bias gate: stay silent unless the score clears the bar or a
        # hard catalyst is new. The score line always leads the push.
        if bias == "bearish" and mode != "PREMARKET":
            prev_score = ((prev.get("tickers") or {}).get(ticker) or {}).get("bearish_score_value")
            fire, batch, pr, why = bearish_gate(signals, new, score, prev_score, cfg_t)
            if not fire and FORCE_NOTIFY and signals:
                fire, batch, pr, why = True, signals, "3", "forced"
            if fire:
                title, body = build_message(report, state, regime, batch)
                send_notification("▼ " + title, body, pr)
                print(f"[{ticker}] pushed ({why}, priority {pr})")
            else:
                print(f"[{ticker}] bearish score {score:.0f} - {why}, staying quiet")
        # Pre-market folds everything into one briefing instead of 3 pushes.
        elif mode == "PREMARKET":
            digest_rows.append((report, state, signals, {x.key for x in new}))
        elif new or (FORCE_NOTIFY and signals):
            batch = new or signals
            title, body = build_message(report, state, regime, batch)
            send_notification(title, body, push_priority(batch, mode))
        elif FORCE_NOTIFY:
            send_notification(f"{ticker} — {state}",
                              f"Test push. No active signals.\n\n"
                              f"[Market: {regime.get('regime', 'unknown')}]", "3")
        else:
            print(f"[{ticker}] nothing new - staying quiet")

        opt = report.readings.get("options") or {}
        today_iv = opt.get("iv_30d") or opt.get("iv_90d")
        if today_iv is not None:
            if not raw_hist or raw_hist[-1].get("d") != today_str:
                raw_hist.append({"d": today_str, "iv": round(float(today_iv), 4)})
            else:
                raw_hist[-1]["iv"] = round(float(today_iv), 4)
            iv_history_all[ticker] = raw_hist[-CONFIG["iv_history_max"]:]

        payload = asdict(report)
        payload["composite_state"] = state
        payload["bearish_score_value"] = score
        out["tickers"][ticker] = payload
        if report.price is not None:
            any_ok = True
        if report.errors:
            print(f"[{ticker}] warnings: {report.errors}")

    if mode == "PREMARKET" and digest_rows:
        already = prev.get("last_premarket_date") == today_str
        if already and not FORCE_NOTIFY:
            print("[premarket] briefing already sent today - skipping")
        else:
            title, body = build_premarket_digest(digest_rows, regime, spy_pm)
            if send_notification(title, body, "4"):
                out["last_premarket_date"] = today_str

    save_state(out)
    return 0 if any_ok else 1


if __name__ == "__main__":
    sys.exit(main())
