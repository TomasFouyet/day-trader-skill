"""trader-analyst/orb_losers.py: same-day stops of the box, features at the breakout and simple skip rules."""

import datetime
import unittest

from _load import load

ol = load("trader-analyst", "orb_losers")


def day(d, moves, base=100.0):
    out, t = [], datetime.datetime.combine(d, datetime.time(8, 0))
    while t.time() < datetime.time(16, 0):
        o, h, l, c = moves.get(t.strftime("%H:%M"), (base, base + 0.1, base - 0.1, base))
        out.append({"t": t, "o": o, "h": h, "l": l, "c": c, "v": 1000})
        t += datetime.timedelta(minutes=5)
    return out


BOX = {"09:00": (100, 101, 99, 100)}            # box 99-101


class Features(unittest.TestCase):
    def setUp(self):
        d0, d1 = datetime.date(2026, 11, 23), datetime.date(2026, 11, 24)
        moves = dict(BOX, **{"10:05": (100.5, 101.3, 100.5, 100.9),    # pokes above, closes inside: a failed try
                             "10:10": (100.8, 101.2, 100.8, 101.1),    # closes 0.1 above: the signal (5% of the box)
                             "10:15": (101.1, 101.15, 98.5, 98.6)})    # straight to the other edge
        self.bars = day(d0, {}) + day(d1, moves)
        self.y = ol.Sym("QQQ", self.bars, ol.orb.ema_15m(self.bars))
        self.d1 = d1

    def test_breakout_features(self):
        i = self.y.at[datetime.datetime.combine(self.d1, datetime.time(10, 10))]
        f = self.y.features(i, 1, 101.0, 99.0, self.d1, None)
        self.assertAlmostEqual(f["pen_box"], 0.05)
        self.assertEqual(f["pokes"], 1)
        self.assertEqual(f["minutes"], 10)
        self.assertAlmostEqual(f["close_loc"], 0.75)

    def test_same_day_stop_is_labelled(self):
        t, = ol.trades_of(self.y, None)
        self.assertTrue(t["same_day_stop"])
        self.assertEqual(t["outcome"], "stop")
        self.assertAlmostEqual(t["f"]["pen_box"], 0.05)

    def test_a_rule_skips_the_entry(self):
        rule = ("pen_box", "<=", 0.1)
        self.assertTrue(ol.skips(rule, {"pen_box": 0.05}))
        self.assertFalse(ol.skips(rule, {"pen_box": 0.2}))
        self.assertFalse(ol.skips(rule, {}))
        self.assertEqual(ol.trades_of(self.y, None, accept=lambda f: not ol.skips(rule, f)), [])


if __name__ == "__main__":
    unittest.main()
