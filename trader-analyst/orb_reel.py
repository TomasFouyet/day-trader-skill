#!/usr/bin/env python3
"""Research: the "pre-market box" strategy from a reel, tested on our data, and what of it could join ours.

    python3 trader-analyst/orb_reel.py --symbols QQQ,SPY,IWM,DIA --days 3650

The reel's rule (as told in it):
  box      high and low of 09:00-09:30 New York (pre-market)
  signal   after 09:30, the first 5 minute close outside the box, that way; none after 10:30
  stop     the other side of the box; target 3R; otherwise out at the close of the day
  filter   longs only with the 15 minute 50 MA above the 200, shorts only below
  claims   NASDAQ, 10 years, after costs: 1,371 trades, 37.3% won, +0.17R a trade, profit factor 1.26,
           drawdown 41R -> 26R with the filter, positive in 2016-2022 and in 2023-today, 16 versions positive

What is checked here, all after costs (--cost-pct a side, 0.01% by default):
1. The rule with and without the filter (EMA and simple MA, the reel says "MA"), with the filter as "skip the
   day if the first breakout is against it" and as "wait for a breakout with it".
2. His split (up to 2022 / from 2023) and every year, his 16 versions (target 2.5-4R x 4 closing times).
3. A Monte Carlo of the trade order (8000 runs): the drawdown to expect.
4. Against our live rule (box 09:00-10:00, entry at the close + 0.15R cap until 12:55, 70% at 1.7R, rest at
   breakeven up to 20 days), and the pieces of his that could join ours (his filter, his box, his target).

Aggregates only (counts, R). Research, never orders.
"""

import argparse
import datetime
import importlib.util
import json
import math
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


timestop = _module("trader_orb_timestop_reel", os.path.join(HERE, "orb_timestop.py"))
optimize, validate, orb = timestop.optimize, timestop.validate, timestop.orb

REEL = {"box_start": "09:00", "box_end": "09:30", "min_box_bars": 6, "last_entry": "10:25", "flat": "16:00",
        "target_r": 3.0, "sides": "both", "filter": "none", "entry": "close", "hold_days": 0, "overlap": False,
        "partial_r": None}
OURS = dict(timestop.LIVE, block_after_loss=True)
SPLIT = "2023-01-01"


