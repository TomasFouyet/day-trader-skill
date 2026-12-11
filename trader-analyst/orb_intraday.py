#!/usr/bin/env python3
"""Research: close every box trade the same day (keep the 70% at 1.7R, the rest out before the close), so the index is
free again for the next day's box, instead of keeping the rest up to 20 days.

    python3 trader-analyst/orb_intraday.py --symbols QQQ,SPY,IWM,DIA --days 3650

The base is the live bot: box 09:00-10:00, both sides, a limit at the breakout close + 0.15R until 12:55, stop at
the other edge, 70% at 1.7R, the rest at breakeven and then trailed once a day to the previous session's box edge,
up to 20 days, one position at a time per index, a stop at a loss does not end the day.

The question was set before looking: "all out the same day at 15:55". The other rows (other close times, a day or a
few days, only the rest out the day the 70% fills, today's rule without the trail) show whether it sits on a plateau,
and they all go into White's Reality Check together.

Aggregates only (counts, R). Research, never orders.
"""

import argparse
import datetime
import importlib.util
import json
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


shortexit = _module("trader_orb_shortexit_id", os.path.join(HERE, "orb_shortexit.py"))
timestop, optimize, validate, orb = shortexit.timestop, shortexit.optimize, shortexit.validate, shortexit.orb

LIVE = dict(timestop.LIVE, block_after_loss=False)
TODAY = shortexit.TODAY
T0955 = shortexit.T0955
PRE = "todo cerrado el mismo dia a las 15:55"


def variants():
    """[(name, engine settings over LIVE, exit)]."""
    out = [("la regla de hoy (hasta 20 dias)", {}, TODAY),
           ("hoy sin el stop siguiendo la caja", {}, dict(TODAY, trail=False)),
           (PRE, {"hold_days": 0, "flat": "15:55"}, TODAY)]
    for hm in ("15:30", "15:00", "14:00"):
        out.append(("todo cerrado el mismo dia a las %s" % hm, {"hold_days": 0, "flat": hm}, TODAY))
    for n in (1, 3, 5):
        out.append(("hasta %d dia%s mas, 15:55" % (n, "" if n == 1 else "s"), {"hold_days": n, "flat": "15:55"}, TODAY))
    out.append(("el resto sale a las 15:55 del dia del 70%", {}, dict(TODAY, runner_eod=datetime.time(15, 50))))
    return out


def walk(bars, i, d, entry, stop, end, ex, pbox):
    """shortexit.walk, plus ex["runner_eod"]: once the 70% is taken, the rest goes out at the close of the first bar
    at or after that time (the 15:50 bar closes at 15:55). -> (R, outcome, bars held)."""
    eod = ex.get("runner_eod")
    if eod is None:
        return shortexit.walk(bars, i, d, entry, stop, end, ex, pbox)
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
                trailed = day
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
                st = entry
        if took and b["t"].time() >= eod:
            return got + left * rr(b["c"]), "parcial+cierre del dia", j - i
    return got + left * rr(bars[end]["c"]), ("close" if not took else "parcial+cierre"), end - i


def make_sim(ex):
    cache = {}

    def sim(bars, i, d, entry, stop, target_r, end, partial_r=None, frac=0.7):
        key = id(bars)
        if key not in cache:
            cache[key] = shortexit.prev_boxes(bars)
        return walk(bars, i, d, entry, stop, end, ex, cache[key])
    return sim


def run_variant(data, over, ex, cost):
    orb.simulate = make_sim(ex)
    try:
        out = []
        for sym, d in data.items():
            for t in orb.run(d["bars"], dict(LIVE, **over), d["ema"]):
                t["sym"] = sym
                t["net"] = validate.net_r(t["R"], t["risk_pct"], cost)
                t["same_day_stop"] = t["outcome"] == "stop" and t["exit_time"][:10] == t["day"]
                t["overnight"] = t["exit_time"][:10] != t["day"]
                t.pop("features", None)
                out.append(t)
    finally:
        orb.simulate = shortexit.ORIGINAL
    out.sort(key=lambda t: (t["day"], t["sym"]))
    return out


