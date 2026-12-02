#!/usr/bin/env python3
"""Backtest: liquidity sweep -> market structure shift (MSS) -> limit entry, on US stocks.

Daily bars (5 years, adjusted for splits and dividends), an hourly variant (Yahoo's 730 days) and 5, 15 and
30-minute bars (regular session; Alpaca's market data when ALPACA_API_KEY_ID / ALPACA_API_SECRET_KEY are set,
years of history, else Yahoo's last 60 days). Same rules and parameters on every timeframe.
Clean-room: public concepts only (swing pivots, sweep, MSS, fair value gap, ATR). Closed bars only,
nothing after a signal is used to make it. Research, never orders: it reads public charts and
writes a report. It does not import or call trader-broker.

Rules (the defaults, fixed before the out-of-sample years were looked at):

  1. Swings     a pivot with `swing_len` (5) bars on each side: the high strictly above the
                `swing_len` highs before it and at least the `swing_len` after it (lows mirrored).
                Known at the close of the 5th bar after the pivot, usable from the next bar.
  2. Sweep      a bar trades through a confirmed, not yet traded-through swing low and closes back
                above it (a LONG idea; a swing high and a close back under it: SHORT). Every level
                the bar traded through is spent. While a sweep waits for its MSS, other sweeps are
                ignored; a close back beyond the swept level cancels it; it expires when no MSS
                came within `sweep_expiry` (10) bars. A bar that sweeps both sides is skipped.
  3. MSS        a close above the latest swing high (pivot after the sweep bar, confirmed before
                the closing bar) for a long; a close under the latest swing low for a short.
                Literal rule: the same N=5 swings. Variant (`--mss-swing-len 2`, declared before any
                result, see MSS_VARIANTS): 2-bar fractals, because N=5 leaves almost no setups.
  4. Entry      the MSS bar is the displacement candle. Its fair value gap needs the next bar:
                low of the bar after > high of the bar before (long). Limit at the gap's near edge
                (the low of the bar after). No gap: limit at 50% of the leg from the sweep extreme
                (lowest low from the sweep bar to the MSS bar) to the highest high of that leg.
                The order is placed at the close of the bar after the MSS.
  5. Stop       sweep extreme -/+ `stop_atr` (0.25) x ATR(14) (Wilder) at placement.
                Target `target_r` (2) x the risk from the limit price.
  6. Invalid    the price reaches the target before the entry (also a bar that touches both, as
                the order inside the bar is unknown), touches the stop before a fill (also an open
                through it), or no fill in `fill_expiry` (10) bars. Also when the placement bar
                already closed beyond the stop or the target.
  7. Exits      a bar that touches stop and target is a stop. An open through the stop (or the
                target) exits at the open. A limit filled on a gap fills at the open (better).
  8. Time       out at the close of the 7th trading day after the fill day (`time_stop_days`).
  9. One setup  per symbol at a time (a waiting sweep, a working order or an open trade).
                Shorts run in the backtest only and are reported apart: Fintual only buys.

Quality Q (0-100, five parts of 20, fixed in advance, transparent, our own):
  displacement  MSS bar body / ATR, full at 1.5 ATR
  sweep depth   (swept level - extreme) / ATR, full at 0.5 ATR
  trend         20 when the placement close is on the trade's side of EMA(200), else 0
  gap           0 without a FVG; 10 + 10 x gap size / (0.5 ATR) with one
  room          distance from the entry to the nearest untouched opposite swing, full at 2R
                (20 when there is none)

Baseline: for every filled trade, one entry at the close of a random bar of the same symbol, side and
period, with the same stop distance in ATR, the same 2R target, the same exits and costs (seed fixed),
and the same draw repeated `--baseline-draws` times for the spread of the random average.

    python3 trader-analyst/sweep_stocks.py                              # daily + hourly, 40 stocks
    python3 trader-analyst/sweep_stocks.py --interval 1d --report docs/backtest_sweep_stocks.md \\
        --csv docs/backtest_sweep_stocks_trades.csv
    python3 trader-analyst/sweep_stocks.py --interval intradia --report docs/backtest_sweep_stocks_intradia.md
    python3 trader-analyst/sweep_stocks.py --offline DIR                # saved <SYM>-1d.json / -1h.json / -5m.json

Standard library only.
"""

import argparse
import csv
import datetime
import gzip
import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# 40 liquid, varied US stocks (sectors: tech, communication, financials, health, consumer, energy,
# industrials, utilities). Chosen today: survivors only (survivorship bias, see the report).
SYMBOLS = ("AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "AMD", "ORCL", "CRM", "ADBE", "INTC", "NFLX",
           "JPM", "BAC", "GS", "V", "MA",
           "JNJ", "UNH", "PFE", "LLY", "MRK", "ABBV",
           "WMT", "COST", "KO", "PEP", "MCD", "NKE", "HD", "DIS", "TSLA",
           "XOM", "CVX", "CAT", "BA", "LMT", "UPS",
           "VZ", "NEE")

PARAMS = {"swing_len": 5, "mss_swing_len": None, "sweep_expiry": 10, "fill_expiry": 10, "atr_len": 14,
          "stop_atr": 0.25, "target_r": 2.0, "time_stop_days": 7, "ema_len": 200}
# The literal rule (MSS on an N=5 swing formed after the sweep, inside the 10-bar expiry) leaves very few
# setups: the swing needs 5 bars on its right to be confirmed. Measured on the setup funnel only (no
# results looked at): of 2,745 daily sweeps, 34 could reach an MSS. So a single variant is declared
# here, before any result: the MSS breaks a 2-bar fractal (Williams) instead. Same everything else.
MSS_VARIANTS = (None, 2)
COMMISSION_PCT = 0.05            # per side, percent of the price
SLIPPAGE_PCT = 0.05              # per side: together the 0.1% per side default
YEARS = 5
IS_YEARS = 3                     # first 3 years in sample, last 2 out of sample
HOURLY_IS_SHARE = 0.6            # the hourly variant keeps the same 3:2 split of its own span
WARMUP_DAYS = 420                # calendar days fetched before the 5 years, for EMA(200) and swings
SEED = 20261202
BASELINE_DRAWS = 1000
MIN_TRADES = 30
Q_BUCKETS = ((0, 40), (40, 60), (60, 80), (80, 101))

INTRADAY = ("5m", "15m", "30m")
INTERVALS = ("1d", "1h") + INTRADAY
GROUPS = {"both": ("1d", "1h"), "intradia": INTRADAY, "all": INTERVALS}
LABELS = {"1d": ("diarias", "Diario"), "1h": ("1 hora", "1 hora"), "5m": ("5 minutos", "5 minutos"),
          "15m": ("15 minutos", "15 minutos"), "30m": ("30 minutos", "30 minutos")}
SESSION = (datetime.time(9, 30), datetime.time(16, 0))   # regular session: Alpaca also serves extended hours
SOURCES = {}                                             # interval -> where its bars came from

UA = "Mozilla/5.0 (compatible; research-backtest/1.0)"
HOSTS = ("query2", "query1")
EPOCH = datetime.datetime(1970, 1, 1)
CLOSE_MIN = 16 * 60 + 15         # a session counts as closed 15 minutes after the bell


