"""Offline, artificial R paths only. No accounts or network."""
import datetime as dt
import io
import math
import statistics
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from _load import load

cx = load("trader-analyst", "orb_context")
D = cx.START
NEXT = D + dt.timedelta(days=1)


def bar(day, hm, c, high=None, low=None):
    return dict(t=dt.datetime.combine(day, dt.time.fromisoformat(hm)), o=c, c=c,
                l=c if low is None else low, h=c if high is None else high)


def session(day, direction):
    return [bar(day, hm, 10, 11, 9) for hm in ("09:30", "09:35", "09:55")] + [
        bar(day, hm, 10 + 2 * direction) for hm in ("10:00", "10:05", "15:25", "15:55")]


def run_path(bars, days, mode="motor"):
    boxes = {day: (11, 9) for day in days}
    regime = {d: dict.fromkeys(cx.GRID["sma"], False) for d in days}
    return cx.symbol_runs("QQQ", bars, days, {}, boxes, {}, regime, mode)


class Signals(unittest.TestCase):
    def test_market_known_as_of_yesterday(self):
        hist = {D - dt.timedelta(days=i): 10 for i in range(1, 221)}
        hist[D - dt.timedelta(days=1)] = 9
        self.assertTrue(cx.regimes(dict(list(hist.items()) + [(D, 20)]))[D][200])
        hist[D] = 20
        hist[NEXT] = 1
        self.assertFalse(cx.regimes(hist)[NEXT][200])
        self.assertRaises(ValueError, cx.regimes, {D: 1})

    def test_never_count_self_simultaneous_or_future(self):
        t = dt.datetime.combine(D, dt.time(10, 10))
        first = {s: {D: (t + dt.timedelta(minutes=i), -1)}
                 for s, i in zip(cx.SYMS, (-10, -5, 0, 5))}
        self.assertEqual(cx.prior_shorts(first, "QQQ", t), 1)
        self.assertFalse(cx.allow(("previos", 2), -1, {}, 1))
        self.assertTrue(cx.allow(("previos", 2), -1, {}, 2))
        self.assertTrue(cx.allow(("sma", 200), 1, {}, 0))
        self.assertTrue(cx.allow(("previos", 3), 1, {}, 0))

    def test_skipping_releases_next_day_only_in_free_replay(self):
        rows = run_path(session(D, -1) + session(NEXT, 1), [D, NEXT])
        self.assertEqual(len(rows["base"]), 2)  # stopped at 09:30, can trade again
        # Keep the earlier short alive through the second day's entry window.
        path = session(D, -1) + session(NEXT, -1)
        for b in path[7:10]:
            b.update(h=10, l=9, o=10, c=10)
        rows = run_path(path, [D, NEXT])
        self.assertEqual(len(rows["base"]), 1)
        self.assertEqual(rows["pares", "sma-200"], [])
        # A new long inside the original stop can now open on the freed day.
        for b in path[10:]:
            b.update(h=10.5, l=10.5, o=10.5, c=10.5)
        bear = {d: dict.fromkeys(cx.GRID["sma"], False) for d in (D, NEXT)}
        rows = cx.symbol_runs("QQQ", path, [D, NEXT], {}, {D: (11, 9), NEXT: (10, 9)}, {}, bear, "motor")
        self.assertEqual(len(rows["base"]), 1)
        self.assertEqual(rows["pares", "sma-200"], [])
        self.assertEqual([t["day"] for t in rows["libre", "sma-200"]], [NEXT.isoformat()])

    def test_no_second_chance_after_rejection(self):
        path = session(D, -1)
        path[4:] = session(D, 1)[4:]
        rows = run_path(path, [D])
        self.assertEqual(rows["libre", "sma-200"], [])
        # exploratory: the rejected short skips the shorts only, the later long of the base still counts
        path.insert(5, bar(D, "10:10", 12))
        rows = run_path(path, [D])
        self.assertEqual(rows["libre", "sma-200"], [])
        self.assertEqual([t["dir"] for t in rows[cx.EXPLORE, "sma-200"]], [1])
        self.assertEqual([t["dir"] for t in rows[cx.EXPLORE, "previos-2"]], [1])

    def test_only_open_is_eligible_at_1300(self):
        bars = [bar(D, "12:55", 12), bar(D, "13:00", 13, 13, 11)]
        self.assertIsNone(cx.fill(bars, 0, 1, 9, [0, 1], True))
        bars[1]["o"] = 12
        self.assertEqual(cx.fill(bars, 0, 1, 9, [0, 1], True), (1, 12))
        self.assertIsNone(cx.fill(bars, 0, 1, 9, [0, 1], False))

    def test_no_extra_hours_in_regular_exits(self):
        bars = session(D, 1) + [bar(D, "17:00", 8)] + session(NEXT, 1)
        for b in bars[8:]:
            b.update(o=12, h=12, l=12, c=12)
        self.assertLess(run_path(bars, [D, NEXT])["base"][0]["net"], -1)
        self.assertGreater(run_path(bars, [D, NEXT], "regular")["base"][0]["net"], -1)
        self.assertEqual(cx.session_end(dt.date(2026, 11, 27)), dt.time(13))


