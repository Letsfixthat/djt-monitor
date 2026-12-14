#!/usr/bin/env python3
"""
BTC 15-minute contract alert assistant
======================================

Built for the "BTC 15 min" event contracts in the Robinhood app, which are
Kalshi's KXBTC15M markets. Each contract asks: will the 60-second average of
the CF Benchmarks BTC index (BRTI) at the end of the 15-minute window be at or
above the target (the same 60-second average taken just before the window
opened)? Pays $1 if right, $0 if wrong.

The model estimates the chance BTC finishes at/above the target from:
  - how far BTC is from the target right now, and how much time is left
  - volatility over the past hour, day and week
  - trend over the past hour, day and week (used only if the backtest shows it helps)

Two kinds of alert
  lean  Once per window, between MAX_TAU and MIN_TAU seconds left, when the side BTC is
        currently on reaches MIN_PROB chance of finishing there. Shows the trend and the
        break-even price.
  live  Only when the model's odds beat the contract price by more than fees + MIN_EDGE.

Commands
  python btc15.py lean --minutes 120     leaning alerts to your phone (ntfy)
  python btc15.py live --minutes 120     mispricing alerts
  python btc15.py backtest --days 45     honesty check on Coinbase history; writes model.json
  python btc15.py edge --days 7          replays real settled contracts at their real prices
  python btc15.py score                  grades logged alerts against settled results
  python btc15.py selftest               offline checks with synthetic data (no network)

Settings are environment variables (see CONFIG). Only dependency: numpy.
"""
import argparse
import csv
import json
import math
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np


def _env(name, default):
    v = os.environ.get(name, "")
    return float(v) if v.strip() else default


CONFIG = dict(
    SERIES=os.environ.get("SERIES") or "KXBTC15M",
    KALSHI=os.environ.get("KALSHI_BASE") or "https://api.elections.kalshi.com/trade-api/v2",
    COINBASE="https://api.exchange.coinbase.com",
    KRAKEN="https://api.kraken.com/0/public",
    NTFY_SERVER=os.environ.get("NTFY_SERVER") or "https://ntfy.sh",
    NTFY_TOPIC=os.environ.get("NTFY_TOPIC", ""),
    FEE=_env("FEE", 0.02),            # $/contract: Robinhood commission + exchange fee
    SLIPPAGE=_env("SLIPPAGE", 0.01),  # assumed Robinhood price above Kalshi's ask
    MIN_EDGE=_env("MIN_EDGE", 0.04),  # live alerts: required edge AFTER fees and slippage
    MIN_PROB=_env("MIN_PROB", 0.75),  # lean alerts: chance the leading side needs to reach
    SIGNALS_IN_ODDS=_env("SIGNALS_IN_ODDS", 1),  # 1 = trend + chart signals always weighted into the %
    MIN_TAU=_env("MIN_TAU", 120),     # no alerts with fewer seconds left than this
    MAX_TAU=_env("MAX_TAU", 840),     # no alerts with more seconds left than this
    POLL=_env("POLL", 15),            # seconds between checks
    SANITY=_env("SANITY", 0.25),      # model vs market gap this big = probably bad data, skip
    BASIS_SD=_env("BASIS_SD", 8.0),   # $ uncertainty in the Coinbase-vs-BRTI gap
    # model + market blend (when the replay saved one): info = alerts fire on the model's rule as before and
    # show the blend, tagging STRONG when the blend also sees value; strict = alerts fire on the blend only (rare);
    # off = ignore it
    MARKET_BLEND=(os.environ.get("MARKET_BLEND") or "info").strip().lower(),
)

ROOT = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(ROOT, "logs")
REPORT_DIR = os.path.join(ROOT, "reports")
MODEL_PATH = os.path.join(ROOT, "model.json")
PT = ZoneInfo("America/Los_Angeles")
UA = "btc15-alert/2.0"
MODEL_VERSION = 4
MINUTES = np.arange(1, 14)   # decision points: 1..13 min after open (14..2 min left)
WEEK_MIN = 7 * 1440
WARM_MIN = 200 * 60 + 240    # 200 hours of history (for the hourly 50/200 cross) before the first window
WARM_DAYS = 10               # days of extra history downloaded for warm-up
COIN_FLIP_LL = math.log(2)
BLENDS = ((1.0, 0.0, 0.0), (0.8, 0.2, 0.0), (0.6, 0.3, 0.1), (0.5, 0.3, 0.2), (0.4, 0.4, 0.2),
          (0.3, 0.4, 0.3))   # candidate mixes of past-hour / past-day / past-week volatility
DEFAULT_BLEND = (0.6, 0.3, 0.1)
TREND_KEYS = ["tr1h", "tr1d", "tr1w"]
TA_KEYS = ["ta_ema", "ta_macd", "ta_rsi", "ta_bb", "ta_cross", "ta_hs", "ta_flag"]
MP_KEYS = ["mp_flag", "mp_trend", "mp_wedge", "mp_range", "mp_hs", "mp_mom", "mp_ema"]  # minute chart, in-window
MP_PATTERNS = ["mp_flag", "mp_trend", "mp_wedge", "mp_range", "mp_hs"]  # on/off breakouts (+1 up, -1 down)
CHART_KEYS = TA_KEYS + MP_KEYS
SIGNALS = {  # key: (name, classic reading). Every value is oriented so positive = bullish under that reading.
    "tr1h": ("Past-hour trend", "the move keeps going"),
    "tr1d": ("Past-day trend", "the move keeps going"),
    "tr1w": ("Past-week trend", "the move keeps going"),
    "ta_ema": ("EMA 9/21 crossover (5-min)", "fast above slow = bullish"),
    "ta_macd": ("MACD 12/26/9 (15-min)", "histogram above zero = bullish"),
    "ta_rsi": ("RSI 14 (15-min)", "under 30 oversold = bullish, over 70 overbought = bearish"),
    "ta_bb": ("Bollinger Bands 20/2 (15-min)", "below lower band = bullish, above upper = bearish"),
    "ta_cross": ("50/200 golden/death cross (1-hour)", "golden = bullish, death = bearish"),
    "ta_hs": ("Head & shoulders (15-min)", "inverse H&S breakout = bullish, H&S breakdown = bearish"),
    "ta_flag": ("Bull/bear flag (15-min)", "breakout continues the pole's direction"),
    "mp_flag": ("Bull/bear flag (1-min, inside the window)", "breakout continues the pole's direction"),
    "mp_trend": ("Trendline breakout (1-min)", "up through falling highs = bullish, down through rising lows = bearish"),
    "mp_wedge": ("Falling/rising wedge (1-min)", "falling wedge breaks up = bullish, rising wedge breaks down = bearish"),
    "mp_range": ("30-min range breakout (1-min)", "new 30-min high = bullish, new 30-min low = bearish"),
    "mp_hs": ("Head & shoulders (1-min)", "inverse H&S breakout = bullish, H&S breakdown = bearish"),
    "mp_mom": ("5-min momentum", "the last 5 minutes' move keeps going"),
    "mp_ema": ("EMA 5/20 crossover (1-min)", "fast above slow = bullish"),
}
MP_NAMES = {"mp_flag": ("Bull flag breakout", "Bear flag breakdown"),
            "mp_trend": ("Break up through falling trendline", "Break down through rising trendline"),
            "mp_wedge": ("Falling wedge breaks up", "Rising wedge breaks down"),
            "mp_range": ("New 30-min high", "New 30-min low"),
            "mp_hs": ("Inverse head & shoulders", "Head & shoulders top")}

# ----------------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------------


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_ts(s):
    return datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()


def pt_label(open_ts, close_ts):
    a, b = datetime.fromtimestamp(open_ts, PT), datetime.fromtimestamp(close_ts, PT)
    return f"{a.strftime('%-I:%M')}-{b.strftime('%-I:%M %p')} PT"


def to_float(v):
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def price_field(m, key):
    """Kalshi prices: *_dollars strings (current API) or integer cents (older)."""
    v = to_float(m.get(key + "_dollars"))
    if v is not None:
        return v
    v = to_float(m.get(key))
    return None if v is None else v / 100.0


_erf = np.vectorize(math.erf, otypes=[float])


def phi(z):
    return 0.5 * (1.0 + _erf(np.asarray(z, dtype=float) / math.sqrt(2.0)))


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30, 30)))


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def logloss(p, y):
    p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    y = np.asarray(y, float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def brier(p, y):
    return float(np.mean((np.asarray(p, float) - np.asarray(y, float)) ** 2))


def tstat(a):
    a = np.asarray(a, float)
    if len(a) < 2:
        return float("nan"), 0.0
    se = float(a.std(ddof=1) / math.sqrt(len(a)))
    return se, (float(a.mean() / se) if se > 0 else 0.0)


# ----------------------------------------------------------------------------
# Network
# ----------------------------------------------------------------------------


def get_json(url, params=None, timeout=10, tries=4):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504):
                raise
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ConnectionError) as e:
            last = e
        time.sleep(min(8.0, 0.5 * 2 ** k))
    raise RuntimeError(f"GET failed after {tries} tries: {url} ({last})")


def ntfy(title, message, priority=4, tags=None):
    topic = CONFIG["NTFY_TOPIC"]
    if not topic:
        print(f"[ntfy off] {title + ' | ' if title else ''}{message}")
        return False
    msg = {"topic": topic, "message": message, "priority": int(priority), "tags": tags or []}
    if title:
        msg["title"] = title
    body = json.dumps(msg).encode()
    req = urllib.request.Request(CONFIG["NTFY_SERVER"].rstrip("/") + "/", data=body,
                                 headers={"Content-Type": "application/json", "User-Agent": UA})
    try:
        urllib.request.urlopen(req, timeout=10).read()
        return True
    except Exception as e:  # never let a push failure kill a session
        print("[ntfy] failed:", e)
        return False


# ----------------------------------------------------------------------------
# Spot data (Coinbase, Kraken fallback)
# ----------------------------------------------------------------------------