class DataError(Exception):
    pass


# ---------------------------------------------------------------- time

def _nth_sunday(year, month, n):
    d = datetime.date(year, month, 1)
    d += datetime.timedelta(days=(6 - d.weekday()) % 7)
    return d + datetime.timedelta(weeks=n - 1)


def to_eastern(utc):
    """Naive UTC -> naive New York time (US DST rule since 2007)."""
    y = utc.year
    start = datetime.datetime.combine(_nth_sunday(y, 3, 2), datetime.time(7, 0))
    end = datetime.datetime.combine(_nth_sunday(y, 11, 1), datetime.time(6, 0))
    return utc + datetime.timedelta(hours=-4 if start <= utc < end else -5)


def parse_now(text):
    """'YYYY-MM-DD HH:MM' New York time -> naive New York time; None -> now."""
    if not text:
        return to_eastern(datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0, tzinfo=None))
    return datetime.datetime.strptime(text.strip(), "%Y-%m-%d %H:%M")


def last_closed_day(now_et):
    """The last date whose session is surely over at `now_et` (weekends skipped, holidays have no bars)."""
    d = now_et.date()
    if now_et.hour * 60 + now_et.minute < CLOSE_MIN:
        d -= datetime.timedelta(days=1)
    while d.weekday() >= 5:
        d -= datetime.timedelta(days=1)
    return d


def add_years(d, n):
    try:
        return d.replace(year=d.year + n)
    except ValueError:                       # 29 February
        return d.replace(year=d.year + n, day=28)


# ---------------------------------------------------------------- data

def _get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def chart_url(sym, interval, host, period1=None, period2=None, rng=None):
    q = urllib.parse.quote(sym.upper().replace(".", "-"))
    if interval == "1d":
        return ("https://%s.finance.yahoo.com/v8/finance/chart/%s?period1=%d&period2=%d&interval=1d"
                "&events=div%%2Csplits" % (host, q, period1, period2))
    return "https://%s.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=%s" % (
        host, q, rng or "730d", interval)


def _marketdata():
    """trader-scanner/marketdata.py (Alpaca market data, read only), or None."""
    m = sys.modules.get("trader_marketdata")
    if m is None:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "trader-scanner",
                            "marketdata.py")
        if not os.path.exists(path):
            return None
        import importlib.util
        spec = importlib.util.spec_from_file_location("trader_marketdata", path)
        m = importlib.util.module_from_spec(spec)
        sys.modules["trader_marketdata"] = m
        spec.loader.exec_module(m)
    return m


def fetch(sym, interval, period1=None, period2=None, pause=0.4, rng=None):
    """Yahoo's chart; 5/15/30-minute bars from Alpaca's market data first when its keys are set (years of
    history instead of Yahoo's 60 days)."""
    if interval in INTRADAY:
        md = _marketdata()
        if md is not None and md.enabled():
            text = md.yahoo_like(chart_url(sym, interval, HOSTS[0], rng=rng))
            if text is not None:
                SOURCES[interval] = "Alpaca (sip, %s)" % rng
                return text
    last = None
    for host in HOSTS:
        for attempt in (0, 1):
            try:
                text = _get(chart_url(sym, interval, host, period1, period2, rng))
                time.sleep(pause)
                SOURCES.setdefault(interval, "Yahoo (%s)" % (rng or ("5 anos" if interval == "1d" else "730d")))
                return text
            except urllib.error.HTTPError as e:
                last = "HTTP %d" % e.code
                if e.code == 429 and attempt == 0:
                    time.sleep(5)
                    continue
                break
            except (urllib.error.URLError, OSError) as e:
                last = str(e)
                break
    raise DataError("Yahoo: %s %s: %s" % (sym, interval, last))


