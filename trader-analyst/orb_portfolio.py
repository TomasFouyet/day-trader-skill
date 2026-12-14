#!/usr/bin/env python3
"""Research: the box as a portfolio with the live bot's money rules, single stocks long only against the bot today.

    python3 trader-analyst/orb_portfolio.py --days 3650

Each trade is the live rule (box 09:00-10:00, a limit at the breakout close + 0.15R until 12:55, stop at the other
edge, 70% at 1.7R, the rest at breakeven then trailed to the previous box edge, up to 20 days, one position at a
time per symbol). On top, the bot's sizing: ORB_RISK_PCT of the equity to the stop, no position above 25% of the
equity, nothing past 100% invested (no margin); an entry that does not fit is cut down, or skipped below 2 shares.
The 70% frees its money when it fills; P&L counts when a part closes (no marking to market in between).

Portfolios (the groups were fixed before this test, by the single-stock study):
  - the bot today: QQQ, SPY, IWM, DIA, both sides
  - the four ETFs, long only
  - the 18 stocks that move most with the market (2021-2026), long only
  - the same 18 stocks, both sides

Aggregates only (%, R, counts). Research, never orders.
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


shortexit = _module("trader_orb_shortexit_pf", os.path.join(HERE, "orb_shortexit.py"))
timestop, optimize, validate, orb = shortexit.timestop, shortexit.optimize, shortexit.validate, shortexit.orb

LIVE = dict(timestop.LIVE, block_after_loss=False)
EXIT = shortexit.TODAY
T0955 = shortexit.T0955
ETFS = ["QQQ", "SPY", "IWM", "DIA"]
STOCKS = ["GOOGL", "META", "TSLA", "AMZN", "MS", "GS", "CAT", "MU", "AVGO", "MSFT", "INTC", "AMD", "NVDA", "ORCL",
          "QCOM", "AAPL", "CSCO", "TXN"]
PORTFOLIOS = [("el bot hoy (4 ETF, largos y cortos)", ETFS, "both"),
              ("4 ETF, solo largos", ETFS, "long"),
              ("18 acciones, solo largos", STOCKS, "long"),
              ("18 acciones, largos y cortos", STOCKS, "both")]


def walk(bars, i, d, entry, stop, end, ex, pbox):
    """shortexit.walk, plus when the 70% filled. -> (R, outcome, bars held, (bar of the 70%, its R) or None)."""
    risk = (entry - stop) * d
    p1 = entry + d * ex["r"] * risk

    def rr(x):
        return (x - entry) * d / risk

    def past(x, level):
        return (x - level) * d >= 0
    left, got, st, took, trailed, part = 1.0, 0.0, stop, False, None, None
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
        why = "stop" if not took else "parcial+resto"
        if not past(o, st) or o == st:
            return got + left * rr(o), why, j - i, part
        if not past(adv, st) or adv == st:
            return got + left * rr(st), why, j - i, part
        if not took:
            px = o if past(o, p1) else (p1 if past(fav, p1) else None)
            if px is not None:
                took = True
                got += ex["frac"] * rr(px)
                left -= ex["frac"]
                part = (j, ex["frac"] * rr(px))
                st = entry
    return got + left * rr(bars[end]["c"]), ("close" if not took else "parcial+cierre"), end - i, part


def trades_of(bars, ema, sides, cost):
    """The live rule's trades on one symbol. -> [{entry, exit, part (time, R) or None, net, risk_pct, dir}]."""
    pbox = shortexit.prev_boxes(bars)
    parts = {}

    def sim(bars_, i, d, entry, stop, target_r, end, partial_r=None, frac=0.7):
        r, why, held, part = walk(bars_, i, d, entry, stop, end, EXIT, pbox)
        parts[(i, d)] = (bars_[part[0]]["t"], part[1]) if part else None
        return r, why, held
    orb.simulate = sim
    try:
        ts = orb.run(bars, dict(LIVE, sides=sides), ema)
    finally:
        orb.simulate = shortexit.ORIGINAL
    idx = {b["t"].strftime("%Y-%m-%d %H:%M"): k for k, b in enumerate(bars)}
    out = []
    for t in ts:
        i = idx.get(t["entry_time"])
        part = parts.get((i, t["dir"]))
        out.append({"entry": datetime.datetime.strptime(t["entry_time"], "%Y-%m-%d %H:%M"),
                    "exit": datetime.datetime.strptime(t["exit_time"], "%Y-%m-%d %H:%M"),
                    "part": part, "net": validate.net_r(t["R"], t["risk_pct"], cost), "gross": t["R"],
                    "risk_pct": t["risk_pct"], "dir": t["dir"]})
    return out


