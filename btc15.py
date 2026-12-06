#!/usr/bin/env python3
"""
BTC 15-minute up/down alert assistant
=====================================

Built for the "BTC 15 min" event contracts in the Robinhood app, which are
Kalshi's KXBTC15M markets. Each contract asks: will the 60-second average of
the CF Benchmarks BTC index (BRTI) at the end of the 15-minute window be at or
above the target (the same 60-second average taken just before the window
opened)? Pays $1 if right, $0 if wrong.

The model does NOT try to call direction from scratch (that is a coin flip).
It PRICES the contract: given how far BTC is from the target right now, how
much time is left, and how volatile BTC is at the moment, what is the fair
probability of YES? An alert fires only when that probability beats the
contract's price by more than fees plus a safety margin.

Commands
  python btc15.py live --minutes 120   alert session, pushes to your phone via ntfy
  python btc15.py backtest --days 45   honesty check on Coinbase history; writes model.json
  python btc15.py edge --days 7        replays real settled contracts: would alerts have made money?
  python btc15.py score                grades logged alerts against settled results
  python btc15.py selftest             offline checks with synthetic data (no network)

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
    MIN_EDGE=_env("MIN_EDGE", 0.04),  # required edge AFTER fees and slippage
    MIN_TAU=_env("MIN_TAU", 120),     # no alerts with under 2 min left (no time to act)
    MAX_TAU=_env("MAX_TAU", 840),     # no alerts in the first minute
    POLL=_env("POLL", 15),            # seconds between checks
    SANITY=_env("SANITY", 0.25),      # model vs market gap this big = probably bad data, skip
    BASIS_SD=_env("BASIS_SD", 8.0),   # $ uncertainty in the Coinbase-vs-BRTI gap
)

ROOT = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(ROOT, "logs")
REPORT_DIR = os.path.join(ROOT, "reports")
MODEL_PATH = os.path.join(ROOT, "model.json")
PT = ZoneInfo("America/Los_Angeles")
UA = "btc15-alert/1.0"
MINUTES = np.arange(1, 14)  # decision points: 1..13 min after open (14..2 min left)
WARM_MIN = 300              # candles of history needed before the first window
COIN_FLIP_LL = math.log(2)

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
        print(f"[ntfy off] {title} | {message}")
        return False
    body = json.dumps({"topic": topic, "title": title, "message": message,
                       "priority": int(priority), "tags": tags or []}).encode()
    req = urllib.request.Request(CONFIG["NTFY_SERVER"].rstrip("/") + "/", data=body,
                                 headers={"Content-Type": "application/json", "User-Agent": UA})
    try:
        urllib.request.urlopen(req, timeout=10).read()
        return True
    except Exception as e:  # never let a push failure kill a session
        print("[ntfy] failed:", e)
        return False


# ----------------------------------------------------------------------------
# Spot data (Coinbase, Kraken fallback) on a 1-minute grid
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
    first = arr[~filled][0, 3]
    last = first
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
# The model
# ----------------------------------------------------------------------------


def vol_series(close, half_life=30, long_n=240):
    """Causal per-minute log-return volatility: blend of a fast EWMA and a 4-hour average."""
    lc = np.log(close)
    r = np.diff(lc, prepend=lc[0])
    r = np.clip(r, -0.015, 0.015)  # cap single-minute outliers
    r2 = r * r
    lam = 0.5 ** (1.0 / half_life)
    ew = np.empty_like(r2)
    acc = float(np.mean(r2[1:min(len(r2), 61)])) if len(r2) > 1 else 1e-7
    for i, v in enumerate(r2):
        acc = lam * acc + (1 - lam) * v
        ew[i] = acc
    cs = np.concatenate([[0.0], np.cumsum(r2)])
    idx = np.arange(len(r2))
    lo = np.maximum(0, idx - long_n + 1)
    long = (cs[idx + 1] - cs[lo]) / (idx - lo + 1)
    return np.sqrt(np.maximum(0.5 * ew + 0.5 * long, 1e-4 ** 2))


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


RAW_MODEL = {"type": "raw", "features": ["zl"], "coef": [0.0, 1.0]}


def load_model():
    try:
        with open(MODEL_PATH) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return dict(RAW_MODEL)


def model_prob(model, z, m5=0.0, m1=0.0):
    feats = {"zl": logit(phi(z)), "m5": np.clip(m5, -6, 6), "m1": np.clip(m1, -6, 6)}
    eta = model["coef"][0] + sum(c * feats[f] for c, f in zip(model["coef"][1:], model["features"]))
    return sigmoid(eta)


def fit_logistic(X, y, l2=5.0, iters=50):
    """Newton/IRLS logistic regression, shrunk toward the pure fair-value model."""
    k = X.shape[1]
    w0 = np.zeros(k)
    w0[1] = 1.0
    w, R = w0.copy(), l2 * np.eye(k)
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


FEATURE_SETS = {"raw": None, "z_only": ["zl"], "z_mom": ["zl", "m5", "m1"]}


def design(S, feats):
    return np.column_stack([np.ones(len(S["y"]))] + [S[f] for f in feats])


# ----------------------------------------------------------------------------
# Backtest 1: calibration on Coinbase history
# ----------------------------------------------------------------------------


def build_samples(cs):
    sig = vol_series(cs.c)
    lc = np.log(cs.c)
    first = cs.t0 + 60 * WARM_MIN
    opens = np.arange(-(-first // 900) * 900, cs.t0 + 60 * cs.n, 900)
    i_o = ((opens - cs.t0) // 60 - 1).astype(int)
    i_c = i_o + 15
    ok = (i_o - 5 >= 0) & (i_c <= cs.n - 1)
    opens, i_o, i_c = opens[ok], i_o[ok], i_c[ok]
    fc = np.concatenate([[0], np.cumsum(cs.filled)])
    clean = (fc[i_c + 1] - fc[i_o - 5]) == 0  # skip windows touching data gaps
    opens, i_o, i_c = opens[clean], i_o[clean], i_c[clean]
    K, A = cs.ohlc4[i_o], cs.ohlc4[i_c]
    I = i_o[:, None] + MINUTES[None, :]
    tau = np.broadcast_to((900 - 60 * MINUTES)[None, :], I.shape)
    sg = sig[I]
    z = fair_z(cs.c[I], K[:, None], sg, tau)
    m5 = (lc[I] - lc[I - 5]) / (sg * math.sqrt(5))
    m1 = (lc[I] - lc[I - 1]) / sg
    nm = len(MINUTES)
    return {
        "z": z.ravel(), "zl": logit(phi(z.ravel())),
        "m5": np.clip(m5.ravel(), -6, 6), "m1": np.clip(m1.ravel(), -6, 6),
        "tau": tau.ravel().astype(float),
        "y": np.repeat((A >= K).astype(float), nm),
        "day": np.repeat(opens // 86400, nm),
        "win": np.repeat(np.arange(len(opens)), nm),
    }


def walk_forward(S, train_days):
    days = np.unique(S["day"])
    oos = {k: np.full(len(S["y"]), np.nan) for k in FEATURE_SETS}
    fold_ll = {k: [] for k in FEATURE_SETS}
    for k in range(train_days, len(days)):
        tr = (S["day"] >= days[k - train_days]) & (S["day"] < days[k])
        te = S["day"] == days[k]
        for name, feats in FEATURE_SETS.items():
            if feats is None:
                p = phi(S["z"][te])
            else:
                X = design(S, feats)
                p = sigmoid(X[te] @ fit_logistic(X[tr], S["y"][tr]))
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


def calibrate(cs, train_days=14, save=True):
    S = build_samples(cs)
    ndays = len(np.unique(S["day"]))
    if ndays < 6:
        raise RuntimeError(f"only {ndays} days of usable data; need at least 6")
    train_days = min(train_days, max(3, ndays // 2))
    oos, fold_ll = walk_forward(S, train_days)
    mask = ~np.isnan(oos["raw"])
    y = S["y"][mask]
    res = {k: (logloss(v[mask], y), brier(v[mask], y)) for k, v in oos.items()}
    folds = len(fold_ll["raw"])
    mom_wins = sum(a < b for a, b in zip(fold_ll["z_mom"], fold_ll["z_only"]))
    if res["z_mom"][0] < res["z_only"][0] - 0.0005 and mom_wins >= 0.6 * folds:
        choice, why = "z_mom", f"momentum features improved out-of-sample log loss and won {mom_wins}/{folds} days"
    else:
        choice, why = "z_only", (f"momentum features did not earn their place (won {mom_wins}/{folds} days, "
                                 f"log loss {res['z_mom'][0]:.4f} vs {res['z_only'][0]:.4f}); kept the simpler model")
        if res["raw"][0] <= res["z_only"][0]:
            choice, why = "fair_value", why + ". Calibration fitting didn't help either, so the plain fair-value math is used"
    days = np.unique(S["day"])
    recent = S["day"] >= days[-train_days]
    key = "raw" if choice == "fair_value" else choice  # result key for the chosen model
    feats = FEATURE_SETS[choice] if choice != "fair_value" else ["zl"]
    coef = (fit_logistic(design(S, feats)[recent], S["y"][recent]) if choice != "fair_value"
            else np.array([0.0, 1.0]))
    model = {"type": choice, "features": feats, "coef": [round(float(c), 5) for c in coef],
             "trained_through": iso(int(days[-1]) * 86400 + 86400), "train_days": int(train_days),
             "oos_logloss": round(res[key][0], 5), "basis_sd": load_model().get("basis_sd")}
    if save:
        with open(MODEL_PATH, "w") as f:
            json.dump(model, f, indent=2)

    p = oos[key][mask]
    L = ["# BTC15 calibration backtest", "",
         f"Coinbase 1-min data, {ndays} days, {int(S['win'].max()) + 1} windows, "
         f"{mask.sum():,} out-of-sample predictions (walk-forward: train {train_days} days, test the next day).", "",
         "Target and outcome here use Coinbase as a stand-in for the CF Benchmarks index.", "",
         "| Model | Log loss (lower = better) | Brier | vs coin flip |", "|---|---|---|---|"]
    names = {"raw": "Fair value, no fitting", "z_only": "Fair value, calibrated", "z_mom": "Calibrated + momentum",
             "fair_value": "Fair value, no fitting"}
    for k in FEATURE_SETS:
        ll, br = res[k]
        L.append(f"| {names[k]} | {ll:.4f} | {br:.4f} | {100 * (1 - ll / COIN_FLIP_LL):.1f}% better |")
    L += ["", f"**Saved model: {names[choice]}** - {why}.", "",
          "## Reliability (does 70% mean 70%?)", "", "| Predicted | Count | Avg predicted | Actually happened |",
          "|---|---|---|---|"]
    for a, b, n, mp, fr in reliability_rows(p, y):
        L.append(f"| {a:.0%}-{b:.0%} | {n:,} | {mp:.1%} | {fr:.1%} |")
    L += ["", "## By time left", "", "| Min left | Avg confidence | Called right | Log loss |", "|---|---|---|---|"]
    tau = S["tau"][mask]
    for m in MINUTES:
        t = 900 - 60 * m
        sel = tau == t
        conf = np.maximum(p[sel], 1 - p[sel])
        hit = ((p[sel] >= 0.5) == (y[sel] == 1)).mean()
        L.append(f"| {t // 60} | {conf.mean():.1%} | {hit:.1%} | {logloss(p[sel], y[sel]):.4f} |")
    L += ["", "Read this right: late in a window the outcome is mostly decided, so high hit rates there are "
          "expected and the market knows it too. Calibration only tells you the odds are honest. "
          "Whether they beat the contract price is what `edge` tests."]
    return {"model": model, "report": "\n".join(L), "res": res, "choice": choice, "key": key,
            "reliability": reliability_rows(p, y)}


def run_backtest(days, train_days):
    end = int(time.time()) // 900 * 900 - 900
    start = end - (int(days) + 1) * 86400
    print(f"Downloading {days + 1} days of Coinbase 1-min candles...")
    cs = coinbase_candles(start, end)
    out = calibrate(cs, train_days)
    publish_report("backtest", out["report"])
    r = out["res"][out["key"]][0]
    ntfy("BTC15 backtest done", f"Saved {out['choice']} model. Out-of-sample log loss {r:.4f} "
         f"(coin flip 0.6931). Next: run edge to test against real contract prices.", priority=2,
         tags=["bar_chart"])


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
# Backtest 2: edge against real settled contracts
# ----------------------------------------------------------------------------


def best_side(p, yb, ya):
    """Return (side, prob_of_side, ask_of_side, edge_after_costs)."""
    cands = [("yes", p, ya), ("no", 1 - p, 1 - yb)]
    side, ps, ask = max(cands, key=lambda c: c[1] - c[2])
    return side, ps, ask, ps - (ask + CONFIG["SLIPPAGE"]) - CONFIG["FEE"]


def simulate(markets, th, delayed):
    pnl, fills, wins, missed = [], [], 0, 0
    for mk in markets:
        for s in mk["samples"]:
            if not (CONFIG["MIN_TAU"] <= s["tau"] <= CONFIG["MAX_TAU"]) or s["q"] is None:
                continue
            yb, ya = s["q"]
            if abs(s["p"] - (ya + yb) / 2) > CONFIG["SANITY"]:
                continue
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
            pnl.append((1.0 if win else 0.0) - fill - CONFIG["FEE"])
            fills.append(fill)
            break
    n = len(pnl)
    if n == 0:
        return {"n": 0, "missed": missed}
    a = np.array(pnl)
    se = float(a.std(ddof=1) / math.sqrt(n)) if n > 1 else float("nan")
    return {"n": n, "missed": missed, "win": wins / n, "fill": float(np.mean(fills)),
            "avg": float(a.mean()), "se": se, "t": float(a.mean() / se) if n > 1 and se > 0 else 0.0,
            "total": float(a.sum())}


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
    print(f"{len(mkts)} contracts. Downloading Coinbase candles...")
    cs = candles_fn(mkts[0]["open"] - 86400, mkts[-1]["close"] + 60)
    sig = vol_series(cs.c)
    lc = np.log(cs.c)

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
        for m in MINUTES:
            t, i, tau = d["open"] + 60 * int(m), d["i_o"] + int(m), 900 - 60 * int(m)
            sg = sig[i]
            z = float(fair_z(cs.c[i] + d["basis"], d["K"], sg, tau, basis_sd))
            m5 = (lc[i] - lc[i - 5]) / (sg * math.sqrt(5))
            m1 = (lc[i] - lc[i - 1]) / sg
            p = float(model_prob(model, z, m5, m1))
            q, qn = quote_at(d["q"], t), quote_at(d["q"], t + 60)
            d["samples"].append({"tau": tau, "p": p, "q": q, "qn": qn})
            if q:
                allp.append(p)
                ally.append(y)
                allm.append((q[0] + q[1]) / 2)

    if model.get("type") != "raw" and os.path.exists(MODEL_PATH):
        model["basis_sd"] = round(basis_sd, 2)
        with open(MODEL_PATH, "w") as f:
            json.dump(model, f, indent=2)

    ths = sorted({0.02, 0.04, 0.06, 0.08, 0.10, round(CONFIG["MIN_EDGE"], 2)})
    L = ["# BTC15 edge test vs real contract prices", "",
         f"{len(keep)} settled KXBTC15M contracts over the last {days} days "
         f"({dropped} dropped for target mismatch). Model: {model.get('type')}. "
         f"Costs assumed: {CONFIG['FEE'] * 100:.0f}c fee + {CONFIG['SLIPPAGE'] * 100:.0f}c Robinhood markup per contract.", "",
         f"Coinbase-vs-index gap moved by about ${basis_sd:.1f} within a window (used as extra uncertainty).", ""]
    if allp:
        llm, llk = logloss(allp, ally), logloss(np.clip(allm, 0.01, 0.99), ally)
        L += ["## Is the model sharper than the market?", "",
              f"On {len(allp):,} minute-by-minute snapshots: model log loss **{llm:.4f}**, "
              f"market (mid price) **{llk:.4f}**. Lower is better.",
              "If the market's number is lower, it already knows more than this model and any 'edge' "
              "the model sees is mostly its own error.", ""]
    L += ["## Paper trades (first alert per window, 1 contract)", ""]
    results = {}
    for label, delayed in (("Instant fill at the alert price", False),
                           ("Realistic: you order ~60 s after the push, limit at the alert's max price", True)):
        L += [f"**{label}**", "", "| Min edge | Trades | Won | Avg paid | Avg P&L | t-stat | Missed |",
              "|---|---|---|---|---|---|---|"]
        for th in ths:
            r = simulate(keep, th, delayed)
            results[(th, delayed)] = r
            if r["n"]:
                L.append(f"| {th * 100:.0f}c | {r['n']} | {r['win']:.1%} | {r['fill'] * 100:.1f}c | "
                         f"{r['avg'] * 100:+.2f}c | {r['t']:+.2f} | {r['missed']} |")
            else:
                L.append(f"| {th * 100:.0f}c | 0 | - | - | - | - | {r['missed']} |")
        L.append("")
    r = results[(round(CONFIG["MIN_EDGE"], 2), True)]
    if r["n"] < 30:
        verdict = f"Too few signals ({r['n']}) at your {CONFIG['MIN_EDGE'] * 100:.0f}c setting to judge. Run edge with more days."
    elif r["avg"] > 0 and r["t"] >= 2:
        verdict = (f"Promising: {r['avg'] * 100:+.1f}c/contract over {r['n']} realistic trades (t={r['t']:.1f}). "
                   "Paper-trade the live alerts for 2+ weeks before risking money.")
    elif r["avg"] > 0:
        verdict = (f"Not proven: {r['avg'] * 100:+.1f}c/contract over {r['n']} trades but t={r['t']:.1f} "
                   "(could easily be luck). Paper-trade only.")
    else:
        verdict = (f"No edge after costs: {r['avg'] * 100:+.1f}c/contract over {r['n']} realistic trades. "
                   "Don't trade these alerts with real money.")
    L += [f"## Verdict at your {CONFIG['MIN_EDGE'] * 100:.0f}c setting", "", verdict, "",
          "A t-stat under about 2 means the result is within normal luck. Past windows are not a promise about future ones."]
    md = "\n".join(L)
    publish_report("edge", md)
    ntfy("BTC15 edge test", verdict, priority=3, tags=["scales"])
    return {"report": md, "verdict": verdict, "results": results, "basis_sd": basis_sd}


# ----------------------------------------------------------------------------
# Live alert session
# ----------------------------------------------------------------------------

ALERT_COLS = ["time_utc", "ticker", "side", "model_p", "ask", "max_price", "edge", "tau_s",
              "spot_adj", "target", "target_src", "window_pt", "result", "pnl"]
POLL_COLS = ["time_utc", "ticker", "tau_s", "spot", "src", "target", "target_src", "basis", "sigma_1m",
             "z", "p_yes", "yes_bid", "yes_ask", "no_ask", "note"]


def append_csv(path, cols, row):
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in cols})


def live_momentum(cs, spot, now, sig):
    out = []
    for back in (300, 60):
        i = cs.i_end((int(now) - back) // 60 * 60)
        if i < 0 or i >= cs.n:
            out.append(0.0)
            continue
        mins = max(0.5, (now - (cs.t0 + 60 * (i + 1))) / 60.0)
        out.append(float((math.log(spot) - math.log(cs.c[i])) / (sig * math.sqrt(mins))))
    return out


def live(minutes=120, clock=time.time, sleep=time.sleep):
    minutes = min(float(minutes), 350.0)
    cfg = CONFIG
    model = load_model()
    basis_sd = model.get("basis_sd") or cfg["BASIS_SD"]
    os.makedirs(LOG_DIR, exist_ok=True)
    t_end = clock() + minutes * 60
    cs, cs_at, seen, n_alerts, errs, last_min = None, -1e18, {}, 0, 0, None
    ntfy("BTC15 session started",
         f"{int(minutes)} min. Model: {model.get('type')}"
         f"{' (not calibrated yet - run backtest)' if model.get('type') == 'raw' else ''}. "
         f"Alerts when edge >= {cfg['MIN_EDGE'] * 100:.0f}c after {cfg['FEE'] * 100:.0f}c fees.",
         priority=2, tags=["hourglass_flowing_sand"])
    while clock() < t_end:
        now = clock()
        try:
            if cs is None or now - cs_at >= 30:
                cs, cs_at = recent_candles(now), now
            mkt = current_market(now)
            if mkt is None:
                sleep(cfg["POLL"])
                continue
            d = parse_market(mkt)
            st = seen.setdefault(d["ticker"], {"alerted": False, "ticks": []})
            spot, src = spot_price(now)
            tau = d["close"] - now
            sig = float(vol_series(cs.c)[-1])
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
            m5, m1 = live_momentum(cs, spot, now, sig)
            p = float(model_prob(model, z, m5, m1))
            yb, ya = price_field(mkt, "yes_bid"), price_field(mkt, "yes_ask")
            valid = yb is not None and ya is not None and 0 < yb <= ya < 1
            note = ""
            if valid and cfg["MIN_TAU"] <= tau <= cfg["MAX_TAU"] and not st["alerted"]:
                side, ps, ask, edge = best_side(p, yb, ya)
                na = price_field(mkt, "no_ask")
                if side == "no" and na is not None and 0 < na < 1:
                    ask = na
                    edge = ps - (ask + cfg["SLIPPAGE"]) - cfg["FEE"]
                if abs(p - (ya + yb) / 2) > cfg["SANITY"]:
                    note = "sanity_skip"
                elif edge >= cfg["MIN_EDGE"]:
                    maxp = math.floor((ps - cfg["FEE"] - cfg["MIN_EDGE"]) * 100) / 100
                    send_alert(d, side, ps, ask, edge, maxp, S, K, ksrc, tau, model)
                    st["alerted"] = True
                    n_alerts += 1
                    note = "ALERT"
                    append_csv(os.path.join(LOG_DIR, "alerts.csv"), ALERT_COLS, {
                        "time_utc": iso(now), "ticker": d["ticker"], "side": side, "model_p": f"{ps:.4f}",
                        "ask": f"{ask:.4f}", "max_price": f"{maxp:.2f}", "edge": f"{edge:.4f}",
                        "tau_s": int(tau), "spot_adj": f"{S:.2f}", "target": f"{K:.2f}", "target_src": ksrc,
                        "window_pt": pt_label(d["open"], d["close"])})
            this_min = int(now // 60)
            if this_min != last_min or note:
                last_min = this_min
                day = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")
                append_csv(os.path.join(LOG_DIR, f"polls-{day}.csv"), POLL_COLS, {
                    "time_utc": iso(now), "ticker": d["ticker"], "tau_s": int(tau), "spot": f"{spot:.2f}",
                    "src": src, "target": f"{K:.2f}", "target_src": ksrc, "basis": f"{basis:.2f}",
                    "sigma_1m": f"{sig:.6f}", "z": f"{z:.3f}", "p_yes": f"{p:.4f}",
                    "yes_bid": yb if yb is not None else "", "yes_ask": ya if ya is not None else "",
                    "no_ask": price_field(mkt, "no_ask") or "", "note": note})
        except Exception as e:
            errs += 1
            print(f"[{iso(now)}] error #{errs}: {e}")
            if errs in (10, 100, 1000):
                ntfy("BTC15 data problems", f"{errs} errors so far. Latest: {str(e)[:200]}", priority=3,
                     tags=["warning"])
        sleep(cfg["POLL"])
    summary = score()
    ntfy("BTC15 session ended", f"{n_alerts} alert(s) this session.\n{summary}", priority=2,
         tags=["checkered_flag"])


def send_alert(d, side, ps, ask, edge, maxp, S, K, ksrc, tau, model):
    up = side == "yes"
    title = f"BTC 15m: {'YES (at/above)' if up else 'NO (below)'} up to {maxp * 100:.0f}c"
    lines = [
        f"Model {ps:.0%} vs ask {ask * 100:.0f}c = edge +{edge * 100:.0f}c after fees",
        f"BTC ~${S:,.0f} vs target ${K:,.2f} ({S - K:+,.0f})",
        f"{int(tau // 60)}:{int(tau % 60):02d} left in the {pt_label(d['open'], d['close'])} window",
        f"Pass if Robinhood shows more than {maxp * 100:.0f}c.",
    ]
    if ksrc == "estimated":
        lines.append("Target estimated from Coinbase - check it in the app.")
    if model.get("type") == "raw":
        lines.append("Model not calibrated yet - treat as a test.")
    ntfy(title, "\n".join(lines), priority=5 if edge >= 0.08 else 4,
         tags=["chart_with_upwards_trend" if up else "chart_with_downwards_trend"])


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
            win = res == r["side"].lower()
            r["result"] = res
            r["pnl"] = f"{(1.0 if win else 0.0) - float(r['ask']) - CONFIG['SLIPPAGE'] - CONFIG['FEE']:.4f}"
            changed = True
    if changed:
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=ALERT_COLS)
            w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, "") for k in ALERT_COLS})
    done = [r for r in rows if r.get("pnl")]
    if not done:
        return f"{len(rows)} alert(s) logged, none settled yet."
    pnl = np.array([float(r["pnl"]) for r in done])
    wins = sum(r["result"] == r["side"].lower() for r in done)
    expected = float(np.mean([float(r["model_p"]) for r in done]))
    se = float(pnl.std(ddof=1) / math.sqrt(len(pnl))) if len(pnl) > 1 else float("nan")
    summary = (f"All-time: {len(done)} settled alert(s), won {wins} ({wins / len(done):.0%}) vs model's "
               f"average {expected:.0%}. Paper P&L {pnl.mean() * 100:+.1f}c/contract after costs"
               + (f" (+/-{se * 100:.1f}c)" if se == se else "") + f", total ${pnl.sum():+.2f} per contract-size.")
    L = ["# BTC15 alert scorecard", "", summary, "",
         "Paper P&L assumes you paid the Kalshi ask + markup at alert time. Under ~100 alerts, treat it as noise.", "",
         "| Time (UTC) | Window | Side | Model | Ask | Result | P&L |", "|---|---|---|---|---|---|---|"]
    for r in rows[-25:][::-1]:
        L.append(f"| {r['time_utc']} | {r['window_pt']} | {r['side']} | {float(r['model_p']):.0%} | "
                 f"{float(r['ask']) * 100:.0f}c | {r.get('result') or 'pending'} | "
                 f"{(float(r['pnl']) * 100 if r.get('pnl') else 0):+.0f}c |")
    with open(os.path.join(LOG_DIR, "scorecard.md"), "w") as f:
        f.write("\n".join(L) + "\n")
    print(summary)
    return summary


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


def _synthetic(days=12, seed=7, t0=1767225600):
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


class _FakeAPI:
    def __init__(self):
        self.markets, self.quotes, self.results, self.open_market = [], {}, {}, None
        self.cs, self.now = None, 0

    def __call__(self, url, params=None, **kw):
        params = params or {}
        if "/candlesticks" in url:
            tk = url.split("/markets/")[1].split("/")[0]
            return {"candlesticks": [{"end_period_ts": ts, "yes_bid": {"close_dollars": f"{yb:.4f}"},
                                      "yes_ask": {"close_dollars": f"{ya:.4f}"}}
                                     for ts, yb, ya in self.quotes.get(tk, [])]}
        if "/products/BTC-USD/candles" in url:
            end = int(self.now) // 60 * 60
            out = []
            for t in range(end, end - 300 * 60, -60):
                i = (t - self.cs.t0) // 60
                if 0 <= i < self.cs.n:
                    out.append([t, self.cs.l[i], self.cs.h[i], self.cs.o[i], self.cs.c[i], 1.0])
            return out
        if "/products/BTC-USD/ticker" in url:
            i = (int(self.now) - self.cs.t0) // 60
            return {"price": str(self.cs.o[i]), "time": iso(int(self.now))}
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
    fails = []
    lines = []

    def check(name, cond, detail=""):
        lines.append(f"{'PASS' if cond else 'FAIL'}  {name}  {detail}")
        print(lines[-1])
        if not cond:
            fails.append(name)

    try:
        CONFIG.update(FEE=0.02, SLIPPAGE=0.01, MIN_EDGE=0.04, MIN_TAU=120, MAX_TAU=840, POLL=15, SANITY=0.25)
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

        # 2) calibration pipeline on synthetic data with NO real signal in momentum
        cs, sig_true = _synthetic()
        out = calibrate(cs, train_days=5, save=True)
        ll = out["res"]["z_only"][0]
        check("model is informative", ll < 0.60, f"(log loss {ll:.3f} vs coin flip 0.693)")
        rel = [abs(mp - fr) for a, b, n, mp, fr in out["reliability"] if n >= 400]
        check("probabilities are calibrated", max(rel) < 0.05, f"(worst bin gap {max(rel):.3f})")
        check("no fake momentum edge selected", out["choice"] != "z_mom", f"(chose {out['choice']})")

        # 3) edge test plumbing: a dumb market must show profit, a smart one must not
        api = _FakeAPI()
        get_json = api
        api.cs = cs
        t_end = cs.t0 + 60 * cs.n
        lc = np.log(cs.c)

        def make_markets(smart, seed):
            r = np.random.default_rng(seed)
            api.markets, api.quotes = [], {}
            for close in range(t_end - 2 * 86400, t_end - 899, 900):
                i_o, i_c = cs.i_end(close - 900), cs.i_end(close)
                K = cs.ohlc4[i_o] + 6.0
                exp = cs.ohlc4[i_c] + 6.0 + r.normal(0, 2)
                tk = f"KXBTC15M-T{close}"
                api.markets.append({"ticker": tk, "close_time": iso(close), "floor_strike": round(K, 2),
                                    "result": "yes" if exp >= K else "no", "expiration_value": f"{exp:.2f}"})
                q = []
                for m in range(0, 16):
                    t = close - 900 + 60 * m
                    if smart:
                        i = i_o + m
                        pt = float(phi(fair_z(cs.c[i] + 6.0, K, sig_true[i], max(900 - 60 * m, 1))))
                        ya = float(np.clip(round(pt + 0.005 + r.normal(0, 0.01), 2), 0.01, 0.99))
                    else:
                        ya = 0.51
                    q.append((t, round(ya - 0.01, 2), ya))
                api.quotes[tk] = q

        make_markets(False, 3)
        dumb = edge_backtest(days=2, now=t_end, candles_fn=lambda a, b: cs, pause=0)
        r = dumb["results"][(0.04, False)]
        check("edge test catches a mispriced market", r["n"] > 50 and r["avg"] > 0.04 and r["t"] > 2,
              f"({r['n']} trades, {r['avg'] * 100:+.1f}c avg, t={r['t']:+.1f})")
        check("basis noise estimated", 0.5 < dumb["basis_sd"] < 5, f"(${dumb['basis_sd']:.2f})")
        make_markets(True, 4)
        smart = edge_backtest(days=2, now=t_end, candles_fn=lambda a, b: cs, pause=0)
        r = smart["results"][(0.04, True)]
        check("no false edge vs a well-priced market", r["n"] == 0 or r["t"] < 2.5,
              f"({r['n']} trades, t={r.get('t', 0):+.2f})")

        # 4) live session with a fake clock and a mispriced contract
        model = load_model()
        target = None
        for close in range(t_end - 900 * 40, t_end - 900 * 5, 900):
            now = close - 600
            i_o = cs.i_end(close - 900)
            i_now = (now - cs.t0) // 60
            sig = float(vol_series(cs.c[:i_now])[-1])
            z = float(fair_z(cs.o[i_now], cs.ohlc4[i_o], sig, 600, model.get("basis_sd") or CONFIG["BASIS_SD"]))
            if 1.0 < z < 1.6:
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
        clock = {"t": float(now)}
        api.now = now

        def fake_sleep(sec):
            clock["t"] += sec
            api.now = clock["t"]

        pushes.clear()
        live(minutes=1.5, clock=lambda: clock["t"], sleep=fake_sleep)
        alerts = [t for t, m in pushes if t.startswith("BTC 15m")]
        check("live session sends exactly one alert per window", len(alerts) == 1, f"({alerts})")
        check("alert picks the underpriced side", bool(alerts) and "YES" in alerts[0])
        with open(os.path.join(LOG_DIR, "alerts.csv")) as f:
            row = list(csv.DictReader(f))[-1]
        exp_pnl = 1 - float(row["ask"]) - 0.03
        check("scorecard grades the alert", row["result"] == "yes" and abs(float(row["pnl"]) - exp_pnl) < 1e-6,
              f"(pnl {row['pnl']})")
        check("session pushes start/end notices", any("started" in t for t, _ in pushes)
              and any("ended" in t for t, _ in pushes))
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
    ntfy("BTC15 selftest", verdict + (" - your phone gets pushes." if not fails else ""), priority=3,
         tags=["white_check_mark" if not fails else "x"])
    return not fails


# ----------------------------------------------------------------------------


def main():
    ap = argparse.ArgumentParser(description="BTC 15-minute contract alert assistant")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("live", help="run an alert session")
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
    if a.cmd == "live":
        live(a.minutes)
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
