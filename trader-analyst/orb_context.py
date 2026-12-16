#!/usr/bin/env python3
"""09:00 NY box, fixed research protocol. Run with no arguments in research.yml.

Mechanisms and decision rules are fixed before the split. Selling against broad
upward drift may be costly (SPY regime). A down move led by several peers may
persist longer (strictly earlier first breaks, not concurrent levels). A small
buffer may let the runner survive a retest of yesterday's edge.

Compare identical base opportunities AND replay from flat with independent
occupancy. Evaluate all nine rules under two execution assumptions. Nothing
here reads an account, sends orders, writes trades or chooses on validation.
"""
import argparse
import datetime as dt
import importlib.util
import json
import math
import os
import random
import statistics
import sys
import traceback
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("context_se", os.path.join(HERE, "orb_shortexit.py"))
se = importlib.util.module_from_spec(spec)
spec.loader.exec_module(se)
ts, orb, study = se.timestop, se.orb, se.optimize.study
SYMS = ("QQQ", "SPY", "IWM", "DIA")
START, LAST = dt.date(2016, 12, 13), dt.date(2026, 12, 11)
COST = 0.01
GRID = {"sma": (180, 200, 220), "previos": (1, 2, 3), "margen": (0.25, 0.5, 0.75)}
RULES = {f"{k}-{v}": (k, v) for k, values in GRID.items() for v in values}
MODES = ("motor", "regular")
VIEWS = ("pares", "libre")
# Declared after the first results (exploratory, outside the pre-registered 36): in the free replay a rejected
# short ends the day, so it also drops the later longs the base takes ("keep every long" in the hypothesis).
# "libre-largos" keeps them: after a rejected short only the later shorts of that day are skipped.
EXPLORE = "libre-largos"
EXPLORE_RULES = [n for n, (k, _) in RULES.items() if k in ("sma", "previos")]
LAST_BAR = dt.time(12, 55)
HOLD = se.LIVE["hold_days"]


class DataError(ValueError):
    """Safe, aggregate-only diagnostic for missing or incomplete inputs."""


def session_end(day):
    # On observed US trading dates in this sample. Skip holidays via the tape.
    early = ((day.month, day.day) in ((7, 3), (12, 24)) or
             (day.month == 11 and day.weekday() == 4 and 23 <= day.day <= 29))
    return dt.time(13) if early else ts.T1600


def load(offline):
    md = None if offline else study.scan._marketdata()
    if not offline and (md is None or not md.enabled()):
        raise DataError("Faltan datos SIP. Use Actions o --offline. Sin respaldo de Yahoo.")
    now = dt.datetime.combine(LAST + dt.timedelta(days=1), dt.time(2))
    data = {}
    for sym in SYMS:
        series = study.fetch(sym, (now.date() - dt.date(2016, 1, 1)).days, offline, now)
        if not series:
            raise DataError("Faltan datos de " + sym)
        # Raw OHLC. clean_spikes can revise an opening fill using that bar's later close.
        rows = []
        for stamp, o, h, low, c in zip(*(series[k] for k in ("t", "o", "h", "l", "c"))):
            t = study.scan.ts_to_eastern(stamp)
            if t.date() > LAST or t.weekday() >= 5 or None in (o, h, low, c):
                continue
            if rows and t <= rows[-1]["t"]:
                raise DataError("Serie desordenada o duplicada en " + sym)
            rows.append(dict(t=t, o=o, h=h, l=low, c=c))
        data[sym] = rows
    return data


def context(data):
    """Features indexed by session. Each first break has its own availability time."""
    closes, boxes, first = {}, {}, {}
    for sym, bars in data.items():
        closes[sym], boxes[sym], first[sym] = {}, {}, {}
        for day, idx in orb.by_day(bars):
            end = session_end(day)
            reg = [i for i in idx if ts.T0930 <= bars[i]["t"].time() < end]
            if not reg:
                continue
            closes[sym][day] = bars[reg[-1]]["c"]
            box = [bars[i] for i in idx if se.T0900 <= bars[i]["t"].time() < se.T1000]
            if len(box) < 3:
                continue
            hi, lo = max(b["h"] for b in box), min(b["l"] for b in box)
            boxes[sym][day] = hi, lo
            for i in reg:
                b = bars[i]
                if se.T1000 <= b["t"].time() <= LAST_BAR and not lo <= b["c"] <= hi:
                    first[sym][day] = b["t"], (1 if b["c"] > hi else -1)
                    break
    cal = sorted(d for d in closes["SPY"] if START <= d <= LAST)
    if not cal or cal[0] != START or cal[-1] != LAST or len(cal) < 2400:
        raise DataError("Cobertura SIP insuficiente para la ventana fijada.")
    for sym in SYMS:
        if sorted(d for d in closes[sym] if START <= d <= LAST) != cal:
            raise DataError("Sesiones incompletas entre indices. Revisar " + sym)
    return cal, boxes, first, regimes(closes["SPY"]), closes


