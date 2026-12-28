"""trader-alerts/dashboard_data.py: the encryption the site undoes in the browser, the trades rebuilt from the
paper orders, the public market data, and that it only reads (no orders) and never publishes the account in
clear."""

import datetime
import json
import os
import re
import tempfile
import unittest

from _load import load, ROOT

dash = load("trader-alerts", "dashboard_data")
DAY = datetime.date(2026, 11, 17)


def bars(moves, start="08:30", end="12:00", base=100.0):
    out, t = [], datetime.datetime.combine(DAY, datetime.time(*map(int, start.split(":"))))
    stop = datetime.datetime.combine(DAY, datetime.time(*map(int, end.split(":"))))
    while t <= stop:
        o, h, l, c = moves.get(t.strftime("%H:%M"), (base, base + 0.1, base - 0.1, base))
        out.append({"t": t, "o": o, "h": h, "l": l, "c": c})
        t += datetime.timedelta(minutes=5)
    return out


class Crypto(unittest.TestCase):
    def test_round_trip_and_wrong_passphrase(self):
        doc = {"account": {"equity": 100412.5}, "trades": [{"symbol": "QQQ", "R": 1.19}], "texto": "ñandú"}
        enc = dash.encrypt(doc, "una frase larga de prueba", rounds=1000)
        self.assertEqual(dash.decrypt(enc, "una frase larga de prueba"), doc)
        with self.assertRaises(ValueError):
            dash.decrypt(enc, "otra frase")
        self.assertNotIn("100412", json.dumps(enc))
        self.assertNotIn("QQQ", json.dumps(enc))

    def test_fresh_salt_and_nonce(self):
        a, b = dash.encrypt({"x": 1}, "frase de prueba 123", 1000), dash.encrypt({"x": 1}, "frase de prueba 123", 1000)
        self.assertNotEqual((a["salt"], a["nonce"], a["ct"]), (b["salt"], b["nonce"], b["ct"]))

    def test_known_keystream(self):
        # the site's decryptDoc computes HMAC-SHA256(k1, nonce || uint32 big-endian i): pin that layout
        import hashlib
        import hmac
        k, n = b"k" * 32, b"n" * 16
        self.assertEqual(dash._keystream(k, n, 40)[:32], hmac.new(k, n + b"\x00\x00\x00\x00", hashlib.sha256).digest())
        self.assertEqual(dash._keystream(k, n, 40)[32:], hmac.new(k, n + b"\x00\x00\x00\x01", hashlib.sha256).digest()[:8])


class Public(unittest.TestCase):
    def test_today(self):
        b = bars({"09:00": (100, 101, 99, 100), "10:10": (100, 102.5, 100, 102)})
        now = dash.scan.eastern_to_utc(datetime.datetime.combine(DAY, datetime.time(10, 20)))
        doc = dash.today_doc({"QQQ": b}, now)
        q = doc["symbols"]["QQQ"]
        self.assertEqual(doc["session"], "2026-11-17")
        self.assertEqual((q["box"]["high"], q["box"]["low"]), (101, 99))
        self.assertEqual((q["signal"]["dir"], q["signal"]["close"], q["signal"]["stop"]), (1, 102, 99))
        self.assertEqual(q["signal"]["partial"], round(102 + 1.7 * 3, 2))
        self.assertTrue(doc["market_open"])

    def test_paths_are_relative_moves(self):
        b = bars({"09:00": (100, 101, 99, 100.5)})
        p = dash.paths_doc({"QQQ": b})["symbols"]["QQQ"][0]
        self.assertEqual(p["day"], "2026-11-17")
        i = [k for k, x in enumerate(b) if x["t"].strftime("%H:%M") == "09:00"][0]
        self.assertEqual(p["bars"][i - 1], [1000, -1000, 500])      # vs the previous close of 100


    def test_history_keeps_the_session_hours(self):
        b = bars({"09:00": (100, 101, 99, 100.5)})
        h = dash.history_doc({"QQQ": b}, datetime.datetime(2026, 11, 17, 21, 0))["symbols"]["QQQ"]
        times = [dash.datetime.datetime.utcfromtimestamp(x[0]).time() for x in h]
        self.assertTrue(h and min(times) >= datetime.time(9, 0) and max(times) < datetime.time(16, 0))


