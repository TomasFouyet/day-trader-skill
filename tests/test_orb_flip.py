"""trader-analyst/orb_flip.py: turn an open box trade around when today's box confirms the other side."""

import datetime
import unittest

from _load import load

fl = load("trader-analyst", "orb_flip")
D1, D2 = datetime.date(2026, 12, 10), datetime.date(2026, 12, 11)


def day_bars(day, moves, base):
    out, t = [], datetime.datetime.combine(day, datetime.time(9, 0))
    while t.time() < datetime.time(16, 0):
        o, h, l, c = moves.get(t.strftime("%H:%M"), (base, base + 0.05, base - 0.05, base))
        out.append({"t": t, "o": o, "h": h, "l": l, "c": c, "v": 1000})
        t += datetime.timedelta(minutes=5)
    return out


class Flip(unittest.TestCase):
    def setUp(self):
        # day one: box 99-101, a short at the 10:00 close of 98.5 (stop 101); its limit fills at 98.3 and it stays open.
        # day two: box 97.5-98.5 around 98, a close above it (98.9) at 10:30 confirms the long side.
        one = {"09:00": (100, 101, 99, 100), "10:00": (99, 99, 98.4, 98.5)}
        for h in range(10, 16):
            for m in range(0, 60, 5):
                k = "%02d:%02d" % (h, m)
                if k > "10:00":
                    one[k] = (98.3, 98.35, 98.25, 98.3)
        two = {"09:00": (98, 98.5, 97.5, 98), "10:30": (98.2, 98.95, 98.2, 98.9)}
        for h in range(10, 16):
            for m in range(0, 60, 5):
                k = "%02d:%02d" % (h, m)
                if k > "10:30":
                    two[k] = (98.9, 98.95, 98.85, 98.9)
        self.bars = day_bars(D1, one, 100.0) + day_bars(D2, two, 98.0)
        self.ema = fl.orb.ema_15m(self.bars, 50, 200, 5)
        self.pbox = fl.shortexit.prev_boxes(self.bars)
        fl.orb.simulate = fl.shortexit.make_sim({"long": fl.EXIT, "short": fl.EXIT})

    def tearDown(self):
        fl.orb.simulate = fl.shortexit.ORIGINAL

    def run_mode(self, mode):
        return fl.run_mode(self.bars, dict(fl.LIVE), self.ema, self.pbox, mode)

    def test_the_rule_of_today_keeps_the_short_and_skips_the_long(self):
        ts = self.run_mode("none")
        self.assertEqual([(t["day"], t["dir"]) for t in ts], [(D1.isoformat(), -1)])

    def test_flip_closes_the_short_at_the_confirming_close_and_goes_long_there(self):
        ts = self.run_mode("flip")
        self.assertEqual([(t["day"], t["dir"]) for t in ts], [(D1.isoformat(), -1), (D2.isoformat(), 1)])
        old, new = ts
        self.assertEqual(old["outcome"], "invertida")
        self.assertAlmostEqual(old["R"], (old["entry"] - 98.9) / (old["stop"] - old["entry"]))
        self.assertTrue(new["flip"])
        self.assertAlmostEqual(new["entry"], 98.9)
        self.assertAlmostEqual(new["stop"], 97.5)

    def test_close_only_does_not_enter(self):
        ts = self.run_mode("close")
        self.assertEqual(len(ts), 1)
        self.assertEqual(ts[0]["outcome"], "invertida")

    def test_only_when_the_70_was_taken(self):
        ts = self.run_mode("flip_runner")                 # the short never reached 1.7R: nothing changes
        self.assertEqual(len(ts), 1)
        self.assertNotEqual(ts[0]["outcome"], "invertida")


if __name__ == "__main__":
    unittest.main()
