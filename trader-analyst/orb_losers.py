#!/usr/bin/env python3
"""Research: the box trades that go to the stop the SAME DAY they are entered. Is there a pattern, known at the
close of the breakout bar, that warns about them? (for example a close only a little past the box that turns
straight to the other side)

    python3 trader-analyst/orb_losers.py --symbols QQQ,SPY,IWM,DIA --days 1827

The rules are the live bot's: box 09:00-10:00, both sides, a limit at the breakout close + 0.15R until 12:55,
stop at the other edge, 70% at 1.7R and the rest at breakeven up to 20 days, one position at a time per index.

1. Anatomy of the same-day stops: how many, how fast, how far they went in favour first (MFE).
2. Each feature (all known at the close of the breakout bar) cut in fifths with the DISCOVERY period alone (the
   first 60% of the days); per fifth: trades, share of same-day stops and R per trade, in discovery and in
   validation (the last 40%, never used to choose). A pattern counts only if it holds in both.
3. Every simple rule "skip the entry when feature <= q" or ">= q" (q from the discovery deciles) is scored in
   discovery; the best of them is checked against chance with a permutation test (the R of the discovery trades
   shuffled 1000 times, the best rule picked again each time: the max over all rules, so the number of rules
   tried is paid for). The top rules are then shown in validation.
4. The best rules run inside the engine (a skipped breakout ends the day, or a later one may still enter), so
   the freed index takes later trades like it would live; discovery and validation apart, with the last 12
   months on their own.

Aggregates only (ratios, counts, R). Research, never orders.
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


optimize = _module("trader_orb_optimize_l", os.path.join(HERE, "orb_optimize.py"))
validate, perf, orb = optimize.validate, optimize.perf, optimize.orb

T0930, T1000, T1600 = datetime.time(9, 30), datetime.time(10, 0), datetime.time(16, 0)

LIVE = {"box_start": "09:00", "box_end": "10:00", "sides": "both", "filter": "none", "last_entry": "12:55",
        "hold_days": 20, "min_box_bars": 6, "entry": "cap", "overlap": False, "target_r": 1.7,
        "partial_r": 1.7, "partial_frac": 0.7}

# name, description (Spanish, for the report), categorical?
FEATURES = [
    ("pen_box", "cuanto cierra fuera de la caja, en alturas de caja", False),
    ("pen_atr", "cuanto cierra fuera de la caja, en ATR diarios", False),
    ("bar_box", "rango de la vela de ruptura / altura de la caja", False),
    ("close_loc", "donde cierra la vela en su rango, a favor (1 = en el extremo)", False),
    ("body", "cuerpo de la vela a favor / su rango (-1 a 1)", False),
    ("minutes", "minutos desde las 10:00 hasta la vela de ruptura", False),
    ("box_atr", "altura de la caja / ATR diario", False),
    ("box_pct", "altura de la caja en % del precio", False),
    ("gap", "gap de la apertura a favor, en ATR", False),
    ("prev_close_loc", "cierre de ayer en su rango, a favor (1 = en el extremo)", False),
    ("room_prev", "distancia al maximo/minimo de ayer a favor, en alturas de caja (<0: ya lo rompio)", False),
    ("pokes", "velas desde las 10:00 que pasaron el borde sin cerrar fuera (intentos fallidos)", False),
    ("opp_pokes", "velas desde las 10:00 que pasaron el borde contrario", False),
    ("vol_rel", "volumen de la vela / promedio de la hora anterior", False),
    ("vwap", "distancia al VWAP de la sesion a favor, en alturas de caja", False),
    ("from_open", "movimiento desde la apertura 09:30 a favor, en alturas de caja", False),
    ("day_range", "rango de la sesion hasta la ruptura / ATR diario", False),
    ("trend", "tendencia EMA 50/200 de 15m: 1 a favor, -1 en contra", True),
    ("ema_dist", "distancia a la EMA 200 de 15m a favor, en ATR", False),
    ("agree_now", "otros indices fuera de su caja en la misma direccion ahora (0-3)", True),
    ("against_now", "otros indices fuera de su caja en la direccion contraria ahora (0-3)", True),
    ("dow", "dia de la semana (0 = lunes)", True),
]
FNAMES = [f[0] for f in FEATURES]
FDESC = {f[0]: f[1] for f in FEATURES}
CATEG = {f[0] for f in FEATURES if f[2]}


class Sym(object):
    """One index's bars and what the features need, computed once."""

    def __init__(self, sym, bars, ema):
        self.sym, self.bars, self.ema = sym, bars, ema
        self.days = orb.by_day(bars)
        self.at = {b["t"]: i for i, b in enumerate(bars)}
        self.info = {}
        trs, prev = [], None
        for d, idx in self.days:
            rth = [i for i in idx if T0930 <= bars[i]["t"].time() < T1600]
            box = [i for i in idx if datetime.time(9, 0) <= bars[i]["t"].time() < T1000]
            inf = {"atr": sum(trs[-14:]) / 14.0 if len(trs) >= 14 else None, "prev": prev, "rth": rth,
                   "open": bars[rth[0]]["o"] if rth and bars[rth[0]]["t"].time() == T0930 else None,
                   "box": (max(bars[i]["h"] for i in box), min(bars[i]["l"] for i in box)) if len(box) >= 6 else None}
            self.info[d] = inf
            if rth:
                h, l, c = max(bars[i]["h"] for i in rth), min(bars[i]["l"] for i in rth), bars[rth[-1]]["c"]
                trs.append(max(h - l, abs(h - prev[2]), abs(l - prev[2])) if prev else h - l)
                prev = (h, l, c)

    def features(self, i, k, hi, lo, d, world):
        """Everything known at the close of bar i (a close past the box in direction k). -> {name: value or None}."""
        bars = self.bars
        b = bars[i]
        c, H = b["c"], hi - lo
        if H <= 0:
            return {}
        edge = hi if k > 0 else lo
        inf = self.info[d]
        atr = inf["atr"]
        rng = b["h"] - b["l"]
        f = {"pen_box": (c - edge) * k / H, "bar_box": rng / H,
             "close_loc": ((c - b["l"]) if k > 0 else (b["h"] - c)) / rng if rng > 0 else 1.0,
             "body": (c - b["o"]) * k / rng if rng > 0 else 0.0,
             "minutes": b["t"].hour * 60 + b["t"].minute - 600, "box_pct": H / c * 100, "dow": b["t"].weekday()}
        f["pen_atr"] = (c - edge) * k / atr if atr else None
        f["box_atr"] = H / atr if atr else None
        prev = inf["prev"]
        if prev and atr and inf["open"] is not None:
            f["gap"] = (inf["open"] - prev[2]) * k / atr
        if prev:
            ph, pl, pc = prev
            f["prev_close_loc"] = (((pc - pl) if k > 0 else (ph - pc)) / (ph - pl)) if ph > pl else None
            f["room_prev"] = ((ph if k > 0 else pl) - c) * k / H
        before = [j for j in inf["rth"] if j < i and bars[j]["t"].time() >= T1000]
        f["pokes"] = sum(1 for j in before if (bars[j]["h"] > hi if k > 0 else bars[j]["l"] < lo))
        f["opp_pokes"] = sum(1 for j in before if (bars[j]["l"] < lo if k > 0 else bars[j]["h"] > hi))
        upto = [j for j in inf["rth"] if j <= i]
        last = [bars[j]["v"] for j in upto[-13:-1]]
        f["vol_rel"] = b["v"] / (sum(last) / len(last)) if last and sum(last) > 0 else None
        pv = sum((bars[j]["h"] + bars[j]["l"] + bars[j]["c"]) / 3.0 * bars[j]["v"] for j in upto)
        vv = sum(bars[j]["v"] for j in upto)
        f["vwap"] = (c - pv / vv) * k / H if vv > 0 else None
        f["from_open"] = (c - inf["open"]) * k / H if inf["open"] is not None else None
        if upto and atr:
            f["day_range"] = (max(bars[j]["h"] for j in upto) - min(bars[j]["l"] for j in upto)) / atr
        fe, se, n = self.ema[i]
        if n >= 200 and fe is not None:
            f["trend"] = 1 if (fe - se) * k > 0 else -1
            f["ema_dist"] = (c - se) * k / atr if atr else None
        if world is not None:
            f["agree_now"], f["against_now"] = world.agreement(self.sym, b["t"], d, k)
        return f