def regimes(closes):
    hist, out = [], {}
    for day in sorted(closes):
        if day >= START:
            if len(hist) < max(GRID["sma"]):
                raise DataError("Falta historial previo de SPY para las medias.")
            out[day] = {n: hist[-1] < sum(hist[-n:]) / n for n in GRID["sma"]}
        hist.append(closes[day])
    return out


def prior_shorts(first, sym, stamp):
    # Strictly earlier bar, no same-bar race, regardless of portfolio occupancy.
    count = 0
    for other, breaks in first.items():
        signal = breaks.get(stamp.date())
        if other != sym and signal and signal[0] < stamp and signal[1] < 0:
            count += 1
    return count


def allow(rule, direction, bear, count):
    kind, value = rule
    if direction > 0:
        return True
    if kind == "sma":
        return bear[value]
    if kind == "previos":
        return count >= value
    return True


class BufferedBoxes:
    """Widen the old box. walk still enforces breakeven and a one-way ratchet."""
    def __init__(self, previous, pad):
        self.previous, self.pad = previous, pad

    def get(self, day):
        box = self.previous.get(day)
        if box:
            return box[0] + self.pad, box[1] - self.pad


# Outside the family of 36: a known reference and the bot's real trail timing (execution sensitivity).
# name -> (rule, trail, per_pass). Each is a free replay from flat, like "libre".
REFS = {"sin-trail": (("base", 0), False, False),
        "pasada": (("base", 0), True, True),
        **{f"margen-{v}-pasada": (("margen", v), True, True) for v in GRID["margen"]}}
_PASS_START = {}


def pass_start(day):
    """First bot pass of the day: the GitHub backup cron starts at 13:00 UTC (08:00 EST, 09:00 EDT)."""
    if day not in _PASS_START:
        off = study.scan.eastern_offset(dt.datetime.combine(day, dt.time(12)))
        _PASS_START[day] = dt.time(8) if off == -5 else dt.time(9)
    return _PASS_START[day]


def walk(bars, i, d, entry, stop, end, ex, pbox, per_pass=False, pre=None):
    """orb_shortexit.walk with the bar of the 70% kept, and optionally the bot's trail timing.
    per_pass False: once a day at the first bar from 09:55, judged on its open (the backtest's rule).
    per_pass True: like the bot, at every pass (each bar start inside the pass hours) with the last
    closed bar, premarket included; `pre` holds the premarket closes when the bars are regular only.
    -> (R, outcome, bars held, (bar of the 70%, its R) or None)."""
    risk = (entry - stop) * d
    p1 = entry + d * ex["r"] * risk

    def rr(x):
        return (x - entry) * d / risk

    def past(x, level):
        return (x - level) * d >= 0
    left, got, st, took, trailed, part, prev_day = 1.0, 0.0, stop, False, None, None, None
    for j in range(i + 1, end + 1):
        b = bars[j]
        o, fav, adv = b["o"], (b["h"] if d > 0 else b["l"]), (b["l"] if d > 0 else b["h"])
        day = b["t"].date()
        new_day, prev_day = day != prev_day, day
        if took and ex.get("trail"):
            if not per_pass:
                if day != trailed and b["t"].time() >= se.T0955:
                    trailed = day                          # once a day, at the backtest's first pass
                    pb = pbox.get(day)
                    lvl = (pb[1] if d > 0 else pb[0]) if pb else None
                    if lvl is not None and (lvl - st) * d > 0 and (o - lvl) * d > 0:
                        st = lvl
            else:
                pb = pbox.get(day)
                lvl = (pb[1] if d > 0 else pb[0]) if pb else None
                if lvl is not None and (lvl - st) * d > 0:
                    seen = list(pre.get(day, ())) if pre is not None and new_day else []
                    q = bars[j - 1]
                    if q["t"].date() == day and pass_start(day) <= b["t"].time() <= dt.time(17, 55):
                        seen.append(q["c"])
                    if any((c - lvl) * d > 0 for c in seen):
                        st = lvl
        why = "stop" if not took else ("parcial+breakeven" if st == entry else "parcial+stop subido")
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


