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
import math
import os
import random
import statistics
import sys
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
    if not offline and not study.scan._marketdata().enabled():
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
    return cal, boxes, first, regimes(closes["SPY"])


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


def outcome(bars, j, direction, entry, stop, signal, end, previous, pad, regular):
    risk = (entry - stop) * direction
    b = bars[j]
    if (b["l"] <= stop if direction > 0 else b["h"] >= stop):
        return -1.0, "stop", 0
    ex = se.TODAY
    if regular:
        target = signal + direction * ex["r"] * abs(signal - stop)
        ex = dict(ex, r=(target - entry) * direction / risk)
    return se.walk(bars, j, direction, entry, stop, end, ex, BufferedBoxes(previous, pad * risk))


def symbol_runs(sym, raw, days, previous, boxes, first, bear, mode):
    """Each rule has its own busy index. Fixed pairs never feed the replay."""
    regular = mode == "regular"
    bars = [b for b in raw if days[0] <= b["t"].date() <= days[-1] and
            (not regular or ts.T0930 <= b["t"].time() < session_end(b["t"].date()))]
    indices = dict(orb.by_day(bars))
    sessions = [[i for i in indices[d] if se.T1000 <= bars[i]["t"].time() < ts.T1600] for d in days]
    if any(not s for s in sessions):
        raise DataError("Falta una sesion de entrada en " + sym)
    busy = dict.fromkeys(["base", *RULES], -1)
    runs = {"base": [], **{(v, name): [] for v in VIEWS for name in RULES}}
    for pos, day in enumerate(days):
        if day not in boxes:
            continue
        hi, lo = boxes[day]
        session = sessions[pos]
        last = min(pos + HOLD, len(days) - 1)
        end = sessions[last][-1]
        if regular and last == pos + HOLD:
            # Last complete bar by 15:30, or the early close.
            end = max(i for i in sessions[last] if bars[i]["t"].time() < dt.time(15, 30))
        signals = [i for i in session if bars[i]["t"].time() <= LAST_BAR and not lo <= bars[i]["c"] <= hi]
        cache = {}

        def take(i, rule):
            c, stamp = bars[i]["c"], bars[i]["t"]
            direction = 1 if c > hi else -1
            if not allow(rule, direction, bear[day], prior_shorts(first, sym, stamp)):
                return None
            pad = rule[1] if rule[0] == "margen" else 0
            key = i, pad
            if key not in cache:
                stop = lo if direction > 0 else hi
                got = fill(bars, i, direction, stop, session, regular)
                if got is None:
                    cache[key] = None
                else:
                    j, entry = got
                    r, why, held = outcome(bars, j, direction, entry, stop, c, end, previous, pad, regular)
                    net = se.validate.net_r(r, 100 * abs(entry - stop) / entry, COST)
                    cache[key] = dict(day=day.isoformat(), sym=sym, dir=direction, net=net, signal=i,
                                      exit=j + held, same_day_stop=why == "stop" and bars[j + held]["t"].date() == day)
            return cache[key]

        for name in busy:
            i = next((i for i in signals if i > busy[name]), None)
            if i is None:
                continue
            trade = take(i, RULES.get(name, ("base", 0)))
            if trade is None:
                continue  # first eligible break rejected or unfilled ends the day
            busy[name] = trade["exit"]
            if name == "base":
                runs["base"].append(trade)
                for label, rule in RULES.items():
                    paired = take(i, rule)
                    if paired is not None:  # otherwise zero contribution on this base opportunity
                        runs["pares", label].append(paired)
            else:
                runs["libre", name].append(trade)
    return runs


def simulate(data, cal, boxes, first, bear):
    split = len(cal) * 3 // 5
    runs = defaultdict(list)
    for sym in SYMS:
        history = sorted(boxes[sym].keys() | set(cal))
        prev = {d: boxes[sym].get(p) for p, d in zip(history, history[1:])}
        for mode in MODES:
            # Truncate the bars themselves. Even a runner can't see across the split.
            for days in (cal[:split], cal[split:]):
                part = symbol_runs(sym, data[sym], days, prev, boxes[sym], first, bear, mode)
                for key, trades in part.items():
                    runs[(mode, "base", "base") if key == "base" else (mode, *key)].extend(trades)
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
    s = ts.stats(trades, days)
    win = 100 * sum(t["net"] > 0 for t in trades) / len(trades) if trades else 0.0
    sd = statistics.stdev(values) if len(values) > 1 else 0
    # Sharpe per month, not annualised. DD on daily entry cohorts as in stats().
    return s["n"], win, s["mean"], s["total"], s["dd"], statistics.mean(values) / sd if sd else 0.0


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


def report_period(runs, label, days, boots):
    rolling = LAST.day if label == "12m" else None
    months = sorted({(bucket(d, rolling) if rolling else d)[:7] for d in days})
    print(f"\n{label} {days[0]} / {days[-1]} | {len(months)} meses")
    print("modelo vista regla grupo lado N gana% R/op totalR DDR ShMes deltaR deltaR/mes t")
    diffs, checks = {}, {}
    for mode in MODES:
        base_months = {}
        keys = [(mode, "base", "base")] + [(mode, v, r) for v in VIEWS for r in RULES]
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
                    n, win, avg, total, dd, sh = metrics(sub, days, values)
                    print(f"{mode} {view} {name} {sym} {side} {n} {win:.1f}% {avg:+.4f} {total:+.2f} "
                          f"{dd:.2f} {sh:+.3f} {sum(delta):+.2f} {statistics.mean(delta):+.3f} "
                          f"{se.paired_t(delta):+.2f}")
    top, p, adjusted = inference(diffs, boots)
    print(f"White RC {label} | {len(diffs)} contrastes | t max {top:.2f} p {p:.4f} | {boots} replicas")
    print("modelo vista regla deltaR sin5operacionesR sin5diasR indicesPositivos pAjustadoBloques")
    results = {}
    for key, delta in diffs.items():
        ops, dates, pos = checks[key]
        print(*key, f"{sum(delta):+.2f} {ops:+.2f} {dates:+.2f}", ",".join(sorted(pos)) or "-",
              f"{adjusted[key]:.4f}")
        results[key] = dict(delta=sum(delta), robust=min(ops, dates) > 1e-9, pos=pos, p=adjusted[key])
    return results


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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--offline", metavar="DIR")
    ap.add_argument("--boot", type=int, default=5000)
    args = ap.parse_args(argv)
    if args.boot < 1:
        ap.error("--boot debe ser positivo")
    try:
        data = load(args.offline)
        cal, boxes, first, bear = context(data)
        runs = simulate(data, cal, boxes, first, bear)
    except DataError as exc:
        print("Estudio incompleto.", str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print("Estudio incompleto.", type(exc).__name__, file=sys.stderr)
        return 1
    report(runs, cal, args.boot)
    return 0


if __name__ == "__main__":
    sys.exit(main())
