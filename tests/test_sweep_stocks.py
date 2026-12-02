"""trader-analyst/sweep_stocks.py: the sweep -> MSS -> limit backtest on stocks, on hand-built bars
(every exit and invalidation rule, the short mirror, no look-ahead) and offline on saved daily charts."""

import datetime
import gzip
import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

from _load import load, FIX

ss = load("trader-analyst", "sweep_stocks")

FLAT = (100.0, 101.0, 99.0, 100.0)


def make(rows):
    """(o, h, l, c) rows -> daily bars on consecutive weekdays."""
    out, d = [], datetime.date(2024, 1, 1)
    for o, h, l, c in rows:
        while d.weekday() >= 5:
            d += datetime.timedelta(days=1)
        out.append({"t": datetime.datetime.combine(d, datetime.time(16)), "day": d, "o": o, "h": h, "l": l,
                    "c": c, "v": 1000})
        d += datetime.timedelta(days=1)
    return out


def scenario(after=None):
    """A bullish setup: swing low 95 at bar 20, sweep at 30 (low 94, close 96), swing high 100 at 32
    (confirmed at 37), MSS close 101 at 38, FVG at 39 (low 99.5 over the high 98.5 of bar 37).
    Entry 99.5. `after` replaces the bars from 40 on (default: fill at 40, target at 43)."""
    rows = [FLAT] * 15
    rows += [(100, 101, 98, 99)] * 5                       # 15..19 lows 98
    rows += [(98, 99, 95, 97)]                             # 20: the swing low 95
    rows += [(97, 99, 97, 98)] * 9                         # 21..29 lows 97
    rows += [(97, 97.5, 94, 96)]                           # 30: sweep of 95, close back above
    rows += [(96, 98, 95.5, 97.5)]                         # 31
    rows += [(97.5, 100, 97, 99)]                          # 32: swing high 100
    rows += [(98.5, 98.5, 96.5, 97.5)] * 5                 # 33..37 highs 98.5
    rows += [(98, 101.5, 97.8, 101)]                       # 38: MSS, close over 100
    rows += [(101, 102, 99.5, 101.5)]                      # 39: low 99.5 > 98.5: the gap
    if after is None:
        after = [(100.5, 101, 99, 100), (100, 104, 99.8, 103.5), (103.5, 108, 103, 107.5),
                 (107.5, 112, 107, 111)]
    rows += after
    rows += [FLAT] * 3
    return make(rows)