class World(object):
    """All indices: whether the others are outside their own box at the same bar."""

    def __init__(self, syms):
        self.syms = syms

    def agreement(self, me, t, d, k):
        same = other = 0
        for s, y in self.syms.items():
            if s == me:
                continue
            j = y.at.get(t)
            box = y.info.get(d, {}).get("box")
            if j is None or not box:
                continue
            c = y.bars[j]["c"]
            if c > box[0]:
                same, other = (same + 1, other) if k > 0 else (same, other + 1)
            elif c < box[1]:
                same, other = (same + 1, other) if k < 0 else (same, other + 1)
        return same, other


def trades_of(y, world, accept=None, mode="skip"):
    """The live rules on one index, each trade with its features at the signal and what happened.
    accept(features) -> False skips that breakout."""
    seen = {}

    def hook(i, k, hi, lo, d):
        f = y.features(i, k, hi, lo, d, world)
        ok = True if accept is None else accept(f)
        if ok:
            seen[d.isoformat()] = (i, k, hi, lo, f)
        return ok
    p = dict(LIVE, accept=hook, accept_mode=mode)
    out = []
    for t in orb.run(y.bars, p, y.ema):
        sig = seen.get(t["day"])
        if sig is None:
            continue
        i, k, hi, lo, f = sig
        fill = y.at.get(datetime.datetime.strptime(t["entry_time"], "%Y-%m-%d %H:%M"))
        ex = y.at.get(datetime.datetime.strptime(t["exit_time"], "%Y-%m-%d %H:%M"))
        mfe = 0.0
        risk = abs(t["entry"] - t["stop"])
        if fill is not None and ex is not None and risk > 0:
            for j in range(fill + 1, ex + 1):
                fav = (y.bars[j]["h"] - t["entry"]) if k > 0 else (t["entry"] - y.bars[j]["l"])
                mfe = max(mfe, fav / risk)
        same = t["outcome"] == "stop" and t["exit_time"][:10] == t["day"]
        out.append({"sym": y.sym, "day": t["day"], "R": t["R"], "risk_pct": t["risk_pct"], "outcome": t["outcome"],
                    "same_day_stop": same, "f": f, "mfe": mfe,
                    "mins_to_exit": ((ex - fill) * 5 if fill is not None and ex is not None else None),
                    "wait_bars": (fill - i) if fill is not None else None,
                    "fill_r": ((t["entry"] - y.bars[i]["c"]) * k / abs(y.bars[i]["c"] - t["stop"])
                               if abs(y.bars[i]["c"] - t["stop"]) > 0 else None)})
    return out


