"""trader-analyst/orb_meta.py: the machine learning gatekeeper of the box. The models learn a planted pattern and
nothing from noise, no year is trained with trades that had not ended, and the trades follow the bot's rules."""

import contextlib
import datetime
import io
import random
import unittest

from _load import load

om = load("trader-analyst", "orb_meta")


def day(d, moves, base=100.0):
    out, t = [], datetime.datetime.combine(d, datetime.time(8, 0))
    while t.time() < datetime.time(18, 0):
        o, h, l, c = moves.get(t.strftime("%H:%M"), (base, base + 0.1, base - 0.1, base))
        out.append({"t": t, "o": o, "h": h, "l": l, "c": c, "v": 1000})
        t += datetime.timedelta(minutes=5)
    return out


def index(bars, sym="QQQ"):
    y = om.losers.Sym(sym, bars, om.orb.ema_15m(bars))
    cal = sorted({b["t"].date() for b in bars})
    return om.Index(sym, y, om.losers.World({sym: y}), 0.0, om.day_flags(cal))


BOX = {"09:00": (100, 101, 99, 100)}            # box 99-101
UP = dict(BOX, **{"10:05": (100.9, 101.2, 100.9, 101.0 + 0.1)})
D0, D1 = datetime.date(2026, 11, 23), datetime.date(2026, 11, 24)


class Models(unittest.TestCase):
    def data(self, n, signal, seed=3):
        rng, rows, y = random.Random(seed), [], []
        for _ in range(n):
            r = [rng.gauss(5, 2), rng.gauss(0, 1), None if rng.random() < 0.1 else rng.gauss(0, 1)]
            rows.append(r)
            y.append(1.0 if rng.random() < om.sigmoid(signal * (r[0] - 5) / 2) else 0.0)
        return rows, y

    def check(self, make, lo, hi, signal):
        rows, y = self.data(3000, signal)
        m = make(rows, y)
        rows, y = self.data(3000, signal, seed=4)
        s = [m.score(r) for r in rows]
        a = om.auc([v for v, t in zip(s, y) if t], [v for v, t in zip(s, y) if not t])
        self.assertTrue(lo < a < hi, a)

    def test_a_planted_pattern_is_found(self):
        for make in (lambda x, y: om.Linear(x, y, True), lambda x, y: om.Linear(x, y, False), om.Stumps):
            self.check(make, 0.68, 0.80, 1.0)

    def test_noise_stays_noise(self):
        for make in (lambda x, y: om.Linear(x, y, True), lambda x, y: om.Linear(x, y, False), om.Stumps):
            self.check(make, 0.46, 0.54, 0.0)

    def test_logistic_probabilities_are_calibrated(self):
        rows, y = self.data(6000, 1.0)
        m = om.Linear(rows, y, True)
        top = [(m.score(r), t) for r, t in zip(rows, y) if m.score(r) > 0.7]
        self.assertAlmostEqual(sum(p for p, _ in top) / len(top), sum(t for _, t in top) / len(top), delta=0.04)

    def test_auc(self):
        self.assertEqual(om.auc([3, 4], [1, 2]), 1.0)
        self.assertEqual(om.auc([1, 1], [1, 1]), 0.5)
        self.assertEqual(om.auc([1, 3], [2]), 0.5)


class NoPeeking(unittest.TestCase):
    def test_a_year_trains_with_trades_that_ended_before_it(self):
        seen = []

        def spy(name, train):
            seen.append(max(t["exit_day"] for t in train))
            return type("M", (), {"score": lambda self, row: row[0]})()
        ex = [{"final": True, "day": "2020-12-20", "exit_day": "2020-12-31", "x": [1.0], "net": 1},
              {"final": True, "day": "2020-12-30", "exit_day": "2021-01-05", "x": [2.0], "net": 1},
              {"final": False, "day": "2020-12-01", "exit_day": "2020-12-02", "x": [3.0], "net": 1}]
        old, om.fit = om.fit, spy
        try:
            out = om.walk_forward(ex, [2021])
        finally:
            om.fit = old
        self.assertEqual(set(seen), {"2020-12-31"})
        self.assertEqual(out[2021]["logistico"][2], 1)

    def test_features_do_not_move_with_later_bars(self):
        a = index(day(D0, {}) + day(D1, UP))
        b = index(day(D0, {}) + day(D1, dict(UP, **{"11:00": (101, 140, 100, 130), "15:00": (130, 150, 90, 91)})))
        ta, tb = a.first_trades()[-1], b.first_trades()[-1]
        self.assertEqual(ta["x"], tb["x"])
        self.assertNotEqual(ta["R"], tb["R"])

    def test_daily_context_uses_earlier_sessions_only(self):
        rng, bars, d, days = random.Random(1), [], datetime.date(2026, 6, 1), []
        while len(days) < 90:
            if d.weekday() < 5:
                bars += day(d, {}, 100 + rng.gauss(0, 1))
                days.append(d)
            d += datetime.timedelta(days=1)
        one = om.daily_context(bars)[days[-1]]
        for b in bars:
            if b["t"].date() == days[-1]:
                b.update(h=300, l=10, c=200, v=9e9)
        self.assertEqual(one, om.daily_context(bars)[days[-1]])
        self.assertIn("vol_rank", one)


