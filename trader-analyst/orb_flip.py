#!/usr/bin/env python3
"""Research: when today's box confirms the side opposite to a position still open from an earlier day, close it and
turn around (what the "invertir" command does by hand), instead of keeping it and skipping the day.

    python3 trader-analyst/orb_flip.py --symbols QQQ,SPY,IWM,DIA --days 3650

The base is the live bot: box 09:00-10:00, both sides, a limit at the breakout close + 0.15R until 12:55, stop at
the other edge, 70% at 1.7R, the rest at breakeven (with --trail, trailed once a day to the previous session's box edge,
the bot's rule until 2026-12), up to 20 days, one position at a time per index, a stop at a loss does not end the day.

The confirmation is the first 5 minute close outside today's box (10:00-12:55) while the earlier position is open.
If it goes against that position, the variants act at that close: the old position goes out at the close and the
new one comes in at the same close (market orders seconds after the bar, as "invertir"), with the bot's exits.

The question was set before looking: "flip always" (close and turn around). The other rows split it up (only close,
only when the 70% was taken, only when it was not) and all go into White's Reality Check together.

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


shortexit = _module("trader_orb_shortexit_fl", os.path.join(HERE, "orb_shortexit.py"))
timestop, optimize, validate, orb = shortexit.timestop, shortexit.optimize, shortexit.validate, shortexit.orb

LIVE = dict(timestop.LIVE, block_after_loss=False)
EXIT = dict(shortexit.TODAY, trail=False)          # the bot since 2026-12; --trail turns it back on
T0955 = shortexit.T0955
PRE = "dar vuelta siempre"
MODES = [("la regla de hoy (no hace nada)", "none"), (PRE, "flip"), ("solo cerrar (no entra al otro lado)", "close"),
         ("dar vuelta solo si ya cobro el 70%", "flip_runner"), ("dar vuelta solo si no cobro el 70%", "flip_full"),
         ("solo cerrar si ya cobro el 70%", "close_runner")]


def walk_to(bars, i, d, entry, stop, end, ex, pbox, cut):
    """shortexit.walk, but if the trade is still open after bar `cut` it goes out at that bar's close.
    -> (R, outcome, bars held, still open at the cut, 70% taken by then)."""
    risk = (entry - stop) * d
    p1 = entry + d * ex["r"] * risk

    def rr(x):
        return (x - entry) * d / risk

    def past(x, level):
        return (x - level) * d >= 0
    left, got, st, took, trailed = 1.0, 0.0, stop, False, None
    for j in range(i + 1, min(end, cut) + 1):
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
        if not past(o, st) or o == st:
            return got + left * rr(o), "salida", j - i, False, took
        if not past(adv, st) or adv == st:
            return got + left * rr(st), "salida", j - i, False, took
        if not took:
            px = o if past(o, p1) else (p1 if past(fav, p1) else None)
            if px is not None:
                took = True
                got += ex["frac"] * rr(px)
                left -= ex["frac"]
                st = entry
    j = min(end, cut)
    return got + left * rr(bars[j]["c"]), ("invertida" if cut < end else "cierre"), j - i, cut < end, took


def run_mode(bars, p, ema, pbox, mode):
    """orb.run for the live settings, plus the turn-around. -> trades (R before costs); turned ones carry 'flip'."""
    p = dict(orb.DEFAULTS, **p)
    assert not p["overlap"] and not p["block_after_loss"] and not p["reverse"]
    last_entry = orb._hm(p["last_entry"])
    days = orb.by_day(bars)
    pos = {d: k for k, (d, _) in enumerate(days)}
    flat = orb._hm(p["flat"])
    avg_rng = orb.daily_ranges(bars, days)
    trades, busy, cur = [], -1, None
    for d, hi, lo, sess in orb.boxes(bars, p):
        first_dir, seen = None, False
        for i in sess:
            if bars[i]["t"].time() > last_entry:
                break
            c = bars[i]["c"]
            k = 1 if c > hi else -1 if c < lo else 0
            if not k:
                continue
            if first_dir is None:
                first_dir = k
            if i <= busy:
                if seen or cur is None or cur["day"] == d.isoformat():
                    continue
                seen = True                                  # the day's confirmation, with the earlier trade open
                if k == cur["dir"] or mode == "none":
                    continue
                t0 = cur
                end0 = t0["_i"] + t0["bars"]
                r, outcome, held, still, took = walk_to(bars, t0["_i"], t0["dir"], t0["entry"], t0["stop"], end0,
                                                        EXIT, pbox, i)
                if not still:
                    continue
                if mode in ("flip_runner", "close_runner") and not took or mode == "flip_full" and took:
                    continue
                t0.update(R=r, outcome=outcome, bars=held, flip_from=dict(R=t0["R"], took=took))
                t0["exit_time"] = bars[i]["t"].strftime("%Y-%m-%d %H:%M")
                busy = i
                if mode.startswith("close"):
                    break                                    # out, and no entry that day
                got = orb._take(bars, p, i, k, hi, lo, d, sess, days, pos, flat, last_entry, "close", avg_rng,
                                first_dir, None, None)
                if got is not None:
                    t, held2 = got
                    t["flip"] = True
                    trades.append(t)
                    busy, cur = t["_i"] + held2, t
                break
            got = orb._take(bars, p, i, k, hi, lo, d, sess, days, pos, flat, last_entry, p["entry"], avg_rng,
                            first_dir, None, None)
            if got is None:
                break
            t, held = got
            trades.append(t)
            busy, cur = t["_i"] + held, t
            break
    return trades


def run_variant(data, mode, cost):
    sim = shortexit.make_sim({"long": EXIT, "short": EXIT})
    orb.simulate = sim
    try:
        out = []
        for sym, d in data.items():
            pbox = shortexit.prev_boxes(d["bars"])
            for t in run_mode(d["bars"], dict(LIVE), d["ema"], pbox, mode):
                t["sym"] = sym
                t["net"] = validate.net_r(t["R"], t["risk_pct"], cost)
                t["same_day_stop"] = t["R"] < -0.1 and t["exit_time"][:10] == t["day"]
                if "flip_from" in t:
                    t["net_was"] = validate.net_r(t["flip_from"]["R"], t["risk_pct"], cost)
                t.pop("_i", None)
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
    ap = argparse.ArgumentParser(description="Turn around an open box trade when today's box confirms the other side.")
    ap.add_argument("--symbols", default="QQQ,SPY,IWM,DIA")
    ap.add_argument("--days", type=int, default=3650)
    ap.add_argument("--cost-pct", type=float, default=0.01)
    ap.add_argument("--offline", metavar="DIR")
    ap.add_argument("--boot", type=int, default=2000)
    ap.add_argument("--discovery", type=float, default=0.6)
    ap.add_argument("--trail", action="store_true", help="the rest trails to the previous box edge (the old rule)")
    a = ap.parse_args(argv)
    global EXIT
    EXIT = dict(shortexit.TODAY, trail=a.trail)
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
    print("Dar vuelta la posicion cuando la caja confirma el otro lado: %s, %s a %s, costo %.3f%% por lado, %s." % (
        ", ".join(sorted(data)), cal[0], cal[-1], a.cost_pct,
        "resto siguiendo la caja anterior" if a.trail else "resto en breakeven"))
    print("Descubrimiento %s a %s | validacion %s a %s | ultimos 12 meses desde %s." % (
        cal[0], split, split, cal[-1], last12))
    rows, runs = [], {}
    for name, mode in MODES:
        ts = run_variant(data, mode, a.cost_pct)
        runs[name] = ts
        row = {"name": name, "mode": mode}
        for k, days in periods.items():
            lo, hi = days[0], days[-1]
            row[k] = timestop.stats([t for t in ts if lo <= t["day"] <= hi], days)
        xs = [t["net"] for t in ts]
        row["pf"] = pf(xs)
        row["win"] = sum(1 for x in xs if x > 0) / float(len(xs)) if xs else 0.0
        rows.append(row)
    base = rows[0]

    print("\n1. Toda la cartera (R despues de costos; d = diferencia contra la regla de hoy en R total):")
    print("   %-38s | %-30s | %-30s | %-14s | %s" % ("", "descubrimiento: n R/op total Sh", "validacion: n R/op total Sh",
                                                  "12m: total", "todo: n total Sh caida PF gan"))
    for r in rows:
        dd, vv, ll, aa = r["desc"], r["valid"], r["12m"], r["todo"]
        print("   %-38s | %4d %+.3f %+6.1f %+.2f d%+5.1f | %4d %+.3f %+6.1f %+.2f d%+5.1f | %+6.1f d%+5.1f | %4d %+6.1f %+.2f %5.1f %.2f %2.0f%%" % (
            r["name"][:38], dd["n"], dd["mean"], dd["total"], dd["sharpe"], dd["total"] - base["desc"]["total"],
            vv["n"], vv["mean"], vv["total"], vv["sharpe"], vv["total"] - base["valid"]["total"],
            ll["total"], ll["total"] - base["12m"]["total"], aa["n"], aa["total"], aa["sharpe"], aa["dd"],
            r["pf"], 100 * r["win"]))

    print("\n2. Los dias en que se da vuelta (%s): que paso con la posicion vieja y con la nueva:" % PRE)
    ts = runs[PRE]
    cut = [t for t in ts if "flip_from" in t]
    new = [t for t in ts if t.get("flip")]
    for label, grp in (("con el 70% ya cobrado", [t for t in cut if t["flip_from"]["took"]]),
                       ("sin el 70% cobrado", [t for t in cut if not t["flip_from"]["took"]])):
        if grp:
            was, now = sum(t["net_was"] for t in grp), sum(t["net"] for t in grp)
            print("   vieja %-22s %4d: si se dejaba %+7.1f R, cerrada al confirmar %+7.1f R (%+.1f)" % (
                label, len(grp), was, now, now - was))
    if new:
        xs = [t["net"] for t in new]
        print("   la nueva posicion (al otro lado) %4d: %+.3f R/op, %+.1f R en total, %.0f%% ganadoras, PF %.2f" % (
            len(xs), sum(xs) / len(xs), sum(xs), 100 * sum(1 for x in xs if x > 0) / len(xs), pf(xs)))
        for side, dv in (("largos", 1), ("cortos", -1)):
            s = [t["net"] for t in new if t["dir"] == dv]
            if s:
                print("      %s nuevos %4d: %+.3f R/op, %+.1f R" % (side, len(s), sum(s) / len(s), sum(s)))
    print("   (en lo que viene despues la cartera cambia: la seccion 1 es la comparacion completa)")

    bm = timestop.monthly(runs[base["name"]], months)
    diffs = {r["name"]: [x - y for x, y in zip(timestop.monthly(runs[r["name"]], months), bm)] for r in rows[1:]}
    pre = diffs[PRE]
    print("\n3. %s, ganancia mensual contra hoy: %+.2f R/mes de media, t %.2f, %d de %d meses mejor, %d peor." % (
        PRE, sum(pre) / len(pre), shortexit.paired_t(pre), sum(1 for x in pre if x > 1e-9), len(pre),
        sum(1 for x in pre if x < -1e-9)))
    for r in rows[1:]:
        v = diffs[r["name"]]
        print("   %-38s %+.2f R/mes, t %.2f" % (r["name"][:38], sum(v) / len(v), shortexit.paired_t(v)))
    best, tb, p = timestop.reality_check(diffs, a.boot, random.Random(5))
    print("   Reality Check de White (%d variantes): la mejor %s, t %.2f, p %.3f (p < 0,05: mejor que la suerte)" % (
        len(diffs), best, tb, p))
    print("\n@@ORBFLIP@@ " + json.dumps(validate.clean({
        "from": cal[0], "split": split, "to": cal[-1], "rc_best": best, "rc_p": p,
        "pre_t": shortexit.paired_t(pre), "rows": rows}), separators=(",", ":")))
    print("\nInvestigacion, no asesoria. %.0fs." % (time.time() - t0), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