class Exits(unittest.TestCase):
    def test_runner_buffer_in_both_directions(self):
        for k in (1, -1):
            bars = [bar(D, "10:05", 10), bar(D, "10:10", 10 + k * 1.7),
                    bar(NEXT, "09:55", 10 + k * 2), bar(NEXT, "10:00", 10 + k * 0.2)]
            pb = {NEXT: (12, 11) if k == 1 else (9, 8)}
            for pad in (0, .5):
                bars[-1]["o"] = 10 + 2 * k
                bars[-1]["h" if k > 0 else "l"] = bars[-1]["o"]
                r, _, _ = cx.outcome(bars, 0, k, 10, 10-k, 10, 3, pb, pad, False)
                self.assertAlmostEqual(r, .7 * 1.7 + .3 * (1-pad))

    def test_signal_target_differs_from_fill_target(self):
        bars = [bar(D, "10:05", 10.1), bar(D, "10:10", 11.8), bar(D, "10:15", 10.1)]
        args = bars, 0, 1, 10.1, 9, 10, 2, {}, 0
        self.assertAlmostEqual(cx.outcome(*args, False)[0], 0)
        self.assertAlmostEqual(cx.outcome(*args, True)[0], .7 * 1.7 / 1.1)

    def test_motor_parity_and_cost(self):
        path = session(D, 1)
        path[-1]["c"] = path[-1]["h"] = 13
        actual = run_path(path, [D])["base"][0]["net"]
        ref = cx.orb.run(path, dict(cx.se.LIVE, min_box_bars=3, block_after_loss=False))[0]
        self.assertAlmostEqual(actual, cx.se.validate.net_r(ref["R"], ref["risk_pct"], .01))


class Corrections(unittest.TestCase):
    def test_walk_matches_shortexit_without_pass_timing(self):
        import random
        rng = random.Random(3)
        for k in (1, -1):
            for _ in range(200):
                bars, px = [], 100.0
                for day in (D, NEXT, NEXT + dt.timedelta(days=1)):
                    for hm in ("08:00", "09:30", "09:55", "10:00", "11:00", "15:55"):
                        o = px
                        px += rng.gauss(0, 1)
                        bars.append(dict(t=dt.datetime.combine(day, dt.time.fromisoformat(hm)), o=o, c=px,
                                         h=max(o, px) + abs(rng.gauss(0, .5)), l=min(o, px) - abs(rng.gauss(0, .5))))
                pb = {NEXT: (101, 99), NEXT + dt.timedelta(days=1): (103, 98)}
                ex = dict(cx.se.TODAY)
                stop = 100 - 2 * k
                ref = cx.se.walk(bars, 0, k, 100, stop, len(bars) - 1, ex, pb)
                self.assertEqual(cx.walk(bars, 0, k, 100, stop, len(bars) - 1, ex, pb)[:3], ref)

    def test_pass_timing_trails_on_a_premarket_close(self):
        # A short after its 70%: before the open the price sits under yesterday's box high (a bot pass trails
        # there), then it opens above it. Once a day at 09:55 the backtest never trails; the bot is stopped.
        bars = [bar(D, "10:05", 10), dict(bar(D, "10:10", 8.2, 10, 8.2), o=9.9),
                bar(NEXT, "08:30", 9.4), bar(NEXT, "09:55", 9.6, 9.7, 9.5), bar(NEXT, "10:00", 9.6, 9.7, 9.5),
                bar(NEXT, "15:55", 9.0)]
        pb = {NEXT: (9.5, 9.0)}
        ex = dict(cx.se.TODAY)
        once = cx.walk(bars, 0, -1, 10, 11, len(bars) - 1, ex, pb)
        each = cx.walk(bars, 0, -1, 10, 11, len(bars) - 1, ex, pb, per_pass=True)
        self.assertAlmostEqual(once[0], .7 * 1.7 + .3 * 1.0)          # runner out at the last close, 9.0
        self.assertAlmostEqual(each[0], .7 * 1.7 + .3 * .4)           # 09:55 opens past 9.5: out at its open
        self.assertEqual(once[3][0], 1)
        # regular-hours bars only: the premarket close comes through `pre`
        rth = [b for b in bars if b["t"].time() >= dt.time(9, 30)]
        got = cx.walk(rth, 0, -1, 10, 11, len(rth) - 1, ex, pb, per_pass=True, pre={NEXT: [9.4]})
        self.assertAlmostEqual(got[0], each[0])
        self.assertAlmostEqual(cx.walk(rth, 0, -1, 10, 11, len(rth) - 1, ex, pb, per_pass=True, pre={})[0],
                               once[0])

    def test_portfolio_money_rules(self):
        cal = [D, NEXT]
        t = dict(sym="QQQ", dir=1, px=100.0, stop=99.0, risk_pct=1.0, net=1.0,
                 entry_t=dt.datetime.combine(D, dt.time(10)), exit_t=dt.datetime.combine(NEXT, dt.time(11)),
                 part=None)
        closes = {"QQQ": {D: 100.5, NEXT: 101.0}}
        res = cx.portfolio([t], closes, cal)
        # 0.25% risk on a 1% stop is 25% of the equity: fits the cap. Marked at +0.5R the first night.
        self.assertAlmostEqual(res["curve"][0][1], 1 + .0025 * .5)
        self.assertAlmostEqual(res["curve"][1][1], 1.0025)
        self.assertEqual((res["taken"], res["cut"]), (1, 0))
        self.assertAlmostEqual(res["expo"][0], 25 / 1.00125)
        wide = dict(t, risk_pct=0.5, stop=99.5)
        self.assertEqual(cx.portfolio([wide], closes, cal)["cut"], 1)
        st = cx.curve_stats(cal, [1.0, 1.1])
        self.assertAlmostEqual(st["total"], 10)
        self.assertEqual(st["dd"], 0)


