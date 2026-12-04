"""trader-analyst/orb_shortexit.py: the shorts out whole at 1R instead of the live exit."""

import datetime
import unittest

from _load import load

se = load("trader-analyst", "orb_shortexit")
D0, D1 = datetime.date(2026, 11, 23), datetime.date(2026, 11, 24)


def day_bars(day, moves, base=100.0):
    out, t = [], datetime.datetime.combine(day, datetime.time(9, 0))
    while t.time() < datetime.time(16, 0):
        o, h, l, c = moves.get(t.strftime("%H:%M"), (base, base + 0.05, base - 0.05, base))
        out.append({"t": t, "o": o, "h": h, "l": l, "c": c, "v": 1000})
        t += datetime.timedelta(minutes=5)
    return out


class Exits(unittest.TestCase):
    def setUp(self):
        # short at 99 (stop 101, 1R = 2): down to 96.9 at 11:00 (past 1R at 97, not 1.7R at 95.6),
        # then to 95.5 at 12:00 (past 1.7R), then back up to 99.5 at 14:00
        moves = {"09:00": (100, 101, 99, 100), "11:00": (98, 98, 96.9, 97.2), "12:00": (97, 97, 95.5, 95.8),
                 "14:00": (96, 99.5, 96, 99.4)}
        for h in range(11, 16):
            for m in range(0, 60, 5):
                k = "%02d:%02d" % (h, m)
                if k not in moves and k > "11:00":
                    lvl = 97.2 if k < "12:00" else (95.8 if k < "14:00" else 99.4)
                    moves[k] = (lvl, lvl + 0.05, lvl - 0.05, lvl)
        self.bars = day_bars(D1, moves)
        self.i = next(k for k, b in enumerate(self.bars) if b["t"].time() == datetime.time(10, 10))
        self.end = len(self.bars) - 1

    def test_all_out_at_one_r(self):
        r, why, _ = se.walk(self.bars, self.i, -1, 99.0, 101.0, self.end, {"r": 1.0, "frac": 1.0}, {})
        self.assertEqual(why, "objetivo")
        self.assertAlmostEqual(r, 1.0)

    def test_today_takes_70_then_breakeven(self):
        r, why, _ = se.walk(self.bars, self.i, -1, 99.0, 101.0, self.end, se.TODAY, {})
        self.assertEqual(why, "parcial+breakeven")
        self.assertAlmostEqual(r, 0.7 * 1.7)            # the rest out at the entry on the 14:00 bounce

    def test_trail_moves_the_rest_to_the_previous_box(self):
        # a second day: the stop of the rest goes down to the previous box high (98.8) at 09:55, then 98.9 is hit
        bars = self.bars + day_bars(datetime.date(2026, 11, 25), {"10:30": (98.5, 98.9, 98.4, 98.8)}, base=98.5)
        pbox = {datetime.date(2026, 11, 25): (98.8, 97.0)}
        r, why, _ = se.walk(bars, self.i, -1, 99.0, 101.0, len(bars) - 1, dict(se.TODAY, r=1.0), pbox)
        self.assertEqual(why, "parcial+breakeven")      # the 14:00 bounce to 99.5 came first, on day one
        bars[self.i + 1:] = [b for b in bars[self.i + 1:] if b["t"].time() < datetime.time(14, 0)
                             or b["t"].date() != D1]
        r, why, _ = se.walk(bars, self.i, -1, 99.0, 101.0, len(bars) - 1, dict(se.TODAY, r=1.0), pbox)
        # no 14:00 bounce now: day one closes at 95.8, the rest trails to 98.8 the next morning and is stopped there
        self.assertEqual(why, "parcial+stop subido")
        self.assertAlmostEqual(r, 0.7 * 1.0 + 0.3 * (99.0 - 98.8) / 2.0)

    def test_prev_boxes(self):
        bars = day_bars(D0, {"09:00": (100, 102, 99, 100)}) + day_bars(D1, {})
        self.assertEqual(se.prev_boxes(bars)[D1], (102, 99))
        self.assertNotIn(D0, se.prev_boxes(bars))

    def test_the_sim_picks_the_side(self):
        sim = se.make_sim({"long": se.TODAY, "short": {"r": 1.0, "frac": 1.0}})
        self.assertEqual(sim(self.bars, self.i, -1, 99.0, 101.0, 1.7, self.end)[1], "objetivo")
        sim = se.make_sim({"long": {"r": 1.0, "frac": 1.0}, "short": se.TODAY})
        self.assertEqual(sim(self.bars, self.i, -1, 99.0, 101.0, 1.7, self.end)[1], "parcial+breakeven")

    def test_preregistered_variant_is_there(self):
        names = [n for n, _ in se.variants()]
        self.assertEqual(names[0], "la regla de hoy")
        self.assertIn(se.PRE, names)


if __name__ == "__main__":
    unittest.main()
