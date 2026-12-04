#!/usr/bin/env python3
"""Research: take the shorts out whole at 1R (one to one) instead of the live exit.

    python3 trader-analyst/orb_shortexit.py --symbols QQQ,SPY,IWM,DIA --days 1827

The base is the live bot: box 09:00-10:00, both sides, a limit at the breakout close + 0.15R until 12:55, stop at
the other edge, 70% at 1.7R, the rest at breakeven and then trailed once a day to the previous session's box edge,
up to 20 days, one position at a time per index, no more entries in an index on the day of a stop at a loss.

The question was set before looking: "shorts: 100% out at 1R". It is the one pre-registered test. The other rows
(other R for the shorts, a partial at 1R, the same for the longs) are only there to see whether 1R sits on a
plateau or is a lucky point, and they all go into White's Reality Check together.

How it avoids fooling itself:
1. Discovery (first 60% of the days) and validation (last 40%) shown apart, plus the last 12 months.
2. The shorts alone, trade against trade: each short with the new exit against the same short with today's.
3. A t-test on the monthly gain of the pre-registered row, and White's Reality Check over every row.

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


timestop = _module("trader_orb_timestop_se", os.path.join(HERE, "orb_timestop.py"))
optimize, validate, orb = timestop.optimize, timestop.validate, timestop.orb

T0900, T1000, T0955 = datetime.time(9, 0), datetime.time(10, 0), datetime.time(9, 55)
LIVE = dict(timestop.LIVE, block_after_loss=True)
TODAY = {"r": 1.7, "frac": 0.7, "trail": True}
ORIGINAL = orb.simulate
PRE = "cortos: todo a 1R (1 a 1)"


def variants():
    """[(name, {"long": exit, "short": exit})]; an exit is {"r", "frac", "trail"} (frac 1.0: all out at r)."""
    out = [("la regla de hoy", {"long": TODAY, "short": TODAY}),
           ("la regla de hoy sin el stop siguiendo la caja", {"long": dict(TODAY, trail=False),
                                                               "short": dict(TODAY, trail=False)})]
    out.append((PRE, {"long": TODAY, "short": {"r": 1.0, "frac": 1.0}}))
    for r in (0.75, 1.25, 1.5, 1.7, 2.0, 2.5):
        out.append(("cortos: todo a %gR" % r, {"long": TODAY, "short": {"r": r, "frac": 1.0}}))
    for f in (0.5, 0.7):
        out.append(("cortos: %d%% a 1R, el resto como hoy" % (f * 100),
                    {"long": TODAY, "short": {"r": 1.0, "frac": f, "trail": True}}))
    out.append(("largos: todo a 1R (comparacion)", {"long": {"r": 1.0, "frac": 1.0}, "short": TODAY}))
    out.append(("largos y cortos: todo a 1R", {"long": {"r": 1.0, "frac": 1.0}, "short": {"r": 1.0, "frac": 1.0}}))
    return out


def prev_boxes(bars):
    """{day: (high, low) of the previous session's 09:00-10:00 box}, or no entry without one."""
    days = orb.by_day(bars)
    box, out, last = {}, {}, None
    for d, idx in days:
        b = [bars[i] for i in idx if T0900 <= bars[i]["t"].time() < T1000]
        if len(b) >= 6:
            box[d] = (max(x["h"] for x in b), min(x["l"] for x in b))
        if last is not None and last in box:
            out[d] = box[last]
        if any(T0900 <= bars[i]["t"].time() < datetime.time(16, 0) for i in idx):
            last = d
    return out


def walk(bars, i, d, entry, stop, end, ex, pbox):
    """One exit: ex["frac"] out at ex["r"], then (frac < 1) the rest at breakeven, trailed to the previous
    session's box edge when ex["trail"]. The stop is checked before a target in a bar, a gap past a level fills at
    the open. -> (R, outcome, bars held)."""
    risk = (entry - stop) * d
    p1 = entry + d * ex["r"] * risk

    def rr(x):
        return (x - entry) * d / risk

    def past(x, level):
        return (x - level) * d >= 0
    left, got, st, took, trailed = 1.0, 0.0, stop, False, None
    for j in range(i + 1, end + 1):
        b = bars[j]
        o, fav, adv = b["o"], (b["h"] if d > 0 else b["l"]), (b["l"] if d > 0 else b["h"])
        if took and ex.get("trail"):
            day = b["t"].date()
            if day != trailed and b["t"].time() >= T0955:
                trailed = day                              # once a day, at the bot's first pass
                pb = pbox.get(day)
                lvl = (pb[1] if d > 0 else pb[0]) if pb else None
                if lvl is not None and (lvl - st) * d > 0 and (o - lvl) * d > 0:
                    st = lvl
        why = "stop" if not took else ("parcial+breakeven" if st == entry else "parcial+stop subido")
        if not past(o, st) or o == st:
            return got + left * rr(o), why, j - i
        if not past(adv, st) or adv == st:
            return got + left * rr(st), why, j - i
        if not took:
            px = o if past(o, p1) else (p1 if past(fav, p1) else None)
            if px is not None:
                took = True
                got += ex["frac"] * rr(px)
                left -= ex["frac"]
                if left <= 1e-9:
                    return got, "objetivo", j - i
                st = entry
    last = bars[end]
    return got + left * rr(last["c"]), ("close" if not took else "parcial+cierre"), end - i


def make_sim(sides):
    cache = {}

    def sim(bars, i, d, entry, stop, target_r, end, partial_r=None, frac=0.7):
        key = id(bars)
        if key not in cache:
            cache[key] = prev_boxes(bars)
        return walk(bars, i, d, entry, stop, end, sides["long" if d > 0 else "short"], cache[key])
    return sim


def run_variant(data, sides, cost):
    orb.simulate = make_sim(sides)
    try:
        out = []
        for sym, d in data.items():
            for t in orb.run(d["bars"], dict(LIVE), d["ema"]):
                t["sym"] = sym
                t["net"] = validate.net_r(t["R"], t["risk_pct"], cost)
                t["same_day_stop"] = t["outcome"] == "stop" and t["exit_time"][:10] == t["day"]
                out.append(t)
    finally:
        orb.simulate = ORIGINAL
    out.sort(key=lambda t: (t["day"], t["sym"]))
    return out


def side_stats(ts):
    xs = [t["net"] for t in ts]
    return {"n": len(xs), "win": sum(1 for x in xs if x > 0) / float(len(xs)) if xs else 0.0,
            "mean": sum(xs) / len(xs) if xs else 0.0, "total": sum(xs)}


def paired_t(v):
    n = len(v)
    if n < 2:
        return 0.0
    m = sum(v) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1))
    return m / (sd / math.sqrt(n)) if sd else 0.0


