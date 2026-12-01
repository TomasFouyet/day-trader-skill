#!/usr/bin/env python3
"""Research: a time exit for the box trades that do not move. "If X minutes after the entry the price has not
gone +Y R in favour, get out" (before the partial only; after it the rest is already at breakeven).

    python3 trader-analyst/orb_timestop.py --symbols QQQ,SPY,IWM,DIA --days 1827

The rules are the live bot's (box 09:00-10:00, both sides, a limit at the breakout close + 0.15R until 12:55,
stop at the other edge, 70% at 1.7R and the rest at breakeven up to 20 days, one position at a time per index)
with one of these added, checked at the close of each 5 minute bar:

  progress X Y   at X minutes, if the best price since the entry never reached +Y R: out at that close
  loss X         at X minutes, if the trade is losing at that close: out
  tighten X Y Z  at X minutes, if it never reached +Y R: the stop moves to -Z R (not out yet)
  eod            at the 15:55 close of the entry day, if the partial was not taken: out (progress) or only if
                 losing (loss)

Every exit runs inside the engine, so an index freed earlier may take the next days' trades like it would live.

How it avoids fooling itself:
1. The variant is chosen with the DISCOVERY days alone (the first 60%); the last 40% (validation) and the last 12
   months are only looked at afterwards.
2. The whole grid is shown, so a lone lucky cell can be told from a plateau.
3. White's Reality Check on the monthly gain against today's rule, over every variant (months resampled 2000 times):
   is the best of all these better than chance?
4. The trades the chosen exit cuts are compared with what they did without it: losers saved against winners lost.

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


optimize = _module("trader_orb_optimize_ts", os.path.join(HERE, "orb_optimize.py"))
validate, perf, orb = optimize.validate, optimize.perf, optimize.orb

T0930, T1555, T1600 = datetime.time(9, 30), datetime.time(15, 55), datetime.time(16, 0)
LIVE = {"box_start": "09:00", "box_end": "10:00", "sides": "both", "filter": "none", "last_entry": "12:55",
        "hold_days": 20, "min_box_bars": 6, "entry": "cap", "overlap": False, "target_r": 1.7,
        "partial_r": 1.7, "partial_frac": 0.7}
XS = (15, 30, 60, 90, 120, 180)
YS = (0.25, 0.5, 1.0)
ORIGINAL = orb.simulate


def variants():
    out = [("la regla de hoy", None)]
    for x in XS:
        for y in YS:
            out.append(("a los %d min sin +%gR: salir" % (x, y), {"kind": "progress", "x": x, "y": y}))
    out.append(("al cierre del dia sin el parcial: salir", {"kind": "progress", "x": "eod", "y": 99.0}))
    for x in (30, 60, 120, 180):
        out.append(("a los %d min perdiendo: salir" % x, {"kind": "loss", "x": x}))
    out.append(("al cierre del dia perdiendo: salir", {"kind": "loss", "x": "eod"}))
    for x in (60, 120):
        out.append(("a los %d min sin +0.5R: stop a -0.5R" % x, {"kind": "tighten", "x": x, "y": 0.5, "to": 0.5}))
    return out


def make_sim(cfg):
    """orb.simulate with a time rule before the partial. Same conventions: the stop is checked before a target
    in a bar, a gap past the stop fills at the open; the time rule is checked at the bar's close."""
    def sim(bars, i, d, entry, stop, target_r, end, partial_r=None, frac=0.7):
        if not partial_r:
            return ORIGINAL(bars, i, d, entry, stop, target_r, end, partial_r, frac)
        risk = (entry - stop) * d
        ptgt = entry + d * partial_r * risk
        run_r = target_r if target_r and target_r > partial_r else None
        rtgt = entry + d * run_r * risk if run_r else None

        def rr(x):
            return (x - entry) * d / risk

        def past(x, level):
            return (x - level) * d >= 0
        t0, day0 = bars[i]["t"], bars[i]["t"].date()
        took = first = None
        mfe, done, st = 0.0, False, stop
        for j in range(i + 1, end + 1):
            b = bars[j]
            o, hi, lo = b["o"], b["h"], b["l"]
            fav, adv = (hi, lo) if d > 0 else (lo, hi)
            if took is None:
                why = "stop" if st == stop else "stop ajustado"
                if not past(o, st) or o == st:
                    return rr(o), why, j - i
                if not past(adv, st) or adv == st:
                    return rr(st), why, j - i
                if past(o, ptgt):
                    took, first = j, rr(o)
                    continue
                if past(fav, ptgt):
                    took, first = j, partial_r
                    continue
                mfe = max(mfe, rr(fav))
                if not done:
                    late = b["t"].date() != day0 or b["t"].time() >= T1555
                    due = late if cfg["x"] == "eod" else (late or (b["t"] - t0).total_seconds() / 60.0 >= cfg["x"])
                    if due:
                        done = True
                        now = rr(b["c"])
                        if cfg["kind"] == "progress" and mfe < cfg["y"]:
                            return now, "tiempo", j - i
                        if cfg["kind"] == "loss" and now < 0:
                            return now, "tiempo", j - i
                        if cfg["kind"] == "tighten" and mfe < cfg["y"]:
                            st = entry - d * cfg["to"] * risk
                            if not past(b["c"], st):
                                return now, "stop ajustado", j - i
                continue
            if not past(o, entry) or o == entry:
                return frac * first + (1 - frac) * rr(o), "parcial+breakeven", j - i
            if not past(adv, entry) or adv == entry:
                return frac * first, "parcial+breakeven", j - i
            if rtgt is not None:
                if past(o, rtgt):
                    return frac * first + (1 - frac) * rr(o), "parcial+objetivo", j - i
                if past(fav, rtgt):
                    return frac * first + (1 - frac) * run_r, "parcial+objetivo", j - i
        last = bars[end]
        if took is None:
            return rr(last["c"]), "close", end - i
        return frac * first + (1 - frac) * rr(last["c"]), "parcial+cierre", end - i
    return sim


