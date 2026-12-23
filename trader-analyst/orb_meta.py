#!/usr/bin/env python3
"""Research: a machine learning gatekeeper for the 09:00 box (meta-labeling). The box gives the signal and the
side; a model that has only seen earlier years says which signals to skip. And, apart: are there kinds of days
(weekday, Fed, jobs report, option expiry, calm or wild market) that are better left alone?

    python3 trader-analyst/orb_meta.py --symbols QQQ,SPY,IWM,DIA --days 3650

Set before looking at any result:
  trades     the live bot: box 09:00-10:00 (3+ bars), first 5 minute close outside until 12:55, a limit at the
             close + 0.15R, stop at the other edge, 70% at 1.7R from the signal's close, the rest at breakeven up
             to 20 sessions, one position per index. Exits only in regular hours, like the bot's orders.
  learning   every index-day's first breakout is an example, taken or not, labelled with what that trade did.
             Walk forward: the model of each year is fitted with the trades that had ENDED before January 1st.
             The first test year is 2020. Features are standardised with the training set only.
  models     logistic (P of a win), ridge (expected R, clipped at 4R) and boosted stumps (P of a win).
  rules      keep the signals above the training set's 1/3, 1/2 or 2/3 quantile of the score, plus the reel's
             P >= 0.55: 10 rules, all in White's Reality Check. The main one is "logistic, keep half".
  judge      the free replay (a skipped signal frees the index) against the bot, against the same share of
             signals skipped AT RANDOM, and against simply dropping the shorts.
  days       judged per day (the four indices move together): first 60% to look, last 40% to confirm, and a
             permutation of the largest |t| over all the kinds of days.

Added after the first run (exploratory, seen data): section 5, whole-history replays that skip given kinds of
days, and how much the bot's own result moves when a few entries are skipped at random.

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
from operator import mul

HERE = os.path.dirname(os.path.abspath(__file__))


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


shortexit = _module("trader_orb_shortexit_meta", os.path.join(HERE, "orb_shortexit.py"))
losers = _module("trader_orb_losers_meta", os.path.join(HERE, "orb_losers.py"))
timestop, optimize, validate, orb = shortexit.timestop, shortexit.optimize, shortexit.validate, shortexit.orb

T0900, T0930, T1000, T1600 = (datetime.time(9), datetime.time(9, 30), datetime.time(10), datetime.time(16))
LAST_BAR = datetime.time(12, 55)
HOLD, MIN_BOX, CAP_R, TARGET, FRAC = 20, 3, 0.15, 1.7, 0.7
FIRST_TEST = 2020
KEEP = ((1 / 3.0, "saltar 1/3"), (0.5, "saltar la mitad"), (2 / 3.0, "saltar 2/3"))
MODELS = ("logistico", "ridge", "arboles")
MAIN = "logistico, saltar la mitad"
REEL = "logistico, P >= 0,55 (reel)"

# the day the Fed announces (scheduled meetings), 14:00 New York
FOMC = set("""2016-12-14 2017-02-01 2017-03-15 2017-05-03 2017-06-14 2017-07-26 2017-09-20 2017-11-01 2017-12-13
2018-01-31 2018-03-21 2018-05-02 2018-06-13 2018-08-01 2018-09-26 2018-11-08 2018-12-19
2019-01-30 2019-03-20 2019-05-01 2019-06-19 2019-07-31 2019-09-18 2019-10-30 2019-12-11
2020-01-29 2020-04-29 2020-06-10 2020-07-29 2020-09-16 2020-11-05 2020-12-16
2021-01-27 2021-03-17 2021-04-28 2021-06-16 2021-07-28 2021-09-22 2021-11-03 2021-12-15
2022-01-26 2022-03-16 2022-05-04 2022-06-15 2022-07-27 2022-09-21 2022-11-02 2022-12-14
2023-02-01 2023-03-22 2023-05-03 2023-06-14 2023-07-26 2023-09-20 2023-11-01 2023-12-13
2024-01-31 2024-03-20 2024-05-01 2024-06-12 2024-07-31 2024-09-18 2024-11-07 2024-12-18
2025-01-29 2025-03-19 2025-05-07 2025-06-18 2025-07-30 2025-09-17 2025-10-29 2025-12-10
2026-01-28 2026-03-18 2026-04-29 2026-06-17 2026-07-29 2026-09-16 2026-10-28 2026-12-09""".split())

BASE_FEATURES = [n for n in losers.FNAMES if n != "dow"]
DAILY = ["lado", "vol20", "vol_rank", "volumen5", "ret5", "ret20", "sma200", "rango_ayer", "gap_abs"]
DAYS = ["lunes", "martes", "miercoles", "jueves", "viernes", "fed", "post_fed", "empleo", "vencimiento", "cambio_mes"]
SYMS = ["es_QQQ", "es_IWM", "es_DIA"]
NAMES = BASE_FEATURES + DAILY + DAYS + SYMS


def session_end(day):
    early = ((day.month, day.day) in ((7, 3), (12, 24)) or
             (day.month == 11 and day.weekday() == 4 and 23 <= day.day <= 29))
    return datetime.time(13) if early else T1600


def day_flags(cal):
    """{day: {flag: 0/1}} for the sorted trading days: known before the open."""
    out = {}
    for k, d in enumerate(cal):
        f = {n: 1.0 if d.weekday() == w else 0.0 for w, n in enumerate(DAYS[:5])}
        f["fed"] = 1.0 if d.isoformat() in FOMC else 0.0
        f["post_fed"] = 1.0 if k and cal[k - 1].isoformat() in FOMC else 0.0
        f["empleo"] = 1.0 if d.weekday() == 4 and d.day <= 7 else 0.0         # jobs report: first Friday (approx.)
        f["vencimiento"] = 1.0 if d.weekday() == 4 and 15 <= d.day <= 21 else 0.0
        # first session of a month, or a last weekday of the month by the calendar (no peek at later sessions)
        nxt = d + datetime.timedelta(days=3 if d.weekday() == 4 else 1)
        f["cambio_mes"] = 1.0 if (k and cal[k - 1].month != d.month) or nxt.month != d.month else 0.0
        out[d] = f
    return out


def daily_context(bars):
    """{day: features from the sessions BEFORE it} (volatility, volume, trend of this index)."""
    rows = []
    for d, idx in orb.by_day(bars):
        end = session_end(d)
        s = [bars[i] for i in idx if T0930 <= bars[i]["t"].time() < end]
        if s:
            rows.append((d, max(b["h"] for b in s), min(b["l"] for b in s), s[-1]["c"], sum(b["v"] or 0 for b in s)))
    out, vols, rets = {}, [], []
    for k, (d, h, l, c, v) in enumerate(rows):
        f = {}
        if k >= 21:
            r = rets[-20:]
            m = sum(r) / 20.0
            vol = math.sqrt(sum((x - m) ** 2 for x in r) / 19.0)
            vols.append(vol)
            f["vol20"] = 100 * vol
            past = vols[-250:]
            if len(past) >= 60:
                f["vol_rank"] = sum(1 for x in past if x < vol) / float(len(past))
            p = rows[k - 1]
            if vol > 0:
                f["ret5"] = math.log(p[3] / rows[k - 6][3]) / (vol * math.sqrt(5))
                f["ret20"] = math.log(p[3] / rows[k - 21][3]) / (vol * math.sqrt(20))
                f["rango_ayer"] = (p[1] - p[2]) / p[3] / vol
                if k >= 200:
                    f["sma200"] = math.log(p[3] / (sum(x[3] for x in rows[k - 200:k]) / 200.0)) / (vol * math.sqrt(200))
            if k >= 60:
                q = sum(x[4] for x in rows[k - 60:k]) / 60.0
                f["volumen5"] = sum(x[4] for x in rows[k - 5:k]) / 5.0 / q if q else None
        out[d] = f
        if k:
            rets.append(math.log(c / rows[k - 1][3]))
    return out


class Index(object):
    """One index: its breakouts, what each trade would have done and what was known at the signal."""

    def __init__(self, sym, y, world, cost, flags):
        self.sym, self.y, self.world, self.cost, self.flags = sym, y, world, cost, flags
        self.ctx = daily_context(y.bars)
        self.bars = [b for b in y.bars if T0930 <= b["t"].time() < session_end(b["t"].date())]
        self.days = orb.by_day(self.bars)
        box = {}
        for d, idx in y.days:
            x = [y.bars[i] for i in idx if T0900 <= y.bars[i]["t"].time() < T1000]
            if len(x) >= MIN_BOX:
                box[d] = (max(b["h"] for b in x), min(b["l"] for b in x))
        self.signals = []                                  # per day: (day, position, hi, lo, bars that close outside)
        for pos, (d, idx) in enumerate(self.days):
            if d in box:
                hi, lo = box[d]
                s = [i for i in idx if T1000 <= self.bars[i]["t"].time() <= LAST_BAR
                     and not lo <= self.bars[i]["c"] <= hi]
                if s:
                    self.signals.append((d, pos, hi, lo, s))
        self.cache = {}

    def trade(self, d, pos, hi, lo, i):
        """The trade of the breakout bar i, or None if its limit never fills."""
        if i in self.cache:
            return self.cache[i]
        bars, c = self.bars, self.bars[i]["c"]
        k = 1 if c > hi else -1
        stop = lo if k > 0 else hi
        cap = c + k * CAP_R * abs(c - stop)
        got = orb.retest_fill(bars, i, k, cap, stop, [j for j in self.days[pos][1] if j > i], LAST_BAR)
        out = None
        if got:
            j, entry = got
            risk = (entry - stop) * k
            last = min(pos + HOLD, len(self.days) - 1)
            end = self.days[last][1][-1]
            b = bars[j]
            if b["l"] <= stop if k > 0 else b["h"] >= stop:
                r, why, held = -1.0, "stop", 0
            else:
                ex = {"r": (c + k * TARGET * abs(c - stop) - entry) * k / risk, "frac": FRAC, "trail": False}
                r, why, held = shortexit.walk(bars, j, k, entry, stop, end, ex, {})
            gone = bars[j + held]["t"]
            out = {"sym": self.sym, "day": d.isoformat(), "dir": k, "R": r, "i": i, "exit": j + held,
                   "exit_day": gone.date().isoformat(), "same_day_stop": why == "stop" and gone.date() == d,
                   "net": validate.net_r(r, 100 * risk / entry, self.cost)}
            # 20 sessions had not passed at the end of the data: the trade is still open, its label is not final
            out["final"] = not (last < pos + HOLD and j + held == end)
        self.cache[i] = out
        if out:
            out["x"] = self.features(d, i, k, hi, lo)
        return out

    def features(self, d, i, k, hi, lo):
        f = dict(self.y.features(self.y.at[self.bars[i]["t"]], k, hi, lo, d, self.world))
        x = self.ctx.get(d, {})
        for n in ("vol20", "vol_rank", "volumen5", "rango_ayer"):
            f[n] = x.get(n)
        for n in ("ret5", "ret20", "sma200"):
            f[n] = x[n] * k if n in x else None            # in the trade's direction
        f["gap_abs"] = abs(f["gap"]) if f.get("gap") is not None else None
        f["lado"] = float(k)
        f.update(self.flags[d])
        for s in SYMS:
            f[s] = 1.0 if s == "es_" + self.sym else 0.0
        return [f.get(n) for n in NAMES]

    def first_trades(self):
        return [t for t in (self.trade(d, pos, hi, lo, s[0]) for d, pos, hi, lo, s in self.signals) if t]

    def replay(self, accept, since):
        """One position at a time from `since` on; accept(trade) False: this index does not trade that day."""
        out, busy = [], -1
        for d, pos, hi, lo, sig in self.signals:
            if d < since:
                continue
            i = next((j for j in sig if j > busy), None)
            if i is None:
                continue
            t = self.trade(d, pos, hi, lo, i)
            if t is None or not accept(t):
                continue
            out.append(t)
            busy = t["exit"]
        return out


# ---------------------------------------------------------------- the models (standard library)

class Scaler(object):
    """Mean and deviation of the training set; a missing value becomes the mean, extremes stop at 3 deviations."""

    def __init__(self, rows):
        self.m, self.s = [], []
        for col in zip(*rows):
            v = [x for x in col if x is not None]
            m = sum(v) / len(v) if v else 0.0
            s = math.sqrt(sum((x - m) ** 2 for x in v) / len(v)) if v else 0.0
            self.m.append(m)
            self.s.append(s if s > 1e-12 else 0.0)

    def __call__(self, row):
        return [0.0 if x is None or not s else max(-3.0, min(3.0, (x - m) / s)) for x, m, s in zip(row, self.m, self.s)]


def solve(a, b):
    n = len(b)
    a = [row[:] + [v] for row, v in zip(a, b)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(a[r][c]))
        a[c], a[p] = a[p], a[c]
        for r in range(c + 1, n):
            z = a[r][c] / a[c][c]
            if z:
                a[r] = [x - z * y for x, y in zip(a[r], a[c])]
    out = [0.0] * n
    for c in range(n - 1, -1, -1):
        out[c] = (a[c][n] - sum(map(mul, a[c][c + 1:n], out[c + 1:]))) / a[c][c]
    return out


def normal(cols, w, z, lam):
    """Solve the penalised weighted least squares step: (X'WX + lam I) b = X'z (the constant is not penalised)."""
    n = len(cols)
    a = [[0.0] * n for _ in range(n)]
    for i in range(n):
        wi = list(map(mul, cols[i], w)) if w else cols[i]
        for j in range(i, n):
            a[i][j] = a[j][i] = sum(map(mul, wi, cols[j]))
        a[i][i] += lam if i else 1e-9
    return solve(a, [sum(map(mul, c, z)) for c in cols])


def sigmoid(v):
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, v))))


class Linear(object):
    """Logistic regression (IRLS) or ridge, with an L2 penalty fixed in advance."""

    def __init__(self, rows, y, logistic, lam=100.0):
        self.sc, self.logistic = Scaler(rows), logistic
        x = [self.sc(r) for r in rows]
        cols = [[1.0] * len(x)] + [list(c) for c in zip(*x)]
        if not logistic:
            self.b = normal(cols, None, y, lam)
            return
        self.b = [0.0] * len(cols)
        for _ in range(8):
            eta = [0.0] * len(x)
            for c, b in zip(cols, self.b):
                if b:
                    eta = [e + b * v for e, v in zip(eta, c)]
            p = [sigmoid(e) for e in eta]
            w = [q * (1 - q) for q in p]
            new = normal(cols, w, [wi * e + (t - q) for wi, e, t, q in zip(w, eta, y, p)], lam)
            step = max(abs(u - v) for u, v in zip(new, self.b))
            self.b = new
            if step < 1e-5:
                break

    def score(self, row):
        v = self.b[0] + sum(map(mul, self.b[1:], self.sc(row)))
        return sigmoid(v) if self.logistic else v


class Stumps(object):
    """Gradient boosting with one split per tree, on 8 bins of the training set."""

    def __init__(self, rows, y, rounds=60, rate=0.1, lam=20.0, leaf=100):
        self.sc = Scaler(rows)
        cols = list(zip(*[self.sc(r) for r in rows]))
        n = len(y)
        cand = []
        for k, c in enumerate(cols):
            s = sorted(c)
            cuts = sorted(set(s[n * q // 8] for q in range(1, 8)))
            bins = [[] for _ in range(len(cuts) + 1)]
            for i, v in enumerate(c):
                bins[sum(1 for q in cuts if v > q)].append(i)
            cand.append((k, cuts, bins))
        m = sum(y) / float(n)
        self.base = math.log(m / (1 - m)) if 0 < m < 1 else 0.0
        self.trees, f = [], [self.base] * n
        for _ in range(rounds):
            p = [sigmoid(v) for v in f]
            g = [t - q for t, q in zip(y, p)]
            h = [q * (1 - q) for q in p]
            sg, sh, best = sum(g), sum(h), None
            for k, cuts, bins in cand:
                gl = hl = cnt = 0
                for q, b in zip(cuts, bins):
                    gl += sum(map(g.__getitem__, b))
                    hl += sum(map(h.__getitem__, b))
                    cnt += len(b)
                    if cnt < leaf or n - cnt < leaf:
                        continue
                    gain = gl * gl / (hl + lam) + (sg - gl) ** 2 / (sh - hl + lam)
                    if best is None or gain > best[0]:
                        best = (gain, k, q, rate * gl / (hl + lam), rate * (sg - gl) / (sh - hl + lam))
            if best is None:
                break
            _, k, q, lo, hi = best
            self.trees.append((k, q, lo, hi))
            f = [v + (lo if x <= q else hi) for v, x in zip(f, cols[k])]

    def score(self, row):
        x = self.sc(row)
        return sigmoid(self.base + sum(lo if x[k] <= q else hi for k, q, lo, hi in self.trees))


def fit(name, train):
    rows = [t["x"] for t in train]
    if name == "ridge":
        return Linear(rows, [min(4.0, t["net"]) for t in train], False)
    y = [1.0 if t["net"] > 0 else 0.0 for t in train]
    return Linear(rows, y, True) if name == "logistico" else Stumps(rows, y)


def walk_forward(examples, years):
    """{year: {model: (fitted, {rule quantile: threshold})}}, each year with trades ended before it."""
    out = {}
    for yr in years:
        train = [t for t in examples if t["final"] and t["exit_day"] < "%d-01-01" % yr]
        out[yr] = {}
        for m in MODELS:
            mod = fit(m, train)
            s = [mod.score(t["x"]) for t in train]
            out[yr][m] = (mod, {q: losers.quantile(s, q) for q, _ in KEEP}, len(train),
                          [losers.quantile(s, k / 5.0) for k in range(1, 5)])
    return out


def score_of(fits, t, model):
    c = t.setdefault("score", {})
    if model not in c:
        c[model] = fits[int(t["day"][:4])][model][0].score(t["x"])
    return c[model]


def auc(pos, neg):
    if not pos or not neg:
        return 0.5
    r = losers.ranks(pos + neg)
    return (sum(r[:len(pos)]) + len(pos) - len(pos) * (len(pos) + 1) / 2.0) / (len(pos) * len(neg))


# ---------------------------------------------------------------- kinds of days

def welch(a, b):
    if len(a) < 5 or len(b) < 5:
        return 0.0
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    va = sum((x - ma) ** 2 for x in a) / (len(a) - 1) / len(a)
    vb = sum((x - mb) ** 2 for x in b) / (len(b) - 1) / len(b)
    return (ma - mb) / math.sqrt(va + vb) if va + vb else 0.0


def day_groups(days, flags, ctx):
    out = [(n, [bool(flags[d][n]) for d in days]) for n in DAYS]
    rank = [ctx.get(d, {}).get("vol_rank") for d in days]
    out.append(("mercado calmo (volatilidad en su 20% bajo)", [r is not None and r < 0.2 for r in rank]))
    out.append(("mercado agitado (volatilidad en su 20% alto)", [r is not None and r >= 0.8 for r in rank]))
    return out


def day_study(examples, flags, ctx, split, perms, rng):
    by = {}
    for t in examples:
        by.setdefault(t["day"], []).append(t["net"])
    days = [datetime.date.fromisoformat(d) for d in sorted(by)]
    x = [sum(by[d.isoformat()]) for d in days]
    n = [len(by[d.isoformat()]) for d in days]
    cut = sum(1 for d in days if d.isoformat() < split)
    groups = day_groups(days, flags, ctx)
    print("\n4. Tipos de dia (la primera ruptura de cada indice, R por operacion; t por dia contra los demas dias):")
    print("   %-46s | %-26s | %s" % ("", "descubrimiento: dias R/op t", "validacion: dias R/op t"))
    rows = []
    for name, mask in groups:
        cells = []
        for a, b in ((0, cut), (cut, len(days))):
            inn = [k for k in range(a, b) if mask[k]]
            oth = [k for k in range(a, b) if not mask[k]]
            cnt = sum(n[k] for k in inn)
            cells.append((len(inn), sum(x[k] for k in inn) / cnt if cnt else 0.0,
                          welch([x[k] for k in inn], [x[k] for k in oth])))
        rows.append({"name": name, "desc": cells[0], "valid": cells[1]})
        print("   %-46s | %5d %+.3f t %+5.2f      | %5d %+.3f t %+5.2f%s" % (
            (name,) + cells[0] + cells[1] + ("   <- igual signo" if cells[0][2] * cells[1][2] > 0 else "",)))
    print("   %-46s | %5d %+.3f              | %5d %+.3f" % (
        "todos los dias", cut, sum(x[:cut]) / max(1, sum(n[:cut])), len(days) - cut, sum(x[cut:]) / max(1, sum(n[cut:]))))
    top = max(abs(r["desc"][2]) for r in rows)
    xs, hits = x[:cut], 0
    for _ in range(perms):
        rng.shuffle(xs)
        mx = max(abs(welch([v for v, s in zip(xs, m) if s], [v for v, s in zip(xs, m) if not s])) for _, m in groups)
        hits += mx >= top
    p = hits / float(perms) if perms else 1.0
    print("   El mayor |t| del descubrimiento es %.2f; barajando los dias al azar, uno igual o mayor sale el %.0f%% de"
          " las veces." % (top, 100 * p))
    return rows, p


SKIP_DAYS = (("saltar miercoles", ("miercoles",)), ("saltar lunes y miercoles", ("lunes", "miercoles")),
             ("saltar dias de Fed", ("fed",)), ("saltar Fed y el dia siguiente", ("fed", "post_fed")))


def sequence(idx, flags, cal, split, sims):
    """Exploratory: skip kinds of days in the whole replay, and the bot's sensitivity to a few skipped entries."""
    days = [d.isoformat() for d in cal]
    print("\n5. Exploratorio (elegido despues de ver los datos, asi que favorece a estas reglas): la cartera completa"
          " de %s a %s" % (days[0], days[-1]))
    out = {}

    def show(name, ts):
        st = timestop.stats(ts, days)
        d = sum(t["net"] for t in ts if t["day"] < split)
        out[name] = {"n": st["n"], "total": st["total"], "dd": st["dd"], "sharpe": st["sharpe"], "desc": d,
                     "valid": st["total"] - d}
        print("   %-32s n %4d | R/op %+.3f | total %+7.1f | caida %5.1f | Sharpe %+.2f | desc %+7.1f | valid %+7.1f" % (
            name, st["n"], st["mean"], st["total"], st["dd"], st["sharpe"], d, st["total"] - d))
    base = flat([t for x in idx for t in x.replay(lambda t: True, cal[0])])
    show("el bot de hoy", base)
    for name, kinds in SKIP_DAYS:
        show(name, flat([t for x in idx for t in x.replay(
            lambda t: not any(flags[datetime.date.fromisoformat(t["day"])][k] for k in kinds), cal[0])]))
    first = {(x.sym, d.isoformat()): s[0] for x in idx for d, _, _, _, s in x.signals}
    a = [t for t in base if first[(t["sym"], t["day"])] == t["i"]]
    b = [t for t in base if first[(t["sym"], t["day"])] != t["i"]]
    for name, ts in (("primera ruptura del dia", a), ("ruptura posterior (indice ocupado antes)", b)):
        print("   Entradas del bot, %s: n %d, R/op %+.3f, total %+.1f" % (
            name, len(ts), sum(t["net"] for t in ts) / max(1, len(ts)), sum(t["net"] for t in ts)))
    real = sum(t["net"] for t in base)
    for share in (0.05, 0.10, 0.25):
        rng, tot = random.Random(17), []
        for _ in range(sims):
            tot.append(sum(t["net"] for x in idx for t in x.replay(lambda t: rng.random() >= share, cal[0])))
        tot.sort()
        out["azar %d" % (100 * share)] = {"p5": losers.quantile(tot, 0.05), "p50": losers.quantile(tot, 0.5),
                                          "p95": losers.quantile(tot, 0.95)}
        print("   Saltar al azar el %.0f%% de las entradas (%d veces): total mediano %+.1f, entre %+.1f y %+.1f (90%%);"
              " el %.0f%% queda sobre el bot" % (100 * share, sims, losers.quantile(tot, 0.5), losers.quantile(tot, 0.05),
                                               losers.quantile(tot, 0.95), 100.0 * sum(1 for v in tot if v > real) / max(1, len(tot))))
    return out


# ---------------------------------------------------------------- the study

def flat(ts):
    return sorted(ts, key=lambda t: (t["day"], t["sym"]))


def main(argv=None):
    ap = argparse.ArgumentParser(description="A machine learning gatekeeper for the 09:00 box.")
    ap.add_argument("--symbols", default="QQQ,SPY,IWM,DIA")
    ap.add_argument("--days", type=int, default=3650)
    ap.add_argument("--cost-pct", type=float, default=0.01)
    ap.add_argument("--offline", metavar="DIR")
    ap.add_argument("--random", type=int, default=300, help="replays skipping the same share at random")
    ap.add_argument("--boot", type=int, default=2000)
    ap.add_argument("--perms", type=int, default=500)
    a = ap.parse_args(argv)
    t0 = time.time()
    data = optimize.load([s.strip().upper() for s in a.symbols.split(",") if s.strip()], a.days, a.offline)
    if not data:
        print("Sin datos.")
        return 1
    syms = {s: losers.Sym(s, d["bars"], d["ema"]) for s, d in data.items()}
    world = losers.World(syms)
    cal = sorted({b["t"].date() for d in data.values() for b in d["bars"]
                  if b["t"].weekday() < 5 and T0930 <= b["t"].time() < T1600})
    flags = day_flags(cal)
    idx = [Index(s, y, world, a.cost_pct, flags) for s, y in syms.items()]
    examples = flat([t for x in idx for t in x.first_trades()])
    since = datetime.date(FIRST_TEST, 1, 1)
    years = sorted({d.year for d in cal if d >= since})
    if not years or not [t for t in examples if t["exit_day"] < since.isoformat()]:
        print("Hacen falta datos de antes y despues de %d." % FIRST_TEST)
        return 1
    print("Portero de machine learning para la caja de las 09:00: %s, %s a %s, costo %.3f%% por lado." % (
        ", ".join(sorted(data)), cal[0], cal[-1], a.cost_pct))
    print("Salidas en horario regular, 70%% a 1,7R, resto en breakeven. %d primeras rupturas; %d variables." % (
        len(examples), len(NAMES)))
    fits = walk_forward(examples, years)
    print("Entrenamiento (operaciones ya cerradas antes de cada ano): " + ", ".join(
        "%d: %d" % (y, fits[y]["logistico"][2]) for y in years))

    test = [t for t in examples if t["day"] >= since.isoformat() and t["final"]]
    print("\n1. Distingue el modelo? %d rupturas de %d en adelante, nunca vistas al entrenar (0,50 = moneda al aire):" % (
        len(test), FIRST_TEST))
    aucs = {}
    for m in MODELS:
        for t in test:
            score_of(fits, t, m)
        w = [t["score"][m] for t in test if t["net"] > 0]
        l = [t["score"][m] for t in test if t["net"] <= 0]
        aucs[m] = auc(w, l)
        per = []
        for y in years:
            z = [t for t in test if t["day"][:4] == str(y)]
            per.append("%d %.2f" % (y, auc([t["score"][m] for t in z if t["net"] > 0], [t["score"][m] for t in z if t["net"] <= 0])))
        rho, z = losers.spearman([t["score"][m] for t in test], [t["net"] for t in test])
        print("   %-10s AUC %.3f | correlacion con el R %+.3f | por ano: %s" % (m, aucs[m], rho, ", ".join(per)))
    print("   Logistico, por quintos de confianza (cortes del entrenamiento):")
    for q in range(5):
        g = [t for t in test if sum(1 for c in fits[int(t["day"][:4])]["logistico"][3] if t["score"]["logistico"] > c) == q]
        if g:
            print("      quinto %d%s: n %4d | promete %.0f%% de ganadoras, dio %.0f%% | R/op %+.3f | largos %.0f%%" % (
                q + 1, " (peor) " if q == 0 else " (mejor)" if q == 4 else "        ", len(g),
                100 * sum(t["score"]["logistico"] for t in g) / len(g), 100.0 * sum(1 for t in g if t["net"] > 0) / len(g),
                sum(t["net"] for t in g) / len(g), 100.0 * sum(1 for t in g if t["dir"] > 0) / len(g)))

    print("   Lo que mas pesa en el logistico (peso medio de los %d modelos; * = mismo signo en todos):" % len(years))
    w = []
    for k, n in enumerate(NAMES):
        b = [fits[y]["logistico"][0].b[k + 1] for y in years]
        w.append((sum(b) / len(b), n, "*" if min(b) > 0 or max(b) < 0 else ""))
    w.sort(key=lambda r: -abs(r[0]))
    print("      " + ", ".join("%s %+.3f%s" % (n, b, s) for b, n, s in w[:10]))

    rules = {}
    for m in MODELS:
        for q, label in KEEP:
            rules["%s, %s" % (m, label)] = (lambda t, m=m, q=q: score_of(fits, t, m) >= fits[int(t["day"][:4])][m][1][q])
    rules[REEL] = lambda t: score_of(fits, t, "logistico") >= 0.55
    days = [d.isoformat() for d in cal if d >= since]
    months = sorted({d[:7] for d in days})
    half = days[len(days) // 2]
    last12 = (cal[-1] - datetime.timedelta(days=365)).isoformat()
    spans = [("todo", days), ("1a", [d for d in days if d < half]), ("2a", [d for d in days if d >= half]),
             ("12m", [d for d in days if d >= last12])]

    def run(accept):
        return flat([t for x in idx for t in x.replay(accept, since)])

    def row(name, ts, base=None):
        r = {"name": name}
        for k, ds in spans:
            r[k] = timestop.stats([t for t in ts if ds[0] <= t["day"] <= ds[-1]], ds)
        r["win"] = sum(1 for t in ts if t["net"] > 0) / float(len(ts)) if ts else 0.0
        z = r["todo"]
        print("   %-32s | %4d %+.3f %+7.1f %5.1f %+.2f %3.0f%% | %+7.1f %+7.1f | %+6.1f |%s" % (
            name, z["n"], z["mean"], z["total"], z["dd"], z["sharpe"], 100 * r["win"], r["1a"]["total"], r["2a"]["total"],
            r["12m"]["total"], "" if base is None else " %+7.1f" % (z["total"] - base["todo"]["total"])))
        return r
    print("\n2. La cartera completa desde %d (una posicion por indice; saltar una ruptura libera el indice):" % FIRST_TEST)
    print("   %-32s | %s | 1a mitad 2a mitad | 12 m   | contra hoy" % ("", "   n  R/op    total caida Shrp gan"))
    runs = {"el bot de hoy": run(lambda t: True)}
    base = row("el bot de hoy", runs["el bot de hoy"])
    longs = run(lambda t: t["dir"] > 0)
    rows = [base]
    for name, acc in rules.items():
        runs[name] = run(acc)
        rows.append(row(name, runs[name], base))
    ref = row("(referencia) solo largos", longs, base)

    bm = timestop.monthly(runs["el bot de hoy"], months)
    diffs = {n: [x - y for x, y in zip(timestop.monthly(runs[n], months), bm)] for n in rules}
    print("\n3. Es el modelo o es suerte?")
    for n in rules:
        print("   %-32s %+.2f R/mes contra hoy, t %+.2f" % (n, sum(diffs[n]) / len(months), shortexit.paired_t(diffs[n])))
    best, tb, p = timestop.reality_check(diffs, a.boot, random.Random(7))
    print("   Reality Check (%d reglas): la mejor %s, t %.2f, p %.3f (p < 0,05: mejor que la suerte)" % (len(rules), best, tb, p))
    rnd = {}
    for name in dict.fromkeys((MAIN, best)):
        kept = [t for t in test if rules[name](t)]
        share, rng, sims = len(kept) / float(len(test)), random.Random(11), []
        for _ in range(a.random):
            ts = run(lambda t: rng.random() < share)
            sims.append((sum(t["net"] for t in ts), sum(t["net"] for t in ts) / max(1, len(ts))))
        mine = (sum(t["net"] for t in runs[name]), sum(t["net"] for t in runs[name]) / max(1, len(runs[name])))
        rnd[name] = [sum(1 for s in sims if s[k] >= mine[k]) / float(max(1, len(sims))) for k in (0, 1)]
        print("   %s deja pasar el %.0f%%. Dejar pasar ese %% AL AZAR (%d veces) da %+.1f R de media; lo iguala o supera"
              " en R total el %.0f%% de las veces y en R/op el %.0f%%." % (
                  name, 100 * share, len(sims), sum(s[0] for s in sims) / max(1, len(sims)), 100 * rnd[name][0], 100 * rnd[name][1]))
    spy = next((x for x in idx if x.sym == "SPY"), idx[0])
    split = cal[int(len(cal) * 0.6)].isoformat()
    drows, dp = day_study([t for t in examples if t["final"]], flags, spy.ctx, split, a.perms, random.Random(13))
    explore = sequence(idx, flags, cal, split, a.random)
    print("\n@@ORBMETA@@ " + json.dumps(validate.clean({
        "from": cal[0].isoformat(), "to": cal[-1].isoformat(), "auc": aucs, "rows": rows, "longs": ref, "rc_best": best,
        "rc_t": tb, "rc_p": p, "random": rnd, "days": drows, "days_p": dp, "explore": explore}), separators=(",", ":")))
    print("\nInvestigacion, no asesoria. %.0fs." % (time.time() - t0), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