def pf(xs):
    w, l = sum(x for x in xs if x > 0), -sum(x for x in xs if x < 0)
    return w / l if l else float("inf")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Every box trade out the same day, the index free for the next box.")
    ap.add_argument("--symbols", default="QQQ,SPY,IWM,DIA")
    ap.add_argument("--days", type=int, default=3650)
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
    print("Cerrar todo el mismo dia (el indice libre al dia siguiente): %s, %s a %s, costo %.3f%% por lado." % (
        ", ".join(sorted(data)), cal[0], cal[-1], a.cost_pct))
    print("Descubrimiento %s a %s | validacion %s a %s | ultimos 12 meses desde %s." % (
        cal[0], split, split, cal[-1], last12))
    rows, runs = [], {}
    for name, over, ex in variants():
        ts = run_variant(data, over, ex, a.cost_pct)
        runs[name] = ts
        row = {"name": name}
        for k, days in periods.items():
            lo, hi = days[0], days[-1]
            row[k] = timestop.stats([t for t in ts if lo <= t["day"] <= hi], days)
        xs = [t["net"] for t in ts]
        row["pf"] = pf(xs)
        row["win"] = sum(1 for x in xs if x > 0) / float(len(xs)) if xs else 0.0
        row["overnight"] = sum(1 for t in ts if t["overnight"]) / float(len(ts)) if ts else 0.0
        for side, dv in (("l", 1), ("s", -1)):
            s = [t["net"] for t in ts if t["dir"] == dv]
            row["n_" + side], row["tot_" + side] = len(s), sum(s)
        rows.append(row)
    base = rows[0]

    print("\n1. Toda la cartera (R despues de costos; d = diferencia contra la regla de hoy en R total):")
    print("   %-40s | %-30s | %-30s | %-14s | %s" % ("", "descubrimiento: n R/op total Sh", "validacion: n R/op total Sh",
                                                  "12m: total", "todo: n total Sh caida PF gan noche"))
    for r in rows:
        dd, vv, ll, aa = r["desc"], r["valid"], r["12m"], r["todo"]
        print("   %-40s | %4d %+.3f %+6.1f %+.2f d%+6.1f | %4d %+.3f %+6.1f %+.2f d%+6.1f | %+6.1f d%+5.1f | %4d %+6.1f %+.2f %5.1f %.2f %2.0f%% %2.0f%%" % (
            r["name"][:40], dd["n"], dd["mean"], dd["total"], dd["sharpe"], dd["total"] - base["desc"]["total"],
            vv["n"], vv["mean"], vv["total"], vv["sharpe"], vv["total"] - base["valid"]["total"],
            ll["total"], ll["total"] - base["12m"]["total"], aa["n"], aa["total"], aa["sharpe"], aa["dd"],
            r["pf"], 100 * r["win"], 100 * r["overnight"]))

    print("\n2. Largos y cortos (n, R total):")
    for r in rows:
        print("   %-40s | largos %4d %+7.1f | cortos %4d %+7.1f" % (r["name"][:40], r["n_l"], r["tot_l"], r["n_s"],
                                                                     r["tot_s"]))

    print("\n3. Por indice (R total, todo el periodo):")
    syms = sorted(data)
    print("   %-40s | %s" % ("", " | ".join("%8s" % s for s in syms)))
    for r in rows:
        ts = runs[r["name"]]
        print("   %-40s | %s" % (r["name"][:40], " | ".join("%+8.1f" % sum(t["net"] for t in ts if t["sym"] == s)
                                                         for s in syms)))

    bm = timestop.monthly(runs[base["name"]], months)
    diffs = {r["name"]: [x - y for x, y in zip(timestop.monthly(runs[r["name"]], months), bm)] for r in rows[1:]}
    pre = diffs[PRE]
    print("\n4. %s, ganancia mensual contra hoy: %+.2f R/mes de media, t %.2f, %d de %d meses mejor, %d peor." % (
        PRE, sum(pre) / len(pre), shortexit.paired_t(pre), sum(1 for x in pre if x > 1e-9), len(pre),
        sum(1 for x in pre if x < -1e-9)))
    for r in rows[1:]:
        v = diffs[r["name"]]
        print("   %-40s %+.2f R/mes, t %.2f" % (r["name"][:40], sum(v) / len(v), shortexit.paired_t(v)))
    best, tb, p = timestop.reality_check(diffs, a.boot, random.Random(5))
    print("   Reality Check de White (%d variantes): la mejor %s, t %.2f, p %.3f (p < 0,05: mejor que la suerte)" % (
        len(diffs), best, tb, p))
    print("\n@@ORBINTRADAY@@ " + json.dumps(validate.clean({
        "from": cal[0], "split": split, "to": cal[-1], "rc_best": best, "rc_p": p,
        "pre_t": shortexit.paired_t(pre), "rows": rows}), separators=(",", ":")))
    print("\nInvestigacion, no asesoria. %.0fs." % (time.time() - t0), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