def run_variant(data, cfg, cost):
    orb.simulate = ORIGINAL if cfg is None else make_sim(cfg)
    try:
        out = []
        for sym, d in data.items():
            for t in orb.run(d["bars"], dict(LIVE), d["ema"]):
                t["sym"] = sym
                t["net"] = validate.net_r(t["R"], t["risk_pct"], cost)
                t["same_day_stop"] = t["outcome"].startswith("stop") and t["exit_time"][:10] == t["day"]
                out.append(t)
    finally:
        orb.simulate = ORIGINAL
    out.sort(key=lambda t: (t["day"], t["sym"]))
    return out


def stats(ts, cal):
    xs = [t["net"] for t in ts]
    x = validate.daily([(t["day"], t["net"]) for t in ts], cal) if cal else []
    return {"n": len(xs), "mean": sum(xs) / len(xs) if xs else 0.0, "total": sum(xs),
            "sharpe": perf.sharpe(x) * math.sqrt(252) if x else 0.0, "dd": validate.max_dd(x) if x else 0.0,
            "sds": sum(1 for t in ts if t["same_day_stop"]) / float(len(ts)) if ts else 0.0}


def monthly(ts, months):
    by = {m: 0.0 for m in months}
    for t in ts:
        by[t["day"][:7]] = by.get(t["day"][:7], 0.0) + t["net"]
    return [by[m] for m in months]