def main(argv=None):
    ap = argparse.ArgumentParser(description="The shorts out whole at 1R instead of the live exit.")
    ap.add_argument("--symbols", default="QQQ,SPY,IWM,DIA")
    ap.add_argument("--days", type=int, default=1827)
    ap.add_argument("--cost-pct", type=float, default=0.01)
    ap.add_argument("--offline", metavar="DIR")
    ap.add_argument("--boot", type=int, default=2000)
    ap.add_argument("--discovery", type=float, default=0.6)
    a = ap.parse_args(argv)
    t0 = time.time()
    data = optimize.load([s.strip().upper() for s in a.symbols.split(",") if s.strip()], a.days, a.offline)
    if not data:
        print("Sin datos.")
        return 1
    cal = sorted({b["t"].date().isoformat() for d in data.values() for b in d["bars"]
                  if b["t"].weekday() < 5 and timestop.T0930 <= b["t"].time() < timestop.T1600})
    split = cal[int(len(cal) * a.discovery)]
    last12 = (datetime.date.fromisoformat(cal[-1]) - datetime.timedelta(days=365)).isoformat()
    periods = {"desc": [c for c in cal if c < split], "valid": [c for c in cal if c >= split],
               "12m": [c for c in cal if c >= last12], "todo": cal}
    months = sorted({c[:7] for c in cal})
    print("Cortos a 1R en la caja de las 09:00: %s, %s a %s, costo %.3f%% por lado." % (
        ", ".join(sorted(data)), cal[0], cal[-1], a.cost_pct))
    print("Descubrimiento %s a %s | validacion %s a %s | ultimos 12 meses desde %s." % (
        cal[0], split, split, cal[-1], last12))
    rows, runs = [], {}
    for name, sides in variants():
        ts = run_variant(data, sides, a.cost_pct)
        runs[name] = ts
        row = {"name": name}
        for k, days in periods.items():
            lo, hi = days[0], days[-1]
            row[k] = timestop.stats([t for t in ts if lo <= t["day"] <= hi], days)
            row[k + "_s"] = side_stats([t for t in ts if lo <= t["day"] <= hi and t["dir"] < 0])
            row[k + "_l"] = side_stats([t for t in ts if lo <= t["day"] <= hi and t["dir"] > 0])
        rows.append(row)
    base = rows[0]

    print("\n1. Toda la cartera (R despues de costos; d = diferencia contra la regla de hoy en R total):")
    print("   %-44s | %-30s | %-30s | %-14s | %s" % ("", "descubrimiento: n R/op total Sh", "validacion: n R/op total Sh",
                                                  "12m: total", "todo: total Sh caida"))
    for r in rows:
        dd, vv, ll, aa = r["desc"], r["valid"], r["12m"], r["todo"]
        print("   %-44s | %4d %+.3f %+6.1f %+.2f d%+5.1f | %4d %+.3f %+6.1f %+.2f d%+5.1f | %+6.1f d%+5.1f | %+6.1f %+.2f %5.1f" % (
            r["name"][:44], dd["n"], dd["mean"], dd["total"], dd["sharpe"], dd["total"] - base["desc"]["total"],
            vv["n"], vv["mean"], vv["total"], vv["sharpe"], vv["total"] - base["valid"]["total"],
            ll["total"], ll["total"] - base["12m"]["total"], aa["total"], aa["sharpe"], aa["dd"]))

    print("\n2. Solo los cortos (n, % ganadoras, R/op, R total):")
    print("   %-44s | %-26s | %-26s | %-26s" % ("", "descubrimiento", "validacion", "ultimos 12 meses"))
    for r in rows:
        cells = []
        for k in ("desc_s", "valid_s", "12m_s"):
            s = r[k]
            cells.append("%4d %3.0f%% %+.3f %+6.1f" % (s["n"], 100 * s["win"], s["mean"], s["total"]))
        print("   %-44s | %-26s | %-26s | %-26s" % (r["name"][:44], cells[0], cells[1], cells[2]))
    print("   (largos con la regla de hoy, para comparar: n %d, %.0f%% ganadoras, %+.3f R/op, %+.1f R en total)" % (
        base["todo_l"]["n"], 100 * base["todo_l"]["win"], base["todo_l"]["mean"], base["todo_l"]["total"]))

    print("\n3. Los cortos uno a uno, %s contra hoy (mismo dia, mismo indice):" % PRE)
    by0 = {(t["sym"], t["day"]): t for t in runs[base["name"]] if t["dir"] < 0}
    pairs = [(t, by0[(t["sym"], t["day"])]) for t in runs[PRE] if t["dir"] < 0 and (t["sym"], t["day"]) in by0]
    kinds = {}
    for t, b in pairs:
        k = b["outcome"]
        g = kinds.setdefault(k, [0, 0.0, 0.0])
        g[0] += 1
        g[1] += b["net"]
        g[2] += t["net"]
    for k in sorted(kinds, key=lambda k: -kinds[k][0]):
        n, was, now = kinds[k]
        print("   hoy terminaban en %-22s %4d: %+7.1f R hoy -> %+7.1f R a 1R (%+.1f)" % (k, n, was, now, now - was))
    gave = [b["net"] - t["net"] for t, b in pairs if t["outcome"] == "objetivo" and b["net"] > t["net"]]
    print("   cortos que tocaban 1R y hoy ganaban mas: %d (lo que se deja de ganar: %+.1f R; la mayor %+.2f R)" % (
        len(gave), -sum(gave), -max(gave) if gave else 0.0))
    print("   cortos solo de una de las dos reglas (el resto de los dias cambia): %d" % (
        sum(1 for t in runs[PRE] if t["dir"] < 0) + len(by0) - 2 * len(pairs)))

    bm = timestop.monthly(runs[base["name"]], months)
    diffs = {r["name"]: [x - y for x, y in zip(timestop.monthly(runs[r["name"]], months), bm)] for r in rows[1:]}
    pre = diffs[PRE]
    print("\n4. %s, ganancia mensual contra hoy: %+.2f R/mes de media, t %.2f, %d de %d meses mejor, %d peor." % (
        PRE, sum(pre) / len(pre), paired_t(pre), sum(1 for x in pre if x > 1e-9), len(pre),
        sum(1 for x in pre if x < -1e-9)))
    best, tb, p = timestop.reality_check(diffs, a.boot, random.Random(5))
    print("   Reality Check de White (%d variantes): la mejor %s, t %.2f, p %.3f (p < 0,05: mejor que la suerte)" % (
        len(diffs), best, tb, p))
    print("\n@@ORBSHORT@@ " + json.dumps(validate.clean({
        "from": cal[0], "split": split, "to": cal[-1], "rc_best": best, "rc_p": p,
        "pre_t": paired_t(pre), "rows": rows}), separators=(",", ":")))
    print("\nInvestigacion, no asesoria. %.0fs." % (time.time() - t0), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