def sma_15m(bars, fast=50, slow=200, bar_minutes=5, span=15):
    """Like orb.ema_15m, with simple moving averages of the completed 15 minute closes."""
    closes, out = [], []
    key = close = None
    pending = False

    def state():
        n = len(closes)
        f = sum(closes[-fast:]) / float(min(n, fast)) if n else None
        s = sum(closes[-slow:]) / float(min(n, slow)) if n else None
        return f, s, n
    cur = (None, None, 0)
    for b in bars:
        t = b["t"]
        k = t.replace(minute=t.minute // span * span, second=0, microsecond=0)
        if pending and k != key:
            closes.append(close)
            pending = False
            cur = state()
        key, close, pending = k, b["c"], True
        if t + datetime.timedelta(minutes=bar_minutes) >= k + datetime.timedelta(minutes=span):
            closes.append(close)
            pending = False
            cur = state()
        out.append(cur)
    return out


def variants():
    """[(name, config, which MA)]"""
    out = [
        ("Reel sin filtro", dict(REEL), "ema"),
        ("Reel + filtro EMA 50/200 (espera ruptura a favor)", dict(REEL, filter="trend"), "ema"),
        ("Reel + filtro EMA, si la 1a ruptura va en contra no opera", dict(REEL, filter="trend", first_only=True), "ema"),
        ("Reel + filtro MA simple 50/200", dict(REEL, filter="trend"), "sma"),
        ("Nuestra regla (en vivo)", dict(OURS), "ema"),
        ("Nuestra regla + filtro EMA 50/200", dict(OURS, filter="trend"), "ema"),
        ("Nuestra regla con su caja 09:00-09:30", dict(OURS, box_end="09:30"), "ema"),
        ("Nuestra regla, todo a 3R y cierre a las 16:00", dict(OURS, partial_r=None, target_r=3.0, hold_days=0), "ema"),
    ]
    return out


def robustness():
    out = []
    for tr in (2.5, 3.0, 3.5, 4.0):
        for fl in ("15:00", "15:30", "15:55", "16:00"):
            out.append(("objetivo %gR, cierre %s" % (tr, fl), dict(REEL, filter="trend", target_r=tr, flat=fl), "ema"))
    return out


def run(data, cfg, ma, cost):
    out = []
    for sym, d in data.items():
        series = d["ema"] if ma == "ema" else d.setdefault("sma", sma_15m(d["bars"]))
        for t in orb.run(d["bars"], dict(cfg), series):
            t["sym"] = sym
            t["net"] = validate.net_r(t["R"], t["risk_pct"], cost)
            t["same_day_stop"] = t["outcome"] == "stop" and t["exit_time"][:10] == t["day"]
            out.append(t)
    out.sort(key=lambda t: (t["day"], t["sym"]))
    return out


def summary(ts, cal):
    xs = [t["net"] for t in ts]
    s = timestop.stats(ts, cal) if ts else {"n": 0, "mean": 0.0, "total": 0.0, "sharpe": 0.0, "dd": 0.0}
    wins = sum(x for x in xs if x > 0)
    losses = -sum(x for x in xs if x < 0)
    eq = peak = dd = 0.0
    for x in xs:
        eq += x
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    s.update({"win": sum(1 for x in xs if x > 0) / float(len(xs)) if xs else 0.0,
              "pf": wins / losses if losses else 0.0, "tdd": dd})
    return s


def monte_carlo(xs, runs, rng):
    """Reshuffle the order of the trades: the drawdown in R (median, 95th percentile, worst)."""
    dds = []
    for _ in range(runs):
        ys = xs[:]
        rng.shuffle(ys)
        eq = peak = dd = 0.0
        for x in ys:
            eq += x
            peak = max(peak, eq)
            dd = max(dd, peak - eq)
        dds.append(dd)
    dds.sort()
    return dds[len(dds) // 2], dds[int(len(dds) * 0.95)], dds[-1]


def line(name, s):
    return "   %-58s %5d  %4.1f%%  %+.3f  %+7.1f  %4.2f  %+.2f  %5.1f" % (
        name[:58], s["n"], 100 * s["win"], s["mean"], s["total"], s["pf"], s["sharpe"], s["tdd"])


HEAD = "   %-58s %5s  %5s  %6s  %7s  %4s  %5s  %5s" % ("", "n", "gana", "R/op", "R total", "PF", "Sh", "caida")


def main(argv=None):
    ap = argparse.ArgumentParser(description="The reel's pre-market box, on our data.")
    ap.add_argument("--symbols", default="QQQ,SPY,IWM,DIA")
    ap.add_argument("--days", type=int, default=3650)
    ap.add_argument("--cost-pct", type=float, default=0.01)
    ap.add_argument("--offline", metavar="DIR")
    ap.add_argument("--mc", type=int, default=8000)
    ap.add_argument("--boot", type=int, default=2000)
    a = ap.parse_args(argv)
    t0 = time.time()
    data = optimize.load([s.strip().upper() for s in a.symbols.split(",") if s.strip()], a.days, a.offline)
    if not data:
        print("Sin datos.")
        return 1
    cal = sorted({b["t"].date().isoformat() for d in data.values() for b in d["bars"]
                  if b["t"].weekday() < 5 and timestop.T0930 <= b["t"].time() < timestop.T1600})
    first = {s: d["bars"][0]["t"].date().isoformat() for s, d in data.items()}
    print("La caja del reel (09:00-09:30, 3R, filtro 50/200 de 15 min): %s, %s a %s, costo %.3f%% por lado." % (
        ", ".join(sorted(data)), cal[0], cal[-1], a.cost_pct))
    print("Desde: %s" % ", ".join("%s %s" % (s, first[s]) for s in sorted(first)))
    halves = {"hasta 2022": [c for c in cal if c < SPLIT], "desde 2023": [c for c in cal if c >= SPLIT]}
    last12 = (datetime.date.fromisoformat(cal[-1]) - datetime.timedelta(days=365)).isoformat()
    runs, out = {}, {"rows": []}

    def show(title, rows, by_sym=False):
        print("\n" + title)
        print(HEAD)
        for name, cfg, ma in rows:
            ts = runs.get(name) or run(data, cfg, ma, a.cost_pct)
            runs[name] = ts
            print(line(name, summary(ts, cal)))
            if by_sym:
                for s in sorted(data):
                    print(line("   " + s, summary([t for t in ts if t["sym"] == s],
                                                  [c for c in cal if c >= first[s]])))
            out["rows"].append({"name": name, "all": summary(ts, cal)})

    show("1. Todas las versiones, todos los indices (R despues de costos; caida = mayor caida en R, operacion a operacion):",
         variants())
    show("2. Por indice, la regla del reel con el filtro y la nuestra:",
         [v for v in variants() if v[0] in ("Reel sin filtro", "Reel + filtro EMA 50/200 (espera ruptura a favor)",
                                            "Nuestra regla (en vivo)")], by_sym=True)

    print("\n3. Su division (hasta 2022 / desde 2023) y los ultimos 12 meses (R/op y R total):")
    for name in ("Reel sin filtro", "Reel + filtro EMA 50/200 (espera ruptura a favor)", "Nuestra regla (en vivo)",
                 "Nuestra regla + filtro EMA 50/200"):
        ts = runs[name]
        cells = []
        for lab, days in list(halves.items()) + [("12m", [c for c in cal if c >= last12])]:
            if not days:
                continue
            s = summary([t for t in ts if days[0] <= t["day"] <= days[-1]], days)
            cells.append("%s: %4d %+.3f %+6.1f" % (lab, s["n"], s["mean"], s["total"]))
        print("   %-50s %s" % (name[:50], " | ".join(cells)))

    print("\n4. Ano por ano (R total):")
    years = sorted({c[:4] for c in cal})
    names = ("Reel sin filtro", "Reel + filtro EMA 50/200 (espera ruptura a favor)", "Nuestra regla (en vivo)")
    print("   %-6s" % "" + "".join("%14s" % n.split(" (")[0][:13] for n in names))
    for y in years:
        print("   %-6s" % y + "".join("%+14.1f" % sum(t["net"] for t in runs[n] if t["day"][:4] == y) for n in names))

    show("5. Sus 16 versiones (con filtro EMA): objetivo x hora de cierre", robustness())

    print("\n6. Monte Carlo (orden de las operaciones al azar, %d veces): caida en R mediana / 95%% / peor" % a.mc)
    rng = random.Random(7)
    for name in names:
        xs = [t["net"] for t in runs[name]]
        if xs:
            med, p95, worst = monte_carlo(xs, a.mc, rng)
            print("   %-58s %6.1f / %6.1f / %6.1f   (total %+.1f)" % (name[:58], med, p95, worst, sum(xs)))

    months = sorted({c[:7] for c in cal})
    base = timestop.monthly(runs["Nuestra regla (en vivo)"], months)
    cands = [n for n, _, _ in variants() if n != "Nuestra regla (en vivo)"]
    diffs = {n: [x - y for x, y in zip(timestop.monthly(runs[n], months), base)] for n in cands}
    print("\n7. Contra nuestra regla, ganancia mensual (R/mes de media, t, meses mejor de %d):" % len(months))
    for n in cands:
        v = diffs[n]
        m = sum(v) / len(v)
        sd = math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1)) if len(v) > 1 else 0.0
        print("   %-58s %+.2f  t %+.2f  %d" % (n[:58], m, m / (sd / math.sqrt(len(v))) if sd else 0.0,
                                             sum(1 for x in v if x > 1e-9)))
    best, tb, p = timestop.reality_check(diffs, a.boot, random.Random(5))
    print("   Reality Check de White (%d variantes): la mejor %s, t %.2f, p %.3f (p < 0,05: mejor que la suerte)" % (
        len(diffs), best, tb, p))
    out.update({"from": cal[0], "to": cal[-1], "rc_best": best, "rc_p": p})
    print("\n@@ORBREEL@@ " + json.dumps(validate.clean(out), separators=(",", ":")))
    print("\nInvestigacion, no asesoria. %.0fs." % (time.time() - t0), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
