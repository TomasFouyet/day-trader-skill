#!/usr/bin/env python3
"""Research: the live box on single stocks (the ones that move the market), by industry, instead of index ETFs.

    python3 trader-analyst/orb_stocks.py --days 1827

The rule is the live bot's, unchanged: box 09:00-10:00, both sides, a limit at the breakout close + 0.15R until
12:55, stop at the other edge, 70% at 1.7R, the rest at breakeven then trailed to the previous session's box edge,
up to 20 days, one position at a time per stock. Costs per side are higher than for the ETFs (--cost-pct).

How it avoids fooling itself with many stocks (the best of 50 looks good by luck alone):
1. Discovery (first 60% of the days) and validation (last 40%) apart.
2. Selection out of sample: the stocks (and industries) ranked on discovery only, then their validation shown.
   If the top ones of discovery are not better than the rest in validation, the ranking was luck.
3. The rank correlation of each stock's result between the two halves (near 0: no lasting stock edge).
4. Correlation with the market (daily returns against QQQ) against the box result, to see whether the stocks that
   move with the market (or the ones that do not) work better.

Aggregates only (counts, R, %). Research, never orders.
"""

import argparse
import datetime
import gc
import importlib.util
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


shortexit = _module("trader_orb_shortexit_st", os.path.join(HERE, "orb_shortexit.py"))
timestop, optimize, validate, orb = shortexit.timestop, shortexit.optimize, shortexit.validate, shortexit.orb

LIVE = dict(timestop.LIVE, block_after_loss=False)
REF = ["QQQ", "SPY"]
SECTORS = {
    "tecnologia": ["AAPL", "MSFT", "NVDA", "AVGO", "ORCL", "CRM", "ADBE", "AMD", "INTC", "QCOM", "CSCO", "MU", "TXN"],
    "comunicaciones": ["GOOGL", "META", "NFLX", "DIS", "TMUS"],
    "consumo discrecional": ["AMZN", "TSLA", "HD", "MCD", "NKE", "SBUX", "LOW"],
    "financiero": ["JPM", "BAC", "WFC", "GS", "MS", "V", "MA"],
    "salud": ["LLY", "UNH", "JNJ", "ABBV", "MRK", "PFE"],
    "energia": ["XOM", "CVX", "COP"],
    "industrial": ["CAT", "BA", "GE", "UNP", "HON"],
    "consumo basico": ["WMT", "COST", "PG", "KO", "PEP"],
}
SECTOR_OF = {s: k for k, v in SECTORS.items() for s in v}


def daily_closes(bars):
    """{day: last regular-session close}."""
    out = {}
    for b in bars:
        t = b["t"].time()
        if timestop.T0930 <= t < timestop.T1600:
            out[b["t"].date()] = b["c"]
    return out


def returns(closes):
    ds = sorted(closes)
    return {d: closes[d] / closes[p] - 1 for p, d in zip(ds, ds[1:]) if closes[p]}