class Trades(unittest.TestCase):
    def test_rebuilt_from_orders(self):
        orders = [
            {"client_order_id": "orb-SPY-20261112-in", "status": "filled", "side": "buy", "filled_avg_price": "740.10",
             "filled_qty": "60", "qty": "60", "type": "market", "filled_at": "2026-11-12T15:40:02Z"},
            {"client_order_id": "orb-SPY-20261112-tp", "status": "filled", "side": "sell", "filled_avg_price": "745.03",
             "filled_qty": "42", "type": "limit", "filled_at": "2026-11-12T18:00:00Z",
             "legs": [{"status": "canceled", "type": "stop", "stop_price": "737.20", "side": "sell"}]},
            {"client_order_id": "orb-SPY-20261112-run", "status": "replaced", "side": "sell", "type": "stop", "stop_price": "737.20"},
            {"client_order_id": "orb-SPY-20261112-run-be", "status": "filled", "side": "sell", "type": "stop",
             "stop_price": "740.10", "filled_avg_price": "740.10", "filled_qty": "18", "filled_at": "2026-11-13T15:00:00Z"},
            {"client_order_id": "something-else", "status": "filled"},
        ]
        t, = dash.trades_from_orders(orders)
        self.assertEqual((t["symbol"], t["day"], t["side"], t["entry"], t["stop"]), ("SPY", "2026-11-12", "largo", 740.10, 737.20))
        self.assertTrue(t["partial_done"])
        self.assertFalse(t["open"])
        # 42 x 4.93 + 18 x 0 over 60 x 2.90
        self.assertAlmostEqual(t["realized_R"], round(42 * 4.93 / (60 * 2.9), 3), places=3)
        self.assertEqual(sorted(x["kind"] for x in t["exits"]), ["run-be", "tp"])   # what the site names each exit
        self.assertEqual((t["tp_price"], t["tp_status"], t["stops_now"]), (None, "filled", []))

    def test_a_trim_cancelled_after_a_partial_fill_still_counts(self):
        # the size trim: an immediate-or-cancel limit that sold 30 of 50 ends "canceled"; the exits put back
        # (b1300) then stopped the other 70 out. Nothing is left: the trade is closed, with all 100 counted
        orders = [
            {"client_order_id": "orb-DIA-20261203-in", "status": "filled", "side": "buy", "filled_avg_price": "500.00",
             "filled_qty": "100", "qty": "100", "filled_at": "2026-12-03T15:10:00Z"},
            {"client_order_id": "orb-DIA-20261203-tp", "status": "canceled", "side": "sell", "type": "limit",
             "limit_price": "503.40", "qty": "70", "filled_qty": "0",
             "legs": [{"status": "canceled", "type": "stop", "stop_price": "498.00", "side": "sell", "qty": "70"}]},
            {"client_order_id": "orb-DIA-20261203-run", "status": "canceled", "side": "sell", "type": "stop",
             "stop_price": "498.00", "qty": "30", "filled_qty": "0"},
            {"client_order_id": "orb-DIA-20261203-trim1300", "status": "canceled", "side": "sell", "type": "limit",
             "qty": "50", "filled_qty": "30", "filled_avg_price": "500.20", "filled_at": None,
             "canceled_at": "2026-12-03T18:00:02Z", "updated_at": "2026-12-03T18:00:02Z"},
            {"client_order_id": "orb-DIA-20261203-b1300-tp", "status": "canceled", "side": "sell", "type": "limit",
             "limit_price": "503.40", "qty": "49", "filled_qty": "0", "submitted_at": "2026-12-03T18:00:05Z",
             "legs": [{"status": "filled", "type": "stop", "stop_price": "498.00", "side": "sell", "qty": "49",
                       "filled_qty": "49", "filled_avg_price": "498.00", "filled_at": "2026-12-04T20:03:00Z"}]},
            {"client_order_id": "orb-DIA-20261203-run-b1300", "status": "filled", "side": "sell", "type": "stop",
             "stop_price": "498.00", "qty": "21", "filled_qty": "21", "filled_avg_price": "498.00",
             "filled_at": "2026-12-04T20:03:00Z"},
        ]
        t, = dash.trades_from_orders(orders)
        self.assertFalse(t["open"])
        self.assertEqual(t["closed_qty"], 100)
        self.assertAlmostEqual(t["realized_R"], round((30 * 0.2 - 70 * 2.0) / (100 * 2.0), 3), places=3)
        self.assertEqual(t["closed_at"], "2026-12-04T20:03:00Z")
        trim, = [x for x in t["exits"] if x["kind"] == "trim1300"]
        self.assertEqual(trim["time"], "2026-12-03T18:00:02Z")

    def test_r_uses_the_first_stop_not_a_moved_one(self):
        orders = [   # newest first, as Alpaca lists them
            {"client_order_id": "orb-QQQ-20261119-run-m1050", "status": "filled", "side": "buy", "type": "stop",
             "stop_price": "660.66", "filled_avg_price": "660.66", "filled_qty": "9", "filled_at": "2026-11-23T14:30:00Z",
             "created_at": "2026-11-20T15:50:00Z"},
            {"client_order_id": "orb-QQQ-20261119-run", "status": "replaced", "side": "buy", "type": "stop",
             "stop_price": "670.00", "qty": "9", "created_at": "2026-11-19T15:40:10Z"},
            {"client_order_id": "orb-QQQ-20261119-tp", "status": "filled", "side": "buy", "type": "limit",
             "filled_avg_price": "663.20", "filled_qty": "21", "filled_at": "2026-11-19T17:00:00Z",
             "legs": [{"status": "canceled", "type": "stop", "stop_price": "670.00", "side": "buy"}]},
            {"client_order_id": "orb-QQQ-20261119-in", "status": "filled", "side": "sell", "filled_avg_price": "667.45",
             "filled_qty": "30", "qty": "30", "filled_at": "2026-11-19T15:40:05Z"},
        ]
        t, = dash.trades_from_orders(orders)
        self.assertEqual(t["stop"], 670.0)
        self.assertAlmostEqual(t["realized_R"], round((21 * 4.25 + 9 * 6.79) / (30 * 2.55), 3), places=3)

    def test_target_and_stops_in_force(self):
        orders = [
            {"client_order_id": "orb-QQQ-20261119-in", "status": "filled", "side": "sell", "filled_avg_price": "667.45",
             "filled_qty": "30", "qty": "30", "filled_at": "2026-11-19T15:40:05Z"},
            {"client_order_id": "orb-QQQ-20261119-tp", "status": "new", "side": "buy", "type": "limit", "limit_price": "663.25",
             "order_class": "oco", "qty": "21",
             "legs": [{"status": "held", "type": "stop", "stop_price": "670.00", "side": "buy", "qty": "21"}]},
            {"client_order_id": "orb-QQQ-20261119-run", "status": "new", "side": "buy", "type": "stop", "stop_price": "670.00", "qty": "9"},
        ]
        t, = dash.trades_from_orders(orders)
        self.assertEqual(t["tp_price"], 663.25)
        self.assertEqual(sorted((x["price"], x["qty"]) for x in t["stops_now"]), [(670.0, 9.0), (670.0, 21.0)])