def simulate_portfolio(trades, risk_pct, max_pos_pct=25.0, max_gross_pct=100.0, equity0=100000.0):
    """trades: [(symbol, trade)]. -> dict of results; equity counts closed P&L only."""
    events = []                                   # (time, order, kind, key)
    for k, (sym, t) in enumerate(trades):
        events.append((t["entry"], 1, "in", k))
        if t["part"] is not None:
            events.append((t["part"][0], 0, "part", k))
        events.append((t["exit"], 0, "out", k))
    events.sort(key=lambda e: (e[0], e[1], trades[e[3]][0]))
    equity, peak, dd = equity0, equity0, 0.0
    open_, used = {}, 0.0
    taken = cut = skipped = 0
    curve = [(events[0][0].date() if events else None, equity0)]
    rs = []
    for when, _, kind, k in events:
        sym, t = trades[k]
        if kind == "in":
            risk_d = equity * risk_pct / 100.0
            notional = risk_d / (t["risk_pct"] / 100.0)
            cap = min(equity * max_pos_pct / 100.0, max(0.0, equity * max_gross_pct / 100.0 - used))
            if notional > cap:
                if cap < equity * 0.005:                  # too little room left: the bot skips below 2 shares
                    skipped += 1
                    continue
                cut += 1
                notional = cap
                risk_d = notional * t["risk_pct"] / 100.0
            taken += 1
            open_[k] = {"risk": risk_d, "notional": notional, "left": 1.0, "paid": 0.0}
            used += notional
            continue
        p = open_.get(k)
        if p is None:
            continue
        if kind == "part":
            got = t["part"][1] * p["risk"]
            equity += got
            p["paid"] += got
            free = p["notional"] * EXIT["frac"]
            used -= free
            p["left"] -= EXIT["frac"]
        else:
            got = t["net"] * p["risk"] - p["paid"]
            equity += got
            used -= p["notional"] * p["left"]
            rs.append(t["net"] * p["risk"] / (equity0 * risk_pct / 100.0))
            del open_[k]
        peak = max(peak, equity)
        dd = max(dd, (peak - equity) / peak)
        curve.append((when.date(), equity))
    return {"equity": equity, "dd": dd, "taken": taken, "cut": cut, "skipped": skipped, "curve": curve,
            "equity0": equity0}


def yearly(curve):
    """{year: % return} from the closed-equity curve."""
    last, first, out = {}, {}, {}
    for d, e in curve:
        if d is None:
            continue
        first.setdefault(d.year, e)
        last[d.year] = e
    prev = None
    for y in sorted(last):
        base = prev if prev is not None else first[y]
        out[y] = (last[y] / base - 1) * 100
        prev = last[y]
    return out


def monthly_sharpe(curve):
    last = {}
    for d, e in curve:
        if d is not None:
            last[(d.year, d.month)] = e
    ks = sorted(last)
    r = [last[b] / last[a] - 1 for a, b in zip(ks, ks[1:]) if last[a]]
    if len(r) < 3:
        return 0.0
    m = sum(r) / len(r)
    sd = math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1))
    return m / sd * math.sqrt(12) if sd else 0.0


def period_return(curve, lo, hi):
    pts = [(d, e) for d, e in curve if d is not None]
    before = [e for d, e in pts if d < lo]
    inside = [e for d, e in pts if lo <= d < hi]
    if not inside:
        return 0.0, 0.0
    start = before[-1] if before else inside[0]
    peak, dd = start, 0.0
    for e in inside:
        peak = max(peak, e)
        dd = max(dd, (peak - e) / peak)
    return (inside[-1] / start - 1) * 100, dd * 100