def read_file(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as fh:
        return fh.read()


def find_file(folder, sym, interval):
    for name in ("%s-%s.json" % (sym, interval), "%s-%s.json.gz" % (sym, interval)):
        p = os.path.join(folder, name)
        if os.path.exists(p):
            return p
    return None


def load_text(sym, interval, offline=None, cache=None, period1=None, period2=None, rng=None):
    """A Yahoo-shaped chart: from --offline DIR, else the cache, else the network (then cached).
    Intraday files carry their range in the name (<SYM>-5m-60d.json); offline also takes <SYM>-5m.json."""
    tag = "%s-%s" % (interval, rng) if interval in INTRADAY else interval
    if offline:
        p = find_file(offline, sym, tag) or find_file(offline, sym, interval)
        if not p:
            raise DataError("no %s-%s.json in %s" % (sym, tag, offline))
        SOURCES.setdefault(interval, "archivos guardados (%s)" % offline)
        return read_file(p)
    if cache:
        p = find_file(cache, sym, tag)
        if p:
            SOURCES.setdefault(interval, "cache (%s)" % tag)
            return read_file(p)
    text = fetch(sym, interval, period1, period2, rng=rng)
    if cache:
        os.makedirs(cache, exist_ok=True)
        with open(os.path.join(cache, "%s-%s.json" % (sym, tag)), "w", encoding="utf-8") as fh:
            fh.write(text)
    return text


def chart_result(text, sym):
    try:
        data = json.loads(text)
        res = data["chart"]["result"]
    except (ValueError, KeyError, TypeError):
        raise DataError("Yahoo returned no chart for %s" % sym)
    if not res:
        raise DataError("Yahoo has no data for %s" % sym)
    return res[0]


def parse_chart(result, last_day, factors=None):
    """Yahoo chart -> (bars oldest first, dropped count). Prices adjusted for splits and dividends:
    daily bars by adjclose / close; hourly bars (no adjclose) by the daily factor of their date
    (`factors`). Bars missing a price, or with high < low, are dropped; nothing after `last_day`."""
    stamps = result.get("timestamp") or []
    ind = result.get("indicators") or {}
    q = (ind.get("quote") or [{}])[0] or {}
    adj = ((ind.get("adjclose") or [{}])[0] or {}).get("adjclose")
    cols = [q.get(k) or [] for k in ("open", "high", "low", "close", "volume")]
    out, seen, dropped, last_f = [], set(), 0, 1.0
    rows = []
    for i, ts in enumerate(stamps):
        vals = [c[i] if i < len(c) else None for c in cols]
        rows.append((ts, vals, adj[i] if adj and i < len(adj) else None))
    for ts, (o, h, l, c, v), a in rows:
        if ts is None:
            continue
        t = to_eastern(EPOCH + datetime.timedelta(seconds=int(ts)))
        day = t.date()
        if day > last_day:
            continue
        if factors is not None and not SESSION[0] <= t.time() < SESSION[1]:
            continue                                      # pre-market and after-hours bars
        if None in (o, h, l, c) or h < l or c <= 0:
            dropped += 1
            continue
        key = day if factors is None else t
        if key in seen:
            continue
        seen.add(key)
        if factors is None:
            f = (a / c) if a else 1.0
        else:
            f = factors.get(day, last_f)
        last_f = f
        hi, lo = max(h, o, c), min(l, o, c)
        out.append({"t": t, "day": day, "o": o * f, "h": hi * f, "l": lo * f, "c": c * f, "v": v or 0})
    out.sort(key=lambda b: b["t"])
    return out, dropped


def daily_factors(result):
    stamps = result.get("timestamp") or []
    ind = result.get("indicators") or {}
    closes = ((ind.get("quote") or [{}])[0] or {}).get("close") or []
    adj = ((ind.get("adjclose") or [{}])[0] or {}).get("adjclose") or []
    out = {}
    for i, ts in enumerate(stamps):
        if ts is None or i >= len(closes) or i >= len(adj) or not closes[i] or not adj[i]:
            continue
        out[to_eastern(EPOCH + datetime.timedelta(seconds=int(ts))).date()] = adj[i] / closes[i]
    return out


# ---------------------------------------------------------------- indicators

def atr_series(bars, n=14):
    """Wilder's ATR; the value at i uses bars 0..i."""
    out = [None] * len(bars)
    trs = []
    a = None
    for i, b in enumerate(bars):
        tr = b["h"] - b["l"] if i == 0 else max(b["h"] - b["l"], abs(b["h"] - bars[i - 1]["c"]),
                                                abs(b["l"] - bars[i - 1]["c"]))
        trs.append(tr)
        if i == n - 1:
            a = sum(trs) / n
        elif i >= n:
            a = (a * (n - 1) + tr) / n
        out[i] = a
    return out


def ema_series(values, n):
    out = [None] * len(values)
    if len(values) < n:
        return out
    k = 2.0 / (n + 1)
    e = sum(values[:n]) / n
    out[n - 1] = e
    for i in range(n, len(values)):
        e = values[i] * k + e * (1 - k)
        out[i] = e
    return out


def mirror(bars):
    """The short side as a long on negated prices: highs become lows."""
    return [{"t": b["t"], "day": b["day"], "o": -b["o"], "h": -b["l"], "l": -b["h"], "c": -b["c"],
             "v": b["v"]} for b in bars]


def pivots(bars, n, key):
    """Confirmed swing lows (key 'l') or highs (key 'h'): {confirm_index: [(pivot_index, level)]}.
    A low strictly under the n lows before it and at or under the n after it (highs mirrored)."""
    out = {}
    for p in range(n, len(bars) - n):
        v = bars[p][key]
        left = [bars[k][key] for k in range(p - n, p)]
        right = [bars[k][key] for k in range(p + 1, p + n + 1)]
        if key == "l":
            ok = all(x > v for x in left) and all(x >= v for x in right)
        else:
            ok = all(x < v for x in left) and all(x <= v for x in right)
        if ok:
            out.setdefault(p + n, []).append((p, v))
    return out


# ---------------------------------------------------------------- the strategy

def quality(X, s, m, level, extreme, entry, risk, atr, ema, P, fvg_size, room):
    """Q 0-100 and its five parts (see the docstring). X is the side's view (long-shaped)."""
    body = max(0.0, X[m]["c"] - X[m]["o"]) / atr
    disp = 20.0 * min(1.0, body / 1.5)
    depth = 20.0 * min(1.0, max(0.0, level - extreme) / atr / 0.5)
    trend = 20.0 if (ema is not None and X[P]["c"] > ema) else 0.0
    gap = 0.0 if fvg_size is None else 10.0 + 10.0 * min(1.0, fvg_size / atr / 0.5)
    room_s = 20.0 if room is None else 20.0 * min(1.0, max(0.0, room) / risk / 2.0)
    parts = {"q_disp": disp, "q_depth": depth, "q_trend": trend, "q_fvg": gap, "q_room": room_s}
    return sum(parts.values()), parts


def walk_trade(X, sess, last_of_session, f, fill_price, stop, target, time_stop_days):
    """Manage an open long-shaped trade from the bar after the fill bar `f`.
    Returns (exit index, exit price, reason)."""
    limit_sess = sess[f] + time_stop_days
    for k in range(f + 1, len(X)):
        b = X[k]
        if b["o"] <= stop:
            return k, b["o"], "stop_gap"
        if b["o"] >= target:
            return k, b["o"], "target_gap"
        if b["l"] <= stop:
            return k, stop, "stop"
        if b["h"] >= target:
            return k, target, "target"
        if sess[k] >= limit_sess and last_of_session[k]:
            return k, b["c"], "time"
    return len(X) - 1, X[-1]["c"], "end_of_data"


def sessions(bars):
    sess, last, n = [], [], -1
    for i, b in enumerate(bars):
        if i == 0 or b["day"] != bars[i - 1]["day"]:
            n += 1
        sess.append(n)
    for i in range(len(bars)):
        last.append(i == len(bars) - 1 or bars[i + 1]["day"] != bars[i]["day"])
    return sess, last


def run_symbol(bars, params=None, start_day=None, funnel=None):
    """Every setup the rules make on one symbol's bars, oldest first (setups placed before
    `start_day` are warm-up and left out). Each one is a dict; real prices, not mirrored.
    `funnel` (a dict) counts the sweeps from `start_day` on and what became of them."""
    p = dict(PARAMS, **(params or {}))
    n = p["swing_len"]
    views = {"long": bars, "short": mirror(bars)}
    atr = atr_series(bars, p["atr_len"])
    ema_l = ema_series([b["c"] for b in bars], p["ema_len"])
    ema = {"long": ema_l, "short": [None if e is None else -e for e in ema_l]}
    lows = {s: pivots(views[s], n, "l") for s in views}       # liquidity under the price, per view
    highs = {s: pivots(views[s], p["mss_swing_len"] or n, "h") for s in views}   # structure the MSS breaks
    sess, last_of_session = sessions(bars)
    active = {"long": [], "short": []}                        # untouched swing lows of each view
    conf_highs = {"long": [], "short": []}                    # confirmed swing highs (pivot, level)
    other = {"long": "short", "short": "long"}
    first_day = start_day or bars[0]["day"]
    out = []
    state = None
    busy_until = -1                                           # an open trade blocks new sweeps until its exit
    for i in range(len(bars)):
        # 1) the working setup reads bar i
        if state is not None:
            side = state["side"]
            X = views[side]
            stage = state["stage"]
            if stage == "swept":
                b = X[i]
                state["extreme"] = min(state["extreme"], b["l"])
                state["leg_high"] = max(state["leg_high"], b["h"])
                ref = None
                if conf_highs[side] and conf_highs[side][-1][0] > state["s"]:
                    ref = conf_highs[side][-1][1]             # the latest swing high, formed after the sweep
                if ref is not None and b["c"] > ref:
                    state.update(stage="mss", m=i, mss_level=ref)
                    count(funnel, state, bars, first_day, "mss")
                elif b["c"] < state["level"]:
                    count(funnel, state, bars, first_day, "cancelled")
                    state = None                              # failed sweep: not a setup
                elif i - state["s"] >= p["sweep_expiry"]:
                    count(funnel, state, bars, first_day, "expired")
                    state = None                              # no MSS in time: not a setup
            elif stage == "mss":
                place_order(state, X, i, atr, ema[side], active[other[side]], p)
            elif stage == "pending":
                pending_bar(state, X, i, p)
            if state is not None and state["stage"] == "filling":
                k, px, why = walk_trade(X, sess, last_of_session, state["fill_i"], state["fill_price"],
                                        state["stop"], state["target"], p["time_stop_days"])
                state.update(stage="closed", exit_i=k, exit_price=px, exit_reason=why)
            if state is not None and state["stage"] in ("closed", "invalid"):
                if bars[state["P"]]["day"] >= first_day:
                    out.append(record(state, bars))
                busy_until = state.get("exit_i", i)
                state = None
        # 2) a new sweep at bar i (levels confirmed before bar i)
        if state is None and i >= busy_until and atr[i] is not None:
            hits = {}
            for side in ("long", "short"):
                b = views[side][i]
                swept = [lvl for lvl in active[side] if b["l"] < lvl < b["c"]]
                if swept:
                    hits[side] = min(swept)
            if len(hits) == 1:                                # both sides in one bar: ambiguous, skipped
                side, lvl = list(hits.items())[0]
                b = views[side][i]
                state = {"side": side, "stage": "swept", "s": i, "level": lvl, "extreme": b["l"],
                         "leg_high": b["h"]}
                count(funnel, state, bars, first_day, "sweeps")
        spend_levels(views, active, i)
        add_pivots(lows, highs, active, conf_highs, i)
    return out                                                # an order still working at the end is left out


def count(funnel, state, bars, first_day, what):
    if funnel is not None and bars[state["s"]]["day"] >= first_day:
        key = (state["side"], what)
        funnel[key] = funnel.get(key, 0) + 1


def spend_levels(views, active, i):
    for side in ("long", "short"):
        lo = views[side][i]["l"]
        active[side] = [lvl for lvl in active[side] if not lo < lvl]


def add_pivots(lows, highs, active, conf_highs, i):
    for side in ("long", "short"):
        for _, lvl in lows[side].get(i, ()):
            active[side].append(lvl)
        for piv, lvl in highs[side].get(i, ()):
            conf_highs[side].append((piv, lvl))


def place_order(state, X, P, atr, ema, opp_active, p):
    """At the close of bar P (= MSS + 1): the limit, stop, target and Q."""
    m, s = state["m"], state["s"]
    a = atr[P]
    fvg_size = None
    if X[P]["l"] > X[m - 1]["h"]:
        entry, kind, fvg_size = X[P]["l"], "fvg", X[P]["l"] - X[m - 1]["h"]
    else:
        entry, kind = state["extreme"] + 0.5 * (state["leg_high"] - state["extreme"]), "50pct"
    stop = state["extreme"] - p["stop_atr"] * a
    risk = entry - stop
    target = entry + p["target_r"] * risk
    above = [-lvl for lvl in opp_active if -lvl > entry]      # the opposite side's untouched swings
    room = (min(above) - entry) if above else None
    q, parts = quality(X, s, m, state["level"], state["extreme"], entry, risk, a, ema[P], P, fvg_size, room)
    state.update(stage="pending", P=P, entry=entry, kind=kind, stop=stop, target=target, risk=risk,
                 risk_atr=risk / a, atr=a, q=q, parts=parts, fvg_size=fvg_size)
    c = X[P]["c"]
    if c <= stop:
        state.update(stage="invalid", status="stop_before_fill")
    elif c >= target:
        state.update(stage="invalid", status="target_before_fill")


def pending_bar(state, X, j, p):
    """A working limit order reads bar j: it stays 'pending', turns 'invalid', fills ('filling': the
    trade is open after this bar) or fills and exits in the same bar ('closed')."""
    b = X[j]
    entry, stop, target = state["entry"], state["stop"], state["target"]
    if b["o"] <= stop:
        state.update(stage="invalid", status="stop_before_fill")
        return
    if b["o"] >= target:
        state.update(stage="invalid", status="target_before_fill")
        return
    if b["o"] <= entry:                                        # a gap fills the limit at the open
        fill = b["o"]
    elif b["l"] <= entry:
        if b["h"] >= target and b["l"] > stop:                 # entry and target in one bar: order unknown
            state.update(stage="invalid", status="target_before_fill", same_bar=True)
            return
        fill = entry
    elif b["h"] >= target:
        state.update(stage="invalid", status="target_before_fill")
        return
    else:
        if j - state["P"] >= p["fill_expiry"]:
            state.update(stage="invalid", status="expired")
        return
    state.update(status="filled", fill_i=j, fill_price=fill)
    if b["l"] <= stop:                                         # filled and stopped in the fill bar
        state.update(stage="closed", exit_i=j, exit_price=stop, exit_reason="stop")
    elif fill == b["o"] and b["h"] >= target:                  # filled at the open, then the target
        state.update(stage="closed", exit_i=j, exit_price=target, exit_reason="target")
    else:
        state["stage"] = "filling"


def record(state, bars):
    """The setup in real prices (a short's mirrored prices flipped back)."""
    sg = 1.0 if state["side"] == "long" else -1.0
    r = {"side": state["side"], "sweep_day": bars[state["s"]]["t"], "mss_day": bars[state["m"]]["t"],
         "placed": bars[state["P"]]["t"], "P": state["P"], "kind": state["kind"],
         "entry": sg * state["entry"], "stop": sg * state["stop"], "target": sg * state["target"],
         "risk": state["risk"], "risk_atr": state["risk_atr"], "q": state["q"], "status": state["status"],
         "same_bar": bool(state.get("same_bar"))}
    r.update(state["parts"])
    if state["status"] == "filled":
        r.update(fill_t=bars[state["fill_i"]]["t"], fill_i=state["fill_i"], fill_price=sg * state["fill_price"],
                 exit_t=bars[state["exit_i"]]["t"], exit_i=state["exit_i"], exit_price=sg * state["exit_price"],
                 exit_reason=state["exit_reason"],
                 r_gross=(state["exit_price"] - state["fill_price"]) / state["risk"])
    return r


def net_r(t, cost_pct):
    """R after costs: `cost_pct` percent of the price on each side."""
    return t["r_gross"] - cost_pct / 100.0 * (abs(t["fill_price"]) + abs(t["exit_price"])) / t["risk"]


# ---------------------------------------------------------------- baseline

def random_trade(X, atr, sess, last, i, risk_atr, p):
    entry = X[i]["c"]
    risk = risk_atr * atr[i]
    stop, target = entry - risk, entry + p["target_r"] * risk
    k, px, why = walk_trade(X, sess, last, i, entry, stop, target, p["time_stop_days"])
    return {"fill_price": entry, "exit_price": px, "risk": risk, "r_gross": (px - entry) / risk, "exit_reason": why}


class Baseline(object):
    """Random entries matched to the strategy's filled trades (symbol, side, period, stop in ATR)."""

    def __init__(self, data, p):
        self.p = p
        self.ctx = {}
        for sym, d in data.items():
            bars = d["bars"]
            atr = atr_series(bars, p["atr_len"])
            sess, last = sessions(bars)
            views = {"long": bars, "short": mirror(bars)}
            idx = {}
            for per in ("IS", "OOS"):
                lo, hi = d["periods"][per]
                idx[per] = [i for i, b in enumerate(bars) if lo <= b["day"] <= hi and atr[i] and i < len(bars) - 1]
            self.ctx[sym] = (views, atr, sess, last, idx)

    def draw(self, trades, rng, cost_pct):
        out = []
        for t in trades:
            views, atr, sess, last, idx = self.ctx[t["symbol"]]
            pool = idx[t["period"]]
            if not pool:
                continue
            i = pool[rng.randrange(len(pool))]
            rt = random_trade(views[t["side"]], atr, sess, last, i, t["risk_atr"], self.p)
            out.append(net_r(rt, cost_pct))
        return out


# ---------------------------------------------------------------- metrics

def summarize(setups, cost_pct):
    n = len(setups)
    filled = [t for t in setups if t["status"] == "filled"]
    f = len(filled)
    rs = [net_r(t, cost_pct) for t in sorted(filled, key=lambda t: (t["exit_t"], t["fill_t"]))]
    wins = sum(r for r in rs if r > 0)
    losses = -sum(r for r in rs if r < 0)
    peak = cum = dd = 0.0
    for r in rs:
        cum += r
        peak = max(peak, cum)
        dd = max(dd, peak - cum)
    mean = sum(rs) / f if f else None
    se = (sum((r - mean) ** 2 for r in rs) / (f - 1) / f) ** 0.5 if f > 1 else None

    def pct(k, base):
        return 100.0 * k / base if base else None

    reasons = {}
    for t in filled:
        reasons[t["exit_reason"]] = reasons.get(t["exit_reason"], 0) + 1
    inv = {}
    for t in setups:
        if t["status"] != "filled":
            inv[t["status"]] = inv.get(t["status"], 0) + 1
    return {"setups": n, "filled": f, "inv": n - f, "inv_pct": pct(n - f, n), "fill_pct": pct(f, n),
            "inv_target": inv.get("target_before_fill", 0), "inv_stop": inv.get("stop_before_fill", 0),
            "inv_expired": inv.get("expired", 0) + inv.get("no_data", 0),
            "tgt_pct": pct(reasons.get("target", 0) + reasons.get("target_gap", 0), f),
            "stop_pct": pct(reasons.get("stop", 0) + reasons.get("stop_gap", 0), f),
            "gap_stops": reasons.get("stop_gap", 0),
            "time_pct": pct(reasons.get("time", 0) + reasons.get("end_of_data", 0), f),
            "exp": mean, "se": se, "pf": (wins / losses) if losses else (None if not wins else float("inf")),
            "dd": dd, "total": sum(rs), "rs": rs}


def fnum(x, fmt="%+.3f", none="-"):
    if x is None:
        return none
    if x == float("inf"):
        return "inf"
    return fmt % x


def fpct(x):
    return "-" if x is None else "%.0f%%" % x


# ---------------------------------------------------------------- the run

def load_symbol(sym, interval, last_day, args):
    """(bars, dropped) for one symbol, or raises DataError."""
    p1 = int((datetime.datetime.combine(add_years(last_day, -YEARS) - datetime.timedelta(days=WARMUP_DAYS),
                                        datetime.time(0)) - EPOCH).total_seconds())
    p2 = int((datetime.datetime.combine(last_day + datetime.timedelta(days=2), datetime.time(0)) - EPOCH)
             .total_seconds())
    daily = chart_result(load_text(sym, "1d", args.offline, args.cache, p1, p2), sym)
    if interval == "1d":
        return parse_chart(daily, last_day)
    rng = args.intraday_range if interval in INTRADAY else None
    intra = chart_result(load_text(sym, interval, args.offline, args.cache, rng=rng), sym)
    return parse_chart(intra, last_day, factors=daily_factors(daily))


def periods_for(bars, interval, last_day, p):
    """{'IS': (first, last day), 'OOS': (...)} and the day setups start being counted."""
    if interval == "1d":
        start = add_years(last_day, -YEARS) + datetime.timedelta(days=1)
        split = add_years(start, IS_YEARS)
        return {"IS": (start, split - datetime.timedelta(days=1)), "OOS": (split, last_day)}, start
    warm = min(len(bars) - 1, p["ema_len"])
    start = bars[warm]["day"]
    split = start + datetime.timedelta(days=int((last_day - start).days * HOURLY_IS_SHARE))
    return {"IS": (start, split - datetime.timedelta(days=1)), "OOS": (split, last_day)}, start


def rule_name(mss_len):
    return "literal" if not mss_len else "fractal%d" % mss_len


def rule_title(mss_len, p):
    if not mss_len:
        return "regla literal (MSS sobre swing N=%d)" % p["swing_len"]
    return "variante pre-registrada (MSS sobre fractal de %d velas)" % mss_len


def load_interval(interval, symbols, last_day, args, p, log):
    data, missing = {}, []
    for sym in symbols:
        try:
            bars, dropped = load_symbol(sym, interval, last_day, args)
        except DataError as e:
            missing.append((sym, str(e)))
            log("  %s %s: %s" % (interval, sym, e))
            continue
        if len(bars) < 300:
            missing.append((sym, "%d bars" % len(bars)))
            continue
        per, start = periods_for(bars, interval, last_day, p)
        data[sym] = {"bars": bars, "periods": per, "dropped": dropped, "start": start}
        log("  %s %s: %d bars" % (interval, sym, len(bars)))
    return data, missing


def run_rule(data, interval, p, funnel=None):
    setups = []
    for sym, d in data.items():
        per = d["periods"]
        for t in run_symbol(d["bars"], p, d["start"], funnel):
            day = t["placed"].date()
            t["period"] = "IS" if per["IS"][0] <= day <= per["IS"][1] else "OOS"
            t["symbol"] = sym
            t["interval"] = interval
            t["rule"] = rule_name(p["mss_swing_len"])
            setups.append(t)
    return setups


def baseline_block(base, trades, cost, draws, seed):
    """One matched random draw (the baseline) and `draws` more for its spread."""
    rng = random.Random(seed)
    first = base.draw(trades, rng, cost)
    means = []
    for _ in range(draws):
        rs = base.draw(trades, rng, cost)
        if rs:
            means.append(sum(rs) / len(rs))
    means.sort()
    return {"exp": sum(first) / len(first) if first else None, "n": len(first), "means": means}


def group(setups, interval=None, side=None, period=None, symbol=None):
    return [t for t in setups if (interval is None or t["interval"] == interval) and (side is None or t["side"] == side)
            and (period is None or t["period"] == period) and (symbol is None or t["symbol"] == symbol)]


HEAD = ("| Grupo | Setups | Invalid. | Llenados | Llegan 2R | Stop | Tiempo | Expect. R | +-1 EE | PF | Max DD R |"
        " Base azar R |\n|---|---|---|---|---|---|---|---|---|---|---|---|")


def row(name, s, base=None):
    warn = " (!)" if s["filled"] < MIN_TRADES else ""
    return "| %s | %d | %s | %d (%s)%s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
        name, s["setups"], fpct(s["inv_pct"]), s["filled"], fpct(s["fill_pct"]), warn, fpct(s["tgt_pct"]),
        fpct(s["stop_pct"]), fpct(s["time_pct"]), fnum(s["exp"]), fnum(s["se"], "%.3f"), fnum(s["pf"], "%.2f"),
        fnum(s["dd"], "%.1f"), fnum(base["exp"]) if base else "-")