def fill(bars, i, direction, stop, session, regular):
    c = bars[i]["c"]
    cap = c + direction * se.LIVE.get("cap_r", orb.DEFAULTS["cap_r"]) * abs(c - stop)
    got = orb.retest_fill(bars, i, direction, cap, stop, session, LAST_BAR)
    if got or not regular:
        return got
    # No 13:00 high/low: cancellation at 13:02:30 is inside that bar.
    for j in session:
        if j <= i:
            continue
        b = bars[j]
        if b["t"].time() == dt.time(13) and (b["o"] - cap) * direction <= 0:
            return (j, b["o"]) if (b["o"] - stop) * direction > 0 else None
        if b["t"].time() <= LAST_BAR and (b["o"] - stop) * direction <= 0:
            break
    return None


def outcome(bars, j, direction, entry, stop, signal, end, previous, pad, regular, trail=True, per_pass=False,
            pre=None, full=False):
    risk = (entry - stop) * direction
    b = bars[j]
    if (b["l"] <= stop if direction > 0 else b["h"] >= stop):
        return (-1.0, "stop", 0, None) if full else (-1.0, "stop", 0)
    ex = dict(se.TODAY, trail=trail)
    if regular:
        target = signal + direction * ex["r"] * abs(signal - stop)
        ex = dict(ex, r=(target - entry) * direction / risk)
    got = walk(bars, j, direction, entry, stop, end, ex, BufferedBoxes(previous, pad * risk), per_pass, pre)
    return got if full else got[:3]


# The two execution models, and each of their four differences alone (the decomposition of the base).
FLAGS = {"motor": dict(rth=False, signal_target=False, fill13=False, liq1530=False),
         "regular": dict(rth=True, signal_target=True, fill13=True, liq1530=True)}
for _k in ("rth", "signal_target", "fill13", "liq1530"):
    FLAGS["motor+" + _k] = dict(FLAGS["motor"], **{_k: True})
    FLAGS["regular-" + _k] = dict(FLAGS["regular"], **{_k: False})
EXEC = [k for k in FLAGS if k not in MODES]


def symbol_runs(sym, raw, days, previous, boxes, first, bear, mode, pre=None, only=None):
    """Each rule has its own busy index. Fixed pairs never feed the replay. `only`: the base alone."""
    f = FLAGS[mode]
    regular = f["rth"]
    bars = [b for b in raw if days[0] <= b["t"].date() <= days[-1] and
            (not regular or ts.T0930 <= b["t"].time() < session_end(b["t"].date()))]
    indices = dict(orb.by_day(bars))
    sessions = [[i for i in indices[d] if se.T1000 <= bars[i]["t"].time() < ts.T1600] for d in days]
    if any(not s for s in sessions):
        raise DataError("Falta una sesion de entrada en " + sym)
    where = {d: k for k, d in enumerate(days)}
    plans = {"base": (("base", 0), True, False), **{n: (r, True, False) for n, r in RULES.items()},
             **{("ref", n): v for n, v in REFS.items()},
             **{(EXPLORE, n): (RULES[n], True, False) for n in EXPLORE_RULES}}
    if only:
        plans = {"base": plans["base"]}
    busy = dict.fromkeys(plans, -1)
    runs = {"base": [], **{(v, name): [] for v in VIEWS for name in RULES}, **{("ref", n): [] for n in REFS},
            **{(EXPLORE, n): [] for n in EXPLORE_RULES}}
    for pos, day in enumerate(days):
        if day not in boxes:
            continue
        hi, lo = boxes[day]
        session = sessions[pos]
        last = min(pos + HOLD, len(days) - 1)
        end = sessions[last][-1]
        if f["liq1530"] and last == pos + HOLD:
            # Last complete bar by 15:30, or the early close.
            end = max(i for i in sessions[last] if bars[i]["t"].time() < dt.time(15, 30))
        signals = [i for i in session if bars[i]["t"].time() <= LAST_BAR and not lo <= bars[i]["c"] <= hi]
        cache = {}

        def take(i, plan):
            rule, trail, per_pass = plan
            c, stamp = bars[i]["c"], bars[i]["t"]
            direction = 1 if c > hi else -1
            if not allow(rule, direction, bear[day], prior_shorts(first, sym, stamp)):
                return None
            pad = rule[1] if rule[0] == "margen" else 0
            key = i, pad, trail, per_pass
            if key not in cache:
                stop = lo if direction > 0 else hi
                got = fill(bars, i, direction, stop, session, f["fill13"])
                if got is None:
                    cache[key] = None
                else:
                    j, entry = got
                    r, why, held, part = outcome(bars, j, direction, entry, stop, c, end, previous, pad,
                                                 f["signal_target"], trail, per_pass, pre if regular else None,
                                                 full=True)
                    risk_pct = 100 * abs(entry - stop) / entry
                    net = se.validate.net_r(r, risk_pct, COST)
                    out_day = bars[j + held]["t"].date()
                    cache[key] = dict(day=day.isoformat(), sym=sym, dir=direction, net=net, signal=i,
                                      exit=j + held, same_day_stop=why == "stop" and out_day == day,
                                      dur=where.get(out_day, len(days) - 1) - pos, entry_t=bars[j]["t"],
                                      exit_t=bars[j + held]["t"], px=entry, stop=stop, risk_pct=risk_pct,
                                      part=(bars[part[0]]["t"], part[1]) if part else None)
            return cache[key]

        for name, plan in plans.items():
            later = [i for i in signals if i > busy[name]]
            if isinstance(name, tuple) and name[0] == EXPLORE:
                # a rejected short skips the day's shorts only: the first later long still counts
                rejected, i = False, None
                for k in later:
                    short = bars[k]["c"] < lo
                    if short and (rejected or not allow(plan[0], -1, bear[day], prior_shorts(first, sym, bars[k]["t"]))):
                        rejected = True
                        continue
                    i = k
                    break
            else:
                i = later[0] if later else None
            if i is None:
                continue
            trade = take(i, plan)
            if trade is None:
                continue  # first eligible break rejected or unfilled ends the day
            busy[name] = trade["exit"]
            if name == "base":
                runs["base"].append(trade)
                for label in () if only else RULES:
                    paired = take(i, plans[label])
                    if paired is not None:  # otherwise zero contribution on this base opportunity
                        runs["pares", label].append(paired)
            elif only:
                pass
            elif name in RULES:
                runs["libre", name].append(trade)
            else:
                runs[name].append(trade)
    return runs


