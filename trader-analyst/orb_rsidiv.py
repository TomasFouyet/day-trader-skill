#!/usr/bin/env python3
"""Research: do not enter the box breakout when the RSI shows a divergence against it.

A long with a bearish divergence: the price makes a higher high than an earlier peak but the RSI(14) makes a
lower one (the mirror for a short: a lower low with a higher RSI low). Two ways to see it, both known at the
close of the breakout bar:

  ruptura      at the breakout bar: its high (low for a short) passes the last confirmed RSI pivot high
               (low), while the RSI now is lower (higher) than at that pivot. What a chart shows at the moment.
               On 15m and 1h the bar still forming counts with its high and RSI so far.
  confirmada   two pivots already confirmed (each needs `fuerza` bars on both sides) form the divergence, and
               the second was confirmed in the last ~2 hours before the breakout.

Grid: timeframe 5m / 15m / 1h (built from the 5 minute bars, extended hours included like a chart with ETH),
pivot strength 2 / 3 / 5 bars, distance between the pivots short / long, the RSI of the earlier pivot
anywhere / above 60 / above 70 (below 40 / 30 for shorts: "the RSI is up"), and what the bot does: skip the day
(salta) or wait for a later breakout without a divergence (espera).

The rules are the live bot's (box 09:00-10:00, both sides, a limit at the close + 0.15R until 12:55, stop at the
other edge, 70% at 1.7R, the rest at breakeven up to 20 days, one position at a time, no new trade on a day with
a losing stop).

How it avoids fooling itself:
1. Without the engine: the base trades with a divergence against them vs the rest, in the discovery days (first
   60%) and the validation days (last 40%). If the flagged ones are not worse, a filter cannot help.
2. Every variant inside the engine; the one chosen with the discovery days alone is shown in validation and in
   the last 12 months.
3. How many variants beat the base in discovery AND in validation, and the median difference.
4. White's Reality Check on the monthly gain against the base over every variant.

    python3 trader-analyst/orb_rsidiv.py --symbols QQQ,SPY,IWM,DIA --days 1827

Aggregates only (counts, R). Research, never orders.
"""

import argparse
import bisect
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


timestop = _module("trader_orb_timestop_r", os.path.join(HERE, "orb_timestop.py"))
optimize, validate, perf, orb = timestop.optimize, timestop.validate, timestop.perf, timestop.orb

T0930, T1600 = datetime.time(9, 30), datetime.time(16, 0)
LIVE = dict(timestop.LIVE, block_after_loss=True)
N_RSI = 14
TFS = (5, 15, 60)
STRENGTHS = (2, 3, 5)
LOOKBACK = {5: (24, 78), 15: (8, 26), 60: (7, 24)}         # bars between the two pivots: short / long
WINDOW = {5: 24, 15: 8, 60: 2}                             # "confirmada": the second pivot confirmed in ~2 hours
THRESH = (None, 60, 70)