class HandOrders(unittest.TestCase):
    """Orders edited or placed on Alpaca's page have a random client id: the panel still counts them."""
    K = "orb-QQQ-20261217-"

    def o(self, id_, name, side="sell", type_="stop", status="new", qty="9", at="2026-12-18T15:00:00Z", **k):
        got = {"filled_qty": qty, "filled_at": at} if status == "filled" else {"filled_qty": "0"}
        return dict(dict({"id": id_, "symbol": "QQQ", "client_order_id": name, "side": side, "type": type_,
                          "status": status, "qty": qty, "submitted_at": at}, **got), **k)

    def base(self, be="replaced"):
        return [self.o("e", self.K + "in", "buy", "limit", "filled", "30", "2026-12-17T15:10:00Z", filled_avg_price="100"),
                self.o("r", self.K + "run", status="replaced", stop_price="98", at="2026-12-17T15:11:00Z"),
                self.o("t", self.K + "tp", "sell", "limit", "filled", "21", "2026-12-17T16:00:00Z",
                       filled_avg_price="103.4", limit_price="103.4"),
                self.o("b", self.K + "run-be", status=be, stop_price="100", replaces="r")]

    def one(self, orders):
        t, = dash.trades_from_orders(list(reversed(orders)))
        return t

    def test_an_edited_stop_shows_at_its_new_level(self):
        t = self.one(self.base() + [self.o("h1", "x1", status="replaced", stop_price="101", replaces="b"),
                                    self.o("h2", "x2", stop_price="102", replaces="h1")])
        self.assertEqual([(x["price"], x["qty"], x["kind"]) for x in t["stops_now"]], [(102.0, 9.0, "run-mano")])
        self.assertEqual((t["open"], t["stop"]), (True, 98.0))             # 1R is still the first stop

    def test_an_edited_stop_that_fills_closes_the_trade(self):
        t = self.one(self.base() + [self.o("h", "x", status="filled", stop_price="102", filled_avg_price="102", replaces="b")])
        self.assertFalse(t["open"])
        self.assertAlmostEqual(t["realized_R"], (21 * 3.4 + 9 * 2) / (30 * 2.0), places=3)
        self.assertEqual(dash.orb.exit_name(t["exits"][-1]["kind"]), "\U0001F6D1 stop movido a mano")

    def test_liquidate_and_a_new_hand_stop(self):
        t = self.one(self.base("canceled") + [self.o("n", "x", stop_price="101.5")])
        self.assertEqual([x["price"] for x in t["stops_now"]], [101.5])
        t = self.one(self.base("canceled") + [self.o("n", "x", status="canceled", stop_price="101.5"),
                                              self.o("l", "y", type_="market", status="filled", filled_avg_price="104")])
        self.assertEqual((t["open"], t["exits"][-1]["kind"], t["closed_at"]), (False, "man-alpaca", "2026-12-18T15:00:00Z"))

    def test_an_edited_70_percent_is_still_the_70_percent(self):
        os_ = self.base("new")
        os_[2] = self.o("t", self.K + "tp", "sell", "limit", "replaced", "21", "2026-12-17T15:11:00Z", limit_price="103.4")
        t = self.one(os_ + [self.o("h", "x", type_="limit", status="filled", qty="21", limit_price="103",
                                   filled_avg_price="103", replaces="t")])
        self.assertEqual((t["partial_done"], t["open"], t["tp_price"], t["closed_qty"]), (True, True, 103.0, 21.0))

    def test_what_is_not_the_trades_stays_out(self):
        full = self.base("new")
        full[3] = self.o("b", self.K + "run-be", status="filled", stop_price="100", filled_avg_price="100")
        want = self.one(full)
        others = [self.o("s", "swing-QQQ-1", status="filled", filled_avg_price="90"),
                  self.o("s2", "x", status="filled", filled_avg_price="90", replaces="s"),
                  self.o("z", "y", type_="market", status="filled", filled_avg_price="90"),            # nothing left
                  self.o("w", "w", stop_price="95"),
                  self.o("i", "v", symbol="IWM", type_="market", status="filled", filled_avg_price="90"),
                  self.o("p", "u", type_="market", status="filled", filled_avg_price="90", at="2026-12-01T15:00:00Z"),
                  self.o("a", "t", "buy", "market", "filled", filled_avg_price="90")]
        self.assertEqual(self.one(full + others), want)

    def test_more_shares_than_the_trade_had(self):
        t = self.one(self.base("canceled") + [self.o("l", "y", type_="market", status="filled", qty="50", filled_avg_price="104")])
        self.assertEqual((t["closed_qty"], t["open"], t["exits"][-1]["qty"]), (30.0, False, 9.0))


