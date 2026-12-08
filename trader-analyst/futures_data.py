#!/usr/bin/env python3
"""Years of 5 minute bars for the Nasdaq 100 and the S&P 500 around the clock (pre-market included), for the box
studies on the indexes themselves instead of their ETFs. Standard library only.

    python3 trader-analyst/futures_data.py --out DIR [--years 10] [--cache DIR]

Source: Dukascopy's free historical feed of its index CFDs (USATECH.IDX = Nasdaq 100, USA500.IDX = S&P 500),
one compressed file of 1 minute candles per day (UTC). They trade almost 24 hours like the futures (NQ, ES),
which the cash indexes do not (no 09:00-09:30 pre-market box). Writes DIR/NQ.json.gz and DIR/ES.json.gz in
Yahoo's chart shape, so `--offline DIR` of the box studies reads them as the symbols NQ and ES.

Before they are used they are checked against the real futures (Yahoo NQ=F / ES=F, 5 minute bars, last 60
days): the 09:00-09:30 box and the first close out of it after 09:30, day by day.

Public market data only. Research, never orders.
"""

import argparse
import concurrent.futures
import datetime
import gzip
import json
import lzma
import os
import struct
import sys
import time
import urllib.error
import urllib.request

FEED = "https://datafeed.dukascopy.com/datafeed/%s/%04d/%02d/%02d/BID_candles_min_1.bi5"
INSTRUMENTS = {"NQ": "USATECHIDXUSD", "ES": "USA500IDXUSD"}
YAHOO = {"NQ": "NQ=F", "ES": "ES=F"}
UA = {"User-Agent": "Mozilla/5.0 (research script)"}
REC = struct.Struct(">5if")             # seconds from the day's start, open, close, low, high (points), volume


def decode(raw, day, scale):
    """One day file -> [(unix seconds, o, h, l, c, v)] of 1 minute candles."""
    if not raw:
        return []
    data = lzma.decompress(raw)
    t0 = int((datetime.datetime.combine(day, datetime.time()) - datetime.datetime(1970, 1, 1)).total_seconds())
    out = []
    for k in range(0, len(data) - REC.size + 1, REC.size):
        dt, o, c, lo, hi, v = REC.unpack_from(data, k)
        out.append((t0 + dt, o / scale, hi / scale, lo / scale, c / scale, v))
    return out


def get(url, tries=3):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return b""
            if k == tries - 1:
                raise
        except (urllib.error.URLError, OSError):
            if k == tries - 1:
                raise
        time.sleep(1.5 * (k + 1))
    return b""


def day_file(inst, day, cache):
    """The raw day file, from the cache when it is there (an empty file: no trading that day)."""
    path = os.path.join(cache, inst, day.isoformat() + ".bi5") if cache else None
    if path and os.path.exists(path):
        with open(path, "rb") as fh:
            return fh.read()
    raw = get(FEED % (inst, day.year, day.month - 1, day.day))
    if path and day < datetime.date.today() - datetime.timedelta(days=2):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(raw)
    return raw


def to_5m(minutes):
    """1 minute candles -> 5 minute bars (by the clock, UTC = New York minutes)."""
    out, cur = [], None
    for t, o, h, l, c, v in sorted(minutes):
        k = t - t % 300
        if cur is None or cur[0] != k:
            if cur is not None:
                out.append(cur)
            cur = [k, o, h, l, c, v]
        else:
            cur[2] = max(cur[2], h)
            cur[3] = min(cur[3], l)
            cur[4] = c
            cur[5] += v
    if cur is not None:
        out.append(cur)
    return out


def chart_doc(sym, bars):
    return {"chart": {"result": [{"meta": {"symbol": sym, "source": "dukascopy"},
                                  "timestamp": [b[0] for b in bars],
                                  "indicators": {"quote": [{"open": [b[1] for b in bars], "high": [b[2] for b in bars],
                                                            "low": [b[3] for b in bars], "close": [b[4] for b in bars],
                                                            "volume": [b[5] for b in bars]}]}}]}}


def yahoo(sym, rng, interval):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/%s?interval=%s&range=%s" % (sym, interval, rng)
    doc = json.loads(get(url))
    res = doc["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    return [(t, o, h, l, c) for t, o, h, l, c in zip(res["timestamp"], q["open"], q["high"], q["low"], q["close"])
            if None not in (o, h, l, c)]


def pick_scale(raw_close, ref):
    """Dukascopy stores prices as integers: the power of ten that puts them next to the futures price."""
    return min((10 ** k for k in range(7)), key=lambda s: abs(raw_close / float(s) - ref))


def ny(ts):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "trader-scanner"))
    import scan                                                          # noqa: E402 (the repo's own time zones)
    return scan.ts_to_eastern(ts)


def box_day(bars):
    """{day: (box high, box low, first direction out after 09:30 until 10:25 or 0)} from (ts, o, h, l, c)."""
    by = {}
    for t, o, h, l, c in bars:
        e = ny(t)
        by.setdefault(e.date(), []).append((e.time(), h, l, c))
    out = {}
    for d, xs in by.items():
        box = [x for x in xs if datetime.time(9, 0) <= x[0] < datetime.time(9, 30)]
        if len(box) < 6:
            continue
        hi, lo = max(x[1] for x in box), min(x[2] for x in box)
        k = 0
        for tm, h, l, c in sorted(xs):
            if datetime.time(9, 30) <= tm <= datetime.time(10, 25):
                if c > hi or c < lo:
                    k = 1 if c > hi else -1
                    break
        out[d] = (hi, lo, k)
    return out