def premarket(raw):
    """{day: closes of the bars before 09:30 that a bot pass could see}, for the regular-hours bars."""
    out = defaultdict(list)
    for b in raw:
        t = b["t"]
        if pass_start(t.date()) <= t.time() < ts.T0930:
            out[t.date()].append(b["c"])
    return out


def simulate(data, cal, boxes, first, bear):
    split = len(cal) * 3 // 5
    runs = defaultdict(list)
    for sym in SYMS:
        history = sorted(boxes[sym].keys() | set(cal))
        prev = {d: boxes[sym].get(p) for p, d in zip(history, history[1:])}
        pre = premarket(data[sym])
        for mode in MODES:
            # Truncate the bars themselves. Even a runner can't see across the split.
            for days in (cal[:split], cal[split:]):
                part = symbol_runs(sym, data[sym], days, prev, boxes[sym], first, bear, mode, pre)
                for key, trades in part.items():
                    runs[(mode, "base", "base") if key == "base" else (mode, *key)].extend(trades)
        for mode in EXEC:
            for days in (cal[:split], cal[split:]):
                part = symbol_runs(sym, data[sym], days, prev, boxes[sym], first, bear, mode, pre, only=True)
                runs["exec", mode].extend(part["base"])
    return runs


def groups(trades):
    out = defaultdict(list)
    for t in trades:
        for sym in ("ETF", t["sym"]):
            for side in ("ambos", "L" if t["dir"] > 0 else "C"):
                out[sym, side].append(t)
    return out


def monthly_values(trades, months, rolling_day=None):
    if rolling_day:
        # Twelve complete rolling months ending on LAST (the 11th).
        trades = [dict(t, day=bucket(t["day"], rolling_day)) for t in trades]
    return ts.monthly(trades, months)


