"""trader-analyst/orb_stocks.py: the live box on single stocks, by industry."""

import datetime
import unittest

from _load import load

st = load("trader-analyst", "orb_stocks")


class Helpers(unittest.TestCase):
    def test_every_stock_has_one_sector(self):
        syms = [s for v in st.SECTORS.values() for s in v]
        self.assertEqual(len(syms), len(set(syms)))
        self.assertTrue(all(st.SECTOR_OF[s] for s in syms))

    def test_summary(self):
        s = st.summary([1.0, -0.5, 0.5])
        self.assertEqual(s["n"], 3)
        self.assertAlmostEqual(s["win"], 2 / 3.0)
        self.assertAlmostEqual(s["pf"], 3.0)

    def test_spearman(self):
        self.assertAlmostEqual(st.spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertAlmostEqual(st.spearman([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)

    def test_corr_and_beta_of_a_stock_that_moves_twice_the_market(self):
        days = [datetime.date(2024, 1, 1) + datetime.timedelta(days=k) for k in range(60)]
        m = {d: 0.01 * ((k % 7) - 3) for k, d in enumerate(days)}
        r = {d: 2 * v for d, v in m.items()}
        c, b = st.corr_beta(r, m)
        self.assertAlmostEqual(c, 1.0)
        self.assertAlmostEqual(b, 2.0)

    def test_daily_closes_keep_the_last_regular_bar(self):
        d = datetime.date(2024, 1, 2)
        bars = [{"t": datetime.datetime.combine(d, datetime.time(h, m)), "c": float(h)}
                for h, m in ((9, 0), (15, 55), (16, 5))]
        self.assertEqual(st.daily_closes(bars), {d: 15.0})


if __name__ == "__main__":
    unittest.main()