def reality_check(diffs, n_boot, rng):
    """White's Reality Check: diffs = {name: monthly gain vs the base}. -> (best name, its t, p)."""
    n = len(next(iter(diffs.values())))

    def tstat(v):
        m = sum(v) / n
        sd = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1)) if n > 1 else 0.0
        return m / (sd / math.sqrt(n)) if sd else 0.0, m, sd
    obs = {k: tstat(v) for k, v in diffs.items()}
    best = max(obs, key=lambda k: obs[k][0])
    centred = {k: [x - obs[k][1] for x in v] for k, v in diffs.items()}
    hits = 0
    for _ in range(n_boot):
        pick = [rng.randrange(n) for _ in range(n)]
        mx = -1e9
        for k, v in centred.items():
            sd = obs[k][2]
            if not sd:
                continue
            m = sum(v[p] for p in pick) / n
            mx = max(mx, m / (sd / math.sqrt(n)))
        if mx >= obs[best][0]:
            hits += 1
    return best, obs[best][0], hits / float(n_boot)


def main(argv=None):
    ap = argparse.ArgumentParser(description="A time exit for the box trades that do not move.")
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
                  if b["t"].weekday() < 5 and T0930 <= b["t"].time() < T1600})
    split = cal[int(len(cal) * a.discovery)]
    last12 = (datetime.date.fromisoformat(cal[-1]) - datetime.timedelta(days=365)).isoformat()
    periods = {"desc": [c for c in cal if c < split], "valid": [c for c in cal if c >= split],
               "12m": [c for c in cal if c >= last12], "todo": cal}
    months = sorted({c[:7] for c in cal})
    print("Salida por tiempo en la caja de las 09:00: %s, %s a %s, costo %.3f%% por lado." % (
        ", ".join(sorted(data)), cal[0], cal[-1], a.cost_pct))
    print("Descubrimiento %s a %s | validacion %s a %s (no se usa para elegir) | ultimos 12 meses desde %s." % (
        cal[0], split, split, cal[-1], last12))
    rows, runs = [], {}
    for name, cfg in variants():
        ts = run_variant(data, cfg, a.cost_pct)
        runs[name] = ts
        row = {"name": name, "cfg": cfg}
        for k, days in periods.items():
            lo, hi = days[0], days[-1]
            row[k] = stats([t for t in ts if lo <= t["day"] <= hi], days)
        row["cut"] = sum(1 for t in ts if t["outcome"] in ("tiempo", "stop ajustado"))
        rows.append(row)
    base = rows[0]
    print("\n1. Cada variante (R despues de costos; d = diferencia contra la regla de hoy en R total):")
    print("   %-40s | %-34s | %-34s | %-14s | %s" % ("", "descubrimiento: n R/op total Sh", "validacion: n R/op total Sh",
                                                  "12m: total", "todo: Sh caida %stop cortadas"))
    for r in rows:
        dd, vv, ll, aa = r["desc"], r["valid"], r["12m"], r["todo"]
        print("   %-40s | %4d %+.3f %+6.1f %+.2f d%+6.1f | %4d %+.3f %+6.1f %+.2f d%+6.1f | %+6.1f d%+6.1f | %+.2f %5.1f %3.0f%% %4d" % (
            r["name"][:40], dd["n"], dd["mean"], dd["total"], dd["sharpe"], dd["total"] - base["desc"]["total"],
            vv["n"], vv["mean"], vv["total"], vv["sharpe"], vv["total"] - base["valid"]["total"],
            ll["total"], ll["total"] - base["12m"]["total"], aa["sharpe"], aa["dd"], 100 * aa["sds"], r["cut"]))

    print("\n2. Mapa: minutos (filas) x +Y R exigido (columnas). Diferencia en R total contra la regla de hoy,"
          " descubrimiento / validacion:")
    print("        " + "".join("%22s" % ("+%gR" % y) for y in YS))
    by = {(r["cfg"]["x"], r["cfg"]["y"]): r for r in rows if r["cfg"] and r["cfg"]["kind"] == "progress"}
    for x in XS:
        cells = []
        for y in YS:
            r = by[(x, y)]
            cells.append("%+7.1f / %+7.1f" % (r["desc"]["total"] - base["desc"]["total"],
                                              r["valid"]["total"] - base["valid"]["total"]))
        print("   %4d " % x + "".join("%22s" % c for c in cells))

    cands = rows[1:]
    pick = max(cands, key=lambda r: r["desc"]["sharpe"])
    print("\n3. Elegida con el descubrimiento (mejor Sharpe): %s" % pick["name"])
    for k, lab in (("desc", "descubrimiento"), ("valid", "validacion"), ("12m", "ultimos 12 meses")):
        print("   %-17s hoy: R/op %+.3f total %+6.1f Sh %+.2f caida %5.1f | elegida: R/op %+.3f total %+6.1f Sh %+.2f caida %5.1f" % (
            lab, base[k]["mean"], base[k]["total"], base[k]["sharpe"], base[k]["dd"],
            pick[k]["mean"], pick[k]["total"], pick[k]["sharpe"], pick[k]["dd"]))
    bm = monthly(runs[base["name"]], months)
    diffs = {r["name"]: [x - y for x, y in zip(monthly(runs[r["name"]], months), bm)] for r in cands}
    best, tb, p = reality_check(diffs, a.boot, random.Random(5))
    print("\n4. Reality Check de White (ganancia mensual contra la regla de hoy, %d variantes, todo el periodo):" % len(cands))
    print("   la mejor: %s, t %.2f, p %.3f (p < 0,05: mejor que la suerte de probar todas)" % (best, tb, p))

    def anatomy(name):
        base_by = {(t["sym"], t["day"]): t for t in runs[base["name"]]}
        cut = [t for t in runs[name] if t["outcome"] in ("tiempo", "stop ajustado")]
        pairs = [(t, base_by.get((t["sym"], t["day"]))) for t in cut]
        pairs = [(t, b) for t, b in pairs if b is not None]
        if not pairs:
            return
        was_stop = [(t, b) for t, b in pairs if b["outcome"] == "stop"]
        was_win = [(t, b) for t, b in pairs if b["outcome"].startswith("parcial")]
        print("   %s: %d cortadas. Sin la regla: %d iban al stop (cortadas en %+.2fR de media en vez de %+.2fR),"
              " %d tomaban el parcial (%+.2fR de media, cortadas en %+.2fR), %d otras." % (
                  name, len(pairs), len(was_stop), sum(validate.net_r(t["R"], t["risk_pct"], a.cost_pct) for t, _ in was_stop) / max(1, len(was_stop)),
                  sum(b["net"] for _, b in was_stop) / max(1, len(was_stop)), len(was_win),
                  sum(b["net"] for _, b in was_win) / max(1, len(was_win)),
                  sum(validate.net_r(t["R"], t["risk_pct"], a.cost_pct) for t, _ in was_win) / max(1, len(was_win)),
                  len(pairs) - len(was_stop) - len(was_win)))
        saved = sum(validate.net_r(t["R"], t["risk_pct"], a.cost_pct) - b["net"] for t, b in was_stop)
        lost = sum(b["net"] - validate.net_r(t["R"], t["risk_pct"], a.cost_pct) for t, b in was_win)
        print("      R ahorrado en las perdedoras %+.1f, R perdido en las ganadoras %+.1f, neto %+.1f (sin contar los"
              " cambios en los dias siguientes)" % (saved, -lost, saved - lost))
    print("\n5. Que corta la regla (cada operacion cortada contra la misma sin la regla):")
    anatomy(pick["name"])
    for name in ("a los 120 min sin +0.5R: salir", "a los 60 min sin +0.5R: salir"):
        if name != pick["name"]:
            anatomy(name)
    print("\n@@ORBTIME@@ " + json.dumps(validate.clean({
        "from": cal[0], "split": split, "to": cal[-1], "pick": pick["name"], "rc_best": best, "rc_p": p,
        "rows": [{k: v for k, v in r.items()} for r in rows]}), separators=(",", ":")))
    print("\nInvestigacion, no asesoria. %.0fs." % (time.time() - t0), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