def main(argv=None):
    ap = argparse.ArgumentParser(description="The box as a portfolio with the bot's money rules.")
    ap.add_argument("--days", type=int, default=3650)
    ap.add_argument("--risks", default="0.25,0.5,1.0", help="ORB_RISK_PCT values to try")
    ap.add_argument("--stock-cost-pct", type=float, default=0.02)
    ap.add_argument("--etf-cost-pct", type=float, default=0.01)
    ap.add_argument("--split", default="2021-12-13", help="the two halves of the earlier study")
    ap.add_argument("--offline", metavar="DIR")
    a = ap.parse_args(argv)
    t0 = time.time()
    split = datetime.date.fromisoformat(a.split)
    per = {}                                       # (symbol, sides) -> trades
    for sym in ETFS + STOCKS:
        data = optimize.load([sym], a.days, a.offline)
        if sym not in data:
            print("  %s: sin datos" % sym, file=sys.stderr)
            continue
        cost = a.etf_cost_pct if sym in ETFS else a.stock_cost_pct
        for sides in ("both", "long"):
            per[(sym, sides)] = trades_of(data[sym]["bars"], data[sym]["ema"], sides, cost)
        print("  %s listo (%.0fs)" % (sym, time.time() - t0), file=sys.stderr)
        del data
        gc.collect()
    allt = [t for v in per.values() for t in v]
    if not allt:
        print("Sin datos.")
        return 1
    first = min(t["entry"] for t in allt).date()
    last = max(t["exit"] for t in allt).date()
    risks = [float(x) for x in a.risks.split(",") if x.strip()]
    print("La caja como cartera, con las reglas de dinero del bot (riesgo por operacion, maximo 25%% por posicion, "
          "100%% invertido como tope): %s a %s." % (first, last))
    print("Costo por lado: acciones %.3f%%, ETF %.3f%%. Resultados sobre el capital cerrado (sin marcar a mercado)." % (
        a.stock_cost_pct, a.etf_cost_pct))
    years = list(range(first.year, last.year + 1))
    out = {}
    for risk in risks:
        print("\nRiesgo por operacion %.2f%% del capital:" % risk)
        print("   %-36s | %8s %6s %6s %5s | %-21s | %-21s | %5s %5s %5s | %5s %5s" % (
            "", "total", "anual", "caida", "Sh", "%s a %s: %%, caida" % (first.year, split.year),
            "%s a %s: %%, caida" % (split.year, last.year), "ops", "corte", "salt", "R/op", "gan"))
        for name, syms, sides in PORTFOLIOS:
            trades = [(s, t) for s in syms for t in per.get((s, sides), [])]
            res = simulate_portfolio(trades, risk)
            yrs = max(0.1, (last - first).days / 365.25)
            tot = (res["equity"] / res["equity0"] - 1) * 100
            cagr = ((res["equity"] / res["equity0"]) ** (1 / yrs) - 1) * 100 if res["equity"] > 0 else -100.0
            p1, d1 = period_return(res["curve"], first, split)
            p2, d2 = period_return(res["curve"], split, last + datetime.timedelta(days=1))
            xs = [t["net"] for _, t in trades]
            win = sum(1 for x in xs if x > 0) / float(len(xs)) * 100 if xs else 0.0
            print("   %-36s | %+7.1f%% %+5.1f%% %5.1f%% %5.2f | %+7.1f%% %5.1f%%       | %+7.1f%% %5.1f%%       | %5d %5d %5d | %+.3f %4.0f%%" % (
                name[:36], tot, cagr, res["dd"] * 100, monthly_sharpe(res["curve"]), p1, d1, p2, d2,
                res["taken"], res["cut"], res["skipped"], sum(xs) / len(xs) if xs else 0.0, win))
            out.setdefault(name, {})["%.2f" % risk] = {"total": tot, "cagr": cagr, "dd": res["dd"] * 100,
                                                       "years": yearly(res["curve"]), "p1": p1, "p2": p2}
        print("   por año (%%): %s" % " ".join("%6d" % y for y in years))
        for name, _, _ in PORTFOLIOS:
            ys = out[name]["%.2f" % risk]["years"]
            print("   %-36s %s" % (name[:36], " ".join("%+6.1f" % ys.get(y, 0.0) for y in years)))
    print("\n(ops = entradas hechas; corte = entradas achicadas por los topes de capital; salt = entradas que no cupieron)")
    print("\n@@ORBPORTFOLIO@@ " + json.dumps(validate.clean({"from": str(first), "to": str(last), "out": out}),
                                            separators=(",", ":")))
    print("\nInvestigacion, no asesoria. %.0fs." % (time.time() - t0), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