class Swing(unittest.TestCase):
    def test_swing_doc(self):
        class Api(object):
            def account(self):
                return {"equity": "100500", "last_equity": "100000", "cash": "40000"}

            def positions(self):
                return [{"symbol": "AAPL", "current_price": "360", "unrealized_pl": "55"}]
        state = {"trades": {
            "a": {"symbol": "AAPL", "side": "buy", "setup": "breakout20", "status": "open", "entry_fill": 354.65,
                  "risk_per_share": 21.09, "stop": 333.56, "target": 541.35, "order_id": "secret-id"},
            "b": {"symbol": "KO", "side": "buy", "setup": "rsi2", "status": "closed", "R": -1.0, "outcome": "stop"},
            "c": {"symbol": "CMG", "side": "buy", "setup": "rsi2", "status": "closed", "R": 0.8, "outcome": "target"}}}
        d = dash.swing_doc(Api(), datetime.datetime(2026, 11, 19, 17, 0), state)
        a = next(t for t in d["trades"] if t["symbol"] == "AAPL")
        self.assertAlmostEqual(a["unrealized_R"], round((360 - 354.65) / 21.09, 3))
        self.assertNotIn("order_id", a)                        # only what the page shows
        self.assertEqual(d["record"], {"closed": 2, "R": -0.2, "wins": 1})
        self.assertIn("breakout20", d["study"])

    def test_swing_shows_what_alpaca_filled_since_the_last_sync(self):
        class Api(object):
            def account(self):
                return {"equity": "100000"}

            def positions(self):
                return [{"symbol": "ZS", "current_price": "210"}]

            def order(self, oid):
                return {"z": {"status": "filled", "filled_avg_price": "200", "filled_at": "2026-11-25T15:00:00Z",
                              "legs": [{"type": "limit", "status": "new"}, {"type": "stop", "status": "held"}]},
                        "h": {"status": "filled", "filled_avg_price": "300",
                              "legs": [{"type": "limit", "status": "filled", "filled_avg_price": "330",
                                        "filled_at": "2026-11-25T18:00:00Z"}, {"type": "stop", "status": "canceled"}]}}[oid]
        state = {"trades": {
            "z": {"symbol": "ZS", "side": "buy", "setup": "rsi2", "status": "submitted", "order_id": "z", "risk_per_share": 10},
            "h": {"symbol": "HD", "side": "buy", "setup": "rsi2", "status": "open", "order_id": "h", "entry_fill": 300,
                  "risk_per_share": 10}}}
        d = dash.swing_doc(Api(), datetime.datetime(2026, 11, 25, 19, 0), state)
        by = {t["symbol"]: t for t in d["trades"]}
        self.assertEqual((by["ZS"]["status"], by["ZS"]["entry_fill"], by["ZS"]["unrealized_R"]), ("open", 200.0, 1.0))
        self.assertEqual((by["HD"]["status"], by["HD"]["outcome"], by["HD"]["R"]), ("closed", "target", 3.0))
        self.assertEqual(state["trades"]["z"]["status"], "submitted")       # the saved state is not touched

    def test_two_pages_one_switch(self):
        read = lambda rel: open(os.path.join(ROOT, rel), encoding="utf-8").read()
        for page in ("site/index.html", "site/swing.html"):
            html = read(page)
            self.assertIn('href="swing.html"', html)
            self.assertLess(html.index("common.js"), html.index("app.js" if "index" in page else "swing.js"))
        self.assertIn("private_swing.json", read("site/swing.js"))
        self.assertIn("encrypt(swing_doc(", read("trader-alerts/dashboard_data.py"))
        self.assertIn("swing-state-", read(".github/workflows/dashboard.yml"))


