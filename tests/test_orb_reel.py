"""trader-analyst/orb_reel.py: the reel's pre-market box (09:00-09:30, 3R, 50/200 filter) on our engine."""

import datetime
import random
import unittest

from _load import load

rl = load("trader-analyst", "orb_reel")
D = datetime.date(2026, 11, 24)


def bars_of(moves, base=100.0):
    out, t = [], datetime.datetime.combine(D, datetime.time(9, 0))
    while t.time() < datetime.time(16, 0):
        o, h, l, c = moves.get(t.strftime("%H:%M"), (base, base + 0.05, base - 0.05, base))
        out.append({"t": t, "o": o, "h": h, "l": l, "c": c, "v": 1000})
        t += datetime.timedelta(minutes=5)
    return out


class Reel(unittest.TestCase):
    def test_breakout_after_the_box_to_3r(self):
        # box 09:00-09:30 is 99-101; 09:40 closes at 101.5 (long, stop 99, 1R = 2.5): 3R is 109
        moves = {"09:00": (100, 101, 99, 100), "09:40": (100.5, 101.6, 100.4, 101.5), "11:00": (102, 109.5, 102, 109)}
        bars = bars_of(moves)
        t, = rl.orb.run(bars, dict(rl.REEL), rl.orb.ema_15m(bars))
        self.assertEqual((t["dir"], t["outcome"]), (1, "target"))
        self.assertAlmostEqual(t["R"], 3.0)

    def test_no_trade_after_1030(self):
        bars = bars_of({"09:00": (100, 101, 99, 100), "10:30": (100.5, 101.6, 100.4, 101.5)})
        self.assertEqual(rl.orb.run(bars, dict(rl.REEL), rl.orb.ema_15m(bars)), [])

    def test_sma_has_the_ema_shape(self):
        bars = bars_of({})
        s, e = rl.sma_15m(bars), rl.orb.ema_15m(bars)
        self.assertEqual(len(s), len(e))
        self.assertEqual(s[-1][2], e[-1][2])            # the same completed 15 minute bars
        self.assertAlmostEqual(s[-1][0], 100.0)

    def test_monte_carlo_drawdown(self):
        med, p95, worst = rl.monte_carlo([1.0, -1.0, -1.0, 2.0], 200, random.Random(1))
        self.assertTrue(1.0 <= med <= p95 <= worst <= 2.0)

    def test_summary_profit_factor(self):
        ts = [{"day": "2026-11-24", "net": x, "same_day_stop": False} for x in (3.0, -1.0, -1.0)]
        s = rl.summary(ts, ["2026-11-24"])
        self.assertAlmostEqual(s["pf"], 1.5)
        self.assertAlmostEqual(s["tdd"], 2.0)


if __name__ == "__main__":
    unittest.main()