def bucket(day, rolling_day):
    d = dt.date.fromisoformat(day)
    if d.day > rolling_day:
        d = (d.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
    return d.isoformat()


def metrics(trades, days, values):
    """-> n, % winners, R/trade, total R, max drawdown R, monthly Sharpe, the same x sqrt(12), the daily
    Sharpe x sqrt(252) (comparable to the earlier studies), profit factor, mean sessions held.
    Every one is on entry cohorts (a trade's whole result on its entry day or month), not a daily
    mark-to-market curve: that one is in the portfolio stage."""
    s = ts.stats(trades, days)
    win = 100 * sum(t["net"] > 0 for t in trades) / len(trades) if trades else 0.0
    sd = statistics.stdev(values) if len(values) > 1 else 0
    month = statistics.mean(values) / sd if sd else 0.0
    gain = sum(t["net"] for t in trades if t["net"] > 0)
    loss = -sum(t["net"] for t in trades if t["net"] < 0)
    pf = gain / loss if loss else (float("inf") if gain else 0.0)
    dur = statistics.mean(t.get("dur", 0) for t in trades) if trades else 0.0
    return s["n"], win, s["mean"], s["total"], s["dd"], month, month * math.sqrt(12), s["sharpe"], pf, dur


def differences(trades, base):
    deltas = defaultdict(float)
    for sign, rows in ((1, trades), (-1, base)):
        for t in rows:
            deltas[t["sym"], t["day"], t["signal"]] += sign * t["net"]
    return deltas


def without_best(values):
    return sum(values) - sum(sorted((v for v in values if v > 0), reverse=True)[:5])


def stability(trades, base):
    delta = differences(trades, base)
    daily, by_sym = defaultdict(float), defaultdict(float)
    for (sym, day, _), value in delta.items():
        daily[day] += value
        by_sym[sym] += value
    return (without_best(delta.values()), without_best(daily.values()),
            {s for s in SYMS if by_sym[s] > 1e-9})


def inference(diffs, boots):
    """Repository White RC + single-step adjusted p per rule with circular
    three-month blocks. Same draws for all ETF, rules, paths and fill models."""
    active = {k: x for k, x in diffs.items() if len(x) > 1 and statistics.stdev(x) > 1e-12}
    adjusted = dict.fromkeys(diffs, 1.0)
    if not active:
        return 0.0, 1.0, adjusted
    _, top, p = ts.reality_check(diffs, boots, random.Random(17))
    n = len(next(iter(active.values())))
    rng = random.Random(17)
    z = {}
    for key, x in active.items():
        mean, scale = statistics.mean(x), statistics.stdev(x) * math.sqrt(n)
        z[key] = [(v - mean) / scale for v in x]
    maxima = []
    for _ in range(boots):
        pick = []
        while len(pick) < n:
            start = rng.randrange(n)
            pick.extend((start + j) % n for j in range(3))
        pick = pick[:n]
        maxima.append(max(sum(x[j] for j in pick) for x in z.values()))
    for key, x in active.items():
        obs = se.paired_t(x)
        adjusted[key] = (1 + sum(mx >= obs for mx in maxima)) / (boots + 1)
    return top, p, adjusted


def row(mode, view, name, sym, side, m, delta):
    n, win, avg, total, dd, sh, sha, shd, pf, dur = m
    return (f"{mode} {view} {name} {sym} {side} {n} {win:.1f}% {avg:+.4f} {total:+.2f} {dd:.2f} {sh:+.3f} "
            f"{sha:+.2f} {shd:+.2f} {pf:.3f} {dur:.1f} {sum(delta):+.2f} {statistics.mean(delta):+.3f} "
            f"{se.paired_t(delta):+.2f}")


def report_period(runs, label, days, boots):
    rolling = LAST.day if label == "12m" else None
    months = sorted({(bucket(d, rolling) if rolling else d)[:7] for d in days})
    print(f"\n{label} {days[0]} / {days[-1]} | {len(months)} meses")
    print("modelo vista regla grupo lado N gana% R/op totalR DDR ShMes ShAnual ShDiaAn PF dur deltaR "
          "deltaR/mes t")
    diffs, checks = {}, {}
    for mode in MODES:
        base_months = {}
        keys = ([(mode, "base", "base")] + [(mode, v, r) for v in VIEWS for r in RULES] +
                [(mode, EXPLORE, r) for r in EXPLORE_RULES])
        for key in keys:
            rows = [t for t in runs[key] if days[0] <= t["day"] <= days[-1]]
            view, name = key[1:]
            if view == "base":
                base = rows
            grouped = groups(rows)
            for sym in ("ETF", *SYMS):
                for side in ("ambos", "L", "C"):
                    sub = grouped[sym, side]
                    values = monthly_values(sub, months, rolling)
                    if view == "base":
                        base_months[sym, side] = values
                    delta = [x - y for x, y in zip(values, base_months[sym, side])]
                    if sym == "ETF" and side == "ambos" and view != "base":
                        diffs[key] = delta
                        checks[key] = stability(rows, base)
                    print(row(mode, view, name, sym, side, metrics(sub, days, values), delta))
    pre = {k: v for k, v in diffs.items() if k[1] != EXPLORE}
    top, p, adjusted = inference(pre, boots)
    print(f"White RC {label} | {len(pre)} contrastes | t max {top:.2f} p {p:.4f} | {boots} replicas")
    print(f"White RC por bloques de 3 meses {label} | p {min(adjusted.values()):.4f} (el menor p ajustado)")
    top2, p2, adjusted2 = inference(diffs, boots)
    print(f"White RC {label} con los exploratorios | {len(diffs)} contrastes | t max {top2:.2f} p {p2:.4f} | "
          f"bloques p {min(adjusted2.values()):.4f}")
    adjusted = adjusted2    # the criteria use the family that includes the exploratory contrasts (stricter)
    print("modelo vista regla deltaR sin5operacionesR sin5diasR indicesPositivos pAjustadoBloques")
    results = {}
    for key, delta in diffs.items():
        ops, dates, pos = checks[key]
        print(*key, f"{sum(delta):+.2f} {ops:+.2f} {dates:+.2f}", ",".join(sorted(pos)) or "-",
              f"{adjusted[key]:.4f}")
        results[key] = dict(delta=sum(delta), robust=min(ops, dates) > 1e-9, pos=pos, p=adjusted[key])
    references(runs, label, days, months, rolling)
    execution(runs, label, days, months, rolling)
    return results


def execution(runs, label, days, months, rolling):
    """How much of the base comes from each execution assumption: motor with one of the four changes on,
    regular with one of them off. A correction of the simulator, never a strategy improvement."""
    print(f"Descomposicion de la ejecucion {label} (solo la base)")
    for name in EXEC:
        against = "motor" if name.startswith("motor+") else "regular"
        rows = [t for t in runs["exec", name] if days[0] <= t["day"] <= days[-1]]
        base = [t for t in runs[against, "base", "base"] if days[0] <= t["day"] <= days[-1]]
        g, b = groups(rows), groups(base)
        for sym in ("ETF", *SYMS):
            values = monthly_values(g[sym, "ambos"], months, rolling)
            delta = [x - y for x, y in zip(values, monthly_values(b[sym, "ambos"], months, rolling))]
            print("exec", row(against, "contra-" + against, name, sym, "ambos",
                              metrics(g[sym, "ambos"], days, values), delta))


def references(runs, label, days, months, rolling):
    """Outside the family: no adjusted p, descriptive only. Free replays against their own base:
    sin-trail and pasada against the base, margen-x-pasada against pasada (the bot's trail timing)."""
    print(f"Referencias {label} (fuera de la familia de 36, solo descriptivas)")
    pairs = [("sin-trail", "base"), ("pasada", "base")] + [(f"margen-{v}-pasada", "pasada") for v in GRID["margen"]]
    for mode in MODES:
        def pick(name):
            key = (mode, "base", "base") if name == "base" else (mode, "ref", name)
            return [t for t in runs[key] if days[0] <= t["day"] <= days[-1]]
        for name, against in pairs:
            rows, base = groups(pick(name)), groups(pick(against))
            for sym in ("ETF", *SYMS):
                for side in (("ambos", "L", "C") if sym == "ETF" else ("ambos",)):
                    values = monthly_values(rows[sym, side], months, rolling)
                    delta = [x - y for x, y in zip(values, monthly_values(base[sym, side], months, rolling))]
                    print("ref", row(mode, "contra-" + against, name, sym, side,
                                     metrics(rows[sym, side], days, values), delta))


def passes(parts, family):
    """No search. Only the three fixed centers can pass, never a winning neighbor."""
    names = [f"{family}-{v}" for v in GRID[family]]
    common = set(SYMS)
    for period in ("desc", "valid"):
        for mode in MODES:
            for view in VIEWS:
                rows = [parts[period][mode, view, name] for name in names]
                center = rows[1]
                common &= center["pos"]
                if not center["robust"] or any(row["delta"] <= 1e-9 for row in rows):
                    return False
                if period == "valid" and center["p"] >= 0.05:
                    return False
    return len(common) >= 3


def passes_explore(parts, family):
    """The same criteria for the exploratory free replay (pairs are the same as pre-registered)."""
    names = [f"{family}-{v}" for v in GRID[family]]
    common = set(SYMS)
    for period in ("desc", "valid"):
        for mode in MODES:
            for view in ("pares", EXPLORE):
                rows = [parts[period][mode, view, name] for name in names]
                center = rows[1]
                common &= center["pos"]
                if not center["robust"] or any(row["delta"] <= 1e-9 for row in rows):
                    return False
                if period == "valid" and center["p"] >= 0.05:
                    return False
    return len(common) >= 3


def report(runs, cal, boots):
    split = len(cal) * 3 // 5
    days = [d.isoformat() for d in cal]
    limit = LAST.replace(year=LAST.year - 1).isoformat()
    parts = {}
    print("Caja 09:00 NY | 4 ETF | costo 0.01% por lado | 9 reglas x 2 vistas x 2 modelos")
    print("Cohortes por entrada. ShMes sin anualizar. Pares omitidos aportan 0R. "
          "Corte plano 60/40. 12m y todo descriptivos.")
    for label, window in (("desc", days[:split]), ("valid", days[split:]),
                          ("12m", [d for d in days if d > limit]), ("todo", days)):
        parts[label] = report_period(runs, label, window, boots)
    print("\nCentros fijados | deltaR sobre su base | p ajustado en validacion")
    print("regla modelo vista descR validR 12mR todoR pValid")
    for family in GRID:
        name = f"{family}-{GRID[family][1]}"
        for mode in MODES:
            for view in VIEWS:
                key = mode, view, name
                changes = " ".join(f"{parts[p][key]['delta']:+.2f}" for p in ("desc", "valid", "12m", "todo"))
                print(name, mode, view, changes, f"{parts['valid'][key]['p']:.4f}")
        print(f"Centro {family}-{GRID[family][1]} | " +
              ("supera criterios de investigacion" if passes(parts, family) else "sin evidencia robusta"))
        if family in ("sma", "previos"):
            for mode in MODES:
                key = mode, EXPLORE, name
                changes = " ".join(f"{parts[p][key]['delta']:+.2f}" for p in ("desc", "valid", "12m", "todo"))
                print(name, mode, EXPLORE, changes, f"{parts['valid'][key]['p']:.4f}")
            print(f"Centro {name} exploratorio ({EXPLORE}) | " +
                  ("supera criterios" if passes_explore(parts, family) else "sin evidencia robusta"))


PORTFOLIOS = (("actual", ("regular", "base", "base")),
              ("actual sin trailing (referencia)", ("regular", "ref", "sin-trail")),
              ("SMA200 para cortos", ("regular", "libre", "sma-200")),
              ("SMA200 para cortos, sin perder largos (exploratorio)", ("regular", EXPLORE, "sma-200")),
              ("trailing con margen 0.5R", ("regular", "libre", "margen-0.5")),
              ("2 indices bajistas antes", ("regular", "libre", "previos-2")),
              ("actual, trailing en cada pasada (como el bot)", ("regular", "ref", "pasada")),
              ("margen 0.5R, trailing en cada pasada", ("regular", "ref", "margen-0.5-pasada")))


def portfolio(trades, closes, cal, risk_pct=0.25, max_pos=25.0, max_gross=100.0, frac=0.7):
    """orb_portfolio's money rules on one set of trades, with a daily mark-to-market curve.
    Sizing on closed equity, 25% at most per position, 100% at most invested, the 70% frees its money,
    an entry that does not fit is cut, or skipped below 0.5% of the equity. Equity starts at 1.0 (only
    percentages leave this function). -> {"curve": [(day, marked, closed)], "expo": [...], counts}."""
    events = []
    for k, t in enumerate(trades):
        events.append((t["entry_t"], 1, "in", k))
        if t["part"] is not None:
            events.append((t["part"][0], 0, "part", k))
        events.append((t["exit_t"], 0, "out", k))
    events.sort(key=lambda e: (e[0], e[1], trades[e[3]]["sym"]))
    eq, used, open_, at = 1.0, 0.0, {}, 0
    curve, expo, count = [], [], dict(taken=0, cut=0, skipped=0)
    for d in cal:
        while at < len(events) and events[at][0].date() <= d:
            _, _, kind, k = events[at]
            at += 1
            t = trades[k]
            if kind == "in":
                risk = eq * risk_pct / 100
                notional = risk / (t["risk_pct"] / 100)
                cap = min(eq * max_pos / 100, max(0.0, eq * max_gross / 100 - used))
                if notional > cap:
                    if cap < eq * 0.005:
                        count["skipped"] += 1
                        continue
                    count["cut"] += 1
                    notional, risk = cap, cap * t["risk_pct"] / 100
                count["taken"] += 1
                open_[k] = dict(risk=risk, notional=notional, left=1.0, paid=0.0)
                used += notional
                continue
            pos = open_.get(k)
            if pos is None:
                continue
            if kind == "part":
                got = t["part"][1] * pos["risk"]
                eq += got
                pos["paid"] += got
                used -= pos["notional"] * frac
                pos["left"] -= frac
            else:
                eq += t["net"] * pos["risk"] - pos["paid"]
                used -= pos["notional"] * pos["left"]
                del open_[k]
        mark = eq
        for k, pos in open_.items():
            t = trades[k]
            c = closes[t["sym"]].get(d)
            if c is not None:
                mark += pos["left"] * (c - t["px"]) * t["dir"] / abs(t["px"] - t["stop"]) * pos["risk"]
        curve.append((d, mark, eq))
        expo.append(100 * used / mark if mark > 0 else 0.0)
    return dict(curve=curve, expo=expo, **count)


def drawdown(values):
    peak, dd = values[0], 0.0
    for v in values:
        peak = max(peak, v)
        dd = max(dd, 1 - v / peak)
    return 100 * dd


def curve_stats(days, values, expo=None):
    """Percent statistics of a daily marked curve. Returns per day, annualised with 252 sessions."""
    rets = [b / a - 1 for a, b in zip(values, values[1:])]
    years = max((days[-1] - days[0]).days / 365.25, 1e-9)
    cagr = 100 * ((values[-1] / values[0]) ** (1 / years) - 1)
    dd = drawdown(values)
    sd = statistics.stdev(rets) if len(rets) > 1 else 0.0
    by_year, prev = {}, values[0]
    for d, v in zip(days, values):
        by_year[d.year] = v
    yearly = {}
    for y in sorted(by_year):
        yearly[y] = 100 * (by_year[y] / prev - 1)
        prev = by_year[y]
    return dict(total=100 * (values[-1] / values[0] - 1), cagr=cagr, dd=dd,
                sharpe=statistics.mean(rets) / sd * math.sqrt(252) if sd else 0.0,
                sortino=ts.perf.sortino(rets) * math.sqrt(252) if rets else 0.0,
                calmar=cagr / dd if dd else 0.0, yearly=yearly,
                pos_years=100 * sum(v > 0 for v in yearly.values()) / len(yearly),
                expo=statistics.mean(expo) if expo else 100.0)


def portfolio_report(runs, closes, cal):
    """Second stage: the money rules, compounding, same trades, costs and dates. Percentages only.
    The trades are the regular-hours model's free replays (each index its own occupancy)."""
    split = len(cal) * 3 // 5
    print("\nEtapa 2: cartera | riesgo 0.25% | 25% por posicion | 100% invertido | interes compuesto")
    print("Curva diaria marcada al cierre regular (no cohortes). Comprar y mantener: solo precio, sin dividendos.")
    print("cartera total% CAGR% caida% Sharpe Sortino Calmar exposicion% anosPositivos% | desc% caidaDesc% | "
          "valid% caidaValid% | tomadas recortadas saltadas")
    out = {}
    rows = [(name, portfolio(sorted(runs[key], key=lambda t: t["entry_t"]), closes, cal)) for name, key in PORTFOLIOS]
    for sym in ("QQQ", "SPY"):
        series = [closes[sym][d] for d in cal]
        rows.append((f"comprar y mantener {sym}", dict(curve=[(d, v / series[0], v / series[0])
                                                             for d, v in zip(cal, series)], expo=None,
                                                       taken=0, cut=0, skipped=0)))
    for name, res in rows:
        days = [d for d, _, _ in res["curve"]]
        marks = [m for _, m, _ in res["curve"]]
        st = curve_stats(days, marks, res["expo"])
        desc = curve_stats(days[:split], marks[:split])
        valid = curve_stats(days[split - 1:], marks[split - 1:])
        print(f"{name} | {st['total']:+.1f} {st['cagr']:+.2f} {st['dd']:.1f} {st['sharpe']:.2f} "
              f"{st['sortino']:.2f} {st['calmar']:.2f} {st['expo']:.1f} {st['pos_years']:.0f} | "
              f"{desc['total']:+.1f} {desc['dd']:.1f} | {valid['total']:+.1f} {valid['dd']:.1f} | "
              f"{res['taken']} {res['cut']} {res['skipped']}")
        print("  por ano: " + " ".join(f"{y} {v:+.1f}" for y, v in st["yearly"].items()))
        closed = [c for _, _, c in res["curve"]]
        print(f"  caida sobre capital cerrado (sin marcar) {drawdown(closed):.1f}%")
        months = {}
        for d, m in zip(days, marks):
            months[d.strftime("%Y-%m")] = m
        out[name] = dict(st, months={k: round(100 * v / marks[0], 2) for k, v in months.items()})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--offline", metavar="DIR")
    ap.add_argument("--boot", type=int, default=5000)
    args = ap.parse_args(argv)
    if args.boot < 1:
        ap.error("--boot debe ser positivo")
    try:
        data = load(args.offline)
        cal, boxes, first, bear, closes = context(data)
        runs = simulate(data, cal, boxes, first, bear)
    except DataError as exc:
        print("Estudio incompleto.", str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        # Market data only in scope: the traceback carries no account data.
        print("Estudio incompleto.", type(exc).__name__, file=sys.stderr)
        traceback.print_exc()
        return 1
    report(runs, cal, args.boot)
    curves = portfolio_report(runs, closes, cal)
    print("\n@@ORBCONTEXT@@ " + json.dumps(curves, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