class AllOrders(unittest.TestCase):
    """Every order since the first box trade, not only Alpaca's latest page of 500."""

    def api(self, n, size):
        orders = [{"id": "o%d" % i, "submitted_at": "2026-12-%02dT14:%02d:00Z" % (1 + i // 60, i % 60)}
                  for i in range(n)][::-1]                     # newest first, as Alpaca sends them
        calls = []

        class Api(object):
            def call(self, method, path):
                calls.append(path)
                until = path.split("until=")[1] if "until=" in path else None
                until = until and until.replace("%3A", ":")
                rows = [o for o in orders if until is None or o["submitted_at"] <= until]   # until is inclusive
                return rows[:size]
        return Api(), calls

    def test_pages_back_to_the_first_order(self):
        api, calls = self.api(23, 5)
        got = dash.all_orders(api, size=5)
        self.assertEqual(len(got), 23)
        self.assertEqual(len({o["id"] for o in got}), 23)
        self.assertGreater(len(calls), 4)
        self.assertTrue(all(c.startswith("/v2/orders?status=all") for c in calls))

    def test_one_short_page_is_one_call(self):
        api, calls = self.api(3, 500)
        self.assertEqual(len(dash.all_orders(api)), 3)
        self.assertEqual(len(calls), 1)


class Safety(unittest.TestCase):
    def read(self, rel):
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            return fh.read()

    def test_read_only(self):
        code = re.sub(r'"""[\s\S]*?"""', "", self.read("trader-alerts/dashboard_data.py"))
        for bad in ('"POST"', '"PATCH"', '"DELETE"', ".submit(", ".replace(o", ".cancel(", ".close(", "trader-broker"):
            self.assertNotIn(bad, code, bad)
        self.assertEqual(re.findall(r"https?://", code), [])

    def test_no_account_in_clear(self):
        code = self.read("trader-alerts/dashboard_data.py")
        self.assertIn("encrypt(private_doc(", code)
        self.assertIn("site/data/", self.read(".gitignore").split())

    def test_workflow(self):
        wf = self.read(".github/workflows/dashboard.yml")
        for must in ("secrets.DASHBOARD_KEY", "pages: write", "id-token: write", "actions/deploy-pages",
                     "dashboard_data.py --out site/data", "contents: read"):
            self.assertIn(must, wf)
        for bad in ("git push", "git commit", "orb_paper.py run", "actions/cache/save"):
            self.assertNotIn(bad, wf)

    def test_live_link_is_paper_only_and_keys_stay_local(self):
        js = self.read("site/app.js")
        for must in ("wss://stream.data.alpaca.markets/v2/iex", "wss://paper-api.alpaca.markets/stream",
                     "https://paper-api.alpaca.markets", "/^PK/", "alpaca-paper-keys"):
            self.assertIn(must, js)
        for bad in ('method: "POST"', 'method: "PATCH"', "https://api.alpaca.markets"):
            self.assertNotIn(bad, js)                     # never places orders, and never the live (real) account
        # its one write: close a position (cancel its orders, DELETE the position), on PAPER only, after a confirm
        self.assertEqual(js.count('method: "DELETE"'), 1)
        self.assertIn('fetch(ALPACA.paper + path, { method: "DELETE"', js)
        self.assertIn("window.confirm(", js)
        self.assertIn('paperDelete("/v2/positions/"', js)
        hosts = set(re.findall(r"(?:https|wss)://([a-z0-9.-]+)", js))
        self.assertEqual(hosts, {"data.alpaca.markets", "stream.data.alpaca.markets", "paper-api.alpaca.markets"})
        html = self.read("site/index.html")
        self.assertIn('integrity="sha384-', html)        # the chart library can't be swapped under the keys

    def test_site_decrypts_the_same_layout(self):
        js = self.read("site/common.js") + self.read("site/app.js")
        for must in ('"PBKDF2"', '"SHA-256"', "setUint32(nonce.length, i)", "doc.rounds", "Frase incorrecta"):
            self.assertIn(must, js)


if __name__ == "__main__":
    unittest.main()