class Protocol(unittest.TestCase):
    def test_monthly_sharpe_and_zero_month(self):
        days = ["2020-01-01", "2020-02-03", "2020-03-02"]
        rows = [dict(net=x, day=d, same_day_stop=False) for x, d in zip([2, -1], days[::2])]
        v = cx.monthly_values(rows, [d[:7] for d in days])
        self.assertEqual(v, [2, 0, -1])
        n, pct, avg, total, dd, sh, sha, _, pf, dur = cx.metrics(rows, days, v)
        self.assertEqual((n, pct, avg, total, dd, pf, dur), (2, 50, .5, 1, 1, 2, 0))
        self.assertAlmostEqual(sha, sh * math.sqrt(12))
        self.assertAlmostEqual(sh, statistics.mean(v) / statistics.stdev(v))
        self.assertAlmostEqual(cx.se.paired_t(v), sh * math.sqrt(3))
        self.assertEqual(cx.bucket("2025-12-12", 11)[:7], "2026-01")

    def test_family_includes_every_contrast_and_zero_variance(self):
        x = {k: [0, 0, 0] for k in cx.RULES}
        self.assertEqual(cx.inference(x, 50)[1], 1)
        x["sma-200"] = [2, 4, 3]
        with patch.object(cx.ts, "reality_check", wraps=cx.ts.reality_check) as rc:
            test = cx.inference(x, 50)
            self.assertEqual(set(rc.call_args.args[0]), set(cx.RULES))
        self.assertEqual(test, cx.inference(x, 50))
        self.assertEqual(test[2]["margen-0.5"], 1)

    def test_concentration_and_common_indices(self):
        self.assertEqual(cx.without_best([100, 1, 1, 1, 1, -1]), -1)
        parts = {p: {(m, v, r): dict(pos=set(cx.SYMS), delta=1, robust=True, p=.01)
                     for m in cx.MODES for v in cx.VIEWS for r in cx.RULES} for p in ("desc", "valid")}
        self.assertTrue(cx.passes(parts, "sma"))
        parts["valid"]["motor", "pares", "sma-220"]["delta"] = -1
        self.assertFalse(cx.passes(parts, "sma"))
        parts["desc"]["regular", "libre", "previos-2"]["pos"].remove("QQQ")
        parts["valid"]["regular", "libre", "previos-2"]["pos"].remove("SPY")
        self.assertFalse(cx.passes(parts, "previos"))

    def test_no_silent_yahoo_fallback(self):
        with patch.object(cx.study.scan._marketdata(), "enabled", return_value=False), \
                patch.object(cx.study, "fetch") as fetch, redirect_stderr(io.StringIO()):
            self.assertEqual(cx.main([]), 1)
            fetch.assert_not_called()

    def test_no_leak_across_cut_and_report(self):
        cal = [D + dt.timedelta(days=i) for i in range(5)]
        data = {s: sum((session(d, 1) for d in cal), []) for s in cx.SYMS}
        boxes = {s: {d: (11, 9) for d in cal} for s in cx.SYMS}
        bear = {d: dict.fromkeys(cx.GRID["sma"], False) for d in cal}
        runs = cx.simulate(data, cal, boxes, {}, bear)
        for bars in data.values():
            for b in bars[21:]:
                b.update(h=22, l=22, c=22, o=22)
        other = cx.simulate(data, cal, boxes, {}, bear)
        def discovery(trades):
            return [t for t in trades if t["day"] < cal[3].isoformat()]
        for key in runs:
            self.assertEqual(discovery(runs[key]), discovery(other[key]))
        # every execution variant is run once per index and period, like the base
        for name in cx.EXEC:
            self.assertEqual(len(runs["exec", name]), len(runs["motor", "base", "base"]))
        buf = io.StringIO()
        with redirect_stdout(buf):
            cx.report_period(runs, "desc", [d.isoformat() for d in cal], 5)
        self.assertIn("36 contrastes", buf.getvalue())
        self.assertIn("regular pares margen-0.5 DIA C", buf.getvalue())
        self.assertNotIn("entry", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