class Frame(object):
    """One timeframe built from the 5 minute bars, with the RSI so far at every 5 minute bar."""

    def __init__(self, bars, tf):
        self.tf = tf
        groups, keys = [], []
        for i, b in enumerate(bars):
            t = b["t"]
            key = (t.date(), (t.hour * 60 + t.minute) // tf)
            if not keys or keys[-1] != key:
                keys.append(key)
                groups.append([i])
            else:
                groups[-1].append(i)
        self.g_of = [0] * len(bars)
        self.last = [False] * len(bars)
        self.hi_now, self.lo_now = [0.0] * len(bars), [0.0] * len(bars)
        for g, idx in enumerate(groups):
            h, l = -1e18, 1e18
            for i in idx:
                self.g_of[i] = g
                h, l = max(h, bars[i]["h"]), min(l, bars[i]["l"])
                self.hi_now[i], self.lo_now[i] = h, l
            self.last[idx[-1]] = True
        self.hi = [max(bars[i]["h"] for i in g) for g in groups]
        self.lo = [min(bars[i]["l"] for i in g) for g in groups]
        cl = [bars[g[-1]]["c"] for g in groups]
        n = len(cl)
        self.rs = [None] * n
        ag, al = [None] * n, [None] * n                    # Wilder's averages after each completed bar
        if n > N_RSI:
            gain = sum(max(cl[k] - cl[k - 1], 0.0) for k in range(1, N_RSI + 1)) / N_RSI
            loss = sum(max(cl[k - 1] - cl[k], 0.0) for k in range(1, N_RSI + 1)) / N_RSI
            ag[N_RSI], al[N_RSI] = gain, loss
            for k in range(N_RSI + 1, n):
                ch = cl[k] - cl[k - 1]
                ag[k] = (ag[k - 1] * (N_RSI - 1) + max(ch, 0.0)) / N_RSI
                al[k] = (al[k - 1] * (N_RSI - 1) + max(-ch, 0.0)) / N_RSI
            for k in range(N_RSI, n):
                self.rs[k] = 100.0 if al[k] == 0 else 100.0 - 100.0 / (1 + ag[k] / al[k])
        # the RSI at each 5 minute bar's close, with the bar of this timeframe still forming
        self.rs_now = [None] * len(bars)
        for i, b in enumerate(bars):
            g = self.g_of[i]
            if self.last[i]:
                self.rs_now[i] = self.rs[g]
            elif g >= 1 and ag[g - 1] is not None:
                ch = b["c"] - cl[g - 1]
                a_ = (ag[g - 1] * (N_RSI - 1) + max(ch, 0.0)) / N_RSI
                l_ = (al[g - 1] * (N_RSI - 1) + max(-ch, 0.0)) / N_RSI
                self.rs_now[i] = 100.0 if l_ == 0 else 100.0 - 100.0 / (1 + a_ / l_)
        self.piv = {}
        for s in STRENGTHS:
            ph, pl = [], []
            for p in range(s, n - s):
                if self.rs[p] is None:
                    continue
                win = [q for q in range(p - s, p + s + 1) if q != p]
                if all(self.hi[p] > self.hi[q] for q in win):
                    ph.append(p)
                if all(self.lo[p] < self.lo[q] for q in win):
                    pl.append(p)
            self.piv[s] = (ph, pl)
        self._conf = {}

    def done(self, i):
        """The last completed bar of this timeframe at the close of 5 minute bar i."""
        g = self.g_of[i]
        return g if self.last[i] else g - 1

    def confirmed(self, s, L, thr, k):
        """Sorted confirmation bars of the divergences against direction k (bearish for a long)."""
        key = (s, L, thr, k)
        if key not in self._conf:
            ph, pl = self.piv[s]
            out = []
            ps = ph if k > 0 else pl
            for a, b in zip(ps, ps[1:]):
                if b - a > L:
                    continue
                if k > 0:
                    ok = self.hi[b] > self.hi[a] and self.rs[b] < self.rs[a] and (thr is None or self.rs[a] >= thr)
                else:
                    ok = self.lo[b] < self.lo[a] and self.rs[b] > self.rs[a] and (thr is None or self.rs[a] <= 100 - thr)
                if ok:
                    out.append(b + s)
            self._conf[key] = out
        return self._conf[key]

    def diverges(self, i, k, form, s, L, thr):
        """A divergence against a breakout in direction k at the close of 5 minute bar i?"""
        D = self.done(i)
        if form == "confirmada":
            conf = self.confirmed(s, L, thr, k)
            a = bisect.bisect_left(conf, D - WINDOW[self.tf] + 1)
            b = bisect.bisect_right(conf, D)
            return b > a
        ph, pl = self.piv[s]
        ps = ph if k > 0 else pl
        j = bisect.bisect_right(ps, D - s) - 1                # the last pivot confirmed by now
        if j < 0:
            return False
        p = ps[j]
        g = self.g_of[i]
        r = self.rs_now[i]
        if r is None or g - p > L or p >= g:
            return False
        if k > 0:
            return self.hi_now[i] > self.hi[p] and r < self.rs[p] and (thr is None or self.rs[p] >= thr)
        return self.lo_now[i] < self.lo[p] and r > self.rs[p] and (thr is None or self.rs[p] <= 100 - thr)


def grid():
    out = []
    for tf in TFS:
        for form in ("ruptura", "confirmada"):
            for s in STRENGTHS:
                for li, L in enumerate(LOOKBACK[tf]):
                    for thr in THRESH:
                        out.append({"tf": tf, "form": form, "s": s, "L": L, "Lname": ("corta", "larga")[li], "thr": thr})
    return out


def dname(v):
    return "%s %s, fuerza %d, distancia %s, RSI %s" % (
        "%dm" % v["tf"] if v["tf"] < 60 else "1h", v["form"], v["s"], v["Lname"],
        "cualquiera" if v["thr"] is None else ">%d/<%d" % (v["thr"], 100 - v["thr"]))


def run(data, frames, cost, v=None, mode="skip", record=None):
    out = []
    for sym, d in data.items():
        fr = frames[sym].get(v["tf"]) if v else None

        def hook(i, k, hi, lo, day, fr=fr, sym=sym):
            if record is not None:
                record[(sym, day.isoformat())] = (i, k)
            return True if v is None else not fr.diverges(i, k, v["form"], v["s"], v["L"], v["thr"])
        for t in orb.run(d["bars"], dict(LIVE, accept=hook, accept_mode=mode), d["ema"]):
            t["sym"] = sym
            t["net"] = validate.net_r(t["R"], t["risk_pct"], cost)
            t["same_day_stop"] = t["outcome"] == "stop" and t["exit_time"][:10] == t["day"]
            out.append(t)
    out.sort(key=lambda t: (t["day"], t["sym"]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Skip the box breakout on an RSI divergence against it.")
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
    frames = {s: {tf: Frame(d["bars"], tf) for tf in TFS} for s, d in data.items()}
    cal = sorted({b["t"].date().isoformat() for d in data.values() for b in d["bars"]
                  if b["t"].weekday() < 5 and T0930 <= b["t"].time() < T1600})
    split = cal[int(len(cal) * a.discovery)]
    last12 = (datetime.date.fromisoformat(cal[-1]) - datetime.timedelta(days=365)).isoformat()
    periods = {"desc": [c for c in cal if c < split], "valid": [c for c in cal if c >= split],
               "12m": [c for c in cal if c >= last12]}
    months = sorted({c[:7] for c in cal})
    print("Divergencias del RSI(14) contra la ruptura de la caja: %s, %s a %s, costo %.3f%% por lado." % (
        ", ".join(sorted(data)), cal[0], cal[-1], a.cost_pct))
    print("Descubrimiento %s a %s | validacion %s a %s (no se usa para elegir) | ultimos 12 meses desde %s." % (
        cal[0], split, split, cal[-1], last12))

    rec = {}
    base = run(data, frames, a.cost_pct, record=rec)

    def st(ts, days):
        lo, hi = days[0], days[-1]
        return timestop.stats([t for t in ts if lo <= t["day"] <= hi], days)
    b = {k: st(base, v) for k, v in periods.items()}
    print("Regla de hoy: descubrimiento n %d, R/op %+.3f, total %+.1fR | validacion n %d, R/op %+.3f, total %+.1fR" % (
        b["desc"]["n"], b["desc"]["mean"], b["desc"]["total"], b["valid"]["n"], b["valid"]["mean"], b["valid"]["total"]))

    variants = grid()
    print("\n1. Sin el motor: las entradas de hoy con divergencia en contra vs sin ella (R/op despues de costos)")
    print("   %-58s | %-30s | %-30s" % ("divergencia", "descubrimiento: con / sin", "validacion: con / sin"))
    diag = []
    for v in variants:
        rows = {}
        for per in ("desc", "valid"):
            days = periods[per]
            ts = [t for t in base if days[0] <= t["day"] <= days[-1]]
            yes = [t["net"] for t in ts if frames[t["sym"]][v["tf"]].diverges(*rec[(t["sym"], t["day"])], v["form"], v["s"], v["L"], v["thr"])]
            no = [t["net"] for t in ts if not frames[t["sym"]][v["tf"]].diverges(*rec[(t["sym"], t["day"])], v["form"], v["s"], v["L"], v["thr"])]
            rows[per] = (len(yes), sum(yes) / len(yes) if yes else 0.0, len(no), sum(no) / len(no) if no else 0.0)
        diag.append((v, rows))
        d_, v_ = rows["desc"], rows["valid"]
        flag = "  <- peor en ambos" if d_[0] >= 15 and v_[0] >= 15 and d_[1] < d_[3] and v_[1] < v_[3] else ""
        print("   %-58s | n %3d %+.3f / %+.3f | n %3d %+.3f / %+.3f%s" % (
            dname(v)[:58], d_[0], d_[1], d_[3], v_[0], v_[1], v_[3], flag))
    worse_both = sum(1 for v, r in diag if r["desc"][0] >= 15 and r["valid"][0] >= 15
                     and r["desc"][1] < r["desc"][3] and r["valid"][1] < r["valid"][3])
    print("   variantes donde las entradas con divergencia rinden menos en ambos periodos: %d de %d" % (worse_both, len(diag)))

    print("\n2. Dentro del motor (salta = no entra ese dia; espera = puede entrar con una ruptura posterior sin divergencia):")
    rows, runs = [], {}
    bm = timestop.monthly(base, months)
    for v in variants:
        for mode in ("skip", "wait"):
            ts = run(data, frames, a.cost_pct, v, mode)
            name = "%s (%s)" % (dname(v), "salta" if mode == "skip" else "espera")
            r = {"name": name, "v": v, "mode": mode}
            for k, days in periods.items():
                r[k] = st(ts, days)
            r["diff"] = [x - y for x, y in zip(timestop.monthly(ts, months), bm)]
            rows.append(r)
    both = [r for r in rows if r["desc"]["total"] > b["desc"]["total"] and r["valid"]["total"] > b["valid"]["total"]]
    dd = sorted(r["desc"]["total"] - b["desc"]["total"] for r in rows)
    vv = sorted(r["valid"]["total"] - b["valid"]["total"] for r in rows)
    print("   %d variantes. Mejoran el descubrimiento: %d; mejoran la validacion: %d; mejoran ambos: %d." % (
        len(rows), sum(1 for x in dd if x > 0), sum(1 for x in vv if x > 0), len(both)))
    print("   Diferencia mediana contra la regla de hoy: descubrimiento %+.1fR, validacion %+.1fR." % (
        dd[len(dd) // 2], vv[len(vv) // 2]))
    print("\n   Las 12 mejores del descubrimiento (por Sharpe):")
    print("   %-66s | %-27s | %-27s | %s" % ("", "descubr.: n total Sh", "validacion: n total Sh", "12m total"))
    print("   %-66s | %4d %+7.1f %+.2f       | %4d %+7.1f %+.2f       | %+6.1f" % (
        "la regla de hoy", b["desc"]["n"], b["desc"]["total"], b["desc"]["sharpe"], b["valid"]["n"], b["valid"]["total"],
        b["valid"]["sharpe"], b["12m"]["total"]))
    ranked = sorted(rows, key=lambda r: -r["desc"]["sharpe"])
    for r in ranked[:12]:
        print("   %-66s | %4d %+7.1f %+.2f d%+5.1f | %4d %+7.1f %+.2f d%+5.1f | %+6.1f" % (
            r["name"][:66], r["desc"]["n"], r["desc"]["total"], r["desc"]["sharpe"], r["desc"]["total"] - b["desc"]["total"],
            r["valid"]["n"], r["valid"]["total"], r["valid"]["sharpe"], r["valid"]["total"] - b["valid"]["total"],
            r["12m"]["total"]))
    pick = ranked[0]
    print("\n   Por marco de tiempo y forma (diferencia mediana en R total, descubrimiento / validacion):")
    for tf in TFS:
        for form in ("ruptura", "confirmada"):
            g = [r for r in rows if r["v"]["tf"] == tf and r["v"]["form"] == form]
            d1 = sorted(r["desc"]["total"] - b["desc"]["total"] for r in g)
            v1 = sorted(r["valid"]["total"] - b["valid"]["total"] for r in g)
            print("     %-4s %-11s %+7.1f / %+7.1f   (mejoran ambos: %d de %d)" % (
                "%dm" % tf if tf < 60 else "1h", form, d1[len(d1) // 2], v1[len(v1) // 2],
                sum(1 for r in g if r in both), len(g)))
    best, tb, p = timestop.reality_check({r["name"]: r["diff"] for r in rows}, a.boot, random.Random(9))
    print("\n3. Elegida con el descubrimiento: %s" % pick["name"])
    for k, lab in (("desc", "descubrimiento"), ("valid", "validacion"), ("12m", "ultimos 12 meses")):
        print("   %-17s hoy: n %4d R/op %+.3f total %+7.1f Sh %+.2f caida %5.1f | elegida: n %4d R/op %+.3f total %+7.1f Sh %+.2f caida %5.1f" % (
            lab, b[k]["n"], b[k]["mean"], b[k]["total"], b[k]["sharpe"], b[k]["dd"],
            pick[k]["n"], pick[k]["mean"], pick[k]["total"], pick[k]["sharpe"], pick[k]["dd"]))
    print("\n4. Reality Check de White (%d variantes, ganancia mensual contra la regla de hoy, todo el periodo):" % len(rows))
    print("   la mejor: %s, t %.2f, p %.3f (p < 0,05: mejor que la suerte de probar todas)" % (best, tb, p))
    print("\n@@ORBRSIDIV@@ " + json.dumps(validate.clean({
        "from": cal[0], "split": split, "to": cal[-1], "base": b, "pick": pick["name"], "rc_best": best, "rc_p": p,
        "worse_both": worse_both, "improve_both": len(both), "n_variants": len(rows),
        "top": [{k: r[k] for k in ("name", "desc", "valid", "12m")} for r in ranked[:12]]}), separators=(",", ":")))
    print("\nInvestigacion, no asesoria. %.0fs." % (time.time() - t0), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