def check(sym, mine):
    """The CFD's box and breakout against the real futures, day by day (last 60 days)."""
    try:
        fut = yahoo(YAHOO[sym], "60d", "5m")
    except Exception as e:                                               # noqa: BLE001
        print("  %s: sin futuros de Yahoo para comparar (%s)" % (sym, type(e).__name__))
        return
    a, b = box_day([(x[0], x[1], x[2], x[3], x[4]) for x in mine]), box_day(fut)
    days = sorted(set(a) & set(b))
    if not days:
        print("  %s: sin dias en comun para comparar" % sym)
        return
    same = sum(1 for d in days if a[d][2] == b[d][2])
    both = [d for d in days if a[d][2] and b[d][2]]
    size = [abs((a[d][0] - a[d][1]) - (b[d][0] - b[d][1])) / max(1e-9, b[d][0] - b[d][1]) for d in days]
    base = [(b[d][0] + b[d][1]) / 2 - (a[d][0] + a[d][1]) / 2 for d in days]
    size.sort()
    base.sort()
    print("  %s contra %s: %d dias; misma senal (o ninguna) %d (%.0f%%); con senal en ambos, misma direccion %d de %d;"
          " tamano de la caja distinto en %.0f%% (mediana); futuro menos CFD %.1f puntos (mediana)" % (
              sym, YAHOO[sym], len(days), same, 100.0 * same / len(days),
              sum(1 for d in both if a[d][2] == b[d][2]), len(both), 100 * size[len(size) // 2], base[len(base) // 2]))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Nasdaq 100 / S&P 500 5 minute bars around the clock (Dukascopy CFDs).")
    ap.add_argument("--out", required=True)
    ap.add_argument("--years", type=float, default=10.0)
    ap.add_argument("--cache")
    ap.add_argument("--symbols", default="NQ,ES")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    end = datetime.date.today()
    start = end - datetime.timedelta(days=int(365.25 * a.years))
    days = [start + datetime.timedelta(days=k) for k in range((end - start).days + 1)]
    days = [d for d in days if d.weekday() != 5]                         # Saturdays: closed
    print("Datos de los indices (Dukascopy, CFD de indices) %s a %s, comparados con los futuros de Yahoo." % (start, end))
    for sym in [s.strip().upper() for s in a.symbols.split(",") if s.strip()]:
        inst = INSTRUMENTS[sym]
        t0 = time.time()
        stats = {"ok": 0, "fail": 0, "t": time.time()}

        def one(d):
            if stats["fail"] >= 30 and stats["fail"] > stats["ok"]:
                return d, None                       # the feed is not answering: stop asking (see the counts)
            try:
                r = day_file(inst, d, a.cache)
                stats["ok"] += 1
            except Exception as e:                                       # noqa: BLE001 (timeouts, refusals)
                stats["fail"] += 1
                if stats["fail"] <= 3:
                    print("    %s %s: %s %s" % (sym, d, type(e).__name__, str(e)[:120]), flush=True)
                r = None
            n = stats["ok"] + stats["fail"]
            if n % 250 == 0:
                print("    %s: %d de %d dias (%d fallaron), %.0fs" % (sym, n, len(days), stats["fail"],
                                                                     time.time() - stats["t"]), flush=True)
            return d, r
        with concurrent.futures.ThreadPoolExecutor(a.workers) as ex:
            raws = list(ex.map(one, days))
        failed = [d for d, r in raws if r is None]
        if failed:
            print("  %s: %d de %d dias no se pudieron bajar (se reintentan en la proxima corrida, el resto queda en"
                  " cache)" % (sym, len(failed), len(days)))
        if len(failed) > 0.02 * len(days):
            print("  %s: demasiados dias sin bajar para un estudio confiable" % sym)
            continue
        raws = [(d, r) for d, r in raws if r is not None]
        # the scale, from the last day with data against the futures' last daily close
        last = next(((d, r) for d, r in reversed(raws) if r), None)
        if last is None:
            print("  %s: sin datos" % sym)
            continue
        probe = decode(last[1], last[0], 1)
        ref = yahoo(YAHOO[sym], "5d", "1d")[-1][4]
        scale = pick_scale(probe[-1][4], ref)
        bars, empty = [], 0
        for d, raw in raws:                                              # day by day: 1 minute candles are many
            got = decode(raw, d, scale)
            empty += 0 if got else 1
            bars += to_5m(got)
        bars.sort(key=lambda b: b[0])
        with gzip.open(os.path.join(a.out, sym + ".json.gz"), "wt", encoding="utf-8") as fh:
            json.dump(chart_doc(sym, bars), fh)
        print("  %s (%s): %d velas de 5 min, %d dias sin datos (fines de semana, feriados), escala 1/%d, %s a %s, %.0fs" % (
            sym, inst, len(bars), empty, scale, ny(bars[0][0]).date(), ny(bars[-1][0]).date(), time.time() - t0))
        check(sym, bars)
    missing = [s_ for s_ in a.symbols.split(",") if not os.path.exists(os.path.join(a.out, s_.strip().upper() + ".json.gz"))]
    return 2 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