def interval_label(interval):
    return LABELS[interval][0]


def report(results, args, p, last_day, cost):
    L = []
    w = L.append
    w("# Backtest: barrido de liquidez -> MSS -> entrada limite, acciones de EE. UU.")
    w("")
    w("Generado por `python3 trader-analyst/sweep_stocks.py` (solo libreria estandar, nunca coloca ordenes ni "
      "toca trader-broker). Datos hasta el cierre del %s (la fuente de cada seccion se indica en ella). Costos: %.2f%% por lado (comision %.2f%% + "
      "slippage %.2f%%). Semilla de la linea base: %d." % (last_day.isoformat(), cost, args.commission_pct,
                                                          args.slippage_pct, args.seed))
    w("")
    w("Parametros (fijados antes de correr el fuera de muestra, no se ajustaron despues): swings N=%d, barrido "
      "expira a %d velas, MSS sobre el ultimo swing contrario formado tras el barrido, entrada limite en el FVG de "
      "la vela de desplazamiento o 50%% del tramo, stop = extremo del barrido -/+ %.2f ATR(%d), objetivo %.0fR, "
      "orden expira a %d velas, time stop al dia habil %d, un setup por simbolo a la vez." % (
          p["swing_len"], p["sweep_expiry"], p["stop_atr"], p["atr_len"], p["target_r"], p["fill_expiry"],
          p["time_stop_days"]))
    w("")
    w("Simbolos (%d): %s." % (len(args.symbols), ", ".join(args.symbols)))
    w("")
    w("## Resumen")
    w("")
    w("Largos = lo unico operable en Fintual; cortos solo en el backtest. Expectancy neta de costos. (!) = menos "
      "de %d trades." % MIN_TRADES)
    w("")
    w("| Velas | Regla | Lado | Periodo | Setups | Trades | Expect. R | Azar (1er sorteo) R | Azar promedio R |"
      " Sorteos >= estrategia |")
    w("|---|---|---|---|---|---|---|---|---|---|")
    for res in results:
        for side in ("long", "short"):
            for period in ("IS", "OOS"):
                s = summarize(group(res["setups"], side=side, period=period), cost)
                b = res["base"].get((side, period)) or {}
                ms = b.get("means") or []
                ge = (sum(1 for x in ms if x >= s["exp"]) / float(len(ms))) if ms and s["exp"] is not None else None
                w("| %s | %s | %s | %s | %d | %d%s | %s | %s | %s | %s |" % (
                    interval_label(res["interval"]), "literal N=%d" % p["swing_len"] if not res["mss_len"]
                    else "fractal %d" % res["mss_len"], "Largos" if side == "long" else "Cortos",
                    "en muestra" if period == "IS" else "FUERA de muestra", s["setups"], s["filled"],
                    " (!)" if s["filled"] < MIN_TRADES else "", fnum(s["exp"]), fnum(b.get("exp")),
                    fnum(sum(ms) / len(ms)) if ms else "-", fpct(None if ge is None else 100 * ge)))
    w("")
    w("### Veredicto general (largos fuera de muestra, lo operable en Fintual)")
    w("")
    for res in results:
        lines = verdict(res, cost)
        w("- %s, %s: %s" % (LABELS[res["interval"]][1], rule_title(res["mss_len"], p),
                            lines[0][len("- Largos: "):]))
    w("")
    for res in results:
        interval = res["interval"]
        setups = res["setups"]
        name = "%s, %s" % ("Velas diarias" if interval == "1d" else "Velas de " + LABELS[interval][0],
                            rule_title(res["mss_len"], p))
        per = res["periods"]
        w("## %s" % name)
        w("")
        if res["missing"]:
            w("Sin datos suficientes: %s." % ", ".join("%s (%s)" % m for m in res["missing"]))
            w("")
        w("En muestra: %s a %s. Fuera de muestra: %s a %s. Barras descartadas por datos faltantes o malos: %d." % (
            per["IS"][0], per["IS"][1], per["OOS"][0], per["OOS"][1], res["dropped"]))
        if interval == "1h":
            w("Yahoo entrega 730 dias de velas de 1 hora: la division 3:2 se aplica a ese periodo; los precios se "
              "ajustan por dividendos con el factor diario de cada fecha. Las expiraciones (10 velas) son en horas; "
              "el time stop sigue siendo 7 dias habiles.")
        elif interval in INTRADAY:
            w("Velas de %s de %s, solo la sesion regular (9:30 a 16:00 de Nueva York). Las primeras %d velas son "
              "calentamiento (EMA200) y el resto se parte 3:2 en el tiempo. Mismas reglas y parametros que en "
              "diario: las expiraciones (10 velas) son de %s; el time stop sigue siendo 7 dias habiles. Precios "
              "ajustados por dividendos con el factor diario de cada fecha." % (
                  LABELS[interval][0], res.get("source", "?"), p["ema_len"], LABELS[interval][0]))
        w("")
        w("### Totales")
        w("")
        w("Largos = lo unico operable en Fintual. Cortos solo en el backtest, aparte. (!) = menos de %d trades: "
          "no concluyente. Expectancy y PF netos de costos. Base azar = misma cantidad de entradas en dias "
          "aleatorios, mismo stop en ATR y objetivo 2R, mismas salidas y costos." % MIN_TRADES)
        w("")
        w(HEAD)
        for side, label in (("long", "LARGOS"), ("short", "CORTOS (solo backtest)")):
            for period in ("IS", "OOS"):
                key = (side, period)
                s = summarize(group(setups, side=side, period=period), cost)
                w(row("%s %s" % (label, "en muestra" if period == "IS" else "fuera de muestra"), s,
                      res["base"].get(key)))
        w("")
        fn = res.get("funnel") or {}
        for side, label in (("long", "largos"), ("short", "cortos")):
            g = group(setups, side=side)
            ra = sorted(t["risk_atr"] for t in g)
            med = ra[len(ra) // 2] if ra else None
            w("Embudo %s (barridos desde el inicio del periodo; setups contados por fecha de la orden): %d barridos -> %d cancelados (cierre de vuelta mas alla del "
              "nivel) y %d expirados sin MSS -> %d MSS -> %d setups contados. Riesgo mediano: %s ATR, asi que 2R "
              "pide un movimiento de unas %s ATR antes del time stop." % (
                  label, fn.get((side, "sweeps"), 0), fn.get((side, "cancelled"), 0), fn.get((side, "expired"), 0),
                  fn.get((side, "mss"), 0), len(g), fnum(med, "%.1f"), fnum(None if med is None else 2 * med, "%.1f")))
            w("")
        w("Invalidaciones (setups no llenados), por motivo:")
        w("")
        w("| Grupo | Objetivo antes de la entrada | Stop antes de llenarse | Sin llenarse en %d velas |" %
          p["fill_expiry"])
        w("|---|---|---|---|")
        for side, label in (("long", "Largos"), ("short", "Cortos")):
            for period in ("IS", "OOS"):
                s = summarize(group(setups, side=side, period=period), cost)
                w("| %s %s | %d | %d | %d |" % (label, period, s["inv_target"], s["inv_stop"], s["inv_expired"]))
        same = sum(1 for t in setups if t.get("same_bar"))
        w("")
        w("De los invalidados por objetivo, %d tocaron entrada y objetivo en la misma vela (orden interno "
          "desconocido: se cuentan como invalidados, no como ganadores)." % same)
        w("")
        w("### Linea base al azar (%d sorteos adicionales con la misma semilla inicial)" % args.baseline_draws)
        w("")
        w("| Grupo | Estrategia R | Azar (1er sorteo) R | Azar promedio R | Azar p5 a p95 | Sorteos >= estrategia |")
        w("|---|---|---|---|---|---|")
        for side in ("long", "short"):
            for period in ("IS", "OOS"):
                s = summarize(group(setups, side=side, period=period), cost)
                b = res["base"].get((side, period))
                if not b or not b["means"] or s["exp"] is None:
                    w("| %s %s | %s | - | - | - | - |" % (side, period, fnum(s["exp"])))
                    continue
                ms = b["means"]
                ge = sum(1 for x in ms if x >= s["exp"]) / float(len(ms))
                w("| %s %s | %s | %s | %s | %s a %s | %.0f%% |" % (
                    "Largos" if side == "long" else "Cortos", period, fnum(s["exp"]), fnum(b["exp"]),
                    fnum(sum(ms) / len(ms)), fnum(ms[int(0.05 * len(ms))]), fnum(ms[int(0.95 * len(ms)) - 1]),
                    100 * ge))
        w("")
        w("### Por rango de calidad Q (largos y cortos por separado)")
        w("")
        w("| Lado | Periodo | Q | Setups | Llenados | Llegan 2R | Expect. R | PF |")
        w("|---|---|---|---|---|---|---|---|")
        for side in ("long", "short"):
            for period in ("IS", "OOS"):
                for lo, hi in Q_BUCKETS:
                    g = [t for t in group(setups, side=side, period=period) if lo <= t["q"] < hi]
                    s = summarize(g, cost)
                    w("| %s | %s | %d-%d | %d | %d%s | %s | %s | %s |" % (
                        "Largos" if side == "long" else "Cortos", period, lo, min(hi, 100), s["setups"], s["filled"],
                        " (!)" if s["filled"] < MIN_TRADES else "", fpct(s["tgt_pct"]), fnum(s["exp"]),
                        fnum(s["pf"], "%.2f")))
        w("")
        w("### Por tipo de entrada")
        w("")
        w("| Lado | Periodo | Entrada | Setups | Llenados | Expect. R |")
        w("|---|---|---|---|---|---|")
        for side in ("long", "short"):
            for period in ("IS", "OOS"):
                for kind in ("fvg", "50pct"):
                    g = [t for t in group(setups, side=side, period=period) if t["kind"] == kind]
                    s = summarize(g, cost)
                    w("| %s | %s | %s | %d | %d | %s |" % ("Largos" if side == "long" else "Cortos", period,
                                                          "FVG" if kind == "fvg" else "50% del tramo", s["setups"],
                                                          s["filled"], fnum(s["exp"])))
        w("")
        w("### Sensibilidad a costos (largos, expectancy R)")
        w("")
        w("| Costo por lado | En muestra | Fuera de muestra |")
        w("|---|---|---|")
        for c in (0.0, 0.1, 0.2):
            a = summarize(group(setups, side="long", period="IS"), c)
            b = summarize(group(setups, side="long", period="OOS"), c)
            w("| %.1f%% | %s | %s |" % (c, fnum(a["exp"]), fnum(b["exp"])))
        w("")
        w("### Por simbolo")
        w("")
        w("Setups / llenados / expectancy R neta. Con tan pocos trades por simbolo, ninguna fila es concluyente "
          "por si sola.")
        w("")
        w("| Simbolo | Largos IS | Largos OOS | Cortos IS | Cortos OOS | Llegan 2R (todos) | Stop | Tiempo | PF todos |"
          " Max DD R |")
        w("|---|---|---|---|---|---|---|---|---|---|")
        for sym in args.symbols:
            if sym not in res["data"]:
                continue
            cells = []
            for side in ("long", "short"):
                for period in ("IS", "OOS"):
                    s = summarize(group(setups, side=side, period=period, symbol=sym), cost)
                    cells.append("%d / %d / %s" % (s["setups"], s["filled"], fnum(s["exp"], "%+.2f")))
            a = summarize(group(setups, symbol=sym), cost)
            w("| %s | %s | %s | %s | %s | %s |" % (sym, " | ".join(cells), fpct(a["tgt_pct"]), fpct(a["stop_pct"]),
                                                  fpct(a["time_pct"]), "%s | %s" % (fnum(a["pf"], "%.2f"),
                                                                                    fnum(a["dd"], "%.1f"))))
        w("")
        w("### Veredicto: %s, %s" % (LABELS[interval][1].lower(), rule_title(res["mss_len"], p)))
        w("")
        for line in verdict(res, cost):
            w(line)
        w("")
    w("## Limitaciones")
    w("")
    for line in LIMITS:
        w("- " + line)
    short = [r for r in results if r["interval"] in INTRADAY and args.intraday_range == "60d"]
    if short:
        w("- Velas de 5, 15 y 30 minutos: solo %s a %s (los 60 dias que entrega Yahoo). Es un solo regimen de "
          "mercado de unas semanas: el fuera de muestra son ~24 dias de bolsa. Con las claves de Alpaca (workflow "
          "Investigacion, estudio sweep-acciones) el mismo codigo corre sobre 5 anos." % (
              short[0]["periods"]["IS"][0], short[0]["periods"]["OOS"][1]))
    w("")
    return "\n".join(L)


LIMITS = (
    "Sesgo de supervivencia: las 40 acciones se eligieron hoy entre las grandes y liquidas; las que quebraron o "
    "salieron del indice no estan.",
    "Velas OHLC: dentro de una vela no se sabe el orden de los precios. Se resuelve siempre en contra de la "
    "estrategia (stop antes que objetivo; entrada y objetivo en la misma vela = invalidado).",
    "Precios ajustados de Yahoo (fuente gratuita, no oficial): un dividendo ajustado cambia levemente los niveles "
    "historicos respecto de lo que se veia ese dia.",
    "Llenado de limites: se supone lleno al tocar el precio; en la realidad un toque exacto puede no llenar "
    "(sesgo a favor de la estrategia).",
    "Un setup por simbolo a la vez y sin limite de capital entre simbolos: no es una simulacion de cartera.",
    "Q es una puntuacion propia y transparente, fijada antes de los resultados; no es la de ningun indicador "
    "comercial.",
)


def verdict(res, cost):
    out = []
    for side, label in (("long", "Largos"), ("short", "Cortos (solo backtest)")):
        s_is = summarize(group(res["setups"], side=side, period="IS"), cost)
        s = summarize(group(res["setups"], side=side, period="OOS"), cost)
        b = res["base"].get((side, "OOS"))
        if s["exp"] is None:
            out.append("- %s: sin trades fuera de muestra." % label)
            continue
        txt = "- %s: fuera de muestra %d trades, expectancy %s R (+-%s), en muestra %s R." % (
            label, s["filled"], fnum(s["exp"]), fnum(s["se"], "%.3f"), fnum(s_is["exp"]))
        if s["filled"] < MIN_TRADES:
            txt += " ADVERTENCIA: menos de %d trades, el resultado no es concluyente." % MIN_TRADES
        if b and b["means"]:
            ms = b["means"]
            avg = sum(ms) / len(ms)
            ge = sum(1 for x in ms if x >= s["exp"]) / float(len(ms))
            if abs(s["exp"] - avg) < 0.02:
                txt += (" Practicamente IGUAL a la linea base al azar (azar %s R en promedio, diferencia menor a "
                        "0.02 R): ninguna ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo."
                        % fnum(avg))
            elif s["exp"] < avg:
                txt += (" NO supera a la linea base al azar (azar %s R en promedio): la estrategia no muestra "
                        "ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo." % fnum(avg))
            elif ge > 0.05:
                txt += (" Supera al azar en promedio (%s R) pero %.0f%% de los sorteos al azar lo igualan o "
                        "superan: la diferencia no es estadisticamente distinguible del azar." % (fnum(avg), 100 * ge))
            else:
                txt += (" Supera al azar (%s R; solo %.0f%% de los sorteos lo igualan)." % (fnum(avg), 100 * ge))
            if s["exp"] <= 0:
                txt += " Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos."
        out.append(txt)
    return out


CSV_COLS = ("interval", "rule", "symbol", "side", "period", "sweep_day", "mss_day", "placed", "kind", "entry", "stop",
            "target", "risk", "risk_atr", "q", "q_disp", "q_depth", "q_trend", "q_fvg", "q_room", "status", "same_bar",
            "fill_t", "fill_price", "exit_t", "exit_price", "exit_reason", "r_gross", "r_net")


def write_csv(path, setups, cost):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(CSV_COLS)
        for t in sorted(setups, key=lambda t: (t["interval"], t["rule"], t["symbol"], t["placed"])):
            vals = []
            for c in CSV_COLS:
                v = net_r(t, cost) if c == "r_net" and t["status"] == "filled" else t.get(c, "")
                if isinstance(v, datetime.datetime):
                    v = v.strftime("%Y-%m-%d" if t["interval"] == "1d" else "%Y-%m-%d %H:%M")
                elif isinstance(v, float):
                    v = "%.4f" % v
                vals.append(v)
            wr.writerow(vals)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sweep -> MSS -> limit backtest on US stocks (research, no orders).")
    ap.add_argument("--interval", default="both",
                    help="1d, 1h, 5m, 15m, 30m, comma-separated, or both (1d,1h, the default), intradia "
                         "(5m,15m,30m), all")
    ap.add_argument("--intraday-range", default=None,
                    help="history of the 5/15/30-minute bars (default: 5y with Alpaca keys, else 60d, Yahoo's limit)")
    ap.add_argument("--symbols", help="comma-separated (default: the 40 in SYMBOLS)")
    ap.add_argument("--offline", help="folder with saved Yahoo charts <SYM>-1d.json(.gz) / <SYM>-1h.json(.gz)")
    ap.add_argument("--cache", default=os.path.join("trader", "sweep_stocks_cache"),
                    help="where downloaded charts are kept (default trader/sweep_stocks_cache, git-ignored)")
    ap.add_argument("--now", help="New York time 'YYYY-MM-DD HH:MM' (default: now)")
    ap.add_argument("--commission-pct", type=float, default=COMMISSION_PCT)
    ap.add_argument("--slippage-pct", type=float, default=SLIPPAGE_PCT)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--baseline-draws", type=int, default=BASELINE_DRAWS)
    ap.add_argument("--report", help="write the Markdown report here (default: print it)")
    ap.add_argument("--csv", help="write every setup and trade here")
    ap.add_argument("--mss-swing-len", default=",".join(str(v or 0) for v in MSS_VARIANTS),
                    help="swing length(s) of the structure the MSS breaks, comma-separated; 0 = the same N as the "
                         "sweep swings (the literal rule). Default: 0,2 (literal + the declared variant)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)
    args.mss_swing_len = [int(v) or None for v in args.mss_swing_len.split(",") if v.strip()]
    args.symbols = [s.strip().upper() for s in args.symbols.split(",")] if args.symbols else list(SYMBOLS)
    intervals = GROUPS.get(args.interval) or tuple(v.strip() for v in args.interval.split(",") if v.strip())
    bad = [v for v in intervals if v not in INTERVALS]
    if bad:
        ap.error("unknown interval %s (use %s)" % (", ".join(bad), ", ".join(INTERVALS + tuple(GROUPS))))
    if args.intraday_range is None:
        md = _marketdata() if not args.offline else None
        args.intraday_range = "5y" if md is not None and md.enabled() else "60d"
    p = dict(PARAMS)
    cost = args.commission_pct + args.slippage_pct
    last_day = last_closed_day(parse_now(args.now))

    def log(msg):
        if not args.quiet:
            print(msg, file=sys.stderr)

    results, all_setups = [], []
    for interval in intervals:
        data, missing = load_interval(interval, args.symbols, last_day, args, p, log)
        if not data:
            log("%s: no data" % interval)
            continue
        base = Baseline(data, p)
        for mss_len in args.mss_swing_len:
            pr = dict(p, mss_swing_len=mss_len)
            funnel = {}
            setups = run_rule(data, interval, pr, funnel)
            log("%s %s: %d setups" % (interval, rule_name(mss_len), len(setups)))
            bres = {}
            for side in ("long", "short"):
                for period in ("IS", "OOS"):
                    trades = [t for t in group(setups, side=side, period=period) if t["status"] == "filled"]
                    bres[(side, period)] = baseline_block(base, trades, cost, args.baseline_draws, args.seed)
            any_sym = next(iter(data.values()))
            results.append({"interval": interval, "mss_len": mss_len, "setups": setups, "data": data, "funnel": funnel,
                            "source": SOURCES.get(interval, "?"),
                            "missing": missing, "base": bres, "periods": any_sym["periods"],
                            "dropped": sum(d["dropped"] for d in data.values())})
            all_setups.extend(setups)
    if not results:
        print("no data for any symbol", file=sys.stderr)
        return 1
    text = report(results, args, p, last_day, cost)
    if args.report:
        d = os.path.dirname(args.report)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(args.report, "w", encoding="utf-8") as fh:
            fh.write(text)
        log("report: %s" % args.report)
    else:
        print(text)
    if args.csv:
        write_csv(args.csv, all_setups, cost)
        log("csv: %s" % args.csv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
