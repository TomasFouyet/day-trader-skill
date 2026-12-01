"""trader-analyst/orb_timestop.py: a time exit before the partial for the box trades that do not move."""

import datetime
import unittest

from _load import load

ts = load("trader-analyst", "orb_timestop")
D = datetime.date(2026, 11, 24)


def bars_of(moves, base=100.0):
    out, t = [], datetime.datetime.combine(D, datetime.time(9, 0))
    while t.time() < datetime.time(16, 0):
        o, h, l, c = moves.get(t.strftime("%H:%M"), (base, base + 0.05, base - 0.05, base))
        out.append({"t": t, "o": o, "h": h, "l": l, "c": c, "v": 1000})
        t += datetime.timedelta(minutes=5)
    return out


def flat_after(moves, level, start="10:15"):
    for h in range(10, 16):
        for m in range(0, 60, 5):
            k = "%02d:%02d" % (h, m)
            if k >= start and k not in moves:
                moves[k] = level
    return moves


class TimeExit(unittest.TestCase):
    def setUp(self):
        # entry long at 101 (stop 99, 1R = 2), then it drifts at 100.8 (never +0.25R) until a stop at 13:00
        moves = flat_after({"09:00": (100, 101, 99, 100), "10:10": (100.5, 101, 100.5, 101)},
                           (100.8, 100.9, 100.7, 100.8))
        moves["13:00"] = (100.8, 100.8, 98.9, 99.0)
        self.bars = bars_of(moves)
        self.i = next(k for k, b in enumerate(self.bars) if b["t"].time() == datetime.time(10, 10))
        self.end = len(self.bars) - 1

    def test_no_rule_is_the_engine(self):
        sim = ts.make_sim({"kind": "progress", "x": 10 ** 6, "y": -1.0})
        self.assertEqual(sim(self.bars, self.i, 1, 101.0, 99.0, 1.7, self.end, 1.7, 0.7),
                         ts.ORIGINAL(self.bars, self.i, 1, 101.0, 99.0, 1.7, self.end, 1.7, 0.7))

    def test_out_after_x_minutes_without_progress(self):
        r, why, held = ts.make_sim({"kind": "progress", "x": 60, "y": 0.5})(
            self.bars, self.i, 1, 101.0, 99.0, 1.7, self.end, 1.7, 0.7)
        self.assertEqual(why, "tiempo")
        self.assertAlmostEqual(r, -0.1)                  # out at 100.8: -0.2 / 2
        self.assertEqual(held, 12)                       # 60 minutes after the 10:10 bar

    def test_tighten_moves_the_stop(self):
        r, why, _ = ts.make_sim({"kind": "tighten", "x": 60, "y": 0.5, "to": 0.5})(
            self.bars, self.i, 1, 101.0, 99.0, 1.7, self.end, 1.7, 0.7)
        self.assertEqual(why, "stop ajustado")
        self.assertAlmostEqual(r, -0.5)


if __name__ == "__main__":
    unittest.main()