def run_all(syms, world, cost, accept=None, mode="skip"):
    ts = []
    for y in syms.values():
        for t in trades_of(y, world, accept, mode):
            t["net"] = validate.net_r(t["R"], t["risk_pct"], cost)
            ts.append(t)
    ts.sort(key=lambda t: (t["day"], t["sym"]))
    return ts


def quantile(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    pos = q * (len(xs) - 1)
    a = int(math.floor(pos))
    b = min(a + 1, len(xs) - 1)
    return xs[a] + (xs[b] - xs[a]) * (pos - a)


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    k = 0
    while k < len(order):
        m = k
        while m + 1 < len(order) and xs[order[m + 1]] == xs[order[k]]:
            m += 1
        for z in range(k, m + 1):
            r[order[z]] = (k + m) / 2.0
        k = m + 1
    return r


def spearman(xs, ys):
    """-> (rho, z) where z ~ rho * sqrt(n - 1) under no relation."""
    n = len(xs)
    if n < 10:
        return 0.0, 0.0
    a, b = ranks(xs), ranks(ys)
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    saa = sum((x - ma) ** 2 for x in a)
    sbb = sum((y - mb) ** 2 for y in b)
    rho = sab / math.sqrt(saa * sbb) if saa and sbb else 0.0
    return rho, rho * math.sqrt(n - 1)


def summary(ts):
    n = len(ts)
    if not n:
        return {"n": 0, "sds": 0.0, "mean": 0.0, "total": 0.0}
    return {"n": n, "sds": sum(1 for t in ts if t["same_day_stop"]) / float(n),
            "mean": sum(t["net"] for t in ts) / n, "total": sum(t["net"] for t in ts)}


def cuts(name, disc):
    vals = [t["f"].get(name) for t in disc if t["f"].get(name) is not None]
    if not vals:
        return []
    if name in CATEG or len(set(vals)) <= 6:
        return sorted(set(vals))
    return [quantile(vals, q) for q in (0.2, 0.4, 0.6, 0.8)]


def discrete(name, cs):
    return name in CATEG or bool(cs) and len(cs) <= 6 and all(isinstance(x, int) for x in cs)


def bucket_of(name, v, cs):
    if discrete(name, cs):
        return v
    for k, c in enumerate(cs):
        if v <= c:
            return k
    return len(cs)


def bucket_label(name, key, cs):
    if discrete(name, cs):
        return "= %s" % key
    lo = "-inf" if key == 0 else "%.2f" % cs[key - 1]
    hi = "+inf" if key >= len(cs) else "%.2f" % cs[key]
    return "%s a %s" % (lo, hi)


def rules_for(name, disc):
    """Candidate rules (name, op, q): skip when the feature <= q, >= q, or == q (categorical)."""
    vals = [t["f"].get(name) for t in disc if t["f"].get(name) is not None]
    if not vals:
        return []
    if name in CATEG:
        return [(name, "==", v) for v in sorted(set(vals))]
    qs = sorted(set(quantile(vals, q / 10.0) for q in range(1, 10)))
    return [(name, "<=", q) for q in qs] + [(name, ">=", q) for q in qs]


def skips(rule, f):
    name, op, q = rule
    v = f.get(name)
    if v is None:
        return False
    return v <= q if op == "<=" else v >= q if op == ">=" else v == q


def rule_text(rule):
    name, op, q = rule
    return "%s %s %s" % (name, op, ("%d" % q) if isinstance(q, int) else ("%.3g" % q))


def score(mask, xs, sd):
    """How much skipping the masked trades helps, as a z: -sum(R skipped) / (sd * sqrt(n skipped))."""
    m = [x for x, s in zip(xs, mask) if s]
    if not m or not sd:
        return 0.0
    return -sum(m) / (sd * math.sqrt(len(m)))


def daily_sharpe(ts, cal):
    if not ts or not cal:
        return 0.0
    x = validate.daily([(t["day"], t["net"]) for t in ts], cal)
    return perf.sharpe(x) * math.sqrt(252)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Same-day stops of the 09:00 box: a pattern at the breakout?")
    ap.add_argument("--symbols", default="QQQ,SPY,IWM,DIA")
    ap.add_argument("--days", type=int, default=1827)
    ap.add_argument("--cost-pct", type=float, default=0.01)
    ap.add_argument("--offline", metavar="DIR")
    ap.add_argument("--perms", type=int, default=1000)
    ap.add_argument("--discovery", type=float, default=0.6, help="share of the days used to choose")
    a = ap.parse_args(argv)
    t0 = time.time()
    data = optimize.load([s.strip().upper() for s in a.symbols.split(",") if s.strip()], a.days, a.offline)
    if not data:
        print("Sin datos.")
        return 1
    syms = {s: Sym(s, d["bars"], d["ema"]) for s, d in data.items()}
    world = World(syms)
    cal = sorted({b["t"].date().isoformat() for d in data.values() for b in d["bars"]
                  if b["t"].weekday() < 5 and T0930 <= b["t"].time() < T1600})
    split = cal[int(len(cal) * a.discovery)]
    last12 = (datetime.date.fromisoformat(cal[-1]) - datetime.timedelta(days=365)).isoformat()
    ts = run_all(syms, world, a.cost_pct)
    disc = [t for t in ts if t["day"] < split]
    val = [t for t in ts if t["day"] >= split]
    print("Stops del mismo dia en la caja de las 09:00: %s, %s a %s, costo %.3f%% por lado." % (
        ", ".join(sorted(data)), cal[0], cal[-1], a.cost_pct))
    print("Reglas del bot: caja 09:00-10:00, ambos lados, limite al cierre + 0,15R hasta 12:55, stop en el otro borde,"
          " 70%% a 1,7R, resto en breakeven hasta 20 dias.")
    print("Descubrimiento: %s a %s (%d operaciones). Validacion: %s a %s (%d operaciones), nunca se usa para elegir." % (
        cal[0], split, len(disc), split, cal[-1], len(val)))

    # 1. anatomy
    print("\n1. Anatomia")
    groups = [("stop el mismo dia", [t for t in ts if t["same_day_stop"]]),
              ("stop otro dia", [t for t in ts if t["outcome"] == "stop" and not t["same_day_stop"]]),
              ("tomaron el parcial", [t for t in ts if t["outcome"].startswith("parcial")]),
              ("otras (cierre por tiempo)", [t for t in ts if t["outcome"] not in ("stop",) and not t["outcome"].startswith("parcial")])]
    for name, g in groups:
        s = summary(g)
        print("   %-26s n %4d (%4.1f%%)  R/op %+.3f  suma %+7.1fR" % (name, s["n"], 100.0 * s["n"] / len(ts), s["mean"], s["total"]))
    sds = groups[0][1]
    if sds:
        mins = sorted(t["mins_to_exit"] for t in sds if t["mins_to_exit"] is not None)
        mfe = sorted(t["mfe"] for t in sds)
        print("   de los stops del mismo dia: minutos hasta el stop mediana %d (25%%: %d, 75%%: %d);"
              " en la vela de entrada o la siguiente %.0f%%; en 30 min o menos %.0f%%" % (
                  quantile(mins, 0.5), quantile(mins, 0.25), quantile(mins, 0.75),
                  100.0 * sum(1 for m in mins if m <= 5) / len(mins), 100.0 * sum(1 for m in mins if m <= 30) / len(mins)))
        print("   lo maximo que fueron a favor antes del stop (MFE): mediana %.2fR; nunca +0,25R %.0f%%;"
              " nunca +0,5R %.0f%%; llegaron a +1R %.0f%%" % (
                  quantile(mfe, 0.5), 100.0 * sum(1 for m in mfe if m < 0.25) / len(mfe),
                  100.0 * sum(1 for m in mfe if m < 0.5) / len(mfe), 100.0 * sum(1 for m in mfe if m >= 1.0) / len(mfe)))
        for name, g in (("stop mismo dia", sds), ("el resto", [t for t in ts if not t["same_day_stop"]])):
            w = [t["wait_bars"] for t in g if t["wait_bars"] is not None]
            fr = [t["fill_r"] for t in g if t["fill_r"] is not None]
            print("   %-15s entra en la vela siguiente %.0f%%, despues de esperar el limite %.0f%%; entrada vs cierre de"
                  " ruptura mediana %+.2fR" % (name, 100.0 * sum(1 for x in w if x <= 1) / max(1, len(w)),
                                              100.0 * sum(1 for x in w if x > 1) / max(1, len(w)), quantile(fr, 0.5) or 0.0))

    # 2. features by fifths
    print("\n2. Cada rasgo por quintos (cortes del descubrimiento). %% stop = stops el mismo dia; R/op despues de costos.")
    print("   rho = correlacion de rangos con el stop del mismo dia (z > 2 o < -2: algo mas que ruido).")
    base_d, base_v = summary(disc), summary(val)
    print("   todas: descubrimiento n %d, %%stop %.0f%%, R/op %+.3f | validacion n %d, %%stop %.0f%%, R/op %+.3f" % (
        base_d["n"], 100 * base_d["sds"], base_d["mean"], base_v["n"], 100 * base_v["sds"], base_v["mean"]))
    feat_rows = {}
    for name in FNAMES:
        cs = cuts(name, disc)
        if not cs:
            continue
        rows = []
        keys = set()
        for t in ts:
            v = t["f"].get(name)
            if v is not None:
                keys.add(bucket_of(name, v, cs))
        rd = [(t["f"][name], 1.0 if t["same_day_stop"] else 0.0) for t in disc if t["f"].get(name) is not None]
        rv = [(t["f"][name], 1.0 if t["same_day_stop"] else 0.0) for t in val if t["f"].get(name) is not None]
        rho_d, z_d = spearman([x for x, _ in rd], [y for _, y in rd])
        rho_v, z_v = spearman([x for x, _ in rv], [y for _, y in rv])
        print("\n   %s: %s" % (name, FDESC[name]))
        print("      rho con el stop: descubrimiento %+.2f (z %+.1f) | validacion %+.2f (z %+.1f)%s" % (
            rho_d, z_d, rho_v, z_v, "  <- igual signo y z > 2 en ambos" if z_d * z_v > 0 and abs(z_d) > 2 and abs(z_v) > 2 else ""))
        for key in sorted(keys):
            gd = [t for t in disc if t["f"].get(name) is not None and bucket_of(name, t["f"][name], cs) == key]
            gv = [t for t in val if t["f"].get(name) is not None and bucket_of(name, t["f"][name], cs) == key]
            sd_, sv_ = summary(gd), summary(gv)
            rows.append({"bucket": bucket_label(name, key, cs), "disc": sd_, "val": sv_})
            print("      %-18s desc n %4d  %%stop %3.0f%%  R/op %+.3f | valid n %4d  %%stop %3.0f%%  R/op %+.3f" % (
                bucket_label(name, key, cs), sd_["n"], 100 * sd_["sds"], sd_["mean"], sv_["n"], 100 * sv_["sds"], sv_["mean"]))
        feat_rows[name] = {"rho_disc": rho_d, "z_disc": z_d, "rho_val": rho_v, "z_val": z_v, "rows": rows}

    # 3. rules, chosen in discovery, permutation test
    rules = []
    for name in FNAMES:
        rules += rules_for(name, disc)
    xs = [t["net"] for t in disc]
    mean = sum(xs) / len(xs)
    sd = math.sqrt(sum((x - mean) ** 2 for x in xs) / (len(xs) - 1))
    masks = []
    for r in rules:
        m = [skips(r, t["f"]) for t in disc]
        frac = sum(m) / float(len(m))
        if 0.05 <= frac <= 0.5:
            masks.append((r, m))
    scored = sorted(((score(m, xs, sd), r, m) for r, m in masks), key=lambda z: -z[0])
    idx_lists = [[k for k, s in enumerate(m) if s] for _, _, m in scored]
    rng = random.Random(11)
    best_null = []
    ys = list(xs)
    for _ in range(a.perms):
        rng.shuffle(ys)
        best = 0.0
        for il in idx_lists:
            z = -sum(ys[k] for k in il) / (sd * math.sqrt(len(il)))
            if z > best:
                best = z
        best_null.append(best)
    best_null.sort()
    top_z = scored[0][0] if scored else 0.0
    p_best = sum(1 for z in best_null if z >= top_z) / float(len(best_null)) if best_null else 1.0
    print("\n3. Reglas simples \"no entrar si ...\" (%d probadas, saltando entre 5%% y 50%% de las entradas)," % len(scored))
    print("   elegidas en el descubrimiento; z = cuanto R se ahorra al saltarlas, en errores estandar.")
    print("   La mejor: %s, z %.2f. Lo que la suerte da a la mejor de %d reglas: mediana %.2f, 95%% %.2f -> p %.3f" % (
        rule_text(scored[0][1]) if scored else "-", top_z, len(scored), quantile(best_null, 0.5) or 0,
        quantile(best_null, 0.95) or 0, p_best))
    print("   (p < 0,05: la mejor regla es mas que suerte de probar muchas; si no, lo que se ve abajo puede ser ruido)")
    print("\n   %-26s %-36s | %-48s" % ("regla (saltar si)", "descubrimiento: saltadas, %stop, R/op, R ahorrado",
                                       "validacion: saltadas, %stop, R/op, R ahorrado"))
    top = []
    used = set()
    for z, r, m in scored:
        if r[0] in used:
            continue                                      # the best rule of each feature only
        used.add(r[0])
        sk_d = [t for t in disc if skips(r, t["f"])]
        sk_v = [t for t in val if skips(r, t["f"])]
        a_, b_ = summary(sk_d), summary(sk_v)
        top.append({"rule": rule_text(r), "z": z, "disc": a_, "val": b_, "_r": r})
        if len(top) <= 12:
            print("   %-26s z %+5.2f n %3d (%2.0f%%) %3.0f%% %+.3f %+6.1fR | n %3d (%2.0f%%) %3.0f%% %+.3f %+6.1fR %s" % (
                rule_text(r)[:26], z, a_["n"], 100.0 * a_["n"] / len(disc), 100 * a_["sds"], a_["mean"], -a_["total"],
                b_["n"], 100.0 * b_["n"] / max(1, len(val)), 100 * b_["sds"], b_["mean"], -b_["total"],
                "<- se mantiene" if b_["n"] >= 15 and b_["mean"] < 0 and -b_["total"] > 0 else ""))

    # 4. the engine, with the top rules and the user's idea (a close only a little past the box)
    print("\n4. Dentro del motor (una ruptura saltada termina el dia, o se espera una posterior), umbrales fijos del"
          " descubrimiento:")
    small = quantile([t["f"]["pen_box"] for t in disc], 0.2)
    cands = [("pen_box", "<=", small)] + [x["_r"] for x in top[:5] if x["_r"][0] != "pen_box"]
    out4 = []

    def line(name, res):
        d_ = [t for t in res if t["day"] < split]
        v_ = [t for t in res if t["day"] >= split]
        l_ = [t for t in res if t["day"] >= last12]
        sd_, sv_, sl_ = summary(d_), summary(v_), summary(l_)
        print("   %-40s desc n %3d %%stop %2.0f%% %+.3f %+6.1fR Sh %+.2f | valid n %3d %%stop %2.0f%% %+.3f %+6.1fR Sh %+.2f"
              " | 12m %+6.1fR" % (name[:40], sd_["n"], 100 * sd_["sds"], sd_["mean"], sd_["total"],
                                   daily_sharpe(d_, [c for c in cal if c < split]), sv_["n"], 100 * sv_["sds"],
                                   sv_["mean"], sv_["total"], daily_sharpe(v_, [c for c in cal if c >= split]), sl_["total"]))
        out4.append({"name": name, "disc": sd_, "val": sv_, "last12": sl_})
    line("la regla de hoy", ts)
    for r in cands:
        for mode in ("skip", "wait"):
            res = run_all(syms, world, a.cost_pct, accept=(lambda f, r=r: not skips(r, f)), mode=mode)
            line("%s (%s)" % (rule_text(r), "salta el dia" if mode == "skip" else "espera otra"), res)
    print("\n   (Sh = Sharpe anual del resultado diario; 12m = los ultimos 12 meses, dentro de la validacion)")
    print("\n@@ORBLOSERS@@ " + json.dumps(validate.clean({
        "from": cal[0], "split": split, "to": cal[-1], "n": len(ts), "p_best": p_best, "best_z": top_z,
        "features": feat_rows, "rules": [{k: v for k, v in x.items() if k != "_r"} for x in top[:12]],
        "engine": out4}), separators=(",", ":")))
    print("\nInvestigacion, no asesoria. %.0fs." % (time.time() - t0), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