class Rules(unittest.TestCase):
    def one(self, bars, **kw):
        out = ss.run_symbol(bars, **kw)
        self.assertEqual(len(out), 1, out)
        return out[0]

    def test_pivots(self):
        bars = scenario()
        lows = ss.pivots(bars, 5, "l")
        self.assertIn((20, 95), lows[25])
        highs = ss.pivots(bars, 5, "h")
        self.assertIn((32, 100), highs[37])

    def test_long_fills_at_the_gap_and_reaches_2r(self):
        t = self.one(scenario())
        self.assertEqual((t["side"], t["kind"], t["status"], t["exit_reason"]), ("long", "fvg", "filled", "target"))
        self.assertAlmostEqual(t["entry"], 99.5)
        self.assertEqual(t["sweep_day"].date(), scenario()[30]["day"])
        self.assertEqual(t["placed"].date(), scenario()[39]["day"])
        atr = ss.atr_series(scenario())[39]
        self.assertAlmostEqual(t["stop"], 94 - 0.25 * atr)
        self.assertAlmostEqual(t["target"], 99.5 + 2 * (99.5 - t["stop"]))
        self.assertAlmostEqual(t["r_gross"], 2.0)
        self.assertLess(ss.net_r(t, 0.1), 2.0)
        self.assertTrue(0 <= t["q"] <= 100)
        self.assertEqual(t["q_fvg"] > 0, True)

    def test_target_before_the_entry_invalidates(self):
        t = self.one(scenario([(101.5, 103, 100.5, 102.5), (102.5, 113, 102, 112)] + [(112, 113, 111, 112)] * 3))
        self.assertEqual(t["status"], "target_before_fill")

    def test_entry_and_target_in_one_bar_is_not_a_winner(self):
        t = self.one(scenario([(101, 113, 99, 112)] + [(112, 113, 111, 112)] * 3))
        self.assertEqual(t["status"], "target_before_fill")
        self.assertTrue(t["same_bar"])

    def test_stop_before_the_fill_invalidates(self):
        t = self.one(scenario([(92, 93, 90, 91)] + [(91, 92, 90, 91)] * 3))
        self.assertEqual(t["status"], "stop_before_fill")

    def test_no_fill_in_ten_bars_expires(self):
        t = self.one(scenario([(101, 102, 100.5, 101.5)] * 12))
        self.assertEqual(t["status"], "expired")

    def test_a_bar_with_stop_and_target_is_a_stop(self):
        t = self.one(scenario([(100.5, 101, 99, 100), (100, 113, 92, 100)]))
        self.assertEqual((t["exit_reason"], round(t["r_gross"], 6)), ("stop", -1.0))

    def test_a_gap_through_the_stop_exits_at_the_open(self):
        t = self.one(scenario([(100.5, 101, 99, 100), (88, 89, 87, 88)]))
        self.assertEqual(t["exit_reason"], "stop_gap")
        self.assertLess(t["r_gross"], -1.0)
        self.assertAlmostEqual(t["exit_price"], 88)

    def test_a_gap_under_the_limit_fills_at_the_open(self):
        t = self.one(scenario([(98, 99, 97.5, 98.5)] + [(98.5, 99, 98, 98.5)] * 10))
        self.assertAlmostEqual(t["fill_price"], 98)

    def test_time_stop_on_the_seventh_trading_day(self):
        bars = scenario([(100.5, 101, 99, 100)] + [(100, 101, 99.6, 100.5)] * 10)
        t = self.one(bars)
        self.assertEqual(t["exit_reason"], "time")
        self.assertEqual(t["exit_i"] - t["fill_i"], 7)
        self.assertAlmostEqual(t["exit_price"], 100.5)

    def test_short_is_the_mirror(self):
        bars = [{"t": b["t"], "day": b["day"], "o": 200 - b["o"], "h": 200 - b["l"], "l": 200 - b["h"],
                 "c": 200 - b["c"], "v": b["v"]} for b in scenario()]
        t = self.one(bars)
        self.assertEqual((t["side"], t["exit_reason"]), ("short", "target"))
        self.assertAlmostEqual(t["entry"], 100.5)
        self.assertGreater(t["stop"], t["entry"])
        self.assertLess(t["target"], t["entry"])
        self.assertAlmostEqual(t["r_gross"], 2.0)
        self.assertLess(ss.net_r(t, 0.1), 2.0)

    def test_no_look_ahead(self):
        # later bars never change an earlier setup, and an unconfirmed swing makes no setup
        full = ss.run_symbol(scenario())[0]
        cut = ss.run_symbol(scenario()[:44])[0]
        self.assertEqual(full, cut)
        self.assertEqual(ss.run_symbol(scenario()[:39]), [])  # no order before the bar after the MSS closes

    def test_mss_on_a_shorter_fractal(self):
        # a 2-bar fractal is a swing high sooner: same sweep, same setup here, the MSS can come earlier
        t = self.one(scenario(), params={"mss_swing_len": 2})
        self.assertEqual((t["side"], t["status"]), ("long", "filled"))
        self.assertEqual(ss.PARAMS["mss_swing_len"], None)    # the literal rule stays the default

    def test_funnel_counts_the_sweeps(self):
        funnel = {}
        ss.run_symbol(scenario(), funnel=funnel)
        self.assertEqual((funnel[("long", "sweeps")], funnel[("long", "mss")]), (1, 1))
        expired = {}                                           # no close over the swing high in 10 bars
        bars = scenario()
        for b in bars[38:]:
            b.update(o=97.5, h=98.0, l=96.5, c=97.5)
        ss.run_symbol(bars, funnel=expired)
        self.assertEqual(expired.get(("long", "mss"), 0), 0)
        self.assertEqual(expired[("long", "expired")], 1)

    def test_warm_up_setups_are_left_out(self):
        bars = scenario()
        self.assertEqual(ss.run_symbol(bars, start_day=bars[40]["day"]), [])

    def test_one_setup_at_a_time(self):
        # while the order works and the trade runs, a second sweep is ignored
        out = ss.run_symbol(scenario())
        self.assertEqual(len(out), 1)

    def test_summary_and_drawdown(self):
        mk = lambda r, d: {"status": "filled", "r_gross": r, "fill_price": 100.0, "exit_price": 100.0, "risk": 1.0,
                           "exit_t": d, "fill_t": d, "exit_reason": "target" if r > 0 else "stop"}
        ts = [mk(2, 1), mk(-1, 2), mk(-1, 3), mk(2, 4), {"status": "expired"}]
        s = ss.summarize(ts, 0.0)
        self.assertEqual((s["setups"], s["filled"]), (5, 4))
        self.assertAlmostEqual(s["exp"], 0.5)
        self.assertAlmostEqual(s["pf"], 2.0)
        self.assertAlmostEqual(s["dd"], 2.0)
        self.assertAlmostEqual(s["inv_pct"], 20.0)


