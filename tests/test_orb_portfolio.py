"""trader-analyst/orb_portfolio.py: the box as a portfolio with the bot's money rules."""

import datetime
import unittest

from _load import load

pf = load("trader-analyst", "orb_portfolio")
T = datetime.datetime


def trade(entry, exit_, net, risk_pct=1.0, part=None):
    return {"entry": entry, "exit": exit_, "net": net, "gross": net, "risk_pct": risk_pct, "dir": 1, "part": part}


class Portfolio(unittest.TestCase):
    def test_one_winner_adds_its_r_times_the_risk(self):
        res = pf.simulate_portfolio([("AAA", trade(T(2024, 1, 2, 10), T(2024, 1, 2, 15), 2.0, risk_pct=5.0))], 0.5)
        self.assertAlmostEqual(res["equity"], 100000 * (1 + 0.005 * 2.0))
        self.assertEqual((res["taken"], res["cut"], res["skipped"]), (1, 0, 0))

    def test_the_25_percent_cap_cuts_a_tight_stop(self):
        # 0.5% risk with a 1% stop wants 50% of the equity: cut to 25%, so the risk is 0.25%
        res = pf.simulate_portfolio([("AAA", trade(T(2024, 1, 2, 10), T(2024, 1, 2, 15), -1.0))], 0.5)
        self.assertAlmostEqual(res["equity"], 100000 * (1 - 0.0025))
        self.assertEqual(res["cut"], 1)

    def test_nothing_past_100_percent_invested(self):
        ts = [("S%d" % k, trade(T(2024, 1, 2, 10, k), T(2024, 1, 5, 15), 1.0, risk_pct=1.0)) for k in range(5)]
        res = pf.simulate_portfolio(ts, 0.25)     # each wants 25%: four fit, the fifth does not
        self.assertEqual((res["taken"], res["skipped"]), (4, 1))

    def test_the_70_frees_its_money(self):
        part = (T(2024, 1, 2, 11), 0.7 * 1.7)
        ts = [("S%d" % k, trade(T(2024, 1, 2, 10, k), T(2024, 1, 5, 15), 0.7 * 1.7, risk_pct=1.0, part=part))
              for k in range(4)]
        ts.append(("LATE", trade(T(2024, 1, 2, 12), T(2024, 1, 2, 15), 1.0, risk_pct=1.0)))
        res = pf.simulate_portfolio(ts, 0.25)
        self.assertEqual(res["taken"], 5)          # the 70% of the first four freed room for the fifth

    def test_yearly(self):
        curve = [(datetime.date(2023, 1, 3), 100.0), (datetime.date(2023, 12, 1), 110.0),
                 (datetime.date(2024, 6, 1), 121.0)]
        ys = pf.yearly(curve)
        self.assertAlmostEqual(ys[2023], 10.0)
        self.assertAlmostEqual(ys[2024], 10.0)


if __name__ == "__main__":
    unittest.main()
