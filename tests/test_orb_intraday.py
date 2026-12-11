"""trader-analyst/orb_intraday.py: every box trade out the same day."""

import datetime
import unittest

from _load import load

it = load("trader-analyst", "orb_intraday")
D1, D2 = datetime.date(2026, 12, 10), datetime.date(2026, 12, 11)


def day_bars(day, moves, base):
    out, t = [], datetime.datetime.combine(day, datetime.time(9, 0))
    while t.time() < datetime.time(16, 0):
        o, h, l, c = moves.get(t.strftime("%H:%M"), (base, base + 0.05, base - 0.05, base))
        out.append({"t": t, "o": o, "h": h, "l": l, "c": c, "v": 1000})
        t += datetime.timedelta(minutes=5)
    return out


class Intraday(unittest.TestCase):
    def setUp(self):
        # a short at 99 (stop 101, 1R = 2): 1.7R (95.6) is hit at 11:00, then it drifts at 96 to the close
        # and keeps falling the next day to 93
        one = {}
        for h in range(10, 16):
            for m in range(0, 60, 5):
                k = "%02d:%02d" % (h, m)
                if k >= "11:00":
                    one[k] = (96.0, 96.05, 95.95, 96.0)
        one["11:00"] = (97.0, 97.0, 95.5, 96.0)
        self.bars = day_bars(D1, one, 99.0) + day_bars(D2, {}, 93.0)
        self.i = next(k for k, b in enumerate(self.bars) if b["t"].time() == datetime.time(10, 10))

    def test_the_rest_goes_out_at_the_close_of_the_day_of_the_70(self):
        ex = dict(it.TODAY, runner_eod=datetime.time(15, 50))
        r, why, held = it.walk(self.bars, self.i, -1, 99.0, 101.0, len(self.bars) - 1, ex, {})
        self.assertEqual(why, "parcial+cierre del dia")
        self.assertAlmostEqual(r, 0.7 * 1.7 + 0.3 * 1.5)    # the rest at the 96 close of 15:50
        self.assertEqual(self.bars[self.i + held]["t"].time(), datetime.time(15, 50))

    def test_today_keeps_the_rest_overnight(self):
        r, why, _ = it.walk(self.bars, self.i, -1, 99.0, 101.0, len(self.bars) - 1, it.TODAY, {})
        self.assertAlmostEqual(r, 0.7 * 1.7 + 0.3 * 3.0)    # the next day's 93 at the end of the data

    def test_variants_start_with_today_and_hold_the_pre_registered_row(self):
        names = [v[0] for v in it.variants()]
        self.assertEqual(names[0], "la regla de hoy (hasta 20 dias)")
        self.assertIn(it.PRE, names)


if __name__ == "__main__":
    unittest.main()