class Candles:
    """1-minute candles on a gap-free grid. Candle i covers [t0+60i, t0+60i+60)."""

    def __init__(self, t0, o, h, l, c, filled):
        self.t0, self.o, self.h, self.l, self.c, self.filled = int(t0), o, h, l, c, filled
        self.n = len(c)
        self.ohlc4 = (o + h + l + c) / 4.0  # proxy for the 60-second average

    def i_end(self, ts):
        """Index of the candle that ends at ts."""
        return int((int(ts) - self.t0) // 60) - 1


def grid_candles(rows, start_ts, end_ts):
    """rows: {bucket_start: (open, high, low, close)} -> Candles over [start, end)."""
    ts = np.arange(int(start_ts), int(end_ts), 60)
    n = len(ts)
    arr = np.full((n, 4), np.nan)
    for k, t in enumerate(ts):
        r = rows.get(int(t))
        if r is not None:
            arr[k] = r
    filled = np.isnan(arr[:, 3])
    if filled.all():
        raise RuntimeError("no candle data returned")
    last = arr[~filled][0, 3]
    for k in range(n):
        if filled[k]:
            arr[k] = last
        else:
            last = arr[k, 3]
    return Candles(start_ts, arr[:, 0], arr[:, 1], arr[:, 2], arr[:, 3], filled)


def coinbase_candles(start_ts, end_ts, pause=0.12):
    start_ts, end_ts = int(start_ts) // 60 * 60, int(end_ts) // 60 * 60
    rows, t, step = {}, start_ts, 290 * 60
    total = max(1, (end_ts - start_ts) // step + 1)
    k = 0
    while t < end_ts:
        t2 = min(t + step, end_ts)
        data = get_json(f"{CONFIG['COINBASE']}/products/BTC-USD/candles",
                        {"granularity": 60, "start": iso(t), "end": iso(t2)})
        for r in data:  # [time, low, high, open, close, volume]
            rows[int(r[0])] = (float(r[3]), float(r[2]), float(r[1]), float(r[4]))
        t = t2
        k += 1
        if k % 50 == 0:
            print(f"  coinbase: {k}/{total} requests")
        if pause:
            time.sleep(pause)
    return grid_candles(rows, start_ts, end_ts)


def recent_candles(now):
    """Last ~300 completed 1-min candles (the in-progress minute is excluded)."""
    try:
        data = get_json(f"{CONFIG['COINBASE']}/products/BTC-USD/candles", {"granularity": 60},
                        timeout=8, tries=2)
        rows = {int(r[0]): (float(r[3]), float(r[2]), float(r[1]), float(r[4])) for r in data}
    except Exception:
        d = get_json(f"{CONFIG['KRAKEN']}/OHLC", {"pair": "XBTUSD", "interval": 1}, timeout=8, tries=2)
        res = d["result"]
        key = next(k for k in res if k != "last")
        rows = {int(r[0]): (float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in res[key]}
    end = int(now) // 60 * 60
    start = max(min(rows), end - 300 * 60)
    return grid_candles(rows, start, end)


def recent_bars(now, gran):
    """Completed bars of `gran` seconds (Coinbase, Kraken fallback): (start_ts, high, low, close)."""
    try:
        data = get_json(f"{CONFIG['COINBASE']}/products/BTC-USD/candles", {"granularity": gran},
                        timeout=8, tries=2)
        rows = {int(r[0]): (float(r[2]), float(r[1]), float(r[4])) for r in data}
    except Exception:
        d = get_json(f"{CONFIG['KRAKEN']}/OHLC", {"pair": "XBTUSD", "interval": gran // 60}, timeout=8, tries=2)
        res = d["result"]
        key = next(k for k in res if k != "last")
        rows = {int(r[0]): (float(r[2]), float(r[3]), float(r[4])) for r in res[key]}
    end = int(now) // gran * gran
    starts = sorted(t for t in rows if t < end)  # bars that have finished
    if len(starts) < 30:
        raise RuntimeError(f"not enough {gran}s bars")
    grid = np.arange(starts[0], end, gran)
    arr, last = np.empty((len(grid), 3)), rows[starts[0]]
    for k, t in enumerate(grid):
        last = rows.get(int(t), (last[2],) * 3)
        arr[k] = last
    return grid, arr[:, 0], arr[:, 1], arr[:, 2]


def recent_hourly(now):
    """Closes at each completed hour boundary for the last ~12 days: (boundary_ts, close)."""
    t, _, _, c = recent_bars(now, 3600)
    return t + 3600, c


def spot_price(now):
    try:
        d = get_json(f"{CONFIG['COINBASE']}/products/BTC-USD/ticker", timeout=6, tries=2)
        if d.get("time") and now - iso_ts(d["time"][:19] + "Z") > 90:
            raise RuntimeError("stale Coinbase ticker")
        return float(d["price"]), "coinbase"
    except Exception:
        d = get_json(f"{CONFIG['KRAKEN']}/Ticker", {"pair": "XBTUSD"}, timeout=6, tries=2)
        res = d["result"]
        return float(res[next(iter(res))]["c"][0]), "kraken"


# ----------------------------------------------------------------------------
# Features: volatility and trend over the past hour, day and week
# ----------------------------------------------------------------------------


def ewma_vol(close, half_life=30):
    """Per-minute log-return volatility, weighted toward the last hour (half-life 30 min)."""
    lc = np.log(close)
    r = np.clip(np.diff(lc, prepend=lc[0]), -0.015, 0.015)
    r2 = r * r
    lam = 0.5 ** (1.0 / half_life)
    ew = np.empty_like(r2)
    acc = float(np.mean(r2[1:min(len(r2), 61)])) if len(r2) > 1 else 1e-7
    for i, v in enumerate(r2):
        acc = lam * acc + (1 - lam) * v
        ew[i] = acc
    return np.sqrt(np.maximum(ew, 1e-4 ** 2))


def hourly_vols(hl):
    """hl: log closes at consecutive hour boundaries -> per-minute vol over the last 24 h and 168 h."""
    hr = np.clip(np.diff(hl, prepend=hl[0]), -0.05, 0.05)
    c2 = np.concatenate([[0.0], np.cumsum(hr * hr)])
    j = np.arange(len(hr))
    out = []
    for n in (24, 168):
        lo = np.maximum(1, j - n + 1)
        cnt = np.maximum(j - lo + 1, 1)
        out.append(np.sqrt(np.maximum((c2[j + 1] - c2[lo]) / cnt, 1e-8) / 60.0))
    return out


def blend_sig(s1h, s1d, s1w, w=DEFAULT_BLEND):
    return np.sqrt(w[0] * s1h ** 2 + w[1] * s1d ** 2 + w[2] * s1w ** 2)


def trend_feats(r, sig, s1d, s1w):
    """Trend over past hour/day/week as z-scores (how unusual the move is for its timespan)."""
    return {"tr1h": np.clip(r["r1h"] / (sig * math.sqrt(60)), -6, 6),
            "tr1d": np.clip(r["r1d"] / (s1d * math.sqrt(1440)), -6, 6),
            "tr1w": np.clip(r["r1w"] / (s1w * math.sqrt(WEEK_MIN)), -6, 6)}


class Feats:
    """Causal volatility and trend inputs for every minute of a Candles history."""

    def __init__(self, cs):
        self.lc = np.log(cs.c)
        self.s1h = ewma_vol(cs.c)
        end_ts = cs.t0 + 60 * (np.arange(cs.n) + 1)
        self.hb = np.nonzero(end_ts % 3600 == 0)[0]      # candles that end on an hour boundary
        if len(self.hb) == 0:
            raise RuntimeError("need at least an hour of data")
        hd, hw = hourly_vols(self.lc[self.hb])
        self.pos = np.searchsorted(self.hb, np.arange(cs.n), side="right") - 1
        p = np.maximum(self.pos, 0)
        ok = self.pos >= 0
        self.s1d = np.where(ok, hd[p], self.s1h)
        self.s1w = np.where(ok, hw[p], self.s1h)
        # classic signals: 15-minute bars aligned to the contract windows, hourly cross, 5-min EMAs
        self.c = cs.c
        a = int(((-cs.t0) % 900) // 60)
        nb = (cs.n - a) // 15
        self.bar_t0 = cs.t0 + 60 * a
        seg = slice(a, a + 15 * nb)
        self.bta = bar_ta(cs.c[seg][14::15], cs.h[seg].reshape(nb, 15).max(1), cs.l[seg].reshape(nb, 15).min(1))
        self.cross = cross_state(cs.c[self.hb])
        self.e_fast, self.e_slow = ema(cs.c, 45), ema(cs.c, 105)  # 9 and 21 five-minute bars
        self.mta = minute_ta(cs.c, cs.h, cs.l)  # minute-chart patterns, updated every minute

    def window_ta(self, opens, i_o):
        """Signals as of each window's open (15-min bars and the hourly cross don't change inside a window)."""
        b = np.maximum(((np.asarray(opens) - self.bar_t0) // 900 - 1).astype(int), 0)
        out = {k: self.bta[k][b] for k in ("ta_macd", "ta_rsi", "ta_bb", "ta_hs", "ta_flag", "rsi", "pctb")}
        out["ta_cross"] = self.cross[np.maximum(self.pos[np.asarray(i_o)], 0)]
        return out

    def sig(self, w):
        return blend_sig(self.s1h, self.s1d, self.s1w, w)

    def trend(self, i):
        """Log returns into minute i from 1 h ago, and from the hour marks 24 h and 7 days ago."""
        i = np.asarray(i)
        lc = self.lc
        return {"r1h": lc[i] - lc[i - 60],
                "r1d": lc[i] - lc[self.hb[self.pos[i - 1440]]],
                "r1w": lc[i] - lc[self.hb[self.pos[i - WEEK_MIN]]]}


def live_feats(now, spot, cs, hourly, w=DEFAULT_BLEND):
    """Same inputs as Feats, built from recent minute candles + hourly candles."""
    hb_ts, hc = hourly
    s1h = float(ewma_vol(cs.c)[-1])
    hd, hw = hourly_vols(np.log(hc))
    s1d, s1w = float(hd[-1]), float(hw[-1])
    sig = float(blend_sig(s1h, s1d, s1w, w))
    i1h = cs.i_end(int(now - 3600) // 60 * 60)
    p1h = cs.c[min(max(i1h, 0), cs.n - 1)]

    def at(ts):
        k = int(np.searchsorted(hb_ts, ts, side="right")) - 1
        return hc[max(k, 0)]

    ls = math.log(spot)
    r = {"r1h": ls - math.log(p1h), "r1d": ls - math.log(at(now - 86400)),
         "r1w": ls - math.log(at(now - WEEK_MIN * 60))}
    return sig, s1d, s1w, r


def live_ta(window_open, cs, bars15, hourly, sig):
    """Classic signals for the live window, matching Feats.window_ta + ema_feat."""
    bt, h, l, c = bars15
    ta = bar_ta(c, h, l)
    b = int(np.searchsorted(bt, window_open - 900, side="right")) - 1
    out = {k: float(ta[k][max(b, 0)]) for k in ("ta_macd", "ta_rsi", "ta_bb", "ta_hs", "ta_flag", "rsi", "pctb")}
    hb_ts, hc = hourly
    k = int(np.searchsorted(hb_ts, window_open, side="right")) - 1
    out["ta_cross"] = float(cross_state(hc)[max(k, 0)])
    out["ta_ema"] = float(ema_feat(ema(cs.c, 45)[-1], ema(cs.c, 105)[-1], cs.c[-1], sig))
    mta = minute_ta(cs.c, cs.h, cs.l)
    out.update({k: float(mta[k][-1]) for k in MP_KEYS})
    return out


# ----------------------------------------------------------------------------
# Classic chart signals (same code for backtest and live)
# ----------------------------------------------------------------------------


def ema(x, span):
    a = 2.0 / (span + 1)
    out = np.empty(len(x))
    acc = float(x[0])
    for i, v in enumerate(x):
        acc += a * (v - acc)
        out[i] = acc
    return out


def rolling_mean_std(x, n):
    x = np.asarray(x, float)
    x0 = x - x[0]
    c1 = np.concatenate([[0.0], np.cumsum(x0)])
    c2 = np.concatenate([[0.0], np.cumsum(x0 * x0)])
    j = np.arange(len(x))
    lo = np.maximum(0, j - n + 1)
    cnt = j - lo + 1
    m = (c1[j + 1] - c1[lo]) / cnt
    v = np.maximum((c2[j + 1] - c2[lo]) / cnt - m * m, 0.0)
    return m + x[0], np.sqrt(v)


def rsi_wilder(c, n=14):
    d = np.diff(c, prepend=c[0])
    up, dn = np.maximum(d, 0), np.maximum(-d, 0)
    au, ad = np.empty(len(c)), np.empty(len(c))
    a_u, a_d = float(np.mean(up[1:n + 1])) if len(c) > 1 else 0.0, float(np.mean(dn[1:n + 1])) if len(c) > 1 else 0.0
    for i in range(len(c)):
        a_u += (up[i] - a_u) / n
        a_d += (dn[i] - a_d) / n
        au[i], ad[i] = a_u, a_d
    return 100.0 - 100.0 / (1.0 + au / np.maximum(ad, 1e-12))


def pivots(hi, lo, k):
    """Swing highs (+1) and lows (-1): extreme of the 2k+1 bars around them. Known k bars later."""
    hi, lo = np.asarray(hi, float), np.asarray(lo, float)
    n = len(hi)
    if k < 1 or n < 2 * k + 1:
        return []
    swv = np.lib.stride_tricks.sliding_window_view
    j = np.arange(k, n - k)
    is_h = (hi[j] >= swv(hi, 2 * k + 1).max(1)[j - k]) & (hi[j] > swv(hi, k).max(1)[j - k])
    is_l = (lo[j] <= swv(lo, 2 * k + 1).min(1)[j - k]) & (lo[j] < swv(lo, k).min(1)[j - k])
    out = []
    for x in np.nonzero(is_h | is_l)[0]:
        jj = int(j[x])
        if is_h[x]:
            out.append((jj, 1, float(hi[jj])))
        if is_l[x]:
            out.append((jj, -1, float(lo[jj])))
    return out


def detect_hs(c, hi, lo, s, k=3, look=64, max_wait=16):
    """Bars where a head-and-shoulders top breaks its neckline (pass negated prices for the inverse)."""
    piv, trig, seq, pi = pivots(hi, lo, k), [], [], 0
    for b in range(1, len(c)):
        while pi < len(piv) and piv[pi][0] + k <= b:
            j, t, v = piv[pi]
            pi += 1
            if seq and seq[-1][1] == t:
                if (t == 1 and v > seq[-1][2]) or (t == -1 and v < seq[-1][2]):
                    seq[-1] = (j, t, v)
            else:
                seq.append((j, t, v))
        while seq and seq[0][0] < b - look:
            seq.pop(0)
        cand = seq[-5:] if seq and seq[-1][1] == 1 else seq[-6:-1]
        if len(cand) < 5 or [x[1] for x in cand] != [1, -1, 1, -1, 1]:
            continue
        (j1, _, h1), (k1, _, l1), (j2, _, h2), (k2, _, l2), (j3, _, h3) = cand
        if b <= j3 or b - j3 > max_wait:
            continue
        slope = (l2 - l1) / (k2 - k1)

        def neck(x):
            return l1 + slope * (x - k1)

        height = h2 - neck(j2)
        if height <= 2.0 * abs(c[b]) * s[b] or not (h2 > h1 and h2 > h3):
            continue
        if min(h1 - neck(j1), h3 - neck(j3)) < 0.3 * height or abs(h1 - h3) > 0.5 * height:
            continue
        if h2 - max(h1, h3) < 0.15 * height:
            continue
        if c[b] < neck(b) and c[b - 1] >= neck(b - 1):
            trig.append(b)
    return trig


def detect_flag(c, hi, lo, s, pole=4, min_m=3, max_m=8):
    """Bars where a bull flag breaks out upward (pass negated prices for a bear flag)."""
    trig = []
    for b in range(pole + max_m + 2, len(c)):
        for m in range(min_m, max_m + 1):
            e = b - m - 1
            ph = c[e] - c[e - pole]
            if ph < 2.5 * abs(c[e]) * s[b] * math.sqrt(pole):
                continue
            chi, clo = hi[b - m:b].max(), lo[b - m:b].min()
            if chi > c[e] + 0.25 * ph or clo < c[e] - 0.5 * ph or chi - clo > 0.6 * ph:
                continue
            if c[b] > chi:
                trig.append(b)
                break
    return trig


def pattern_state(n, bull, bear, hold):
    out = np.zeros(n)
    for b, v in sorted([(b, 1.0) for b in bull] + [(b, -1.0) for b in bear]):
        out[b:b + hold] = v
    return out


def bar_ta(c, h, l):
    """Per-bar signal states for 15-minute bars, each known at that bar's close."""
    c, h, l = (np.asarray(x, float) for x in (c, h, l))
    n = len(c)
    lc = np.log(c)
    r = np.diff(lc, prepend=lc[0])
    c2 = np.concatenate([[0.0], np.cumsum(r * r)])
    j = np.arange(n)
    lo = np.maximum(1, j - 95)
    s = np.sqrt(np.maximum((c2[j + 1] - c2[lo]) / np.maximum(j - lo + 1, 1), 1e-10))  # per-bar vol, past day
    m = ema(c, 12) - ema(c, 26)
    hist = m - ema(m, 9)
    rsi = rsi_wilder(c, 14)
    mid, sd = rolling_mean_std(c, 20)
    pctb = (c - mid) / np.maximum(2 * sd, 1e-9)
    return {
        "s15": s, "rsi": rsi, "pctb": pctb,
        "ta_macd": np.clip(hist / (c * s), -3, 3),
        "ta_rsi": np.where(rsi < 30, 1.0, np.where(rsi > 70, -1.0, 0.0)),
        "ta_bb": np.where(pctb < -1, 1.0, np.where(pctb > 1, -1.0, 0.0)),
        "ta_hs": pattern_state(n, detect_hs(-c, -l, -h, s), detect_hs(c, h, l, s), hold=8),
        "ta_flag": pattern_state(n, detect_flag(c, h, l, s), detect_flag(-c, -l, -h, s), hold=4),
    }


# ---- Minute-chart patterns: update every minute, including inside the contract window ----


def rolling_vol(c, n=60):
    """Per-minute log-return volatility over the past n minutes (identical live and in backtest)."""
    lc = np.log(np.asarray(c, float))
    r = np.clip(np.diff(lc, prepend=lc[0]), -0.015, 0.015)
    c2 = np.concatenate([[0.0], np.cumsum(r * r)])
    j = np.arange(len(r))
    lo = np.maximum(1, j - n + 1)
    v = (c2[j + 1] - c2[lo]) / np.maximum(j + 1 - lo, 1)
    return np.sqrt(np.maximum(v, 1e-4 ** 2))


def flag_breaks(c, hi, lo, s, poles=(5, 10, 15), ms=range(3, 31)):
    """Bars where a bull flag breaks out upward (pass negated prices for a bear flag): a sharp move up
    (the pole, 5-15 min), a tight sideways-or-down drift (the flag, 3-30 min), then a close above the flag."""
    c, hi, lo, s = (np.asarray(x, float) for x in (c, hi, lo, s))
    n = len(c)
    hit = np.zeros(n, bool)
    swv = np.lib.stride_tricks.sliding_window_view
    for m in ms:
        b0 = m + 1 + min(poles)
        if n <= b0:
            continue
        chi_all, clo_all = swv(hi, m).max(1), swv(lo, m).min(1)
        b = np.arange(b0, n)
        e = b - m - 1
        chi, clo = chi_all[b - m], clo_all[b - m]
        brk = c[b] > chi
        for P in poles:
            okp = e - P >= 0
            ph = np.where(okp, c[e] - c[np.maximum(e - P, 0)], 0.0)
            good = (okp & brk & (ph >= 2.5 * np.abs(c[e]) * s[b] * math.sqrt(P))
                    & (chi <= c[e] + 0.25 * ph) & (clo >= c[e] - 0.5 * ph) & (chi - clo <= 0.6 * ph))
            hit[b[good]] = True
    return list(np.nonzero(hit)[0])


def trend_breaks(c, hi, lo, s, k=3, look=60, min_span=5):
    """Trendline breakouts on the minute chart. Resistance = line through the last two swing highs,
    support = line through the last two swing lows (only swings already confirmed, k bars after them).
    Returns bars where price closes up through FALLING resistance, down through RISING support, and the
    wedge subsets (both lines slope the same way and converge: falling wedge breaks up, rising breaks down)."""
    c = np.asarray(c, float)
    piv = pivots(hi, lo, k)
    H, L, pi = [], [], 0
    tu, td, wu, wd = [], [], [], []
    for b in range(2, len(c)):
        while pi < len(piv) and piv[pi][0] + k <= b:
            j, t, v = piv[pi]
            pi += 1
            (H if t == 1 else L).append((j, v))
        while H and H[0][0] < b - look:
            H.pop(0)
        while L and L[0][0] < b - look:
            L.pop(0)
        unit = abs(c[b]) * s[b]
        sl_l = ((L[-1][1] - L[-2][1]) / (L[-1][0] - L[-2][0])) if len(L) >= 2 else None
        sl_h = ((H[-1][1] - H[-2][1]) / (H[-1][0] - H[-2][0])) if len(H) >= 2 else None
        if sl_h is not None:
            (j1, v1), (j2, v2) = H[-2], H[-1]
            if j2 - j1 >= min_span and v1 - v2 >= 0.3 * unit * math.sqrt(j2 - j1) and b - 1 > j2:
                line = v2 + sl_h * (np.arange(j2 + 1, b + 1) - j2)
                if c[b] > line[-1] and np.all(c[j2 + 1:b] <= line[:-1]):
                    tu.append(b)
                    if sl_l is not None and sl_h < sl_l < 0:
                        wu.append(b)
        if sl_l is not None:
            (j1, v1), (j2, v2) = L[-2], L[-1]
            if j2 - j1 >= min_span and v2 - v1 >= 0.3 * unit * math.sqrt(j2 - j1) and b - 1 > j2:
                line = v2 + sl_l * (np.arange(j2 + 1, b + 1) - j2)
                if c[b] < line[-1] and np.all(c[j2 + 1:b] >= line[:-1]):
                    td.append(b)
                    if sl_h is not None and sl_l > sl_h > 0:
                        wd.append(b)
    return tu, td, wu, wd


def range_breaks(c, hi, lo, n=30):
    """Bars that first close above the prior n-minute high (up) or below the prior n-minute low (down)."""
    c, hi, lo = (np.asarray(x, float) for x in (c, hi, lo))
    if len(c) < n + 2:
        return [], []
    swv = np.lib.stride_tricks.sliding_window_view
    mx, mn = swv(hi, n).max(1), swv(lo, n).min(1)
    b = np.arange(n + 1, len(c))
    up = (c[b] > mx[b - n]) & (c[b - 1] <= mx[b - 1 - n])
    dn = (c[b] < mn[b - n]) & (c[b - 1] >= mn[b - 1 - n])
    return list(b[up]), list(b[dn])


MP_HOLD = 3  # minutes a minute-chart breakout stays "on" after it happens


def minute_ta(c, h, l):
    """Minute-chart signals for every 1-min candle, each known at that candle's close."""
    c, h, l = (np.asarray(x, float) for x in (c, h, l))
    n = len(c)
    s = rolling_vol(c)
    lc = np.log(c)
    tu, td, wu, wd = trend_breaks(c, h, l, s)
    ru, rd = range_breaks(c, h, l)
    r5 = lc - np.concatenate([np.full(5, lc[0]), lc[:-5]])
    return {
        "mp_flag": pattern_state(n, flag_breaks(c, h, l, s), flag_breaks(-c, -l, -h, s), hold=MP_HOLD),
        "mp_trend": pattern_state(n, tu, td, hold=MP_HOLD),
        "mp_wedge": pattern_state(n, wu, wd, hold=MP_HOLD),
        "mp_range": pattern_state(n, ru, rd, hold=MP_HOLD),
        "mp_hs": pattern_state(n, detect_hs(-c, -l, -h, s, k=3, look=60, max_wait=10),
                               detect_hs(c, h, l, s, k=3, look=60, max_wait=10), hold=5),
        "mp_mom": np.clip(r5 / (s * math.sqrt(5)), -3, 3),
        "mp_ema": np.clip((ema(c, 5) - ema(c, 20)) / (c * s * math.sqrt(10)), -3, 3),
    }


def cross_state(c):
    """+1 while the 50-bar average is above the 200-bar average (golden), -1 below (death)."""
    c = np.asarray(c, float)
    m50, _ = rolling_mean_std(c, 50)
    m200, _ = rolling_mean_std(c, 200)
    out = np.sign(m50 - m200)
    out[:199] = 0.0
    return out


def cross_info(c):
    """(state, bars since it last flipped) for the newest bar, or None without 200 bars."""
    if len(c) < 205:
        return None
    st = cross_state(c)
    k = len(st) - 1
    while k > 200 and st[k - 1] == st[-1]:
        k -= 1
    return int(st[-1]), len(st) - k


def ema_feat(e_fast, e_slow, price, sig):
    return np.clip((e_fast - e_slow) / (price * sig * math.sqrt(60)), -3, 3)


# ----------------------------------------------------------------------------
# The model
# ----------------------------------------------------------------------------


def fair_z(S, K, sigma_1m, tau, basis_sd=0.0, obs_avg=None):
    """
    z-score of (final 60s average - target) under a driftless random walk.
    S: current price, K: target, sigma_1m: per-minute log vol, tau: seconds left.
    With tau > 60 s the averaging window has not started: Var = s^2 (tau - 40).
    Inside the final minute part of the average is already known (obs_avg).
    """
    S, K, sig, tau = (np.asarray(x, dtype=float) for x in (S, K, sigma_1m, tau))
    s2 = (S * sig) ** 2 / 60.0  # $^2 per second
    tau = np.maximum(tau, 1.0)
    var_far = s2 * (tau - 40.0)
    if obs_avg is None:
        mean_near, var_near = S, s2 * tau / 3.0
    else:
        e = 60.0 - np.minimum(tau, 60.0)
        mean_near = (e * obs_avg + np.minimum(tau, 60.0) * S) / 60.0
        var_near = s2 * np.minimum(tau, 60.0) ** 3 / 10800.0
    far = tau > 60
    mean = np.where(far, S, mean_near)
    var = np.where(far, var_far, var_near) + float(basis_sd) ** 2
    return (mean - K) / np.sqrt(np.maximum(var, 1e-9))


RAW_MODEL = {"type": "raw", "features": ["zl"], "coef": [0.0, 1.0], "blend": DEFAULT_BLEND}
FEATURE_SETS = {"raw": None, "z_only": ["zl"], "z_trend": ["zl"] + TREND_KEYS, "z_ta": ["zl"] + TA_KEYS,
                "z_mp": ["zl"] + MP_KEYS, "z_all": ["zl"] + TREND_KEYS + TA_KEYS + MP_KEYS}
KNOWN_FEATURES = {"zl"} | set(TREND_KEYS) | set(TA_KEYS) | set(MP_KEYS)


def load_model():
    try:
        with open(MODEL_PATH) as f:
            m = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return dict(RAW_MODEL)
    feats = m.get("features") or []
    if (m.get("version") != MODEL_VERSION or not set(feats) <= KNOWN_FEATURES
            or len(m.get("coef") or []) != len(feats) + 1):
        return dict(RAW_MODEL, basis_sd=m.get("basis_sd"))  # old model file: rerun backtest
    m["blend"] = tuple(m.get("blend") or DEFAULT_BLEND)
    return m


MIX_GRID = np.round(np.arange(0.0, 1.0001, 0.05), 2)
MIX_MIN_DAYS = 5


def market_mix(p, mid, w):
    """Combine the model's odds with the contract's own price (mid of bid/ask). w = weight on the model:
    1 = model only, 0 = market only. Done on the log-odds scale."""
    m = np.clip(np.asarray(mid, float), 0.02, 0.98)
    return sigmoid(w * logit(p) + (1 - w) * logit(m))


def fit_market_mix(p, mid, y, day):
    """Pick the model weight on the grid. Leave-one-day-out: each day's blended odds use a weight fitted on the
    other days only. Returns (weight on all days, out-of-sample blended odds, weight used for each day)."""
    p, mid, y, day = (np.asarray(a) for a in (p, mid, y, day))
    lp, lm = logit(p), logit(np.clip(mid.astype(float), 0.02, 0.98))
    days = np.unique(day)
    ll = np.zeros((len(MIX_GRID), len(days)))
    for a, w in enumerate(MIX_GRID):
        q = np.clip(sigmoid(w * lp + (1 - w) * lm), 1e-6, 1 - 1e-6)
        e = -(y * np.log(q) + (1 - y) * np.log(1 - q))
        for b, d in enumerate(days):
            ll[a, b] = e[day == d].sum()
    tot = ll.sum(1)
    oos, w_day = np.empty(len(p)), {}
    for b, d in enumerate(days):
        w = float(MIX_GRID[int(np.argmin(tot - ll[:, b]))])
        w_day[int(d)] = w
        sel = day == d
        oos[sel] = sigmoid(w * lp[sel] + (1 - w) * lm[sel])
    return float(MIX_GRID[int(np.argmin(tot))]), oos, w_day


def saved_model_field(key):
    """Read one field from model.json as saved (even if the rest of the file is from an older version)."""
    try:
        with open(MODEL_PATH) as f:
            return json.load(f).get(key)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def model_prob(model, z, tr=None):
    tr = tr or {}
    zl = logit(phi(z))
    eta = model["coef"][0]
    for c, f in zip(model["coef"][1:], model["features"]):
        eta = eta + c * (zl if f == "zl" else np.asarray(tr.get(f, 0.0), float))
    return sigmoid(eta)


def odds_breakdown(model, z, feats):
    """P(YES) with everything, with trend + signals switched off, and each input's shift (YES points)."""
    used = [f for f in model["features"] if f != "zl"]
    p = model_prob(model, z, feats)
    base = model_prob(model, z, {})
    trend = p - model_prob(model, z, {k: v for k, v in feats.items() if k not in TREND_KEYS})
    chart = p - model_prob(model, z, {k: v for k, v in feats.items() if k not in CHART_KEYS})
    each = {f: p - model_prob(model, z, {k: v for k, v in feats.items() if k != f}) for f in used}
    return p, base, trend, chart, each


L2_GRID = (5.0, 50.0, 500.0, 5000.0, 50000.0)  # how hard signal weights are pulled toward zero


def fit_logistic(X, y, l2=5.0, iters=50, l2_sig=None):
    """Newton/IRLS logistic regression, shrunk toward the pure fair-value model.
    l2_sig: separate (usually stronger) pull toward zero for the trend/signal weights."""
    k = X.shape[1]
    w0 = np.zeros(k)
    w0[1] = 1.0
    pen = np.full(k, float(l2))
    if l2_sig is not None:
        pen[2:] = float(l2_sig)
    w, R = w0.copy(), np.diag(pen)
    for _ in range(iters):
        p = sigmoid(X @ w)
        W = p * (1 - p) + 1e-9
        g = X.T @ (p - y) + R @ (w - w0)
        H = (X * W[:, None]).T @ X + R
        step = np.linalg.solve(H, g)
        w = w - step
        if np.max(np.abs(step)) < 1e-9:
            break
    return w


def design(S, feats):
    return np.column_stack([np.ones(len(S["y"]))] + [S[f] for f in feats])


# ----------------------------------------------------------------------------
# Backtest 1: calibration on Coinbase history
# ----------------------------------------------------------------------------


def build_samples(cs, F, w):
    sig_all = F.sig(w)
    first = cs.t0 + 60 * WARM_MIN
    opens = np.arange(-(-first // 900) * 900, cs.t0 + 60 * cs.n, 900)
    i_o = ((opens - cs.t0) // 60 - 1).astype(int)
    i_c = i_o + 15
    ok = (i_o - 5 >= 0) & (i_c <= cs.n - 1)
    opens, i_o, i_c = opens[ok], i_o[ok], i_c[ok]
    fc = np.concatenate([[0], np.cumsum(cs.filled)])
    clean = (fc[i_c + 1] - fc[i_o - 5]) == 0  # skip windows touching data gaps
    opens, i_o, i_c = opens[clean], i_o[clean], i_c[clean]
    if len(opens) == 0:
        raise RuntimeError("no usable windows (need more than a week of data)")
    K, A = cs.ohlc4[i_o], cs.ohlc4[i_c]
    I = i_o[:, None] + MINUTES[None, :]
    tau = np.broadcast_to((900 - 60 * MINUTES)[None, :], I.shape)
    sg = sig_all[I]
    z = fair_z(cs.c[I], K[:, None], sg, tau)
    tr = trend_feats(F.trend(I), sg, F.s1d[I], F.s1w[I])
    nm = len(MINUTES)
    S = {"z": z.ravel(), "zl": logit(phi(z.ravel())), "tau": tau.ravel().astype(float),
         "y": np.repeat((A >= K).astype(float), nm), "day": np.repeat(opens // 86400, nm),
         "win": np.repeat(np.arange(len(opens)), nm)}
    for k, v in tr.items():
        S[k] = v.ravel()
    wta = F.window_ta(opens, i_o)
    for k in TA_KEYS:
        if k != "ta_ema":
            S[k] = np.repeat(wta[k], nm)
    S["ta_ema"] = ema_feat(F.e_fast[I], F.e_slow[I], cs.c[I], sg).ravel()
    for k in MP_KEYS:
        S[k] = F.mta[k][I].ravel()
    lcI = np.log(cs.c)
    S["fwd5"] = (lcI[np.minimum(I + 5, cs.n - 1)] - lcI[I]).ravel()  # next 5 minutes' move (report only)
    return S


def walk_forward(S, train_days, sets, l2s=None):
    l2s = l2s or {}
    days = np.unique(S["day"])
    oos = {k: np.full(len(S["y"]), np.nan) for k in sets}
    fold_ll = {k: [] for k in sets}
    X = {k: design(S, f) for k, f in sets.items() if f}
    for k in range(train_days, len(days)):
        tr = (S["day"] >= days[k - train_days]) & (S["day"] < days[k])
        te = S["day"] == days[k]
        for name, feats in sets.items():
            if feats is None:
                p = phi(S["z"][te])
            else:
                p = sigmoid(X[name][te] @ fit_logistic(X[name][tr], S["y"][tr], l2_sig=l2s.get(name)))
            oos[name][te] = p
            fold_ll[name].append(logloss(p, S["y"][te]))
    return oos, fold_ll


def reliability_rows(p, y, bins=10):
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        m = (p >= a) & (p < b if b < 1 else p <= b)
        if m.sum():
            out.append((a, b, int(m.sum()), float(p[m].mean()), float(y[m].mean())))
    return out


def lean_thresholds():
    return sorted({0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, round(CONFIG["MIN_PROB"], 2)})


def lean_alerts(p, y, tau, win, sigs, th):
    """First moment in each window (inside the alert range) when a side reaches th.
    For each signal: +1 = points the same way as the alert, -1 = the other way, 0 = not active."""
    lo, hi = CONFIG["MIN_TAU"], CONFIG["MAX_TAU"]
    pl = np.maximum(p, 1 - p)
    out, done = [], set()
    for k in np.nonzero((tau >= lo) & (tau <= hi))[0]:
        w = int(win[k])
        if w in done or pl[k] < th:
            continue
        done.add(w)
        sgn = 1.0 if p[k] >= 0.5 else -1.0
        out.append({"pl": float(pl[k]), "won": bool((y[k] >= 0.5) == (sgn > 0)),
                    "with": {f: int(np.sign(sigs[f][k] * sgn)) if abs(sigs[f][k]) >= 0.5 else 0 for f in sigs}})
    return out


def range_label():
    return f"{CONFIG['MAX_TAU'] / 60:g} to {CONFIG['MIN_TAU'] / 60:g} min left"


def calibrate(cs, train_days=14, save=True):
    F = Feats(cs)
    S = build_samples(cs, F, BLENDS[0])
    ndays = len(np.unique(S["day"]))
    if ndays < 6:
        raise RuntimeError(f"only {ndays} days of usable data; need at least 6")
    train_days = min(train_days, max(3, ndays // 2))
    # pick the hour/day/week volatility mix using only the first training block (never a test day)
    first_block = S["day"] < np.unique(S["day"])[train_days]
    blend_ll = {}
    for w in BLENDS:
        Sw = build_samples(cs, F, w)
        blend_ll[w] = logloss(phi(Sw["z"][first_block]), Sw["y"][first_block])
    blend = min(blend_ll, key=blend_ll.get)
    S = build_samples(cs, F, blend)

    oos, fold_ll = walk_forward(S, train_days, FEATURE_SETS)
    single = {f: ["zl", f] for f in SIGNALS}
    oos1, fold1 = walk_forward(S, train_days, single)
    mask = ~np.isnan(oos["raw"])
    y = S["y"][mask]
    # how strongly to shrink trend/signal weights: whatever predicts best on test days
    grid = {f"z_all@{v:g}": FEATURE_SETS["z_all"] for v in L2_GRID}
    oos_g, fold_g = walk_forward(S, train_days, grid, {f"z_all@{v:g}": v for v in L2_GRID})
    grid_ll = {v: logloss(oos_g[f"z_all@{v:g}"][mask], y) for v in L2_GRID}
    l2_sig = min(grid_ll, key=grid_ll.get)
    oos["z_all"], fold_ll["z_all"] = oos_g[f"z_all@{l2_sig:g}"], fold_g[f"z_all@{l2_sig:g}"]
    res = {k: (logloss(v[mask], y), brier(v[mask], y)) for k, v in oos.items()}
    folds = len(fold_ll["raw"])
    names = {"raw": "Fair value, no fitting", "z_only": "Fair value, calibrated",
             "z_trend": "Calibrated + hour/day/week trend", "z_ta": "Calibrated + classic chart signals (15-min)",
             "z_mp": "Calibrated + minute-chart patterns (inside the window)",
             "z_all": "Calibrated + trend + chart signals (all in the %)", "fair_value": "Fair value, no fitting"}

    def days_won(a, fl=fold_ll):
        return sum(x < y_ for x, y_ in zip(fl[a], fold_ll["z_only"]))

    def gain_t(a, fl=fold_ll):
        """t-stat of the day-by-day improvement over the calibrated model (positive = better)."""
        return tstat(np.array(fold_ll["z_only"]) - np.array(fl[a]))[1]

    gain, gt = res["z_only"][0] - res["z_all"][0], gain_t("z_all")
    sig_verdict = ("helped" if gain > 0.0005 and gt >= 2 else "hurt" if gain < -0.0005 and gt <= -2
                   else "no measurable effect")
    best = None
    for name in ("z_trend", "z_ta", "z_mp", "z_all"):
        if (res[name][0] < res["z_only"][0] - 0.0005 and days_won(name) >= 0.6 * folds and gain_t(name) >= 2
                and (best is None or res[name][0] < res[best][0])):
            best = name
    if CONFIG["SIGNALS_IN_ODDS"] >= 0.5:
        choice = "z_all"
        why = ("trend and chart signals are always weighted into the % (SIGNALS_IN_ODDS=1). On test days they "
               + {"helped": "made the odds more accurate",
                  "hurt": "made the odds slightly LESS accurate",
                  "no measurable effect": "made no measurable difference to accuracy"}[sig_verdict]
               + f" (log loss {res['z_all'][0]:.4f} vs {res['z_only'][0]:.4f} for price & time alone, "
               f"better on {days_won('z_all')}/{folds} test days)")
    elif best:
        choice, why = best, (f"it improved out-of-sample accuracy (log loss {res[best][0]:.4f} vs "
                             f"{res['z_only'][0]:.4f}) and was better on {days_won(best)}/{folds} test days")
    else:
        choice, why = "z_only", ("neither the trend nor the chart signals improved out-of-sample accuracy "
                                 "enough to use, so alerts show them for information only")
        if res["raw"][0] <= res["z_only"][0]:
            choice = "fair_value"
    key = "raw" if choice == "fair_value" else choice
    feats = FEATURE_SETS[key] or ["zl"]
    days = np.unique(S["day"])
    recent = S["day"] >= days[-train_days]
    # final weights use every day available (more data = steadier weights)
    coef = (fit_logistic(design(S, feats), S["y"], l2_sig=l2_sig if key == "z_all" else None)
            if choice != "fair_value" else np.array([0.0, 1.0]))
    model = {"type": choice, "version": MODEL_VERSION, "features": feats, "blend": list(blend),
             "coef": [round(float(c), 5) for c in coef], "signals_verdict": sig_verdict, "l2_sig": l2_sig,
             "trained_through": iso(int(days[-1]) * 86400 + 86400), "train_days": int(train_days),
             "oos_logloss": round(res[key][0], 5), "basis_sd": load_model().get("basis_sd"),
             "mkt_w": saved_model_field("mkt_w")}  # model+market blend from the last replay (refit by the replay)
    if save:
        with open(MODEL_PATH, "w") as f:
            json.dump(model, f, indent=2)

    p = oos[key][mask]
    tau, win = S["tau"][mask], S["win"][mask]
    sigs = {f: S[f][mask] for f in SIGNALS}
    test_days = len(np.unique(S["day"][mask]))
    L = ["# BTC15 calibration backtest", "",
         f"Coinbase 1-min data, {ndays} days, {int(S['win'].max()) + 1} windows, "
         f"{mask.sum():,} out-of-sample predictions (walk-forward: train {train_days} days, test the next day).", "",
         "Target and outcome use Coinbase as a stand-in for the CF Benchmarks index.", "",
         f"**Volatility mix chosen from the data:** past hour {blend[0]:.0%}, past day {blend[1]:.0%}, "
         f"past week {blend[2]:.0%} (picked on the first {train_days} days only; log loss by mix: "
         + ", ".join(f"{a:.0%}/{b:.0%}/{c:.0%} {v:.4f}" for (a, b, c), v in blend_ll.items()) + ").", "",
         "| Model | Log loss (lower = better) | Brier | vs coin flip |", "|---|---|---|---|"]
    for k in FEATURE_SETS:
        ll, br = res[k]
        L.append(f"| {names[k]} | {ll:.4f} | {br:.4f} | {100 * (1 - ll / COIN_FLIP_LL):.1f}% better |")
    L += ["", f"**Saved model: {names[choice]}** - {why}.", "",
          "## Do the trend and classic signals help?", "",
          "Each signal added on its own to the calibrated model and tested on days it wasn't trained on. "
          "'Weight' is fitted on the last " + f"{train_days} days: positive means the classic reading worked, "
          "negative means the opposite worked, near zero means no effect.", "",
          "'Helps' needs a better log loss, better on most test days, and a t-stat of 2.5+ across days "
          f"(a strict bar because {len(SIGNALS)} signals are tested at once and some will look good by luck).", "",
          "| Signal | Classic reading | Active | Weight | Better on test days | Log loss change | t | Verdict |",
          "|---|---|---|---|---|---|---|---|"]
    verdicts = {}
    for f, (lab, reading) in SIGNALS.items():
        d = logloss(oos1[f][mask], y) - res["z_only"][0]
        won, t = days_won(f, fold1), gain_t(f, fold1)
        wt = fit_logistic(design(S, ["zl", f])[recent], S["y"][recent])[2]
        act = float(np.mean(np.abs(sigs[f]) >= 0.5))
        verdicts[f] = ("helps" if d < -0.0003 and won >= 0.6 * folds and t >= 2.5
                       else "hurts" if d > 0.0003 and t <= -2.5 else "no measurable effect")
        shown = verdicts[f] + (" (opposite of classic reading)" if verdicts[f] == "helps" and wt < 0 else "")
        L.append(f"| {lab} | {reading} | {act:.0%} | {wt:+.3f} | {won}/{folds} | {d:+.4f} | {t:+.1f} | {shown} |")

    if len(feats) > 1:
        sel = (S["tau"] >= CONFIG["MIN_TAU"]) & (S["tau"] <= CONFIG["MAX_TAU"])
        fz = {f: S[f][sel] for f in SIGNALS}
        pf, pb, ptr, pch, each = odds_breakdown(model, S["z"][sel], fz)
        shift = np.abs(pf - pb) * 100
        L += ["", f"## How much trend + signals move the % ({range_label()})", "",
              "Their weights are pulled toward zero as hard as the test days call for: noise gets little say, "
              f"real effects keep theirs (pull strength chosen: {l2_sig:g}; log loss by strength: "
              + ", ".join(f"{v:g} {ll:.4f}" for v, ll in grid_ll.items()) + ").", "",
              f"Compared with price & time alone, they moved the % by {np.mean(shift):.1f} points on average "
              f"(under {np.percentile(shift, 90):.1f} points 90% of the time). Trend part: "
              f"{np.mean(np.abs(ptr)) * 100:.1f} pts, chart-signal part: {np.mean(np.abs(pch)) * 100:.1f} pts.", "",
              "| Input | Weight in the % | Typical shift when active |", "|---|---|---|"]
        for f, c in zip(feats[1:], coef[2:]):
            act = np.abs(fz[f]) >= 0.5
            sh = np.mean(np.abs(each[f][act])) * 100 if act.any() else 0.0
            L.append(f"| {SIGNALS[f][0]} | {c:+.3f} | {sh:.1f} pts |")
    # ---- minute-chart patterns: did the breakout's direction win more often than price & time implied?
    base = oos["z_only"][mask]
    inr = (tau >= CONFIG["MIN_TAU"]) & (tau <= CONFIG["MAX_TAU"])
    fwd = S["fwd5"][mask]
    mp_rows = {}
    L += ["", f"## Minute-chart patterns inside the window ({range_label()})", "",
          "These are drawn on the 1-minute chart and update every minute, so a flag or trendline that forms and "
          "breaks inside a contract window counts. Each row uses the first time in a window that the pattern "
          "fired while your alert range was open.", "",
          "'Price & time said' is the chance the model gave the pattern's direction using price and time alone "
          "(no patterns). If the pattern adds real information, 'Actually won' beats it. 'Next 5 min' is how "
          "often price kept moving the pattern's way over the next 5 minutes (50% = coin flip).", "",
          "| Pattern | Times | Price & time said | Actually won | Difference | t | Next 5 min | Verdict |",
          "|---|---|---|---|---|---|---|---|"]
    for k in MP_PATTERNS:
        for dirn, lab in zip((1, -1), MP_NAMES[k]):
            seen, pick = set(), []
            for i in np.nonzero(inr & (sigs[k] == dirn))[0]:
                if int(win[i]) not in seen:
                    seen.add(int(win[i]))
                    pick.append(i)
            pick = np.array(pick, int)
            if len(pick) == 0:
                L.append(f"| {lab} | 0 | - | - | - | - | - | none seen |")
                continue
            said = base[pick] if dirn > 0 else 1 - base[pick]
            won = ((y[pick] >= 0.5) if dirn > 0 else (y[pick] < 0.5)).astype(float)
            dd = won - said
            t = tstat(dd)[1]
            follow = float(np.mean(np.sign(fwd[pick]) == dirn))
            vd = ("too few to judge" if len(pick) < 30 else
                  "beats the odds" if dd.mean() > 0 and t >= 2.5 else
                  "worse than the odds" if dd.mean() < 0 and t <= -2.5 else "no clear effect")
            mp_rows[(k, dirn)] = {"n": len(pick), "said": float(said.mean()), "won": float(won.mean()),
                                  "t": t, "follow": follow, "verdict": vd}
            L.append(f"| {lab} | {len(pick)} | {said.mean():.1%} | {won.mean():.1%} | {dd.mean() * 100:+.1f} pts | "
                     f"{t:+.1f} | {follow:.0%} | {vd} |")
    L += ["", "'Beats the odds' needs 30+ cases and t of 2.5+. With 10 rows, one will often look good at t near 2 "
          "by luck, so a single borderline row isn't proof. A pattern can also win often simply because price is "
          "already well past the target; that's why the comparison is against 'Price & time said', not 50%."]

    L += ["", "## Reliability (does 70% mean 70%?)", "",
          "| Predicted | Count | Avg predicted | Actually happened |", "|---|---|---|---|"]
    for a, b, n, mp, fr in reliability_rows(p, y):
        L.append(f"| {a:.0%}-{b:.0%} | {n:,} | {mp:.1%} | {fr:.1%} |")

    lean = {th: lean_alerts(p, y, tau, win, sigs, th) for th in lean_thresholds()}
    L += ["", f"## Leaning alerts ({range_label()})", "",
          "First moment in each window that the side BTC is on reaches the threshold.", "",
          "| Alert when a side reaches | Alerts per day | Model said | Actually won |", "|---|---|---|---|"]
    for th, rows in lean.items():
        if rows:
            L.append(f"| {th:.0%} | {len(rows) / test_days:.1f} | {np.mean([r['pl'] for r in rows]):.1%} | "
                     f"{np.mean([r['won'] for r in rows]):.1%} |")
    mp_ = round(CONFIG["MIN_PROB"], 2)
    rows = lean.get(mp_, [])
    L += ["", f"### When a signal agrees with the alert, does it win more? (alerts at {mp_:.0%})", "",
          "If a signal mattered beyond what the model already counts, 'won' would beat 'model said' when it "
          "agrees and fall short when it disagrees.", "",
          "| Signal | Agrees: alerts / model said / won | Disagrees: alerts / model said / won |", "|---|---|---|"]
    for f, (lab, _) in SIGNALS.items():
        cells = []
        for flag in (1, -1):
            g = [r for r in rows if r["with"][f] == flag]
            cells.append(f"{len(g)} / {np.mean([r['pl'] for r in g]):.1%} / {np.mean([r['won'] for r in g]):.1%}"
                         if g else "0")
        L.append(f"| {lab} | {cells[0]} | {cells[1]} |")
    L += ["", "Under ~100 alerts in a cell, differences of a few points are noise.", "",
          "The daily 50/200 golden/death cross isn't tested here: it flips only a few times a year, so 45 days "
          "can't measure it. Alerts show it for context.", "",
          "Winning often is not the same as profiting: a side with an 80% chance costs about 80c. "
          "Run `7day_market_replay` to see what buying these alerts at real contract prices would have returned."]
    return {"model": model, "report": "\n".join(L), "res": res, "choice": choice, "key": key,
            "reliability": reliability_rows(p, y), "lean": lean, "test_days": test_days, "verdicts": verdicts,
            "sig_verdict": sig_verdict, "S": S, "mp_rows": mp_rows}


def run_backtest(days, train_days):
    end = int(time.time()) // 900 * 900 - 900
    start = end - (int(days) + WARM_DAYS) * 86400
    print(f"Downloading {days + WARM_DAYS} days of Coinbase 1-min candles (includes warm-up)...")
    cs = coinbase_candles(start, end)
    out = calibrate(cs, train_days)
    publish_report("backtest", out["report"])
    r = out["res"][out["key"]][0]
    rows = out["lean"].get(round(CONFIG["MIN_PROB"], 2), [])
    lean_line = ""
    if rows:
        lean_line = (f"\nLeaning alerts at {CONFIG['MIN_PROB']:.0%}+: about {len(rows) / out['test_days']:.0f}/day, "
                     f"won {np.mean([x['won'] for x in rows]):.0%} (model said "
                     f"{np.mean([x['pl'] for x in rows]):.0%}).")
    helped = [SIGNALS[f][0] for f, v in out["verdicts"].items() if v == "helps"]
    sig_line = ("\nSignals that helped on their own: " + ", ".join(helped) + "." if helped
                else "\nNo single trend or chart signal measurably helped.")
    sig_line += f"\nAll of them together in the %: {out['sig_verdict']} on test days."
    beat = [MP_NAMES[k][0 if d > 0 else 1] for (k, d), r in out["mp_rows"].items() if r["verdict"] == "beats the odds"]
    mp_part = ("minute patterns that beat the odds: " + ", ".join(beat)) if beat else "no minute pattern beat the odds"
    if rows:
        line = (f"BTC15 backtest done: {CONFIG['MIN_PROB']:.0%}+ calls won {np.mean([x['won'] for x in rows]):.0%} "
                f"(model said {np.mean([x['pl'] for x in rows]):.0%}); trend+signals {out['sig_verdict']}; {mp_part}. "
                "Run 7day_market_replay next.")
    else:
        line = f"BTC15 backtest done: trend+signals {out['sig_verdict']}; {mp_part}. Run 7day_market_replay next."
    ntfy(None, line, priority=2)


# ----------------------------------------------------------------------------
# Kalshi market data (public, no login)
# ----------------------------------------------------------------------------


def market_target(m):
    fs = to_float(m.get("floor_strike"))
    if fs:
        return fs, "floor_strike"
    pat = re.compile(r"\$\s?([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]{4,}(?:\.[0-9]+)?)")
    for key in ("yes_sub_title", "no_sub_title", "subtitle", "title", "rules_primary"):
        hit = pat.search(str(m.get(key) or ""))
        if hit:
            return float(hit.group(1).replace(",", "")), key
    return None, None


def parse_market(m):
    close = int(round(iso_ts(m["close_time"])))
    K, src = market_target(m)
    return {"ticker": m["ticker"], "open": close - 900, "close": close, "K": K, "src": src,
            "result": (m.get("result") or "").lower(), "exp": to_float(m.get("expiration_value"))}


def current_market(now):
    d = get_json(f"{CONFIG['KALSHI']}/markets", {"series_ticker": CONFIG["SERIES"], "status": "open",
                                                  "limit": 50}, timeout=8, tries=2)
    best = None
    for m in d.get("markets", []):
        c = iso_ts(m["close_time"])
        if c - 900 <= now < c and (best is None or c < iso_ts(best["close_time"])):
            best = m
    return best


def kalshi_settled_markets(min_ts):
    out, cursor = [], None
    while True:
        params = {"series_ticker": CONFIG["SERIES"], "status": "settled", "limit": 1000,
                  "min_settled_ts": int(min_ts)}
        if cursor:
            params["cursor"] = cursor
        d = get_json(f"{CONFIG['KALSHI']}/markets", params)
        batch = d.get("markets", [])
        out += batch
        cursor = d.get("cursor")
        if not cursor or not batch:
            return out


def kalshi_quotes(ticker, start_ts, end_ts):
    params = {"start_ts": int(start_ts), "end_ts": int(end_ts), "period_interval": 1}
    path = f"/series/{CONFIG['SERIES']}/markets/{ticker}/candlesticks"
    try:
        d = get_json(CONFIG["KALSHI"] + path, params)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        d = get_json(f"{CONFIG['KALSHI']}/historical/markets/{ticker}/candlesticks", params)
    out = []
    for c in d.get("candlesticks", []):
        yb = price_field(c.get("yes_bid") or {}, "close")
        ya = price_field(c.get("yes_ask") or {}, "close")
        out.append((int(c["end_period_ts"]), yb, ya))
    return sorted(out)


def quote_at(qs, t):
    best = None
    for ts, yb, ya in qs:
        if ts > t:
            break
        if yb is not None and ya is not None and 0 < yb <= ya < 1:
            best = (yb, ya)
    return best


# ----------------------------------------------------------------------------
# Backtest 2: real settled contracts at their real prices
# ----------------------------------------------------------------------------


def best_side(p, yb, ya):
    """Return (side, prob_of_side, ask_of_side, edge_after_costs)."""
    cands = [("yes", p, ya), ("no", 1 - p, 1 - yb)]
    side, ps, ask = max(cands, key=lambda c: c[1] - c[2])
    return side, ps, ask, ps - (ask + CONFIG["SLIPPAGE"]) - CONFIG["FEE"]


def in_range(tau):
    return CONFIG["MIN_TAU"] <= tau <= CONFIG["MAX_TAU"]


def sane(s):
    return s["q"] is None or abs(s["p"] - (s["q"][0] + s["q"][1]) / 2) <= CONFIG["SANITY"]


def summarize(pnl, fills, wins, said, missed):
    n = len(pnl)
    if n == 0:
        return {"n": 0, "missed": missed}
    se, t = tstat(pnl)
    return {"n": n, "missed": missed, "win": wins / n, "fill": float(np.mean(fills)),
            "said": float(np.mean(said)), "avg": float(np.mean(pnl)), "se": se, "t": t,
            "total": float(np.sum(pnl))}


def simulate(markets, th, delayed):
    """Mispricing alerts: first alert per window with edge >= th."""
    pnl, fills, wins, said, missed = [], [], 0, [], 0
    for mk in markets:
        for s in mk["samples"]:
            if not in_range(s["tau"]) or s["q"] is None or not sane(s):
                continue
            yb, ya = s["q"]
            side, ps, ask, edge = best_side(s["p"], yb, ya)
            if edge < th:
                continue
            maxp = ps - CONFIG["FEE"] - th
            fill = ask + CONFIG["SLIPPAGE"]
            if delayed:  # you see the push, open the app, order ~60 s later at a limit of maxp
                if s["qn"] is None:
                    missed += 1
                    break
                yb2, ya2 = s["qn"]
                fill = (ya2 if side == "yes" else 1 - yb2) + CONFIG["SLIPPAGE"]
                if fill > maxp + 1e-9:
                    missed += 1
                    break
            win = mk["result"] == side
            wins += win
            said.append(ps)
            pnl.append((1.0 if win else 0.0) - fill - CONFIG["FEE"])
            fills.append(fill)
            break
    return summarize(pnl, fills, wins, said, missed)


def simulate_lean(markets, th, delayed):
    """Leaning alerts: buy the leading side the first time it reaches th, at whatever it costs."""
    pnl, fills, wins, said, missed = [], [], 0, [], 0
    for mk in markets:
        for s in mk["samples"]:
            if not in_range(s["tau"]) or not sane(s):
                continue
            pl = max(s["p"], 1 - s["p"])
            if pl < th:
                continue
            side = "yes" if s["p"] >= 0.5 else "no"
            q = s["qn"] if delayed else s["q"]
            if q is None:
                missed += 1
                break
            fill = (q[1] if side == "yes" else 1 - q[0]) + CONFIG["SLIPPAGE"]
            win = mk["result"] == side
            wins += win
            said.append(pl)
            pnl.append((1.0 if win else 0.0) - fill - CONFIG["FEE"])
            fills.append(fill)
            break
    return summarize(pnl, fills, wins, said, missed)


def blend_edge(s, side, at="q"):
    """Blend's edge for buying `side` at this snapshot's price, after costs (None if no blend)."""
    if s.get("p_mix") is None or s.get(at) is None:
        return None
    ps = s["p_mix"] if side == "yes" else 1 - s["p_mix"]
    yb, ya = s[at]
    return ps - ((ya if side == "yes" else 1 - yb) + CONFIG["SLIPPAGE"]) - CONFIG["FEE"]


def simulate_trade(markets, prob_th, edge_th, delayed=True, pkey="p", tiers=False):
    """Buy alerts: the side BTC is on, at least prob_th sure, and its odds beat the price by edge_th after
    costs. A BUY - PENDING heads-up comes first; the BUY alert only goes out later if the same side
    still qualifies (live: 30 s, replay: re-checked at the next minute because quotes are one-minute). Realistic fill: you order ~60 s after the BUY alert and only if the price is still <= its max."""
    pnl, fills, wins, said, missed = [], [], 0, [], 0
    tier_of, tier_missed = [], []  # STRONG = the blend also sees value at the alert price

    def qualifies(s):
        if s["q"] is None or s.get(pkey) is None or not sane(s):
            return None
        pv = s[pkey]
        pl = max(pv, 1 - pv)
        side = "yes" if pv >= 0.5 else "no"
        yb, ya = s["q"]
        ask = ya if side == "yes" else 1 - yb
        if pl < prob_th or pl - (ask + CONFIG["SLIPPAGE"]) - CONFIG["FEE"] < edge_th:
            return None
        return side, pl

    for mk in markets:
        sm = mk["samples"]
        for j, s in enumerate(sm):
            if not (CONFIG["MIN_TAU"] + REPLAY_LEAD <= s["tau"] <= CONFIG["MAX_TAU"] + REPLAY_LEAD):
                continue
            c1 = qualifies(s)
            if c1 is None or j + 1 >= len(sm):
                continue
            s2 = sm[j + 1]
            c2 = qualifies(s2) if in_range(s2["tau"]) else None
            if c2 is None or c2[0] != c1[0]:
                continue  # heads-up was cancelled, nothing to buy
            side, pl = c2
            be = blend_edge(s2, side)
            tier = None if be is None else ("strong" if be >= 0 else "pricey")
            maxp = pl - CONFIG["FEE"] - edge_th
            yb, ya = s2["q"]
            fill = (ya if side == "yes" else 1 - yb) + CONFIG["SLIPPAGE"]
            if delayed:
                if s2["qn"] is None:
                    missed += 1
                    tier_missed.append(tier)
                    break
                fill = (s2["qn"][1] if side == "yes" else 1 - s2["qn"][0]) + CONFIG["SLIPPAGE"]
                if fill > maxp + 1e-9:
                    missed += 1
                    tier_missed.append(tier)
                    break
            win = mk["result"] == side
            wins += win
            said.append(pl)
            pnl.append((1.0 if win else 0.0) - fill - CONFIG["FEE"])
            fills.append(fill)
            tier_of.append(tier)
            break
    out = summarize(pnl, fills, wins, said, missed)
    if tiers:
        out["tiers"] = {}
        for tk in ("strong", "pricey"):
            ix = [i for i, t in enumerate(tier_of) if t == tk]
            out["tiers"][tk] = summarize([pnl[i] for i in ix], [fills[i] for i in ix],
                                         sum(1 for i in ix if pnl[i] > 0), [said[i] for i in ix],
                                         sum(1 for t in tier_missed if t == tk))
    return out


def trade_verdict(r, days):
    if r["n"] < 30:
        return f"only {r['n']} buy signals in {days} days at your settings - too few to judge"
    tail = ("promising, start small" if r["avg"] > 0 and r["t"] >= 2 else
            "slight edge, not proven yet" if r["avg"] > 0 else "no edge at these settings")
    return f"{r['avg'] * 100:+.1f}c/contract over {r['n']} trades, won {r['win']:.0%} - {tail}"


def edge_backtest(days=7, now=None, candles_fn=None, pause=0.08, max_markets=None):
    now = now or time.time()
    candles_fn = candles_fn or coinbase_candles
    model = load_model()
    print("Listing settled contracts...")
    raw = kalshi_settled_markets(now - days * 86400)
    mkts = []
    for m in raw:
        try:
            d = parse_market(m)
        except (KeyError, ValueError):
            continue
        if d["result"] in ("yes", "no") and d["K"] and d["close"] % 900 == 0 and d["close"] <= now:
            mkts.append(d)
    mkts.sort(key=lambda d: d["open"])
    if max_markets:
        mkts = mkts[-int(max_markets):]
    if len(mkts) < 20:
        md = f"# BTC15 edge test\n\nOnly {len(mkts)} usable settled contracts found (of {len(raw)} listed). " \
             "Not enough to judge. Try more days, or check that the series ticker is still KXBTC15M."
        publish_report("edge", md)
        return {"report": md, "verdict": "insufficient data"}
    print(f"{len(mkts)} contracts. Downloading Coinbase candles (plus warm-up)...")
    cs = candles_fn(mkts[0]["open"] - WARM_DAYS * 86400, mkts[-1]["close"] + 60)
    F = Feats(cs)
    sig_all = F.sig(model["blend"])

    keep, dropped, drifts = [], 0, []
    for d in mkts:
        i_o, i_c = cs.i_end(d["open"]), cs.i_end(d["close"])
        if i_o < WARM_MIN or i_c >= cs.n:
            continue
        kp = cs.ohlc4[i_o]
        if abs(d["K"] / kp - 1) > 0.01:
            dropped += 1
            continue
        d["basis"], d["i_o"] = d["K"] - kp, i_o
        if d["exp"]:
            drifts.append((d["exp"] - cs.ohlc4[i_c]) - d["basis"])
        keep.append(d)
    if drifts:
        dr = np.array(drifts)
        basis_sd = max(1.0, float(1.4826 * np.median(np.abs(dr - np.median(dr)))))
    else:
        basis_sd = CONFIG["BASIS_SD"]

    print(f"Downloading 1-min contract prices for {len(keep)} contracts...")
    for k, d in enumerate(keep):
        try:
            d["q"] = kalshi_quotes(d["ticker"], d["open"] - 60, d["close"])
        except Exception as e:
            print("  quotes failed", d["ticker"], e)
            d["q"] = []
        if pause:
            time.sleep(pause)
        if (k + 1) % 100 == 0:
            print(f"  {k + 1}/{len(keep)}")

    allp, ally, allm = [], [], []
    for d in keep:
        d["samples"] = []
        y = 1.0 if d["result"] == "yes" else 0.0
        wta = {k: float(v[0]) for k, v in F.window_ta([d["open"]], [d["i_o"]]).items()}
        for m in MINUTES:
            t, i, tau = d["open"] + 60 * int(m), d["i_o"] + int(m), 900 - 60 * int(m)
            sg = sig_all[i]
            z = float(fair_z(cs.c[i] + d["basis"], d["K"], sg, tau, basis_sd))
            tr = trend_feats(F.trend(i), sg, F.s1d[i], F.s1w[i])
            tr.update(wta)
            tr["ta_ema"] = float(ema_feat(F.e_fast[i], F.e_slow[i], cs.c[i], sg))
            tr.update({k: float(F.mta[k][i]) for k in MP_KEYS})
            p = float(model_prob(model, z, tr))
            q, qn = quote_at(d["q"], t), quote_at(d["q"], t + 60)
            d["samples"].append({"tau": tau, "p": p, "p_raw": p, "q": q, "qn": qn,
                                 "mid": (q[0] + q[1]) / 2 if q else None, "day": int(d["open"] // 86400)})
            if q:
                allp.append(p)
                ally.append(y)
                allm.append((q[0] + q[1]) / 2)

    # ---- model + market blend: does mixing in the contract's own price make the odds more accurate?
    rng_lo, rng_hi = CONFIG["MIN_TAU"], CONFIG["MAX_TAU"] + REPLAY_LEAD  # where alerts (and their heads-up) happen
    pts = [(d, s) for d in keep for s in d["samples"] if s["q"] is not None]
    fit_pts = [(d, s) for d, s in pts if rng_lo <= s["tau"] <= rng_hi]
    n_days = len({s["day"] for _, s in fit_pts})
    old_w = model.get("mkt_w")
    trade_raw = simulate_trade(keep, CONFIG["MIN_PROB"], CONFIG["MIN_EDGE"])
    mix = {"days": n_days, "adopted": False, "refit": n_days >= MIX_MIN_DAYS, "w": None, "old_w": old_w,
           "trade_raw": trade_raw}
    if mix["refit"]:
        y_f = np.array([1.0 if d["result"] == "yes" else 0.0 for d, _ in fit_pts])
        p_f = np.array([s["p_raw"] for _, s in fit_pts])
        m_f = np.array([s["mid"] for _, s in fit_pts])
        day_f = np.array([s["day"] for _, s in fit_pts])
        w_all, oos_f, w_day = fit_market_mix(p_f, m_f, y_f, day_f)
        dd = []
        for dy in np.unique(day_f):
            sel = day_f == dy
            dd.append(logloss(p_f[sel], y_f[sel]) - logloss(oos_f[sel], y_f[sel]))
        dd = np.array(dd)
        t_mix = tstat(dd)[1]
        mix.update({"w": w_all, "ll_model": logloss(p_f, y_f), "ll_market": logloss(np.clip(m_f, 0.02, 0.98), y_f),
                    "ll_mix": logloss(oos_f, y_f), "better_days": int((dd > 0).sum()), "n_test_days": len(dd),
                    "t": t_mix, "n": len(p_f)})
        mix["adopted"] = bool(w_all < 1.0 and dd.mean() > 0 and t_mix >= 2.0)
        if mix["adopted"]:
            for d, s in pts:  # every snapshot gets the weight fitted without its own day
                s["p_mix"] = float(market_mix(s["p_raw"], s["mid"], w_day.get(s["day"], w_all)))
            model["mkt_w"] = w_all
        else:
            model["mkt_w"] = None
    elif old_w is not None:
        for d, s in pts:
            s["p_mix"] = float(market_mix(s["p_raw"], s["mid"], old_w))
    mix["has_mix"] = any(s.get("p_mix") is not None for _, s in pts)
    mix["mode"] = CONFIG["MARKET_BLEND"] if mix["has_mix"] else "off"
    if mix["has_mix"]:
        mix["trade_raw"] = simulate_trade(keep, CONFIG["MIN_PROB"], CONFIG["MIN_EDGE"], tiers=True)
        mix["trade_mix"] = simulate_trade(keep, CONFIG["MIN_PROB"], CONFIG["MIN_EDGE"], pkey="p_mix")
        if mix["mode"] == "strict":
            for d, s in pts:
                if s.get("p_mix") is not None:
                    s["p"] = s["p_mix"]
    else:
        mix["trade_mix"] = {"n": 0, "missed": 0}

    if model.get("type") != "raw" and os.path.exists(MODEL_PATH):
        model["basis_sd"] = round(basis_sd, 2)
        with open(MODEL_PATH, "w") as f:
            json.dump(model, f, indent=2)

    def cents(x):
        return f"{x * 100:+.2f}c"

    L = ["# BTC15 edge test vs real contract prices", "",
         f"{len(keep)} settled KXBTC15M contracts over the last {days} days "
         f"({dropped} dropped for target mismatch). Model: {model.get('type')}. Alert range: {range_label()}. "
         f"Costs assumed: {CONFIG['FEE'] * 100:.0f}c fee + {CONFIG['SLIPPAGE'] * 100:.0f}c Robinhood markup per contract.", "",
         f"Coinbase-vs-index gap moved by about ${basis_sd:.1f} within a window (used as extra uncertainty).", ""]
    if allp:
        llm, llk = logloss(allp, ally), logloss(np.clip(allm, 0.01, 0.99), ally)
        L += ["## Is the model sharper than the market?", "",
              f"On {len(allp):,} minute-by-minute snapshots: model log loss **{llm:.4f}**, "
              f"market (mid price) **{llk:.4f}**. Lower is better.",
              "If the market's number is lower, it already knows more than this model.", ""]

    def trade_cells(r):
        return (f"{r['n']} | {r['said']:.1%} | {r['win']:.1%} | {r['fill'] * 100:.1f}c | {cents(r['avg'])} | "
                f"{r['t']:+.2f} | {r['missed']}") if r["n"] else f"0 | - | - | - | - | - | {r['missed']}"

    L += ["## Model + market blend", ""]
    if mix["refit"]:
        L += [f"The model's odds were mixed with the contract's own price (mid of bid and ask), with the weight "
              f"picked from the data. Each day was scored with a weight fitted on the other {mix['n_test_days'] - 1} "
              f"days, so the test is out-of-sample. Snapshots used: {mix['n']:,} in your alert range.", "",
              "| Odds from | Log loss (lower = better) |", "|---|---|",
              f"| Model only | {mix['ll_model']:.4f} |", f"| Market price only | {mix['ll_market']:.4f} |",
              f"| Blend: {mix['w']:.0%} model, {1 - mix['w']:.0%} market | {mix['ll_mix']:.4f} |", "",
              f"The blend beat the model alone on {mix['better_days']} of {mix['n_test_days']} days (t={mix['t']:+.1f}).", ""]
        if mix["adopted"] and mix["mode"] == "strict":
            L += [f"**Adopted, strict mode.** Live alerts fire only when {mix['w']:.0%} model + {1 - mix['w']:.0%} market "
                  "sees an edge. Every table below uses the blended odds (out-of-sample).", ""]
        elif mix["adopted"]:
            L += [f"**Adopted, info mode.** Your alerts still fire on the model's rule (same number as before). Each "
                  f"one also shows the blend ({mix['w']:.0%} model + {1 - mix['w']:.0%} market) and is tagged STRONG "
                  "when the blend agrees the price is worth it after costs. Tables below use the model's rule.", ""]
        else:
            L += ["**Not adopted:** the blend didn't clearly beat the model (needs a better log loss and t of 2+). "
                  "Live alerts use the model's odds alone.", ""]
    else:
        L += [f"Only {mix['days']} day(s) of data: need {MIX_MIN_DAYS}+ to refit the blend. "
              + (f"Keeping the saved weight ({mix['old_w']:.0%} model); tables below use it." if mix["old_w"] is not None
                 else "No saved blend; tables use the model's odds alone."), ""]
    L += [f"Your buy alerts ({CONFIG['MIN_PROB']:.0%} sure, {CONFIG['MIN_EDGE'] * 100:.0f}c edge), realistic fills:", "",
          "| Alerts | Trades | Odds said | Won | Avg paid | Avg P&L | t-stat | Missed |", "|---|---|---|---|---|---|---|---|",
          "| Model's rule (info mode) | " + trade_cells(mix["trade_raw"]) + " |"]
    if mix["has_mix"]:
        tz_ = mix["trade_raw"].get("tiers", {})
        L += ["| ...tagged STRONG (blend agrees) | " + trade_cells(tz_.get("strong", {"n": 0, "missed": 0})) + " |",
              "| ...not tagged (blend says pricey) | " + trade_cells(tz_.get("pricey", {"n": 0, "missed": 0})) + " |",
              "| Blend's rule only (strict mode) | " + trade_cells(mix["trade_mix"]) + " |", "",
              "If STRONG alerts keep doing clearly better than untagged ones over several runs, favor them "
              "(or size them a little bigger). Untagged alerts are the ones the market price disagrees with."]
    L.append("")

    # the buy alerts you actually get
    trade = {}
    probs = sorted({0.60, 0.70, 0.75, 0.80, 0.85, round(CONFIG["MIN_PROB"], 2)})
    edges = sorted({0.02, 0.04, 0.06, round(CONFIG["MIN_EDGE"], 2)})
    L += ["## Your buy alerts (side BTC is on, odds beat the price)", "",
          f"Realistic: you order ~60 s after the push, only if the price is still at or under the alert's max. "
          f"Your settings: {CONFIG['MIN_PROB']:.0%} sure, {CONFIG['MIN_EDGE'] * 100:.0f}c edge.", "",
          "| Sure at least | Edge at least | Trades | Model said | Won | Avg paid | Avg P&L | t-stat | Missed |",
          "|---|---|---|---|---|---|---|---|---|"]
    for pth in probs:
        for eth in edges:
            r = simulate_trade(keep, pth, eth)
            trade[(pth, eth)] = r
            mark = " **(yours)**" if (pth, eth) == (round(CONFIG["MIN_PROB"], 2), round(CONFIG["MIN_EDGE"], 2)) else ""
            if r["n"]:
                L.append(f"| {pth:.0%}{mark} | {eth * 100:.0f}c | {r['n']} | {r['said']:.1%} | {r['win']:.1%} | "
                         f"{r['fill'] * 100:.1f}c | {cents(r['avg'])} | {r['t']:+.2f} | {r['missed']} |")
            else:
                L.append(f"| {pth:.0%}{mark} | {eth * 100:.0f}c | 0 | - | - | - | - | - | {r['missed']} |")
    L += ["", "Picking the best-looking row from this table is how people fool themselves: one week is a small "
          "sample. Change settings only if a row looks good for several weeks in a row.", ""]

    # same buy rule, other alert ranges and times of day (your settings are not changed)
    def in_window(lo_min, hi_min, fn):
        saved_r = CONFIG["MIN_TAU"], CONFIG["MAX_TAU"]
        CONFIG["MIN_TAU"], CONFIG["MAX_TAU"] = lo_min * 60, hi_min * 60
        try:
            return fn()
        finally:
            CONFIG["MIN_TAU"], CONFIG["MAX_TAU"] = saved_r

    def row_cells(r, rl):
        main = (f"{r['n']} | {r['win']:.0%} | {r['said']:.0%} | {r['fill'] * 100:.0f}c | {cents(r['avg'])} | "
                f"{r['t']:+.1f} | {r['missed']}") if r["n"] else f"0 | - | - | - | - | - | {r['missed']}"
        return main + (f" | {rl['n']} / {cents(rl['avg'])} |" if rl["n"] else " | 0 / - |")

    mp_, me_ = CONFIG["MIN_PROB"], CONFIG["MIN_EDGE"]
    mine = (int(round(CONFIG["MIN_TAU"] / 60)), int(round(CONFIG["MAX_TAU"] / 60)))
    windows = [(10, 14), (8, 12), (6, 10), (4, 10), (4, 8), (2, 6)]
    if mine not in windows:
        windows.append(mine)
    head = "| Trades | Won | Model said | Avg paid | Avg P&L | t | Missed | Any price: trades / P&L |"
    L += ["## Which minutes-left range works best?", "",
          f"Your buy rule ({mp_:.0%} sure, {me_ * 100:.0f}c edge) tried with other alert ranges. 'Any price' buys the "
          f"leading side at {mp_:.0%}+ whatever it costs: many more trades, so it shows where the market's prices are "
          "fairest (closer to zero = fairer, more negative = the market charges more for that time).", "",
          "| Minutes left " + head, "|---|---|---|---|---|---|---|---|---|"]
    by_range = {}
    for lo_m, hi_m in windows:
        r = in_window(lo_m, hi_m, lambda: simulate_trade(keep, mp_, me_))
        rl = in_window(lo_m, hi_m, lambda: simulate_lean(keep, mp_, True))
        by_range[(lo_m, hi_m)] = (r, rl)
        L.append(f"| {hi_m} to {lo_m}{' **(yours)**' if (lo_m, hi_m) == mine else ''} | " + row_cells(r, rl))
    blocks = [(0, 6, "Midnight-6 AM"), (6, 12, "6 AM-noon"), (12, 18, "Noon-6 PM"), (18, 24, "6 PM-midnight")]
    L += ["", f"## Time of day (Pacific), your range ({range_label()})", "",
          "| Contracts opening " + head, "|---|---|---|---|---|---|---|---|---|"]
    by_block = {}
    for h0, h1, lab in blocks:
        sub = [d for d in keep if h0 <= datetime.fromtimestamp(d["open"], PT).hour < h1]
        r, rl = simulate_trade(sub, mp_, me_), simulate_lean(sub, mp_, True)
        by_block[lab] = (r, rl)
        L.append(f"| {lab} | " + row_cells(r, rl))
    L += ["", "With a week of data most rows hold a few dozen trades or fewer, so gaps of several cents are usually "
          "luck. For a fair comparison run the replay with 30 in Days, and only change your range or hours if the "
          "same row comes out ahead across several runs.", ""]

    # leaning alerts at real prices
    lean = {}
    trade["by_range"], trade["by_block"] = by_range, by_block
    L += ["## Baseline: buying the side BTC is on at any price", "",
          "Buy the side BTC is on the first time it reaches the threshold, ~60 s after the push, at whatever "
          "the contract costs then.", "",
          "| Alert at | Trades | Model said | Won | Avg paid | Avg P&L | t-stat |", "|---|---|---|---|---|---|---|"]
    for th in lean_thresholds():
        r = simulate_lean(keep, th, True)
        lean[th] = r
        if r["n"]:
            L.append(f"| {th:.0%} | {r['n']} | {r['said']:.1%} | {r['win']:.1%} | {r['fill'] * 100:.1f}c | "
                     f"{cents(r['avg'])} | {r['t']:+.2f} |")
        else:
            L.append(f"| {th:.0%} | 0 | - | - | - | - | - |")
    L.append("")

    # mispricing alerts
    results = {}
    ths = sorted({0.02, 0.04, 0.06, 0.08, 0.10, round(CONFIG["MIN_EDGE"], 2)})
    for label, delayed in (("Mispricing alerts, instant fill at the alert price", False),
                           ("Mispricing alerts, realistic: you order ~60 s after the push, limit at the alert's max price",
                            True)):
        L += [f"## {label}", "", "| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |",
              "|---|---|---|---|---|---|---|"]
        for th in ths:
            r = simulate(keep, th, delayed)
            results[(th, delayed)] = r
            if r["n"]:
                L.append(f"| {th * 100:.0f}c | {r['n']} | {r['win']:.1%} | {r['fill'] * 100:.1f}c | "
                         f"{cents(r['avg'])} | {r['t']:+.2f} | {r['missed']} |")
            else:
                L.append(f"| {th * 100:.0f}c | 0 | - | - | - | - | {r['missed']} |")
        L.append("")

    r = results[(round(CONFIG["MIN_EDGE"], 2), True)]
    if r["n"] < 30:
        verdict = f"Too few signals ({r['n']}) at your {CONFIG['MIN_EDGE'] * 100:.0f}c setting to judge. Run 7day_market_replay with more days."
    elif r["avg"] > 0 and r["t"] >= 2:
        verdict = (f"Promising: {r['avg'] * 100:+.1f}c/contract over {r['n']} realistic trades (t={r['t']:.1f}). "
                   "Paper-trade the live alerts for 2+ weeks before risking money.")
    elif r["avg"] > 0:
        verdict = (f"Not proven: {r['avg'] * 100:+.1f}c/contract over {r['n']} trades but t={r['t']:.1f} "
                   "(could easily be luck). Paper-trade only.")
    else:
        verdict = (f"No edge after costs: {r['avg'] * 100:+.1f}c/contract over {r['n']} realistic trades. "
                   "Don't trade these alerts with real money.")
    tv = trade_verdict(trade[(round(CONFIG["MIN_PROB"], 2), round(CONFIG["MIN_EDGE"], 2))], days)
    lr = lean.get(round(CONFIG["MIN_PROB"], 2), {"n": 0})
    if lr["n"]:
        lean_line = (f"Leaning alerts at {CONFIG['MIN_PROB']:.0%}+: {lr['n']} trades, won {lr['win']:.0%}, "
                     f"paid {lr['fill'] * 100:.0f}c avg, P&L {lr['avg'] * 100:+.1f}c/contract (t={lr['t']:.1f}).")
    else:
        lean_line = f"Leaning alerts at {CONFIG['MIN_PROB']:.0%}+: no trades in this period."
    L += ["## Verdict", "", f"**Your buy alerts:** {tv}", "",
          f"**Mispricing alerts (either side) at {CONFIG['MIN_EDGE'] * 100:.0f}c:** {verdict}", "",
          f"**{lean_line}**", "",
          "A t-stat under about 2 means the result is within normal luck. Past windows are not a promise about future ones."]
    md = "\n".join(L)
    publish_report("edge", md)
    mix_note = ((f" Market blend on ({mix['w']:.0%} model), "
                 + ("strict." if mix["mode"] == "strict" else "shown on alerts.")) if mix["adopted"] else
                " Market blend off." if mix["refit"] else "")
    ntfy(None, f"BTC15 7-day replay: {tv}{mix_note}", priority=3)
    return {"report": md, "verdict": verdict, "results": results, "lean": lean, "trade": trade,
            "basis_sd": basis_sd, "mix": mix}


# ----------------------------------------------------------------------------
# Live alert sessions
# ----------------------------------------------------------------------------

ALERT_COLS = ["time_utc", "mode", "ticker", "side", "model_p", "ask", "max_price", "edge", "tau_s",
              "spot_adj", "target", "target_src", "window_pt", "trend_1m", "blend_p", "blend_edge", "result", "pnl"]
POLL_COLS = (["time_utc", "ticker", "tau_s", "spot", "src", "target", "target_src", "basis", "sigma_1m", "z", "p_yes",
              "p_price_only", "p_model", "p_blend"]
             + TREND_KEYS + CHART_KEYS + ["yes_bid", "yes_ask", "no_ask", "note"])


def append_csv(path, cols, row):
    if os.path.exists(path):
        with open(path, newline="") as f:
            head = next(csv.reader(f), None)
        if head is not None and head != cols and set(head) <= set(cols):
            # older format with fewer columns: upgrade in place, keeping every row (new columns left blank)
            with open(path, newline="") as f:
                old_rows = list(csv.DictReader(f))
            with open(path, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=cols)
                w.writeheader()
                for r in old_rows:
                    w.writerow({k: r.get(k, "") for k in cols})
        elif head != cols:  # unrelated format: keep it under another name and start fresh
            os.replace(path, path[:-4] + f"-old-{int(time.time())}.csv")
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in cols})


def trend_vs_side(state, side):
    """Did the 1-min trendline break point the same way as the alert? agrees / against / none."""
    v = float(state or 0.0) * (1 if side == "yes" else -1)
    return "agrees" if v > 0 else "against" if v < 0 else "none"


def log_alert(now, mode, d, side, ps, ask, maxp, edge, tau, S, K, ksrc, trend_1m="", blend_p=None, blend_edge=None):
    append_csv(os.path.join(LOG_DIR, "alerts.csv"), ALERT_COLS, {
        "time_utc": iso(now), "mode": mode, "ticker": d["ticker"], "side": side, "model_p": f"{ps:.4f}",
        "ask": "" if ask is None else f"{ask:.4f}", "max_price": f"{maxp:.2f}",
        "edge": "" if edge is None else f"{edge:.4f}", "tau_s": int(tau), "spot_adj": f"{S:.2f}",
        "target": f"{K:.2f}", "target_src": ksrc, "window_pt": pt_label(d["open"], d["close"]),
        "trend_1m": trend_1m, "blend_p": f"{blend_p:.4f}" if blend_p is not None else "",
        "blend_edge": f"{blend_edge:.4f}" if blend_edge is not None else ""})


def live(minutes=120, mode="edge", clock=time.time, sleep=time.sleep):
    minutes = min(float(minutes), 350.0)
    cfg = CONFIG
    model = load_model()
    basis_sd = model.get("basis_sd") or cfg["BASIS_SD"]
    os.makedirs(LOG_DIR, exist_ok=True)
    t_end = clock() + minutes * 60
    cs, cs_at, hourly, hr_at, bars15, b15_at, daily, d_at = None, -1e18, None, -1e18, None, -1e18, None, -1e18
    seen, n_alerts, errs, last_min = {}, 0, 0, None
    uncal = " (model not calibrated - run backtest)" if model.get("type") == "raw" else ""
    if model.get("mkt_w") is not None and CONFIG["MARKET_BLEND"] in ("info", "strict"):
        mw_ = float(model["mkt_w"])
        uncal += (f", odds {mw_:.0%} model + {1 - mw_:.0%} market (strict)" if CONFIG["MARKET_BLEND"] == "strict"
                  else f", blend shown ({mw_:.0%} model + {1 - mw_:.0%} market)")
    ntfy(None, f"BTC15 on for {int(minutes)} min, {range_label()}{uncal}", priority=2)
    while clock() < t_end:
        now = clock()
        try:
            if cs is None or now - cs_at >= 30:
                cs, cs_at = recent_candles(now), now
            if hourly is None or now - hr_at >= 600:
                hourly, hr_at = recent_hourly(now), now
            if bars15 is None or now - b15_at >= 60:
                bars15, b15_at = recent_bars(now, 900), now
            if now - d_at >= 6 * 3600:
                d_at = now
                try:
                    daily = cross_info(recent_bars(now, 86400)[3])
                except Exception:
                    daily = None
            mkt = current_market(now)
            if mkt is None:
                sleep(cfg["POLL"])
                continue
            d = parse_market(mkt)
            st = seen.setdefault(d["ticker"], {"alerted": False, "ticks": []})
            spot, src = spot_price(now)
            tau = d["close"] - now
            sig, s1d, s1w, r = live_feats(now, spot, cs, hourly, model["blend"])
            tr = trend_feats(r, sig, s1d, s1w)
            ta = live_ta(d["open"], cs, bars15, hourly, sig)
            tr.update({k: ta[k] for k in CHART_KEYS})
            i_o = cs.i_end(d["open"])
            kp = float(cs.ohlc4[i_o]) if 0 <= i_o < cs.n else None
            K, ksrc, bsd = d["K"], d["src"], basis_sd
            if K is not None and kp is not None and abs(K / kp - 1) > 0.01:
                K = None  # implausible target text; fall back to estimate
            if K is None:
                if kp is None:
                    sleep(cfg["POLL"])
                    continue
                K, ksrc, basis, bsd = kp, "estimated", 0.0, 2 * basis_sd
            else:
                basis = K - kp if kp is not None else 0.0
            S = spot + basis
            if tau <= 60:
                st["ticks"].append(S)
            obs = float(np.mean(st["ticks"])) if (tau <= 60 and st["ticks"]) else None
            z = float(fair_z(S, K, sig, tau, bsd, obs_avg=obs))
            bd = odds_breakdown(model, z, tr)
            p = p_model = float(bd[0])
            yb, ya, na = price_field(mkt, "yes_bid"), price_field(mkt, "yes_ask"), price_field(mkt, "no_ask")
            valid = yb is not None and ya is not None and 0 < yb <= ya < 1
            p_mix = None
            if valid and model.get("mkt_w") is not None and cfg["MARKET_BLEND"] in ("info", "strict"):
                p_mix = float(market_mix(p_model, (yb + ya) / 2, float(model["mkt_w"])))  # model + market blend
                if cfg["MARKET_BLEND"] == "strict":
                    p = p_mix
            note = ""
            cand = None
            if not st["alerted"] and valid and tau > 0:
                if abs(p_model - (ya + yb) / 2) > cfg["SANITY"]:
                    note = "sanity_skip"
                elif mode == "lean":
                    pl = max(p, 1 - p)
                    side = "yes" if p >= 0.5 else "no"
                    ask = ya if side == "yes" else (na if na is not None and 0 < na < 1 else 1 - yb)
                    edge = pl - (ask + cfg["SLIPPAGE"]) - cfg["FEE"]
                    if pl >= cfg["MIN_PROB"] and edge >= cfg["MIN_EDGE"]:
                        cand = (side, pl, ask, edge)
                else:
                    side, ps, ask, edge = best_side(p, yb, ya)
                    if side == "no" and na is not None and 0 < na < 1:
                        ask = na
                        edge = ps - (ask + cfg["SLIPPAGE"]) - cfg["FEE"]
                    if edge >= cfg["MIN_EDGE"]:
                        cand = (side, ps, ask, edge)
            bl_side = bl_edge = None
            if cand is not None:
                maxp = math.floor((cand[1] - cfg["FEE"] - cfg["MIN_EDGE"]) * 100) / 100
                if p_mix is not None:
                    bl_side = p_mix if cand[0] == "yes" else 1 - p_mix
                    bl_edge = bl_side - (cand[2] + cfg["SLIPPAGE"]) - cfg["FEE"]
            strong = bl_edge is not None and bl_edge >= 0
            show_bl = bl_side if cfg["MARKET_BLEND"] == "info" else None
            pend = st.get("pending")
            if not st["alerted"] and pend is None:
                # heads-up first: only when the real alert still fits inside the range a minute later
                if cand is not None and cfg["MIN_TAU"] + PENDING_LEAD + cfg["POLL"] <= tau <= cfg["MAX_TAU"] + PENDING_LEAD:
                    send_pending(d, cand[0], cand[1], ksrc, model, blend=show_bl)
                    st["pending"] = {"t": now, "side": cand[0]}
                    note = "PENDING"
            elif not st["alerted"] and pend is not None and now - pend["t"] >= PENDING_LEAD:
                st["pending"] = None
                if cand is not None and cand[0] == pend["side"] and in_range(tau):
                    send_buy(d, cand[0], cand[1], maxp, ksrc, model, blend=show_bl, strong=strong)
                    log_alert(now, mode if mode == "lean" else "live", d, cand[0], cand[1], cand[2], maxp,
                              cand[3], tau, S, K, ksrc, trend_vs_side(tr.get("mp_trend"), cand[0]),
                              blend_p=bl_side, blend_edge=bl_edge)
                    st["alerted"], note = True, "ALERT"
                    n_alerts += 1
                else:
                    send_pending_cancel(d)
                    note = "PENDING_CANCELED"
            this_min = int(now // 60)
            if this_min != last_min or note:
                last_min = this_min
                day = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")
                append_csv(os.path.join(LOG_DIR, f"polls-{day}.csv"), POLL_COLS, {
                    "time_utc": iso(now), "ticker": d["ticker"], "tau_s": int(tau), "spot": f"{spot:.2f}",
                    "src": src, "target": f"{K:.2f}", "target_src": ksrc, "basis": f"{basis:.2f}",
                    "sigma_1m": f"{sig:.6f}", "z": f"{z:.3f}", "p_yes": f"{p:.4f}",
                    "p_price_only": f"{float(bd[1]):.4f}", "p_model": f"{p_model:.4f}",
                    "p_blend": f"{p_mix:.4f}" if p_mix is not None else "",
                    **{k: f"{float(tr[k]):.2f}" for k in TREND_KEYS + CHART_KEYS},
                    "yes_bid": yb if yb is not None else "", "yes_ask": ya if ya is not None else "",
                    "no_ask": na if na is not None else "", "note": note})
        except Exception as e:
            errs += 1
            print(f"[{iso(now)}] error #{errs}: {e}")
            if errs in (10, 100, 1000):
                ntfy(None, f"BTC15 data problems: {errs} errors, latest: {str(e)[:80]}", priority=3)
        sleep(cfg["POLL"])
    score()
    ntfy(None, f"BTC15 off: {n_alerts} alert(s) this session. {score_line()}", priority=2)


def tau_str(tau):
    return f"{int(tau // 60)}:{int(tau % 60):02d}"


PENDING_LEAD = 30  # seconds between the BUY - PENDING heads-up and the BUY alert
REPLAY_LEAD = 60  # the replay only has one-minute quotes, so it re-checks one minute later


def send_pending(d, side, prob, ksrc, model, blend=None):
    """Heads-up one line, at least 30 seconds before the BUY alert, if it still holds."""
    end = datetime.fromtimestamp(d["close"], PT).strftime("%-I:%M %p")
    bl = f" | blend {blend:.0%}" if blend is not None else ""
    line = (f"BUY - PENDING | {'YES (up)' if side == 'yes' else 'NO (down)'} | {prob:.0%}{bl} | ends {end} | wait for confirm"
            + (" | check target" if ksrc == "estimated" else ""))
    ntfy(None, line, priority=3, tags=["hourglass"])


def send_pending_cancel(d):
    end = datetime.fromtimestamp(d["close"], PT).strftime("%-I:%M %p")
    ntfy(None, f"BUY - CANCELED | ends {end} | no longer tracking, skip it", priority=3, tags=["x"])


def send_buy(d, side, prob, maxp, ksrc, model, blend=None, strong=False):
    """The one-line push: what to buy, the most to pay, the odds, and which contract. STRONG = the model + market
    blend also says the price is worth it after costs."""
    end = datetime.fromtimestamp(d["close"], PT).strftime("%-I:%M %p")
    bl = f"blend {blend:.0%} | " if blend is not None else ""
    line = (f"{'STRONG ' if strong else ''}BUY {'YES (up)' if side == 'yes' else 'NO (down)'} up to {maxp * 100:.0f}c | {prob:.0%} | {bl}"
            f"ends {end}" + (" | check target" if ksrc == "estimated" else "")
            + (" | uncalibrated" if model.get("type") == "raw" else ""))
    ntfy(None, line, priority=5 if strong else 4, tags=["arrow_up" if side == "yes" else "arrow_down"])


# ----------------------------------------------------------------------------
# Scorecard
# ----------------------------------------------------------------------------


def score():
    path = os.path.join(LOG_DIR, "alerts.csv")
    if not os.path.exists(path):
        return "No alerts logged yet."
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    changed = False
    for r in rows:
        if r.get("result"):
            continue
        try:
            m = get_json(f"{CONFIG['KALSHI']}/markets/{r['ticker']}", timeout=8, tries=2).get("market", {})
        except Exception:
            continue
        res = (m.get("result") or "").lower()
        if res in ("yes", "no"):
            r["result"] = res
            if r.get("ask"):
                win = res == r["side"].lower()
                r["pnl"] = f"{(1.0 if win else 0.0) - float(r['ask']) - CONFIG['SLIPPAGE'] - CONFIG['FEE']:.4f}"
            changed = True
    if changed:
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=ALERT_COLS)
            w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, "") for k in ALERT_COLS})
    parts = []
    for mode in sorted({r.get("mode") or "live" for r in rows}):
        mr = [r for r in rows if (r.get("mode") or "live") == mode]
        done = [r for r in mr if r.get("result")]
        if not done:
            parts.append(f"{mode}: {len(mr)} alert(s), none settled yet.")
            continue
        wins = sum(r["result"] == r["side"].lower() for r in done)
        said = float(np.mean([float(r["model_p"]) for r in done]))
        s = f"{mode}: {len(done)} settled, won {wins} ({wins / len(done):.0%}) vs model's {said:.0%}"
        priced = [float(r["pnl"]) for r in done if r.get("pnl")]
        if priced:
            se, _ = tstat(priced)
            s += (f"; paper P&L {np.mean(priced) * 100:+.1f}c/contract"
                  + (f" (+/-{se * 100:.1f}c)" if se == se else "") + f" over {len(priced)} priced")
        parts.append(s + ".")
    summary = "\n".join(parts)
    L = ["# BTC15 alert scorecard", "", summary.replace("\n", "  \n"), "",
         "Paper P&L assumes you paid the contract ask + markup at alert time. Under ~100 alerts, treat it as noise.", "",
         "## Minute trendline break vs your moderate alerts", "",
         "Tracks the one lead from the backtest: alerts won more often when a 1-min trendline break pointed the "
         "same way. Nothing here changes your alerts. If 'Agrees' keeps beating 'Model said' and 'Against' keeps "
         "falling short as the counts grow past ~100, the lead is real.", "",
         "| Trendline break | Settled | Won | Model said | Paper P&L |", "|---|---|---|---|---|"]
    lean_done = [r for r in rows if (r.get("mode") or "live") == "lean" and r.get("result")]
    for key, lab in (("agrees", "Agrees with alert"), ("against", "Against alert"), ("none", "No break"),
                     ("", "Not recorded (older alerts)")):
        g = [r for r in lean_done if (r.get("trend_1m") or "") == key]
        if not g:
            L.append(f"| {lab} | 0 | - | - | - |")
            continue
        gw = sum(r["result"] == r["side"].lower() for r in g)
        gp = [float(r["pnl"]) for r in g if r.get("pnl")]
        L.append(f"| {lab} | {len(g)} | {gw / len(g):.0%} | {np.mean([float(r['model_p']) for r in g]):.0%} | "
                 + (f"{np.mean(gp) * 100:+.1f}c |" if gp else "- |"))
    L += ["", "## STRONG (blend agrees) vs other moderate alerts", "",
          "STRONG = the model + market blend also said the price was worth it after costs. If STRONG keeps winning "
          "more and earning more as the counts grow, favor those alerts.", "",
          "| Alerts | Settled | Won | Model said | Blend said | Paper P&L |", "|---|---|---|---|---|---|"]
    for lab, test in (("STRONG", lambda r: r.get("blend_edge") not in (None, "") and float(r["blend_edge"]) >= 0),
                      ("Not tagged", lambda r: r.get("blend_edge") not in (None, "") and float(r["blend_edge"]) < 0),
                      ("No blend recorded", lambda r: r.get("blend_edge") in (None, ""))):
        g = [r for r in lean_done if test(r)]
        if not g:
            L.append(f"| {lab} | 0 | - | - | - | - |")
            continue
        gw = sum(r["result"] == r["side"].lower() for r in g)
        gp = [float(r["pnl"]) for r in g if r.get("pnl")]
        bs = [float(r["blend_p"]) for r in g if r.get("blend_p")]
        L.append(f"| {lab} | {len(g)} | {gw / len(g):.0%} | {np.mean([float(r['model_p']) for r in g]):.0%} | "
                 + (f"{np.mean(bs):.0%} | " if bs else "- | ") + (f"{np.mean(gp) * 100:+.1f}c |" if gp else "- |"))
    L += ["", "## Last 30 alerts", "",
          "| Time (UTC) | Mode | Window | Side | Model | Ask | 1m trend | Result | P&L |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in rows[-30:][::-1]:
        ask = f"{float(r['ask']) * 100:.0f}c" if r.get("ask") else "-"
        pnl = f"{float(r['pnl']) * 100:+.0f}c" if r.get("pnl") else "-"
        L.append(f"| {r['time_utc']} | {r.get('mode') or 'live'} | {r['window_pt']} | {r['side']} | "
                 f"{float(r['model_p']):.0%} | {ask} | {r.get('trend_1m') or '-'} | {r.get('result') or 'pending'} | {pnl} |")
    with open(os.path.join(LOG_DIR, "scorecard.md"), "w") as f:
        f.write("\n".join(L) + "\n")
    print(summary)
    return summary


def score_line():
    """Running record of buy alerts that had a price, in one line."""
    path = os.path.join(LOG_DIR, "alerts.csv")
    if not os.path.exists(path):
        return "No alerts yet."
    with open(path, newline="") as f:
        rows = [r for r in csv.DictReader(f) if r.get("pnl")]
    if not rows:
        return "None settled yet."
    pnl = np.array([float(r["pnl"]) for r in rows])
    wins = sum(r["result"] == r["side"].lower() for r in rows)
    return f"Record: {wins}/{len(rows)} won, {pnl.mean() * 100:+.1f}c/contract ({pnl.sum():+.2f} per contract-size)."


def publish_report(name, md):
    os.makedirs(REPORT_DIR, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for fn in (f"{name}-{stamp}.md", f"{name}-latest.md"):
        with open(os.path.join(REPORT_DIR, fn), "w") as f:
            f.write(md + "\n")
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        with open(summ, "a") as f:
            f.write(md + "\n\n")
    print(md)


# ----------------------------------------------------------------------------
# Self-test (offline, synthetic data)
# ----------------------------------------------------------------------------


def _synthetic(days=22, seed=7, t0=1767225600):
    """1-second BTC-like path: random walk with fat tails and switching volatility."""
    rng = np.random.default_rng(seed)
    n = days * 86400
    levels = np.array([0.6, 1.0, 1.8]) * 0.0008 / math.sqrt(60)
    hours = n // 3600
    reg = np.empty(hours, int)
    reg[0] = 1
    for h in range(1, hours):
        reg[h] = reg[h - 1] if rng.random() < 0.85 else rng.integers(0, 3)
    sig_s = np.repeat(levels[reg], 3600)
    lp = math.log(90000.0) + np.cumsum(sig_s * rng.standard_t(4, n) / math.sqrt(2.0))
    px = np.exp(lp).reshape(-1, 60)
    cs = Candles(t0, px[:, 0], px.max(1), px.min(1), px[:, -1], np.zeros(px.shape[0], bool))
    sig_true_1m = np.repeat(levels[reg], 60) * math.sqrt(60)  # per-minute log vol for each candle
    return cs, sig_true_1m


def _planted_breakouts(drift, seed=21, days=24, t0=1767225600):
    """Minute path where a fresh 30-min breakout keeps going for 8 minutes (drift x volatility per minute)."""
    rng = np.random.default_rng(seed)
    n, sd = days * 1440, 0.0008
    z = rng.standard_normal(n)
    lc = np.empty(n + 1)
    lc[0] = math.log(90000.0)
    left, dirn = 0, 0
    for i in range(n):
        lc[i + 1] = lc[i] + (dirn * drift * sd if left > 0 else 0.0) + sd * z[i]
        left -= 1
        if i >= 32:
            if lc[i + 1] > lc[i - 30:i + 1].max() and lc[i] <= lc[i - 31:i].max():
                dirn, left = 1, 8
            elif lc[i + 1] < lc[i - 30:i + 1].min() and lc[i] >= lc[i - 31:i].min():
                dirn, left = -1, 8
    c, o = np.exp(lc[1:]), np.exp(lc[:-1])
    return Candles(t0, o, np.maximum(o, c), np.minimum(o, c), c, np.zeros(n, bool))


def _shape_1m(vertices, pre=120, seed=3, base=90000.0):
    """1-min candles: noise, then straight lines through (minute, $ change) points."""
    r = np.random.default_rng(seed)
    noise = base + np.cumsum(r.standard_normal(pre) * 25)
    pts, seg = [(0, 0.0)] + list(vertices), []
    for (a0, v0), (a1, v1) in zip(pts, pts[1:]):
        seg += list(np.linspace(v0, v1, a1 - a0 + 1)[1:])
    c = np.concatenate([noise, noise[-1] + np.array(seg)])
    o = np.concatenate([[c[0]], c[:-1]])
    return c, np.maximum(o, c), np.minimum(o, c)


class _FakeAPI:
    def __init__(self):
        self.markets, self.quotes, self.results, self.open_market = [], {}, {}, None
        self.cs, self.now = None, 0

    def __call__(self, url, params=None, **kw):
        params = params or {}
        cs = self.cs
        if "/candlesticks" in url:
            tk = url.split("/markets/")[1].split("/")[0]
            return {"candlesticks": [{"end_period_ts": ts, "yes_bid": {"close_dollars": f"{yb:.4f}"},
                                      "yes_ask": {"close_dollars": f"{ya:.4f}"}}
                                     for ts, yb, ya in self.quotes.get(tk, [])]}
        g = params.get("granularity")
        if "/products/BTC-USD/candles" in url and g in (900, 3600, 86400):
            now = int(self.now)
            out = []
            for s in range(now // g * g, now // g * g - 300 * g, -g):  # includes the in-progress bar
                i_first = (s - cs.t0) // 60
                if i_first < 0:
                    break
                i_last = min((s + g - cs.t0) // 60 - 1, (now - cs.t0) // 60 - 1)
                if i_last < i_first:
                    continue
                seg = slice(i_first, i_last + 1)
                out.append([s, cs.l[seg].min(), cs.h[seg].max(), cs.o[i_first], cs.c[i_last], 1.0])
            return out
        if "/products/BTC-USD/candles" in url:
            end = int(self.now) // 60 * 60
            out = []
            for t in range(end, end - 300 * 60, -60):
                i = (t - cs.t0) // 60
                if 0 <= i < cs.n:
                    out.append([t, cs.l[i], cs.h[i], cs.o[i], cs.c[i], 1.0])
            return out
        if "/products/BTC-USD/ticker" in url:
            i = (int(self.now) - cs.t0) // 60
            return {"price": str(cs.o[i]), "time": iso(int(self.now))}
        if "/markets/" in url:
            tk = url.split("/markets/")[1]
            return {"market": {"ticker": tk, "result": self.results.get(tk, "")}}
        if url.endswith("/markets"):
            if params.get("status") == "open":
                return {"markets": [self.open_market] if self.open_market else []}
            return {"markets": self.markets, "cursor": ""}
        raise RuntimeError("unexpected url " + url)


def selftest():
    global LOG_DIR, REPORT_DIR, MODEL_PATH, get_json, ntfy
    saved = (LOG_DIR, REPORT_DIR, MODEL_PATH, get_json, ntfy, dict(CONFIG))
    gh_summary = os.environ.pop("GITHUB_STEP_SUMMARY", None)
    tmp = tempfile.mkdtemp(prefix="btc15-")
    LOG_DIR, REPORT_DIR, MODEL_PATH = (os.path.join(tmp, "logs"), os.path.join(tmp, "reports"),
                                       os.path.join(tmp, "model.json"))
    pushes = []
    ntfy = lambda title, message, priority=4, tags=None: pushes.append((title, message)) or True  # noqa: E731
    fails, lines = [], []

    def check(name, cond, detail=""):
        lines.append(f"{'PASS' if cond else 'FAIL'}  {name}  {detail}")
        print(lines[-1])
        if not cond:
            fails.append(name)

    try:
        CONFIG.update(FEE=0.02, SLIPPAGE=0.01, MIN_EDGE=0.04, MIN_PROB=0.75, MIN_TAU=240, MAX_TAU=600,
                      POLL=15, SANITY=0.25, SIGNALS_IN_ODDS=1)
        rng = np.random.default_rng(1)
        # 1) the fair-value math vs brute-force simulation
        S0, sg = 90000.0, 0.0008
        s = S0 * sg / math.sqrt(60)
        worst = 0.0
        for tau in (600, 300, 90):
            paths = S0 + np.cumsum(rng.normal(0, s, (8000, tau)), axis=1)
            A = paths[:, -60:].mean(axis=1)
            for dk in (-80, -25, 0, 30, 90):
                emp = float((A >= S0 + dk).mean())
                th = float(phi(fair_z(S0, S0 + dk, sg, tau)))
                worst = max(worst, abs(emp - th))
        paths = S0 + np.cumsum(rng.normal(0, s, (8000, 30)), axis=1)
        obs = S0 - 15.0
        A = (30 * obs + paths.sum(axis=1)) / 60
        for dk in (-30, -8, 0, 10):
            emp = float((A >= S0 + dk).mean())
            th = float(phi(fair_z(S0, S0 + dk, sg, 30, obs_avg=obs)))
            worst = max(worst, abs(emp - th))
        check("fair-value formula matches simulation", worst < 0.02, f"(worst gap {worst:.3f})")

        # 2) hour/day/week features agree between backtest and live code paths
        cs, sig_true = _synthetic()
        F = Feats(cs)
        api = _FakeAPI()
        api.cs = cs
        get_json = api
        t_chk = cs.t0 + 60 * (cs.n - 3000) + 37
        api.now = t_chk
        i_chk = cs.i_end(t_chk // 60 * 60)
        sig_l, s1d_l, s1w_l, r_l = live_feats(t_chk, cs.c[i_chk], recent_candles(t_chk), recent_hourly(t_chk))
        r_b = F.trend(i_chk)
        sig_b = F.sig(DEFAULT_BLEND)
        gaps = [abs(sig_l / sig_b[i_chk] - 1), abs(s1d_l / F.s1d[i_chk] - 1), abs(s1w_l / F.s1w[i_chk] - 1)]
        gaps += [abs(r_l[k] - float(r_b[k])) / (sig_b[i_chk] * 10) for k in ("r1h", "r1d", "r1w")]
        check("live and backtest features match", max(gaps) < 0.05, f"(worst {max(gaps):.3f})")

        # 2b) chart-pattern detectors find hand-drawn patterns
        def shape(points, base=90000.0, pre=120, noise=8.0):
            lead = base + np.cumsum(rng.normal(0, 30, pre))
            lead += base - lead[-1]
            path = [base]
            for nb, lvl in points:
                path += list(np.linspace(path[-1], base + lvl, nb + 1)[1:])
            c = np.concatenate([lead, np.array(path[1:])]) + rng.normal(0, noise, pre + len(path) - 1)
            return c, c + np.abs(rng.normal(0, noise, len(c))), c - np.abs(rng.normal(0, noise, len(c)))

        hs_pts = [(6, 600), (6, 200), (6, 1000), (6, 200), (6, 600), (6, -200), (4, -400)]
        got = []
        for pts, key, want in ((hs_pts, "ta_hs", -1), ([(n, -v) for n, v in hs_pts], "ta_hs", 1),
                               ([(4, 700), (5, 520), (2, 900)], "ta_flag", 1),
                               ([(4, -700), (5, -520), (2, -900)], "ta_flag", -1)):
            got.append(bar_ta(*shape(pts))[key][-1] == want)
        check("head & shoulders and flag detectors work", all(got), f"({got})")
        fw = [(6, 900), (12, 300), (18, 700), (24, 200), (30, 500), (36, 100), (40, 800)]   # falling wedge
        chan = [(6, 900), (12, 300), (18, 750), (24, 150), (30, 600), (36, 0), (40, 900)]  # falling channel
        fl = [(8, 1200), (18, 1000), (20, 1500)]                                         # pole, flag, breakout
        want = [(fw, "mp_wedge", 1), ([(a, -v) for a, v in fw], "mp_wedge", -1), (fw, "mp_trend", 1),
                (chan, "mp_trend", 1), (chan, "mp_wedge", 0), (fl, "mp_flag", 1), ([(a, -v) for a, v in fl], "mp_flag", -1)]
        got = [minute_ta(*_shape_1m(v))[k][-1] == w for v, k, w in want]
        rr = 90000 + np.cumsum(np.random.default_rng(5).standard_normal(150) * 20)
        rr = np.concatenate([rr, [rr.max() + 300]])
        ro = np.concatenate([[rr[0]], rr[:-1]])
        got.append(minute_ta(rr, np.maximum(ro, rr), np.minimum(ro, rr))["mp_range"][-1] == 1)
        check("minute-chart detectors: wedges, trendlines, flags, range breakouts", all(got), f"({got})")

        t_open = (cs.t0 + 60 * (cs.n - 4000)) // 900 * 900
        t_chk = t_open + 7 * 60 + 37
        api.now = t_chk
        i_o, i_last = cs.i_end(t_open), cs.i_end(t_chk // 60 * 60)
        sg_b = F.sig(DEFAULT_BLEND)
        live_cs = recent_candles(t_chk)
        ta_l = live_ta(t_open, live_cs, recent_bars(t_chk, 900), recent_hourly(t_chk), float(sg_b[i_last]))
        ta_b = {k: float(v[0]) for k, v in F.window_ta([t_open], [i_o]).items()}
        ta_b["ta_ema"] = float(ema_feat(F.e_fast[i_last], F.e_slow[i_last], cs.c[i_last], sg_b[i_last]))
        diffs = {k: abs(ta_l[k] - ta_b[k]) for k in TA_KEYS + ["rsi"]}
        check("live and backtest chart signals match", max(diffs.values()) < 0.05,
              f"(worst {max(diffs, key=diffs.get)} {max(diffs.values()):.3f})")
        same, cont = [], []
        for i in np.random.default_rng(4).integers(WARM_MIN, cs.n - 1, 150):
            tail = minute_ta(cs.c[i - 299:i + 1], cs.h[i - 299:i + 1], cs.l[i - 299:i + 1])
            same += [tail[k][-1] == F.mta[k][i] for k in MP_PATTERNS]
            cont += [abs(tail[k][-1] - F.mta[k][i]) for k in ("mp_mom", "mp_ema")]
        mk = {k: float(ta_l[k]) == float(F.mta[k][i_last]) for k in MP_PATTERNS}
        check("live and backtest minute patterns match", np.mean(same) >= 0.98 and max(cont) < 0.01 and all(mk.values()),
              f"({np.mean(same):.1%} identical over 150 random minutes, worst momentum/EMA gap {max(cont):.4f})")

        # 3) calibration pipeline on synthetic data with NO real trend signal
        out = calibrate(cs, train_days=5, save=True)
        ll = out["res"]["z_only"][0]
        check("model is informative", ll < 0.60, f"(log loss {ll:.3f} vs coin flip 0.693)")
        rel = [abs(mp - fr) for a, b, n, mp, fr in out["reliability"] if n >= 400]
        check("probabilities are calibrated", max(rel) < 0.05, f"(worst bin gap {max(rel):.3f})")
        def mean_shift(o):
            Sx, m = o["S"], o["model"]
            sel = (Sx["tau"] >= 240) & (Sx["tau"] <= 600)
            pf, pb = odds_breakdown(m, Sx["z"][sel], {f: Sx[f][sel] for f in SIGNALS})[:2]
            return float(np.mean(np.abs(pf - pb)) * 100)

        sh = mean_shift(out)
        check("random data: signals in the % but barely move it", out["choice"] == "z_all"
              and out["sig_verdict"] != "helped" and sh < 2.0, f"({out['sig_verdict']}, avg shift {sh:.1f} pts)")
        CONFIG["SIGNALS_IN_ODDS"] = 0
        auto = calibrate(cs, train_days=5, save=False)
        CONFIG["SIGNALS_IN_ODDS"] = 1
        check("auto mode adds no fake signals", auto["choice"] not in ("z_trend", "z_ta", "z_all"),
              f"(chose {auto['choice']})")
        # planted momentum: the past hour's move tends to continue -> signals must move the % and help
        mr = np.random.default_rng(11)
        nmin = 24 * 1440
        rr, acc = np.empty(nmin), 0.0
        for i in range(nmin):
            rr[i] = 0.7 * acc / 60.0 + 0.0008 * mr.standard_normal()
            acc += rr[i] - (rr[i - 60] if i >= 60 else 0.0)
        mc = 90000.0 * np.exp(np.cumsum(rr))
        mo = np.concatenate([[mc[0]], mc[:-1]])
        mcs = Candles(cs.t0, mo, np.maximum(mo, mc) * 1.0002, np.minimum(mo, mc) * 0.9998, mc, np.zeros(nmin, bool))
        mom = calibrate(mcs, train_days=5, save=False)
        sh = mean_shift(mom)
        check("real momentum: signals move the % and help", mom["sig_verdict"] == "helped" and sh > 2.0,
              f"({mom['sig_verdict']}, avg shift {sh:.1f} pts)")
        check("signal report covers every signal", all(SIGNALS[f][0] in out["report"] for f in SIGNALS))
        fake = [MP_NAMES[k][0 if d > 0 else 1] for (k, d), r in out["mp_rows"].items() if r["verdict"] == "beats the odds"]
        check("random data: no minute pattern beats the odds",
              not fake and all(out["verdicts"][k] != "helps" for k in MP_KEYS)
              and "Minute-chart patterns inside the window" in out["report"], f"({fake or 'none'})")
        strong = calibrate(_planted_breakouts(0.3), train_days=5, save=False)
        sr = [strong["mp_rows"][("mp_range", d)] for d in (1, -1)]
        check("planted breakout follow-through is found (strong)",
              all(r["verdict"] == "beats the odds" for r in sr) and strong["verdicts"]["mp_range"] == "helps",
              f"(new high: said {sr[0]['said']:.0%} won {sr[0]['won']:.0%}, t={sr[0]['t']:+.1f}; "
              f"signal verdict {strong['verdicts']['mp_range']})")
        weak = calibrate(_planted_breakouts(0.15, days=48), train_days=5, save=False)  # ~your 45-day backtest
        wr = [weak["mp_rows"][("mp_range", d)] for d in (1, -1)]
        check("planted breakout follow-through is found (modest, 48 days)", all(r["verdict"] == "beats the odds" for r in wr),
              f"(new high: said {wr[0]['said']:.0%} won {wr[0]['won']:.0%}, t={wr[0]['t']:+.1f})")
        rows = out["lean"][0.75]
        said, won = np.mean([r["pl"] for r in rows]), np.mean([r["won"] for r in rows])
        check("leaning alerts win about as often as stated", len(rows) > 200 and abs(said - won) < 0.06,
              f"({len(rows)} alerts, said {said:.1%}, won {won:.1%})")

        # 4) edge test plumbing: a dumb market must show profit, a smart one must not
        t_end = cs.t0 + 60 * cs.n

        def make_markets(smart, seed, ndays=2, lead=0):
            r = np.random.default_rng(seed)
            api.markets, api.quotes = [], {}
            for close in range(t_end - ndays * 86400, t_end - 899, 900):
                i_o, i_c = cs.i_end(close - 900), cs.i_end(close)
                K = cs.ohlc4[i_o] + 6.0
                exp = cs.ohlc4[i_c] + 6.0 + r.normal(0, 2)
                tk = f"KXBTC15M-T{close}"
                api.markets.append({"ticker": tk, "close_time": iso(close), "floor_strike": round(K, 2),
                                    "result": "yes" if exp >= K else "no", "expiration_value": f"{exp:.2f}"})
                q = []
                for m in range(0, 16):
                    t = close - 900 + 60 * m
                    if smart:  # lead > 0: the market already sees prices `lead` minutes ahead (fast traders)
                        i = min(i_o + m + lead, i_c)
                        pt = float(phi(fair_z(cs.c[i] + 6.0, K, sig_true[i], max(900 - 60 * (m + lead), 1))))
                        ya = float(np.clip(round(pt + 0.005 + r.normal(0, 0.01), 2), 0.01, 0.99))
                    else:
                        ya = 0.51
                    q.append((t, round(ya - 0.01, 2), ya))
                api.quotes[tk] = q

        make_markets(False, 3)
        CONFIG["SANITY"] = 1.0  # the dumb market is deliberately far off; don't filter it as bad data
        dumb = edge_backtest(days=2, now=t_end, candles_fn=lambda a, b: cs, pause=0)
        CONFIG["SANITY"] = 0.25
        r = dumb["results"][(0.04, False)]
        check("edge test catches a mispriced market", r["n"] > 50 and r["avg"] > 0.04 and r["t"] > 2,
              f"({r['n']} trades, {r['avg'] * 100:+.1f}c avg, t={r['t']:+.1f})")
        lr = dumb["lean"][0.75]
        check("lean test profits when favorites are underpriced", lr["n"] > 50 and lr["avg"] > 0.1,
              f"({lr['n']} trades, {lr['avg'] * 100:+.1f}c avg)")
        check("basis noise estimated", 0.5 < dumb["basis_sd"] < 5, f"(${dumb['basis_sd']:.2f})")
        tr_ = dumb["trade"][(0.75, 0.04)]
        check("buy rule profits when the market underprices the leader", tr_["n"] > 50 and tr_["avg"] > 0.1,
              f"({tr_['n']} trades, {tr_['avg'] * 100:+.1f}c avg)")
        mine_ = (int(round(CONFIG["MIN_TAU"] / 60)), int(round(CONFIG["MAX_TAU"] / 60)))
        br = dumb["trade"]["by_range"]
        blk_n = sum(v[0]["n"] for v in dumb["trade"]["by_block"].values())
        check("range and time-of-day tables add up and leave your settings alone",
              br[mine_][0]["n"] == dumb["trade"][(round(CONFIG["MIN_PROB"], 2), round(CONFIG["MIN_EDGE"], 2))]["n"]
              and blk_n == br[mine_][0]["n"] and len(br) >= 6
              and (int(round(CONFIG["MIN_TAU"] / 60)), int(round(CONFIG["MAX_TAU"] / 60))) == mine_
              and "Which minutes-left range works best?" in dumb["report"] and "Time of day (Pacific)" in dumb["report"],
              f"({len(br)} ranges, yours {br[mine_][0]['n']} trades, blocks {blk_n})")
        make_markets(True, 4)
        smart = edge_backtest(days=2, now=t_end, candles_fn=lambda a, b: cs, pause=0)
        r = smart["results"][(0.04, True)]
        check("no false edge vs a well-priced market", r["n"] == 0 or r["t"] < 2.5,
              f"({r['n']} trades, t={r.get('t', 0):+.2f})")
        tr_ = smart["trade"][(0.75, 0.04)]
        check("buy rule shows no false profit vs a well-priced market", tr_["n"] < 30 or tr_["t"] < 2.5,
              f"({tr_['n']} trades, t={tr_.get('t', 0):+.2f})")
        lr = smart["lean"][0.75]
        check("lean test shows the cost when favorites are fairly priced", lr["n"] > 50 and lr["avg"] < 0.01,
              f"({lr['n']} trades, won {lr['win']:.0%}, {lr['avg'] * 100:+.1f}c avg)")

        # model + market blend
        def set_mkt_w(w):
            with open(MODEL_PATH) as f:
                mm = json.load(f)
            mm["mkt_w"] = w
            with open(MODEL_PATH, "w") as f:
                json.dump(mm, f)

        check("market blend math: weight 1 = model's odds, weight 0 = contract price",
              abs(float(market_mix(0.8, 0.6, 1.0)) - 0.8) < 1e-9 and abs(float(market_mix(0.8, 0.6, 0.0)) - 0.6) < 1e-9
              and 0.6 < float(market_mix(0.8, 0.6, 0.5)) < 0.8)
        check("short replay doesn't refit the blend", not smart["mix"]["refit"] and saved_model_field("mkt_w") is None)
        make_markets(True, 5, ndays=6)
        fair6 = edge_backtest(days=6, now=t_end, candles_fn=lambda a, b: cs, pause=0)
        check("blend not adopted when the contract price knows no more than the model",
              fair6["mix"]["refit"] and not fair6["mix"]["adopted"] and saved_model_field("mkt_w") is None,
              f"(weight {fair6['mix'].get('w')}, t={fair6['mix'].get('t', 0):+.1f})")
        make_markets(True, 7, ndays=6, lead=1)
        sm6 = edge_backtest(days=6, now=t_end, candles_fn=lambda a, b: cs, pause=0)
        mx = sm6["mix"]
        check("blend adopted when the contract price knows more than the model",
              mx["adopted"] and mx["w"] < 0.9 and mx["ll_mix"] < mx["ll_model"] and saved_model_field("mkt_w") == mx["w"]
              and "Model + market blend" in sm6["report"],
              f"(weight {mx.get('w')}, log loss model {mx.get('ll_model', 0):.4f} / market {mx.get('ll_market', 0):.4f} "
              f"/ blend {mx.get('ll_mix', 0):.4f}, t={mx.get('t', 0):+.1f})")
        tz_ = mx["trade_raw"].get("tiers", {})
        check("info mode: tables keep your alert count; STRONG + untagged add up",
              mx["mode"] == "info" and mx["trade_raw"]["n"] == sm6["trade"][(round(CONFIG["MIN_PROB"], 2),
                                                                          round(CONFIG["MIN_EDGE"], 2))]["n"]
              and tz_.get("strong", {}).get("n", 0) + tz_.get("pricey", {}).get("n", 0) == mx["trade_raw"]["n"]
              and "STRONG" in sm6["report"],
              f"({mx['trade_raw']['n']} alerts: {tz_.get('strong', {}).get('n', 0)} STRONG, "
              f"{tz_.get('pricey', {}).get('n', 0)} untagged; strict rule {mx['trade_mix']['n']})")
        check("backtest keeps the saved blend weight",
              calibrate(cs, train_days=5, save=False)["model"].get("mkt_w") == mx["w"])
        make_markets(False, 6, ndays=6)
        CONFIG["SANITY"] = 1.0
        dm6 = edge_backtest(days=6, now=t_end, candles_fn=lambda a, b: cs, pause=0)
        CONFIG["SANITY"] = 0.25
        check("blend dropped when the contract price is useless",
              dm6["mix"]["refit"] and not dm6["mix"]["adopted"] and saved_model_field("mkt_w") is None,
              f"(weight {dm6['mix'].get('w')})")

        # 5) live sessions with a fake clock and a mispriced contract
        model = load_model()
        sig_m = F.sig(model["blend"])
        target = None
        for close in range(t_end - 900 * 150, t_end - 900 * 5, 900):
            now = close - 600
            i_o = cs.i_end(close - 900)
            i_now = (now - cs.t0) // 60
            z = float(fair_z(cs.o[i_now], cs.ohlc4[i_o], sig_m[i_now - 1], 600,
                             model.get("basis_sd") or CONFIG["BASIS_SD"]))
            if 1.0 < z < 1.8:
                target = (close, now, float(model_prob(model, z)))
                break
        check("found a test window", target is not None)
        close, now, p = target
        ya = round(p - 0.14, 2)
        api.open_market = {"ticker": "KXBTC15M-LIVE", "close_time": iso(close),
                           "floor_strike": round(float(cs.ohlc4[cs.i_end(close - 900)]) + 6.0, 2),
                           "yes_bid_dollars": f"{ya - 0.01:.4f}", "yes_ask_dollars": f"{ya:.4f}",
                           "no_ask_dollars": f"{1 - ya + 0.01:.4f}"}
        api.results["KXBTC15M-LIVE"] = "yes"

        def run(mode, after_first=None):
            clock = {"t": float(now)}
            api.now = now
            stamp = []

            def fake_sleep(sec):
                clock["t"] += sec
                api.now = clock["t"]
                if after_first is not None and not stamp:
                    after_first()
                stamp.append(1)

            pushes.clear()
            times = []
            global ntfy
            orig_ntfy = ntfy

            def timed_ntfy(title, message, priority=3, tags=None):
                times.append((clock["t"], message))
                return orig_ntfy(title, message, priority, tags)

            ntfy = timed_ntfy
            try:
                live(minutes=1.5, mode=mode, clock=lambda: clock["t"], sleep=fake_sleep)
            finally:
                ntfy = orig_ntfy
            def is_buy(m):
                return (m.startswith("BUY ") or m.startswith("STRONG BUY ")) and "PENDING" not in m and "CANCELED" not in m

            buys = [(t, m) for t, m in pushes if is_buy(m)]
            pend = [t for t, m in times if "BUY - PENDING" in m]
            conf = [t for t, m in times if is_buy(m)]
            canc = [m for _, m in pushes if "BUY - CANCELED" in m]
            return buys, pend, conf, canc

        alerts, pend, conf, canc = run("edge")
        check("mispricing session sends exactly one alert", len(alerts) == 1, f"({[a[1] for a in alerts]})")
        check("mispricing alert picks the underpriced side", bool(alerts) and "BUY YES" in alerts[0][1])
        alerts, pend, conf, canc = run("lean")
        check("buy session sends exactly one alert", len(alerts) == 1, f"({[a[1] for a in alerts]})")
        check("BUY - PENDING heads-up comes at least 30 seconds before the BUY",
              len(pend) == 1 and len(conf) == 1 and conf[0] - pend[0] >= 30, f"(pending {pend}, buy {conf})")
        check("buy alert is one line: side, max price, odds, contract",
              bool(alerts) and alerts[0][0] is None and "\n" not in alerts[0][1]
              and re.match(r"BUY YES \(up\) up to \d+c \| \d+% \| ends \d+:\d\d [AP]M$", alerts[0][1]) is not None,
              f"({alerts[0][1] if alerts else ''})")
        n_rows = len(list(csv.DictReader(open(os.path.join(LOG_DIR, "alerts.csv")))))
        saved_mkt = dict(api.open_market)

        def spike_price():
            api.open_market["yes_ask_dollars"] = "0.9500"
            api.open_market["yes_bid_dollars"] = "0.9400"

        alerts_c, pend_c, conf_c, canc_c = run("lean", after_first=spike_price)
        api.open_market = saved_mkt
        check("pending is cancelled, with no BUY, if the price stops tracking",
              len(pend_c) == 1 and not alerts_c and len(canc_c) == 1, f"(pending {pend_c}, buys {len(alerts_c)}, cancels {canc_c})")
        check("cancelled heads-up logs no alert",
              len(list(csv.DictReader(open(os.path.join(LOG_DIR, "alerts.csv"))))) == n_rows)
        with open(os.path.join(LOG_DIR, "alerts.csv")) as f:
            rows = list(csv.DictReader(f))
        last = rows[-1]
        check("alerts log the 1-min trendline vs the alert side",
              all(r.get("trend_1m") in ("agrees", "against", "none") for r in rows),
              f"({[r.get('trend_1m') for r in rows]})")
        card = open(os.path.join(LOG_DIR, "scorecard.md")).read()
        check("scorecard shows the trendline breakdown",
              "Minute trendline break vs your moderate alerts" in card and "| 1m trend |" in card)
        mig = os.path.join(tmp, "mig.csv")
        old_cols = [c for c in ALERT_COLS if c != "trend_1m"]
        with open(mig, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=old_cols)
            w.writeheader()
            for i_ in range(3):
                w.writerow({c: f"{c}{i_}" for c in old_cols})
        append_csv(mig, ALERT_COLS, {"time_utc": "new", "trend_1m": "agrees"})
        with open(mig, newline="") as f:
            mr = list(csv.DictReader(f))
        check("adding the new column keeps your existing alert history",
              len(mr) == 4 and mr[0]["result"] == "result0" and mr[2]["pnl"] == "pnl2"
              and mr[3]["trend_1m"] == "agrees" and not [p for p in os.listdir(tmp) if "mig-old" in p],
              f"({len(mr)} rows)")
        exp_pnl = 1 - float(last["ask"]) - 0.03
        check("scorecard grades both alert types",
              len(rows) == 2 and last["mode"] == "lean" and all(r["result"] == "yes" for r in rows)
              and abs(float(last["pnl"]) - exp_pnl) < 1e-6, f"(lean pnl {last['pnl']})")
        set_mkt_w(0.0)  # odds = the contract's own price: a mispriced-looking contract no longer is
        CONFIG["MARKET_BLEND"] = "strict"
        alerts_m, pend_m, _, _ = run("lean")
        CONFIG["MARKET_BLEND"] = "info"
        check("strict blend: alerts follow the blend (all-market odds see no edge)", not alerts_m and not pend_m,
              f"({len(alerts_m)} buys, {len(pend_m)} pending)")
        alerts_i, pend_i, _, _ = run("lean")
        with open(os.path.join(LOG_DIR, "alerts.csv")) as f:
            last_i = list(csv.DictReader(f))[-1]
        check("info blend: same alert as before, shows the blend, not STRONG when the market disagrees",
              len(alerts_i) == 1 and len(pend_i) == 1 and alerts_i[0][1].startswith("BUY YES")
              and re.search(r"\| blend \d+% \|", alerts_i[0][1]) is not None
              and last_i["blend_p"] != "" and float(last_i["blend_edge"]) < 0,
              f"({alerts_i[0][1] if alerts_i else 'no alert'})")
        set_mkt_w(1.0)  # blend = model: the blend agrees, so the alert is STRONG
        alerts_s, _, _, _ = run("lean")
        set_mkt_w(None)
        check("info blend: STRONG when the blend also sees value",
              len(alerts_s) == 1 and alerts_s[0][1].startswith("STRONG BUY YES"),
              f"({alerts_s[0][1] if alerts_s else 'no alert'})")
        check("sessions push one-line start/end notices",
              any(m.startswith("BTC15 on for") for _, m in pushes) and any(m.startswith("BTC15 off") for _, m in pushes)
              and all("\n" not in m for _, m in pushes), f"({[m for _, m in pushes if not m.startswith('BUY')]})")
    except Exception as e:
        import traceback
        traceback.print_exc()
        fails.append(f"crashed: {e}")
    finally:
        LOG_DIR, REPORT_DIR, MODEL_PATH, get_json, ntfy = saved[:5]
        CONFIG.clear()
        CONFIG.update(saved[5])
        shutil.rmtree(tmp, ignore_errors=True)
        if gh_summary:
            os.environ["GITHUB_STEP_SUMMARY"] = gh_summary
    verdict = "ALL PASSED" if not fails else f"{len(fails)} FAILED: {', '.join(fails)}"
    publish_report("selftest", "# BTC15 selftest\n\n```\n" + "\n".join(lines) + "\n```\n\n" + verdict)
    ntfy(None, f"BTC15 selftest: {verdict}" + (" - pushes work" if not fails else ""), priority=3)
    return not fails


# ----------------------------------------------------------------------------


def main():
    ap = argparse.ArgumentParser(description="BTC 15-minute contract alert assistant")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, hlp in (("lean", "leaning alerts: which side is likely to win"),
                      ("live", "mispricing alerts: model odds vs contract price")):
        p = sub.add_parser(name, help=hlp)
        p.add_argument("--minutes", type=float, default=120)
    p = sub.add_parser("backtest", help="calibration test on Coinbase history; writes model.json")
    p.add_argument("--days", type=int, default=45)
    p.add_argument("--train-days", type=int, default=14)
    p = sub.add_parser("edge", help="replay settled contracts against their real prices")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--max-markets", type=int, default=None)
    sub.add_parser("score", help="grade logged alerts")
    sub.add_parser("selftest", help="offline checks, no network needed")
    a = ap.parse_args()
    if a.cmd == "lean":
        live(a.minutes, "lean")
    elif a.cmd == "live":
        live(a.minutes, "edge")
    elif a.cmd == "backtest":
        run_backtest(a.days, a.train_days)
    elif a.cmd == "edge":
        edge_backtest(a.days, max_markets=a.max_markets)
    elif a.cmd == "score":
        print(score())
    elif a.cmd == "selftest":
        sys.exit(0 if selftest() else 1)


if __name__ == "__main__":
    main()