def corr_beta(r, m):
    days = [d for d in r if d in m]
    if len(days) < 50:
        return None, None
    x, y = [m[d] for d in days], [r[d] for d in days]
    mx, my = sum(x) / len(x), sum(y) / len(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if not sxx or not syy:
        return None, None
    return sxy / math.sqrt(sxx * syy), sxy / sxx


def summary(xs):
    n = len(xs)
    if not n:
        return {"n": 0, "win": 0.0, "mean": 0.0, "total": 0.0, "pf": 0.0}
    w, l = sum(x for x in xs if x > 0), -sum(x for x in xs if x < 0)
    return {"n": n, "win": sum(1 for x in xs if x > 0) / float(n), "mean": sum(xs) / n, "total": sum(xs),
            "pf": w / l if l else float("inf")}


def ranks(v):
    order = sorted(range(len(v)), key=lambda k: v[k])
    r = [0.0] * len(v)
    for pos, k in enumerate(order):
        r[k] = float(pos)
    return r


def spearman(a, b):
    if len(a) < 3:
        return 0.0
    ra, rb = ranks(a), ranks(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return num / den if den else 0.0


def run_symbol(bars, ema, cost):
    orb.simulate = shortexit.make_sim({"long": shortexit.TODAY, "short": shortexit.TODAY})
    try:
        ts = orb.run(bars, dict(LIVE), ema)
    finally:
        orb.simulate = shortexit.ORIGINAL
    return [{"day": t["day"], "dir": t["dir"], "net": validate.net_r(t["R"], t["risk_pct"], cost)} for t in ts]


def main(argv=None):
    ap = argparse.ArgumentParser(description="The live box on single market-moving stocks, by industry.")
    ap.add_argument("--symbols", help="comma list instead of the built-in list (sector: otro)")
    ap.add_argument("--days", type=int, default=1827)
    ap.add_argument("--cost-pct", type=float, default=0.02, help="cost per side for the stocks, %% of the price")
    ap.add_argument("--etf-cost-pct", type=float, default=0.01)
    ap.add_argument("--offline", metavar="DIR")
    ap.add_argument("--discovery", type=float, default=0.6)
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--since", help="only bars from this day (YYYY-MM-DD)")
    ap.add_argument("--until", help="only bars before this day (YYYY-MM-DD): an earlier period, out of sample")
    ap.add_argument("--groups", help="fixed groups chosen beforehand, 'name=AAA,BBB;other=CCC,DDD': pooled results")
    a = ap.parse_args(argv)
    since = datetime.date.fromisoformat(a.since) if a.since else None
    until = datetime.date.fromisoformat(a.until) if a.until else None
    t0 = time.time()
    syms = [s.strip().upper() for s in a.symbols.split(",")] if a.symbols else [s for v in SECTORS.values() for s in v]
    res, mret, split, first, last = {}, None, None, None, None
    for sym in REF + [s for s in syms if s not in REF]:
        data = optimize.load([sym], a.days, a.offline)
        if sym not in data:
            print("  %s: sin datos" % sym, file=sys.stderr)
            continue
        bars, ema = data[sym]["bars"], data[sym]["ema"]
        if since or until:
            bars = [b for b in bars if (since is None or b["t"].date() >= since)
                    and (until is None or b["t"].date() < until)]
            if len(bars) < 2000:
                print("  %s: sin datos en el periodo" % sym, file=sys.stderr)
                continue
            ema = orb.ema_15m(bars)
        closes = daily_closes(bars)
        if sym == REF[0]:
            ds = sorted(closes)
            first, last = ds[0], ds[-1]
            split = ds[int(len(ds) * a.discovery)].isoformat()
            mret = returns(closes)
        ts = run_symbol(bars, ema, a.etf_cost_pct if sym in REF else a.cost_pct)
        c, b = corr_beta(returns(closes), mret) if mret else (None, None)
        res[sym] = {"sector": "referencia (ETF)" if sym in REF else SECTOR_OF.get(sym, "otro"), "corr": c, "beta": b,
                    "desc": summary([t["net"] for t in ts if t["day"] < split]),
                    "valid": summary([t["net"] for t in ts if t["day"] >= split]),
                    "todo": summary([t["net"] for t in ts]),
                    "long": summary([t["net"] for t in ts if t["dir"] > 0]),
                    "short": summary([t["net"] for t in ts if t["dir"] < 0]),
                    "_ts": ts}
        print("  %s listo (%d operaciones, %.0fs)" % (sym, len(ts), time.time() - t0), file=sys.stderr)
        del data, bars, ema
        gc.collect()
    if split is None:
        print("Sin datos de %s." % REF[0])
        return 1
    stocks = [s for s in res if s not in REF]
    print("La caja de las 09:00 en acciones (regla del bot sin cambios): %d acciones, %s a %s, costo %.3f%% por lado "
          "(ETFs %.3f%%)." % (len(stocks), first, last, a.cost_pct, a.etf_cost_pct))
    print("Descubrimiento hasta %s | validacion desde %s. Ganadoras = operaciones con R > 0 despues de costos." % (
        split, split))

    def cell(s):
        return "%4d %3.0f%% %+.3f %+6.1f %4.2f" % (s["n"], 100 * s["win"], s["mean"], s["total"], min(s["pf"], 9.99))

    print("\n1. Cada accion (n, % ganadoras, R/op, R total, PF), ordenadas por sector y por R/op de todo el periodo:")
    print("   %-6s %-20s %5s %5s | %-26s | %-26s | %-26s | largos R  cortos R" % (
        "", "sector", "corr", "beta", "descubrimiento", "validacion", "todo"))
    for sym in REF + sorted(stocks, key=lambda s: (res[s]["sector"], -res[s]["todo"]["mean"])):
        r = res[sym]
        print("   %-6s %-20s %5s %5s | %s | %s | %s | %+7.1f %+7.1f" % (
            sym, r["sector"][:20], "%.2f" % r["corr"] if r["corr"] is not None else "-",
            "%.2f" % r["beta"] if r["beta"] is not None else "-", cell(r["desc"]), cell(r["valid"]), cell(r["todo"]),
            r["long"]["total"], r["short"]["total"]))

    print("\n2. Por sector (todas sus acciones juntas):")
    sectors = sorted({res[s]["sector"] for s in stocks})
    for sec in sectors:
        ms = [s for s in stocks if res[s]["sector"] == sec]
        out = []
        for k in ("desc", "valid", "todo"):
            xs = [t["net"] for s in ms for t in res[s]["_ts"]
                  if (k == "todo" or (k == "desc") == (t["day"] < split))]
            out.append(cell(summary(xs)))
        print("   %-20s (%2d) | %s | %s | %s" % (sec, len(ms), out[0], out[1], out[2]))
    allx = {k: [t["net"] for s in stocks for t in res[s]["_ts"] if k == "todo" or (k == "desc") == (t["day"] < split)]
            for k in ("desc", "valid", "todo")}
    print("   %-20s (%2d) | %s | %s | %s" % ("todas las acciones", len(stocks), cell(summary(allx["desc"])),
                                            cell(summary(allx["valid"])), cell(summary(allx["todo"]))))

    print("\n3. Eleccion fuera de muestra: se ordena por el descubrimiento y se mira la validacion.")
    for key, label in (("mean", "R/op"), ("win", "% ganadoras")):
        order = sorted(stocks, key=lambda s: -res[s]["desc"][key])
        top, bot = order[:a.top], order[-a.top:]
        for name, grp in (("las %d mejores" % a.top, top), ("las %d peores" % a.top, bot), ("todas", order)):
            xs = [t["net"] for s in grp for t in res[s]["_ts"] if t["day"] >= split]
            print("   por %-12s %-16s en validacion: %s" % (label, name, cell(summary(xs))))
        print("      las mejores por %s: %s" % (label, ", ".join(top)))
        rho = spearman([res[s]["desc"][key] for s in stocks], [res[s]["valid"][key] for s in stocks])
        print("      correlacion de rangos descubrimiento -> validacion (%s): %+.2f (cerca de 0: no se mantiene)" % (
            label, rho))
    sec_rank = sorted(sectors, key=lambda sec: -summary([t["net"] for s in stocks if res[s]["sector"] == sec
                                                          for t in res[s]["_ts"] if t["day"] < split])["mean"])
    print("   sectores ordenados por el descubrimiento: %s" % ", ".join(sec_rank))
    best = sec_rank[0]
    xs = [t["net"] for s in stocks if res[s]["sector"] == best for t in res[s]["_ts"] if t["day"] >= split]
    print("   el mejor sector del descubrimiento (%s) en validacion: %s" % (best, cell(summary(xs))))

    print("\n4. Correlacion con el mercado (retornos diarios contra %s) y el resultado de la caja:" % REF[0])
    with_c = [s for s in stocks if res[s]["corr"] is not None]
    print("   correlacion de rangos entre corr con %s y R/op: %+.2f | entre beta y R/op: %+.2f | entre corr y %% ganadoras: %+.2f" % (
        REF[0], spearman([res[s]["corr"] for s in with_c], [res[s]["todo"]["mean"] for s in with_c]),
        spearman([res[s]["beta"] for s in with_c], [res[s]["todo"]["mean"] for s in with_c]),
        spearman([res[s]["corr"] for s in with_c], [res[s]["todo"]["win"] for s in with_c])))
    by_c = sorted(with_c, key=lambda s: -res[s]["corr"])
    third = max(1, len(by_c) // 3)
    for name, grp in (("las que mas se mueven con el mercado", by_c[:third]), ("las del medio", by_c[third:-third]),
                      ("las que menos", by_c[-third:])):
        xs = [t["net"] for s in grp for t in res[s]["_ts"]]
        print("   %-38s (corr %.2f a %.2f): %s" % (name, res[grp[-1]]["corr"], res[grp[0]]["corr"], cell(summary(xs))))

    if a.groups:
        print("\n5. Grupos fijados de antemano (sin mirar este periodo):")
        for part in a.groups.split(";"):
            if "=" not in part:
                continue
            name, lst = part.split("=", 1)
            grp = [x.strip().upper() for x in lst.split(",") if x.strip()]
            got = [x for x in grp if x in res]
            out = []
            for k in ("desc", "valid", "todo"):
                xs = [t["net"] for x in got for t in res[x]["_ts"] if k == "todo" or (k == "desc") == (t["day"] < split)]
                out.append(cell(summary(xs)))
            lg = summary([t["net"] for x in got for t in res[x]["_ts"] if t["dir"] > 0])
            sh = summary([t["net"] for x in got for t in res[x]["_ts"] if t["dir"] < 0])
            print("   %-22s (%2d de %2d) | %s | %s | %s | largos %+.3f cortos %+.3f R/op" % (
                name.strip()[:22], len(got), len(grp), out[0], out[1], out[2], lg["mean"], sh["mean"]))
            pos = sum(1 for x in got if res[x]["todo"]["mean"] > 0)
            print("      acciones positivas: %d de %d" % (pos, len(got)))

    for r in res.values():
        r.pop("_ts", None)
    print("\n@@ORBSTOCKS@@ " + json.dumps(validate.clean({"from": str(first), "split": split, "to": str(last),
                                                          "res": res}), separators=(",", ":")))
    print("\nInvestigacion, no asesoria. %.0fs." % (time.time() - t0), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