class Trades(unittest.TestCase):
    def test_target_from_the_signal_close_and_rest_at_breakeven(self):
        # signal 101.10, stop 99: target 101.10 + 1.7 x 2.10 = 104.67; filled at 101.05, 0.05 better
        moves = dict(UP, **{"10:10": (101.05, 101.2, 101.0, 101.1), "10:15": (101.1, 105, 101.1, 104),
                            "10:20": (104, 104, 100, 100.5)})
        t = index(day(D0, {}) + day(D1, moves)).first_trades()[-1]
        self.assertAlmostEqual(t["R"], 0.7 * (104.67 - 101.05) / 2.05)

    def test_a_stop_touched_after_hours_does_not_fill(self):
        quiet = {}
        for h in range(10, 18):
            for m in range(0, 60, 5):
                quiet["%02d:%02d" % (h, m)] = (101.1, 101.2, 101.0, 101.1)
        moves = dict(quiet, **UP)
        moves["17:00"] = (101, 101, 95, 101)
        t = index(day(D0, {}) + day(D1, moves)).first_trades()[-1]
        self.assertGreater(t["R"], -0.5)
        self.assertFalse(t["final"])                      # 20 sessions have not passed: it does not teach

    def test_replay_one_at_a_time_and_a_skip_frees_the_index(self):
        hold = {}
        for h in range(8, 18):
            for m in range(0, 60, 5):
                hold["%02d:%02d" % (h, m)] = (101.1, 101.2, 101.0, 101.1)
        nxt = dict(hold, **{"09:00": (101.1, 102, 100.5, 101.1), "10:05": (101.9, 102.3, 101.9, 102.2)})
        for h in range(10, 18):
            for m in range(10 if h == 10 else 0, 60, 5):
                nxt["%02d:%02d" % (h, m)] = (102.2, 102.3, 102.1, 102.2)
        first = dict({k: v for k, v in hold.items() if k >= "10:10"}, **UP)        # the box stays 99-101
        x = index(day(D0, first) + day(D1, nxt))
        self.assertEqual([t["day"] for t in x.replay(lambda t: True, D0)], [D0.isoformat()])
        self.assertEqual([t["day"] for t in x.replay(lambda t: t["day"] != D0.isoformat(), D0)], [D1.isoformat()])


class Days(unittest.TestCase):
    def test_flags(self):
        cal = [datetime.date(2026, 12, d) for d in (1, 2, 3, 4, 7, 8, 9, 10, 11, 14, 15, 16, 17, 18, 31)]
        f = om.day_flags(cal)
        self.assertEqual([d.day for d in cal if f[d]["fed"]], [9])
        self.assertEqual([d.day for d in cal if f[d]["post_fed"]], [10])
        self.assertEqual([d.day for d in cal if f[d]["empleo"]], [4])
        self.assertEqual([d.day for d in cal if f[d]["vencimiento"]], [18])
        self.assertEqual([d.day for d in cal if f[d]["cambio_mes"]], [31])
        self.assertTrue(all(sum(f[d][n] for n in om.DAYS[:5]) == 1 for d in cal))
        self.assertTrue(all(datetime.date.fromisoformat(d).weekday() < 5 for d in om.FOMC))


class EndToEnd(unittest.TestCase):
    def test_runs_on_random_walks(self):
        def mk(seed):
            rng, bars, d, p = random.Random(seed), [], datetime.date(2019, 1, 2), 100.0
            while d < datetime.date(2020, 9, 1):
                if d.weekday() < 5:
                    t = datetime.datetime.combine(d, datetime.time(9, 0))
                    while t.time() < datetime.time(16, 0):
                        o, p = p, p * (1 + rng.gauss(0, 0.001))
                        bars.append({"t": t, "o": o, "h": max(o, p) * 1.0003, "l": min(o, p) * 0.9997, "c": p,
                                     "v": rng.randrange(1000, 2000)})
                        t += datetime.timedelta(minutes=5)
                d += datetime.timedelta(days=1)
            return {"bars": bars, "ema": om.orb.ema_15m(bars)}
        old = om.optimize.load
        om.optimize.load = lambda syms, days, off: {s: mk(k) for k, s in enumerate(syms)}
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(om.main(["--symbols", "SPY,QQQ", "--random", "5", "--boot", "50", "--perms", "10"]), 0)
        finally:
            om.optimize.load = old
        text = out.getvalue()
        for must in ("AUC", "Reality Check (10 reglas)", "AL AZAR", "vencimiento", "saltar miercoles", "Saltar al azar el 10%", "@@ORBMETA@@"):
            self.assertIn(must, text)


if __name__ == "__main__":
    unittest.main()