class Offline(unittest.TestCase):
    def test_report_and_csv_on_saved_daily_charts(self):
        tmp = tempfile.mkdtemp()
        try:
            for sym in ("AAPL", "TSLA"):
                shutil.copy(os.path.join(FIX, "trader-timemachine", "%s-5y1d.json.gz" % sym),
                            os.path.join(tmp, "%s-1d.json.gz" % sym))
            rep, csvp = os.path.join(tmp, "r.md"), os.path.join(tmp, "t.csv")
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = ss.main(["--offline", tmp, "--symbols", "AAPL,TSLA,NOPE", "--interval", "1d",
                                "--now", "2026-10-30 17:00", "--baseline-draws", "20", "--report", rep,
                                "--csv", csvp])
            self.assertEqual(code, 0, err.getvalue())
            with open(rep, encoding="utf-8") as fh:
                text = fh.read()
            for s in ("## Velas diarias", "LARGOS fuera de muestra", "CORTOS (solo backtest)", "Linea base al azar",
                      "Por rango de calidad Q", "Veredicto", "NOPE", "menos de 30"):
                self.assertIn(s, text)
            self.assertNotIn("\u2014", text)
            with open(csvp, encoding="utf-8") as fh:
                lines = fh.read().splitlines()
            self.assertTrue(lines[0].startswith("interval,rule,symbol,side,period"))
            self.assertIn("## Resumen", text)
            self.assertIn("Veredicto general", text)
            self.assertIn("Embudo largos", text)
            self.assertIn("regla literal (MSS sobre swing N=5)", text)
            self.assertIn("variante pre-registrada (MSS sobre fractal de 2 velas)", text)
            self.assertEqual({l.split(",")[1] for l in lines[1:]} <= {"literal", "fractal2"}, True)
            self.assertGreater(len(lines), 1)
        finally:
            shutil.rmtree(tmp)

    def test_hourly_bars_take_the_daily_dividend_factor(self):
        day = datetime.date(2024, 3, 4)
        ts = int((datetime.datetime(2024, 3, 4, 15, 30) - ss.EPOCH).total_seconds())   # 10:30 New York
        res = {"timestamp": [ts], "indicators": {"quote": [{"open": [10.0], "high": [11.0], "low": [9.0],
                                                            "close": [10.0], "volume": [5]}]}}
        bars, dropped = ss.parse_chart(res, day, factors={day: 0.5})
        self.assertEqual((len(bars), dropped), (1, 0))
        self.assertAlmostEqual(bars[0]["c"], 5.0)
        self.assertEqual(bars[0]["t"].hour, 10)

    def test_intraday_keeps_the_regular_session_only(self):
        day = datetime.date(2024, 3, 4)
        stamps = [int((datetime.datetime(2024, 3, 4, h, m) - ss.EPOCH).total_seconds())
                  for h, m in ((13, 0), (14, 25), (14, 30), (20, 55), (21, 0))]   # 08:00, 09:25, 09:30, 15:55, 16:00
        q = {k: [10.0] * 5 for k in ("open", "high", "low", "close")}
        q["volume"] = [1] * 5
        bars, _ = ss.parse_chart({"timestamp": stamps, "indicators": {"quote": [q]}}, day, factors={day: 1.0})
        self.assertEqual([b["t"].strftime("%H:%M") for b in bars], ["09:30", "15:55"])

    def test_five_minute_bars_offline(self):
        tmp = tempfile.mkdtemp()
        try:
            shutil.copy(os.path.join(FIX, "trader-timemachine", "TSLA-5y1d.json.gz"), os.path.join(tmp, "TSLA-1d.json.gz"))
            shutil.copy(os.path.join(FIX, "trader-timemachine", "TSLA-60d5m.json.gz"), os.path.join(tmp, "TSLA-5m.json.gz"))
            rep = os.path.join(tmp, "r.md")
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = ss.main(["--offline", tmp, "--symbols", "TSLA", "--interval", "5m", "--now", "2026-10-30 17:00",
                                "--baseline-draws", "10", "--report", rep])
            self.assertEqual(code, 0, err.getvalue())
            with open(rep, encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn("## Velas de 5 minutos, regla literal", text)
            self.assertIn("solo la sesion regular", text)
            self.assertIn("los 60 dias que entrega Yahoo", text)
        finally:
            shutil.rmtree(tmp)

    def test_unknown_interval_is_refused(self):
        with redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                ss.main(["--interval", "2m"])

    def test_missing_prices_are_dropped(self):
        res = {"timestamp": [1704290400, 1704376800],
               "indicators": {"quote": [{"open": [1, None], "high": [2, None], "low": [0.5, None], "close": [1.5, None],
                                         "volume": [1, 0]}], "adjclose": [{"adjclose": [0.75, None]}]}}
        bars, dropped = ss.parse_chart(res, datetime.date(2030, 1, 1))
        self.assertEqual((len(bars), dropped), (1, 1))
        self.assertAlmostEqual(bars[0]["c"], 0.75)
        self.assertAlmostEqual(bars[0]["h"], 1.0)


if __name__ == "__main__":
    unittest.main()
