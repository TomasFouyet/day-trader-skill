"""trader-analyst/orb_rsidiv.py: RSI divergences against the box breakout, known at the breakout bar's close."""

import datetime
import unittest

from _load import load

dv = load("trader-analyst", "orb_rsidiv")


def series(closes, start=datetime.datetime(2026, 11, 18, 8, 0)):
    out, t, prev = [], start, closes[0]
    for c in closes:
        out.append({"t": t, "o": c, "h": c + 0.01, "l": c - 0.01, "c": c, "v": 1})
        prev, t = c, t + datetime.timedelta(minutes=5)
    return out


# a strong rise to a peak, a pullback, then a slow climb to a higher high: price up, RSI down (bearish)
CLOSES = [100 + 0.0 * k for k in range(20)] + [100 + 0.5 * k for k in range(1, 15)] + \
    [106.5, 106.0, 105.5, 105.0] + [105.0 + 0.15 * k for k in range(1, 18)]


class Divergence(unittest.TestCase):
    def setUp(self):
        self.bars = series(CLOSES)
        self.fr = dv.Frame(self.bars, 5)
        self.last = len(self.bars) - 1

    def test_bearish_at_the_breakout(self):
        self.assertGreater(self.bars[self.last]["h"], max(b["h"] for b in self.bars[:38]))
        self.assertTrue(self.fr.diverges(self.last, 1, "ruptura", 2, 78, None))
        self.assertFalse(self.fr.diverges(self.last, -1, "ruptura", 2, 78, None))

    def test_needs_the_rsi_up_when_asked(self):
        self.assertTrue(self.fr.diverges(self.last, 1, "ruptura", 2, 78, 60))

    def test_no_lookahead(self):
        # the same answer when the bars after the breakout are not there yet
        fr = dv.Frame(self.bars + series([110, 111, 112], self.bars[-1]["t"] + datetime.timedelta(minutes=5)), 5)
        self.assertEqual(fr.diverges(self.last, 1, "ruptura", 2, 78, None),
                         self.fr.diverges(self.last, 1, "ruptura", 2, 78, None))

    def test_grid_size(self):
        self.assertEqual(len(dv.grid()), 3 * 2 * 3 * 2 * 3)


if __name__ == "__main__":
    unittest.main()
