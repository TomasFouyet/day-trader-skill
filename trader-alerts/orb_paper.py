#!/usr/bin/env python3
"""The 09:00 box breakout on Alpaca PAPER, every day. Standard library only.

    python3 trader-alerts/orb_paper.py status                 # box, signal, positions and orders now (read only)
    python3 trader-alerts/orb_paper.py run --dry-run          # what this pass would do, without orders
    python3 trader-alerts/orb_paper.py run --telegram         # one pass: places and manages orders
    python3 trader-alerts/orb_paper.py report --telegram      # open trades and today's events

PAPER ONLY. Orders go through paper_trader.Paper, which refuses any host but
https://paper-api.alpaca.markets (a simulated account, no real money). It never loads trader-broker. It places
orders only when PAPER_TRADING is 1 / true / si / yes / on, besides ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY.
Market data comes from Alpaca's data API (trader-scanner/marketdata.py).

The strategy (STRATEGY below; the validation is in README section 13):
  1. The box: high and low of the 5 minute bars from 09:00 to 10:00 New York (pre-market included).
  2. From 10:00, the first 5 minute bar that CLOSES outside the box is the signal: above = long, below = short.
     Both sides, no moving-average filter. Only bars that close by 13:00. One trade a day per symbol, and none
     while a trade on that symbol is still open.
  3. Entry at the market right after that bar closes. Stop at the other edge of the box.
  4. At 1.7R, 70% of the position is sold (an OCO order: that limit or the stop). The other 30% has its own
     stop at the box edge, moved to the entry price (breakeven) once the 70% is out. It has no target.
     (STRATEGY["trail_prev_box"], off: it would then trail that stop to the previous session's box edge. It was
     a rule added by hand; the study in the research/orb-context branch found the rest at breakeven better.)
  5. A trade still open 20 trading days after the entry is closed at the market (after 15:30).

Run it every 5 minutes on trading days from 09:55 to 16:05 New York (the workflow caja-diaria.yml, started by
cron-job.org or its own schedule). Each pass is idempotent: orders carry client ids orb-SYMBOL-YYYYMMDD-...
and the account is the record of what happened. A signal whose bar closed more than 10 minutes before the pass
is skipped for the day ("se paso la senal"): entering later would not be the tested trade.

Differences from the backtest: live bars come from IEX (Alpaca's free real-time feed; the backtest used the
consolidated tape), entries are market orders a minute or two after the close, and Alpaca triggers stops only
in regular hours.
"""

import argparse
import datetime
import importlib.util
import json
import math
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATE = os.environ.get("ORB_STATE") or "trader/state/orb_paper.json"   # ORB_STATE: a second bot keeps its own

STRATEGY = {
    "symbols": ["QQQ", "SPY", "DIA", "IWM"],
    "box_start": "09:00", "box_end": "10:00", "min_box_bars": 3,
    "last_entry": "12:55",            # the last bar that may signal starts at 12:55 and closes at 13:00
    "partial_r": 1.7, "partial_frac": 0.7,
    "max_days": 20,                   # trading days a trade may stay open
    "grace_minutes": 10,              # a signal older than this at the pass is skipped for the day
    "trail_prev_box": False,          # True: after the 70%, the rest's stop follows the previous session's box
                                      #   edge (off since 2026-12: worse than breakeven, research/orb-context)
    "block_after_loss": False,        # True: a stop at a loss today (also of an earlier day's trade) ends the day for the index
    "trim_oversized": True,           # a position above ORB_MAX_NOTIONAL_PCT is cut down to it, before the 70%,
    "trim_cost_pct": 0.01,            #   once the price pays these costs (% per side) plus trim_min_r of profit
    "trim_min_r": 0.05,
    "feed": "iex",
}


# Entries rest until 13:00 New York. The last signal bar (12:55-13:00) closes at 13:00, so the cut falls a
# moment later: its order gets its try, and whatever still waits is cancelled for the day.
ENTRY_CANCEL = datetime.time(13, 2, 30)
ENTRY_CANCEL_TEXT = "13:00"


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


paper = _load("orb_paper_trader", "trader-alerts/paper_trader.py")
scan = _load("orb_paper_scan", "trader-scanner/scan.py")


def _hm(text):
    h, m = text.split(":")
    return datetime.time(int(h), int(m))


def env_float(name, default):
    try:
        return float(os.environ.get(name) or default)
    except ValueError:
        return default


def risk_pct():
    """% of the equity risked per trade (ORB_RISK_PCT, default 0.25: four symbols can be open at once)."""
    return env_float("ORB_RISK_PCT", 0.25)


def max_notional_pct():
    """Largest position, as % of the equity (ORB_MAX_NOTIONAL_PCT, default 25: four at once fit in the account)."""
    return env_float("ORB_MAX_NOTIONAL_PCT", 25.0)


def max_gross_pct():
    """Everything invested at once (all positions plus resting box entries), as % of the equity
    (ORB_MAX_GROSS_PCT, default 100: never on margin)."""
    return env_float("ORB_MAX_GROSS_PCT", 100.0)


def in_use(acct):
    """Money already invested: every position's market value plus what the box entries still waiting may buy."""
    used = 0.0
    for p in acct.positions().values():
        mv = _f(p.get("market_value"))
        if mv is None:
            mv = (_f(p.get("qty")) or 0) * (_f(p.get("current_price")) or 0)
        used += abs(mv)
    for o in acct.orders("open", None, 200):
        c = o.get("client_order_id") or ""
        if c.startswith("orb-") and c.endswith("-in") and o.get("limit_price"):
            left = (_f(o.get("qty")) or 0) - (_f(o.get("filled_qty")) or 0)
            used += max(0.0, left) * (_f(o.get("limit_price")) or 0)
    return used


def max_slip_r():
    """How far past the breakout bar's close the entry may fill, in R (ORB_MAX_SLIP_R, default 0.15). The entry
    is a limit order at that price, immediate-or-cancel: never worse, and no entry if the price already ran."""
    return env_float("ORB_MAX_SLIP_R", 0.15)


def symbols():
    raw = os.environ.get("ORB_SYMBOLS")
    return [s.strip().upper() for s in raw.split(",") if s.strip()] if raw else list(STRATEGY["symbols"])


def sides():
    """The sides this bot trades (ORB_SIDES: both, the default, or long / short). -> set of directions."""
    raw = str(os.environ.get("ORB_SIDES") or "both").strip().lower()
    return {1} if raw in ("long", "largos") else {-1} if raw in ("short", "cortos") else {1, -1}


def title(default):
    """The name in the Telegram messages: ORB_LABEL tells a second bot apart."""
    return os.environ.get("ORB_LABEL") or default


# ---------------------------------------------------------------- bars and the box

def ny_bars(raw):
    """Alpaca bars (t in UTC) -> [{t: New York datetime of the bar start, o, h, l, c}], in time order."""
    out = []
    for b in raw or []:
        utc = datetime.datetime.strptime(str(b["t"])[:19], "%Y-%m-%dT%H:%M:%S")
        out.append({"t": scan.to_eastern(utc), "o": float(b["o"]), "h": float(b["h"]), "l": float(b["l"]),
                    "c": float(b["c"])})
    out.sort(key=lambda b: b["t"])
    return out


def box_of(bars, day, s=STRATEGY):
    """(high, low, number of bars) of the box on `day`, or None if it has too few bars or is not over."""
    b0, b1 = _hm(s["box_start"]), _hm(s["box_end"])
    inside = [b for b in bars if b["t"].date() == day and b0 <= b["t"].time() < b1]
    if len(inside) < s["min_box_bars"]:
        return None
    return max(b["h"] for b in inside), min(b["l"] for b in inside), len(inside)


def first_signal(bars, day, box, now_et, since=None, s=STRATEGY):
    """The first completed bar of the day that closes outside the box, from the box end (or `since`) to the
    last entry bar. -> (bar, direction 1 / -1) or None."""
    hi, lo, _ = box
    start = _hm(s["box_end"])
    if since:                                       # the bar that was forming when the earlier trade closed counts
        start = max(start, (datetime.datetime.combine(day, since) - datetime.timedelta(minutes=5)).time())
    last = _hm(s["last_entry"])
    allow = sides()                                 # long only: a close below the box is not a signal
    for b in bars:
        t = b["t"]
        if t.date() != day or t.time() < start or t.time() > last:
            continue
        if t + datetime.timedelta(minutes=5) > now_et:
            break                                   # still forming
        if b["c"] > hi and 1 in allow:
            return b, 1
        if b["c"] < lo and -1 in allow:
            return b, -1
    return None


def plan(direction, entry, box, equity, s=STRATEGY, used=0.0):
    """Order sizes and prices for a trade: ORB_RISK_PCT of the equity to the stop, but no position above
    ORB_MAX_NOTIONAL_PCT of the equity and nothing past ORB_MAX_GROSS_PCT invested in all (`used` is what is
    already in). -> dict, or None when the size rounds below 2 shares."""
    hi, lo, _ = box
    stop = lo if direction > 0 else hi
    risk = (entry - stop) * direction
    if risk <= 0:
        return None
    qty = int(equity * risk_pct() / 100.0 / risk)
    qty = min(qty, int(equity * max_notional_pct() / 100.0 / entry))
    qty = min(qty, int(max(0.0, equity * max_gross_pct() / 100.0 - used) / entry))
    if qty < 2:
        return None
    part = max(1, min(qty - 1, int(round(qty * s["partial_frac"]))))
    return {"dir": direction, "qty": qty, "partial_qty": part, "runner_qty": qty - part, "entry": entry,
            "stop": round(stop, 2), "partial_px": round(entry + direction * s["partial_r"] * risk, 2),
            "risk": risk}


# ---------------------------------------------------------------- the account

def cid(sym, day, part):
    return "orb-%s-%s-%s" % (sym, day.strftime("%Y%m%d"), part)


class Account(object):
    """The few PAPER calls this needs, on top of paper_trader.Paper (which refuses any other host)."""

    def __init__(self, api):
        self.api = api

    def equity(self):
        return float(self.api.account().get("equity") or 0)

    def positions(self):
        return {p["symbol"]: p for p in (self.api.positions() or [])}

    def get(self, client_id):
        try:
            return self.api.by_client_id(client_id)
        except paper.PaperError as e:
            if "404" in str(e):
                return None
            raise

    def orders(self, status="all", sym=None, limit=200):
        q = "status=%s&limit=%d&direction=desc&nested=true" % (status, limit)
        if sym:
            q += "&symbols=%s" % sym
        return self.api.call("GET", "/v2/orders?" + q) or []

    def submit(self, body):
        return self.api.submit(body)

    def replace(self, order_id, body):
        return self.api.call("PATCH", "/v2/orders/%s" % order_id, body)

    def cancel(self, order_id):
        return self.api.cancel(order_id)

    def close(self, sym):
        return self.api.close_position(sym)


def unused(acct, client_id, again=None):
    """client_id, or a numbered one if an order already used it: Alpaca never takes an id twice, not even a
    cancelled order's (an exit deleted by hand would stay missing). again: the numbered name, with %d."""
    n, name = 1, client_id
    while acct.get(name) is not None:
        n += 1
        name = (again or client_id.replace("%", "%%") + "-%d") % n
    return name


def once(state, day, key, events, item):
    """Add an event only the first time this day (passes run every 5 minutes)."""
    said = state.setdefault("said", {}).setdefault(day.isoformat(), [])
    if key not in said:
        said.append(key)
        events.append(item)


def _filled(o):
    return o is not None and o.get("status") == "filled"


def _got(o):
    """Shares an order actually got (an immediate-or-cancel entry can fill in part, then show "canceled")."""
    try:
        return abs(float((o or {}).get("filled_qty") or 0))
    except (TypeError, ValueError):
        return 0.0


def entry_of(acct, sym):
    """The filled orb entry order behind the open position in sym (newest first), or None."""
    for o in acct.orders("closed", sym, 100):
        c = o.get("client_order_id") or ""
        if c.startswith("orb-%s-" % sym) and c.endswith("-in") and (_filled(o) or _got(o) > 0):
            return o
    return None


def tp_of(acct, sym, day):
    """The trade's 70% order: the first one (...-tp) or, after a trim put the exits back, the newest copy
    (...-bHHMM-tp)."""
    first = acct.get(cid(sym, day, "tp"))
    later = [o for o in acct.orders("all", sym, 100)
             if (o.get("client_order_id") or "").startswith(cid(sym, day, "b")) and (o.get("client_order_id") or "").endswith("-tp")]
    if later:
        return sorted(later, key=lambda o: o.get("submitted_at") or o.get("created_at") or "")[-1]
    return first


def trimmed_qty(acct, sym, day):
    """Shares a trade sold to fit the size limit (orders ...-trimHHMM)."""
    return sum(_got(o) for o in acct.orders("all", sym, 100)
               if (o.get("client_order_id") or "").startswith(cid(sym, day, "trim")))


def trim_oversized(acct, sym, pos, day, fill, direction, held, tp, runner, now_et, events, state, dry_run, sleep=time.sleep):
    """Cut a position larger than ORB_MAX_NOTIONAL_PCT of the equity down to it, before the 70%, and only at a
    small profit: once the price is past the entry by the round-trip cost (trim_cost_pct a side) plus trim_min_r.
    The trade's exits are cancelled, the extra shares sold with a limit at that price (immediate or cancel),
    and the 70% order and the rest's stop put back for what is left, at the same prices. -> True if it acted."""
    price = _f(pos.get("current_price"))
    leg = next((x for x in (tp or {}).get("legs") or [] if x.get("type") == "stop"), None)
    if not price or tp is None or leg is None or not runner:
        return False
    stop, target = _f(leg.get("stop_price")), _f(tp.get("limit_price"))
    risk = (fill - stop) * direction if stop else 0
    if risk <= 0 or not target:
        return False
    keep = int(acct.equity() * max_notional_pct() / 100.0 / price)
    extra = int(held) - keep
    if extra < 1 or keep < 1:
        return False
    need = 2 * STRATEGY["trim_cost_pct"] / 100.0 * fill / risk + STRATEGY["trim_min_r"]
    if (price - fill) * direction / risk < need:
        once(state, day, "trimwait-" + sym, events, (sym, "posicion sobre el %g%% de la cuenta: se achica %d accion(es) "
             "cuando este en +%.2fR (costos + %.2fR)" % (max_notional_pct(), extra, need, STRATEGY["trim_min_r"])))
        return False
    level = fill + direction * need * risk
    level = math.ceil(level * 100) / 100.0 if direction > 0 else math.floor(level * 100) / 100.0
    if dry_run:
        events.append((sym, "(prueba) achicaria %d accion(es) a %.2f" % (extra, level)))
        return True
    tag = now_et.strftime("%H%M")
    exit_side = "sell" if direction > 0 else "buy"
    mine = [o for o in acct.orders("open", sym, 100) if (o.get("client_order_id") or "").startswith(cid(sym, day, ""))
            and not (o.get("client_order_id") or "").endswith("-in")]
    for o in mine:
        acct.cancel(o["id"])
    for _ in range(10):                                   # wait for Alpaca to free the shares the exits held
        if not [o for o in acct.orders("open", sym, 100) if (o.get("client_order_id") or "").startswith(cid(sym, day, ""))
                and not (o.get("client_order_id") or "").endswith("-in")]:
            break
        sleep(1.0)
    got = 0
    try:
        tid = cid(sym, day, "trim" + tag)
        acct.submit({"symbol": sym, "qty": str(extra), "side": exit_side, "type": "limit", "time_in_force": "ioc",
                     "limit_price": "%.2f" % level, "client_order_id": tid})
        got = int(_got(wait_fill(acct, tid, tries=8, sleep=sleep)))
    finally:
        left = int(held) - got                            # the exits go back whatever happened
        part = max(1, min(left - 1, int(round(left * STRATEGY["partial_frac"])))) if left > 1 else left
        q = {"dir": direction, "partial_qty": part, "runner_qty": left - part, "stop": stop, "partial_px": target}
        oco, run_body, _ = exit_bodies(sym, day, q, fill)
        oco["client_order_id"] = cid(sym, day, "b%s-tp" % tag)
        run_body["client_order_id"] = cid(sym, day, "run-b%s" % tag)
        if left > 0:
            acct.submit(oco)
        if q["runner_qty"] > 0:
            acct.submit(run_body)
    if got:
        events.append((sym, "posicion achicada: vendidas %d accion(es) a %.2f o mejor (+%.2fR despues de costos); "
                       "quedan %d con el mismo stop %.2f y el mismo 70%% %.2f" % (
                           got, level, STRATEGY["trim_min_r"], left, stop, target)))
    else:
        events.append((sym, "no se lleno el recorte a %.2f (el precio se movio): salidas repuestas, se reintenta" % level))
    return True


def exit_bodies(sym, day, p, entry_px):
    """The OCO for the 70% (target at partial_r, stop at the box edge) and the stop for the other 30%.

    The target is measured from the close of the breakout bar (p["partial_px"]), like the backtest and the
    Pine strategy: a market order filled a little later does not move it. Without that close (exits put back
    for a trade with no saved record) it is measured from the fill."""
    side = "sell" if p["dir"] > 0 else "buy"
    if p.get("partial_px"):
        target = round(p["partial_px"], 2)
    else:
        risk = (entry_px - p["stop"]) * p["dir"]
        target = round(entry_px + p["dir"] * STRATEGY["partial_r"] * risk, 2)
    oco = {"symbol": sym, "qty": str(p["partial_qty"]), "side": side, "type": "limit", "time_in_force": "gtc",
           "order_class": "oco", "limit_price": "%.2f" % target, "take_profit": {"limit_price": "%.2f" % target},
           "stop_loss": {"stop_price": "%.2f" % p["stop"]}, "client_order_id": cid(sym, day, "tp")}
    runner = {"symbol": sym, "qty": str(p["runner_qty"]), "side": side, "type": "stop", "time_in_force": "gtc",
              "stop_price": "%.2f" % p["stop"], "client_order_id": cid(sym, day, "run")}
    return oco, runner, target


# ---------------------------------------------------------------- one pass

def trading_days_between(a, b):
    n, d = 0, a
    while d < b:
        d += datetime.timedelta(days=1)
        if scan.trading_day(d)[0]:
            n += 1
    return n


def manage(acct, sym, pos, now_et, events, dry_run, state, bars):
    """An open orb position: move the runner's stop to breakeven after the partial, repair missing exits,
    close it after max_days."""
    entry = entry_of(acct, sym)
    if entry is None:
        once(state, now_et.date(), "foreign-" + sym, events, (sym, "posicion abierta que no es de esta estrategia: no se toca"))
        return
    day = datetime.datetime.strptime(entry["client_order_id"].split("-")[2], "%Y%m%d").date()
    fill = float(entry.get("filled_avg_price") or 0)
    direction = 1 if entry.get("side") == "buy" else -1
    held = abs(float(pos.get("qty") or 0))
    mine = [o for o in acct.orders("open", sym, 100) if (o.get("client_order_id") or "").startswith(cid(sym, day, ""))]
    for o in [o for o in mine if (o.get("client_order_id") or "").endswith("-in")]:
        if not dry_run:                                   # a resting entry filled in part: keep what it got
            try:
                acct.cancel(o["id"])
            except paper.PaperError:
                pass
    open_orders = [o for o in mine if not (o.get("client_order_id") or "").endswith("-in")]
    age = trading_days_between(day, now_et.date())
    if age >= STRATEGY["max_days"] and now_et.time() >= datetime.time(15, 30):
        events.append((sym, "%d dias abierta: se cierra a mercado" % age))
        if not dry_run:
            for o in open_orders:
                acct.cancel(o["id"])
            acct.close(sym)
        return
    tp = tp_of(acct, sym, day)
    # the 70% is in when its order filled, or when the position is smaller than the entry (an order replaced
    # by hand gets a new id, but the shares tell)
    try:
        bought = abs(float(entry.get("filled_qty") or 0))
    except (TypeError, ValueError):
        bought = 0.0
    bought -= trimmed_qty(acct, sym, day)                 # shares sold to fit the size limit are not the 70%
    # (a "replaced" 70% order was edited by hand: its new copy, not this one, carries on, so the shares decide)
    tp_open = tp is not None and tp.get("status") in ("new", "accepted", "held", "pending_new", "partially_filled",
                                                      "pending_replace")
    # ... but not when the 70% left through its own stop leg: then nothing was banked and the rest keeps its stop
    leg_out = tp is not None and any(_filled(x) for x in tp.get("legs") or [] if x.get("type") == "stop")
    partial_done = (tp is not None and _filled(tp)) or (bought > 0 and held < bought and not tp_open and not leg_out)
    runner = [o for o in open_orders if (o.get("client_order_id") or "").startswith(cid(sym, day, "run"))]
    if not partial_done and tp_open and STRATEGY.get("trim_oversized") and \
            trim_oversized(acct, sym, pos, day, fill, direction, held, tp, runner, now_et, events, state, dry_run):
        return
    if partial_done:
        # the rest's stop: the entry (breakeven), or the previous session's box edge once that is better and the
        # price is still on the right side of it (STRATEGY["trail_prev_box"]); only ever closer to the price
        target, tag, why = fill, "run-be", "parcial cobrado: stop del resto a la entrada"
        lvl = trail_level(bars, now_et.date(), direction) if STRATEGY.get("trail_prev_box") else None
        last = bars[-1]["c"] if bars else None
        if lvl is not None and last is not None and (lvl - fill) * direction > 0.005 and (last - lvl) * direction > 0:
            target, tag = lvl, "run-t" + now_et.strftime("%Y%m%d")
            why = "stop del resto al %s de la caja anterior" % ("minimo" if direction > 0 else "maximo")
        exit_side = "sell" if direction > 0 else "buy"
        # stops on the same shares that are not the bot's (the swing tool's protection, a hand stop) follow too
        guards = [o for o in acct.orders("open", sym, 100) if not (o.get("client_order_id") or "").startswith("orb-")
                  and o.get("type") == "stop" and o.get("side") == exit_side]
        for o in runner + guards:
            cur = float(o.get("stop_price") or 0)
            if (target - cur) * direction > 0.005:        # only closer to the price, never back
                events.append((sym, ("%s %.2f" % (why, target)) if tag == "run-be" else
                               ("%s: %.2f -> %.2f" % (why, cur, target))))
                if not dry_run:
                    body = {"stop_price": "%.2f" % target}
                    # a replaced order needs a new id: keep it recognisable (Alpaca would give it a random one)
                    body["client_order_id"] = unused(acct, cid(sym, day, tag) if o in runner else
                                                     "protect-%s-%s" % (sym, now_et.strftime("%Y%m%d%H%M")))
                    acct.replace(o["id"], body)
        if not runner:
            covered = sum(abs(_f(o.get("qty")) or 0) for o in acct.orders("open", sym, 100)
                          if o.get("side") == exit_side and o.get("type") in ("stop", "stop_limit"))
            # plus the stop legs of shares added later (sumar: one OTO order, its stop rides as a leg)
            for o in acct.orders("all", sym, 100):
                if "-add" in (o.get("client_order_id") or "") and o.get("order_class") == "oto":
                    covered += sum(abs(_f(x.get("qty")) or 0) for x in o.get("legs") or []
                                   if x.get("type") == "stop" and x.get("status") in ("new", "accepted", "held"))
            if covered >= held:
                return                                    # e.g. only shares added later are left, with their stop
            events.append((sym, "parcial cobrado y el resto sin stop: se pone en %.2f" % fill))
            if not dry_run:
                acct.submit({"symbol": sym, "qty": str(int(held - covered)), "side": "sell" if direction > 0 else "buy",
                             "type": "stop", "time_in_force": "gtc", "stop_price": "%.2f" % fill,
                             "client_order_id": unused(acct, cid(sym, day, "run-be2"))})
        return
    if open_orders and runner:
        # every share needs a stop: shares that filled after the exits were sized get one at the runner's stop
        sells = [o for o in acct.orders("open", sym, 100) if o.get("side", "sell" if direction > 0 else "buy")
                 == ("sell" if direction > 0 else "buy") and o.get("type") in ("stop", "limit")]
        if any(_f(o.get("qty")) is None for o in sells):
            return                                        # cannot count them: leave it
        covered = sum(abs(float(o["qty"])) for o in sells)
        missing = int(held - covered)
        if missing > 0:
            px_ = float(runner[0].get("stop_price") or 0)
            events.append((sym, "%d accion(es) sin stop: se pone en %.2f" % (missing, px_)))
            if not dry_run and px_:
                acct.submit({"symbol": sym, "qty": str(missing), "side": "sell" if direction > 0 else "buy",
                             "type": "stop", "time_in_force": "gtc", "stop_price": "%.2f" % px_,
                             "client_order_id": unused(acct, cid(sym, day, "run-x%s" % now_et.strftime("%H%M")))})
        return
    if open_orders and not runner:
        # the 70% order is there but the rest has no stop (Alpaca refused it, e.g. while the entry was still
        # being cancelled): put it at the 70% order's stop
        oco = next((o for o in open_orders if (o.get("client_order_id") or "").endswith("-tp")), None)
        leg = next((x for x in (oco or {}).get("legs") or [] if x.get("type") == "stop"), None)
        covered = sum(abs(float(o.get("qty") or 0)) for o in open_orders if o.get("type") in ("stop", "limit"))
        missing = int(held - covered)
        if leg is not None and missing > 0:
            events.append((sym, "el resto (%d) no tenia stop: se pone en %.2f" % (missing, float(leg["stop_price"]))))
            if not dry_run:
                acct.submit({"symbol": sym, "qty": str(missing), "side": "sell" if direction > 0 else "buy",
                             "type": "stop", "time_in_force": "gtc", "stop_price": "%.2f" % float(leg["stop_price"]),
                             "client_order_id": unused(acct, cid(sym, day, "run"), cid(sym, day, "run-b%d"))})
        return
    if not open_orders:
        # the exits never got placed (or were lost): put them back from the entry and the box
        stop = stop_of(state, entry, bars, day)
        if stop is None:
            once(state, now_et.date(), "nostop-" + sym, events, (sym, "sin ordenes de salida y sin stop conocido: revisar a mano"))
            return
        part = max(1, min(int(held) - 1, int(round(held * STRATEGY["partial_frac"]))))
        p = {"dir": direction, "partial_qty": part, "runner_qty": int(held) - part, "stop": stop}
        rec = (state.get("trades") or {}).get(entry.get("client_order_id") or "", {})
        if rec.get("signal") is not None and rec.get("stop") is not None:
            p["partial_px"] = rec["signal"] + direction * STRATEGY["partial_r"] * abs(rec["signal"] - rec["stop"])
        oco, run_body, target = exit_bodies(sym, day, p, fill)
        if rec.get("limit") is not None and rec.get("fill") is None:
            rec["fill"] = fill
            events.append((sym, "se lleno la orden limite: entro %d a %.2f; salidas puestas (parcial %.2f, stop %.2f)" % (
                int(held), fill, target, stop)))
        else:
            events.append((sym, "faltaban las salidas: stop %.2f, parcial %.2f" % (stop, target)))
        if not dry_run:
            # deleted by hand: the names of the first exits are taken, so they go back named like a trim's copies
            oco["client_order_id"] = unused(acct, oco["client_order_id"], cid(sym, day, "b%d-tp"))
            run_body["client_order_id"] = unused(acct, run_body["client_order_id"], cid(sym, day, "run-b%d"))
            acct.submit(oco)
            if p["runner_qty"] > 0:
                acct.submit(run_body)


def prev_session(day):
    """The trading day before `day`."""
    d = day - datetime.timedelta(days=1)
    while not scan.trading_day(d)[0]:
        d -= datetime.timedelta(days=1)
    return d


def trail_level(bars, today, direction):
    """Where the rest's stop trails to: the previous session's box edge on the far side (its low for a long, its
    high for a short), or None without that box."""
    box = box_of(bars, prev_session(today))
    if box is None:
        return None
    return round(box[1] if direction > 0 else box[0], 2)


def stop_of(state, entry, bars, day):
    """The box edge used as the stop: saved at entry time, or rebuilt from that day's box."""
    rec = (state.get("trades") or {}).get(entry.get("client_order_id") or "", {})
    if rec.get("stop") is not None:
        return rec["stop"]
    box = box_of(bars, day)
    if box is None:
        return None
    return round(box[1] if entry.get("side") == "buy" else box[0], 2)


def wait_fill(acct, client_id, tries=10, pause=1.0, sleep=time.sleep):
    for _ in range(tries):
        o = acct.get(client_id)
        if _filled(o):
            return o
        if o is not None and o.get("status") in ("canceled", "expired", "rejected"):
            return o
        sleep(pause)
    return acct.get(client_id)


def enter(acct, sym, now_et, bars, positions, equity, events, state, dry_run, sleep=time.sleep):
    day = now_et.date()
    if sym in positions:
        return
    if acct.get(cid(sym, day, "in")) is not None:
        return                                                     # already traded today
    if STRATEGY.get("block_after_loss") and stopped_at_loss_today(acct, sym, day):
        once(state, day, "lossday-" + sym, events, (sym, "hoy toco stop con perdida: no opera mas este indice hoy"))
        return
    box = box_of(bars, day)
    if box is None:
        if now_et.time() >= _hm(STRATEGY["box_end"]):
            once(state, day, "box-" + sym, events, (sym, "caja con menos de %d velas: hoy no opera" % STRATEGY["min_box_bars"]))
        return
    since = _since(state, sym, day, acct)
    sig = first_signal(bars, day, box, now_et, since)
    if sig is None:
        return
    bar, direction = sig
    closed_at = bar["t"] + datetime.timedelta(minutes=5)
    if now_et - closed_at > datetime.timedelta(minutes=STRATEGY["grace_minutes"]):
        once(state, day, "missed-" + sym, events, (sym, "se paso la senal de las %s: hoy no entra" % closed_at.strftime("%H:%M")))
        return
    p = plan(direction, bar["c"], box, equity, used=in_use(acct))
    if p is None:
        once(state, day, "small-" + sym, events, (sym, "tamano menor a 2 acciones (riesgo configurado o la cuenta ya invertida al limite): no entra"))
        return
    side = "buy" if direction > 0 else "sell"
    label = "largo" if direction > 0 else "corto"
    events.append((sym, "%s %d a mercado (cierre %.2f fuera de la caja %.2f-%.2f); stop %.2f, %d%% a %.2f" % (
        label, p["qty"], bar["c"], box[1], box[0], p["stop"], round(100 * STRATEGY["partial_frac"]), p["partial_px"])))
    if dry_run:
        return
    in_id = cid(sym, day, "in")
    state.setdefault("trades", {})[in_id] = {"stop": p["stop"], "box": [box[0], box[1]], "signal": bar["c"],
                                             "bar": bar["t"].strftime("%H:%M"),
                                             "dir": direction, "qty": p["qty"], "at": now_et.isoformat()}
    paper.write_json(STATE, state)
    # a limit at the bar's close plus a small allowance, immediate-or-cancel: the fill is never further from
    # the close than max_slip_r(), so the 1.7R target stays where the rule puts it
    cap = round(bar["c"] + direction * max_slip_r() * p["risk"], 2)
    state["trades"][in_id]["limit"] = cap
    acct.submit({"symbol": sym, "qty": str(p["qty"]), "side": side, "type": "limit", "limit_price": "%.2f" % cap,
                 "time_in_force": "day", "client_order_id": in_id})
    o = wait_fill(acct, in_id, tries=3, sleep=sleep)
    got = int(_got(o))
    if got < 1:
        if o is not None and o.get("status") in ("canceled", "expired", "rejected"):
            events.append((sym, "la orden de entrada fue %s" % o.get("status")))
        else:
            events.append((sym, "el precio ya paso %.2f (cierre %.2f + %.2fR): la orden limite queda esperando hasta "
                                "las %s; si se llena, se ponen las salidas" % (cap, bar["c"], max_slip_r(),
                                                                              ENTRY_CANCEL_TEXT)))
        return
    if not _filled(o):                                    # filled in part: keep those shares, drop the rest
        try:
            acct.cancel(o["id"])
        except paper.PaperError:
            pass
        for _ in range(6):                                # more shares can fill while the cancel goes through
            o = acct.get(in_id) or o
            if o.get("status") in ("canceled", "filled", "expired", "rejected"):
                break
            sleep(0.5)
        got = int(_got(o))
    if got < p["qty"]:                                    # the exits follow the shares it got
        part = max(1, min(got - 1, int(round(got * STRATEGY["partial_frac"])))) if got > 1 else 1
        p = dict(p, qty=got, partial_qty=part, runner_qty=got - part)
        state["trades"][in_id]["qty"] = got
    fill = float(o.get("filled_avg_price") or bar["c"])
    oco, run_body, target = exit_bodies(sym, day, p, fill)
    acct.submit(oco)
    if p["runner_qty"] > 0:
        for i in range(4):                                # a just-cancelled entry can make Alpaca refuse it a moment
            try:
                acct.submit(run_body)
                break
            except paper.PaperError:
                if i == 3:
                    raise
                sleep(2.0)
    state["trades"][in_id]["fill"] = fill
    events.append((sym, "entro a %.2f; salidas puestas (parcial %.2f, stop %.2f)" % (fill, target, p["stop"])))


def _since(state, sym, day, acct=None):
    """A trade from an earlier day that closed during today's session: only bars after it may signal (the
    backtest's one-position-at-a-time rule). Two sources, the later wins: the pass that first saw the
    position gone (saved state), and Alpaca's own fill time of that closing order, which does not depend on
    the saved state (a lost cache cannot make an earlier breakout look tradable)."""
    t = (state.get("closed_today") or {}).get("%s-%s" % (sym, day.isoformat()))
    since = _hm(t) if t else None
    if acct is not None:
        f = closed_today_at(acct, sym, day)
        if f is not None and (since is None or f > since):
            since = f
    return since


def stopped_at_loss_today(acct, sym, day):
    """True if a stop order of a box trade in sym filled today at a loss (worse than that trade's entry by more
    than 0.05% of the price: a breakeven stop with a cent of slippage does not count)."""
    for o in acct.orders("closed", sym, 100):
        c = o.get("client_order_id") or ""
        if not c.startswith("orb-%s-" % sym):
            continue
        for x in [o] + list(o.get("legs") or []):
            if x.get("type") != "stop" or not _filled(x) or not x.get("filled_at"):
                continue
            try:
                at = scan.to_eastern(datetime.datetime.strptime(x["filled_at"][:19], "%Y-%m-%dT%H:%M:%S"))
            except ValueError:
                continue
            if at.date() != day:
                continue
            pre = "-".join(c.split("-")[:3])
            e = acct.get(pre + ("-add" if c.startswith(pre + "-add") else "-in"))
            if e is None or not _got(e) or not e.get("filled_avg_price") or not x.get("filled_avg_price"):
                continue
            entry, fill = float(e["filled_avg_price"]), float(x["filled_avg_price"])
            d = 1 if e.get("side") == "buy" else -1
            if (fill - entry) * d < -0.0005 * entry:
                return True
    return False


def closed_today_at(acct, sym, day):
    """New York time of the latest fill today of an order in sym that is not today's entry: the stop, the
    partial or the day-limit close of a trade from an earlier day. -> time or None."""
    today = cid(sym, day, "")
    last = None
    for o in acct.orders("closed", sym, 100):
        if (o.get("client_order_id") or "").startswith(today):
            continue                                    # today's trade and its legs (they carry their own ids)
        for x in [o] + list(o.get("legs") or []):
            if not _filled(x) or not x.get("filled_at"):
                continue
            try:
                at = scan.to_eastern(datetime.datetime.strptime(x["filled_at"][:19], "%Y-%m-%dT%H:%M:%S"))
            except ValueError:
                continue
            if at.date() == day and (last is None or at > last):
                last = at
    return last.time().replace(second=0, microsecond=0) if last else None


def track_open(state, positions, now_et):
    """Note the time a position seen open on an earlier pass is gone (closed by its stop or target)."""
    was = state.get("open") or {}
    for sym in symbols():
        if was.get(sym) and sym not in positions:
            key = "%s-%s" % (sym, now_et.date().isoformat())
            state.setdefault("closed_today", {}).setdefault(key, now_et.strftime("%H:%M"))
    state["open"] = {sym: True for sym in symbols() if sym in positions}


def run_pass(acct, now_utc, bars_by_sym, dry_run=False, state=None, sleep=time.sleep):
    """One pass over every symbol. -> list of (symbol, event text)."""
    state = state if state is not None else (paper.read_json(STATE, {}) or {})
    now_et = scan.to_eastern(now_utc)
    events = []
    ok, why = scan.trading_day(now_et.date())
    if not ok:
        return [("-", "mercado cerrado (%s)" % why)]
    positions = acct.positions()
    gone = [sym for sym in symbols() if (state.get("open") or {}).get(sym) and sym not in positions]
    track_open(state, positions, now_et)
    for sym in gone:
        closed_event(acct, sym, now_et, events, state)
    for sym, pos in positions.items():
        if sym in symbols():
            try:                                          # one index failing does not stop the others
                manage(acct, sym, pos, now_et, events, dry_run, state, bars_by_sym.get(sym) or [])
            except paper.PaperError as e:
                once(state, now_et.date(), "err-manage-%s-%s" % (sym, str(e)[:40]), events,
                     (sym, "\u26a0\ufe0f Alpaca rechazo una orden de salida: %s" % e))
    if now_et.time() >= ENTRY_CANCEL:
        cancel_resting_entries(acct, now_et, events, state, dry_run)
    if _hm(STRATEGY["box_end"]) <= now_et.time() < ENTRY_CANCEL:
        equity = acct.equity()
        for sym in symbols():
            try:
                enter(acct, sym, now_et, bars_by_sym.get(sym) or [], positions, equity, events, state, dry_run, sleep)
            except paper.PaperError as e:
                once(state, now_et.date(), "err-enter-%s-%s" % (sym, str(e)[:40]), events,
                     (sym, "\u26a0\ufe0f Alpaca rechazo una orden de la entrada: %s" % e))
    prune(state, now_et)
    if not dry_run:
        paper.write_json(STATE, state)
    return events


def resting_entries(acct, day):
    """Today's box entry orders still waiting (a limit that did not fill at once)."""
    tag = "-%s-in" % day.strftime("%Y%m%d")
    return [o for o in acct.orders("open", None, 100) if (o.get("client_order_id") or "").startswith("orb-")
            and (o.get("client_order_id") or "").endswith(tag)]


def cancel_resting_entries(acct, now_et, events, state, dry_run):
    for o in resting_entries(acct, now_et.date()):
        sym = (o.get("client_order_id") or "").split("-")[1]
        if not dry_run:
            try:
                acct.cancel(o["id"])
            except paper.PaperError:
                continue
        once(state, now_et.date(), "cancel-in-" + sym, events,
             (sym, "la orden limite de entrada no se lleno antes de las %s: cancelada, hoy no opera" % ENTRY_CANCEL_TEXT))


def closed_event(acct, sym, now_et, events, state):
    """A box trade that was open on the last pass and is gone now: say how it ended (the rest at breakeven,
    a stop, the day-20 close) with its R and dollars, once."""
    try:
        trades = trades_from_orders(acct.orders("closed", sym, 100))
    except paper.PaperError:
        trades = []
    done = [t for t in trades if t["symbol"] == sym and not t["open"]]
    if not done:
        once(state, now_et.date(), "closed-" + sym, events, (sym, "posicion cerrada"))
        return
    t = max(done, key=lambda x: (x["day"], x["entry_time"] or ""))
    risk = abs(t["entry"] - t["stop"]) if t.get("entry") and t.get("stop") else None
    parts = []
    for x in sorted(t.get("exits") or [], key=lambda x: x.get("time") or ""):
        part = (x.get("qty") or 0) / t["qty"] if t.get("qty") else 0
        r = (x["price"] - t["entry"]) * t["dir"] / risk * part if risk and x.get("price") is not None else None
        if r is not None and abs(r) < 0.005:
            r = 0.0                                            # breakeven: no "-0.00R"
        parts.append("%s %s" % (exit_name(x.get("kind")), ("%+.2fR" % r) if r is not None else ""))
    text = "operacion %s del %s cerrada: %s \u00b7 total %s (%s)" % (
        t["side"], t["day"], ", ".join(parts) or "salida",
        ("%+.2fR" % t["realized_R"]) if t.get("realized_R") is not None else "-", _usd(t.get("realized_pnl") or 0))
    once(state, now_et.date(), "closed-" + t["id"], events, (sym, text))


def prune(state, now_et):
    """Keep two weeks of daily notes."""
    cut = (now_et.date() - datetime.timedelta(days=14)).isoformat()
    state["said"] = {d: v for d, v in (state.get("said") or {}).items() if d >= cut}
    state["closed_today"] = {k: v for k, v in (state.get("closed_today") or {}).items() if k[-10:] >= cut}


def fetch_bars(now_utc, http=None):
    md = scan._marketdata()
    if md is None or not md.enabled():
        raise paper.PaperError("set ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY for the market data")
    day = prev_session(scan.to_eastern(now_utc).date())    # the previous session too: its box trails the stops
    start = scan.eastern_to_utc(datetime.datetime.combine(day, datetime.time(8, 30)))
    raw = md.multi_bars(symbols(), "5Min", md._iso(start), md._iso(now_utc), STRATEGY["feed"], http=http)
    return {s: ny_bars(raw.get(s)) for s in symbols()}


# ---------------------------------------------------------------- texts

def _utc_of(stamp):
    try:
        return datetime.datetime.strptime(str(stamp)[:19], "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None


def audit_rows(acct, now_utc, bars_by_sym, day=None):
    """Each box entry of `day` against the rule: entry at the close of the breakout bar, stop at the other box
    edge, 70% at 1.7R. -> list of dicts in R and seconds (no prices or sizes: the CI log is public)."""
    day = day or scan.to_eastern(now_utc).date()
    out = []
    for sym in symbols():
        o = acct.get(cid(sym, day, "in"))
        if not (_filled(o) or _got(o) > 0):             # a limit entry that filled in part counts too
            continue
        bars = bars_by_sym.get(sym) or []
        box = box_of(bars, day)
        end = scan.to_eastern(_utc_of(o.get("filled_at")) or now_utc)
        sig = first_signal(bars, day, box, end + datetime.timedelta(minutes=1)) if box else None
        fill = float(o.get("filled_avg_price") or 0)
        d = 1 if o.get("side") == "buy" else -1
        row = {"symbol": sym, "dir": d, "part": _got(o) < float(o.get("qty") or 0)}
        if sig and box:
            close = sig[0]["c"]
            edge = box[1] if d > 0 else box[0]
            risk = abs(close - edge)
            closed_at = sig[0]["t"] + datetime.timedelta(minutes=5)
            row.update(bar=sig[0]["t"].strftime("%H:%M"), delay_s=int((end - closed_at).total_seconds()),
                       slip_R=(close - fill) * d / risk if risk else None, risk_ratio=abs(fill - edge) / risk if risk else None)
        tp = tp_of(acct, sym, day)
        if tp is not None:
            row["tp_status"] = tp.get("status")
        filled_at = scan.to_eastern(_utc_of(o.get("filled_at")) or now_utc)
        rec = (paper.read_json(STATE, {}) or {}).get("trades", {}).get(cid(sym, day, "in"), {})
        stop0 = rec.get("stop") or ((box[1] if d > 0 else box[0]) if box else None)
        after = [b for b in bars if b["t"] + datetime.timedelta(minutes=5) > filled_at]
        if after and stop0 is not None and fill != stop0:
            best = max(b["h"] for b in after) if d > 0 else min(b["l"] for b in after)
            row["best_R_from_fill"] = (best - fill) * d / abs(fill - stop0)
            if tp is not None and tp.get("limit_price"):
                row["touched_tp"] = (best - float(tp["limit_price"])) * d >= 0
        if tp is not None:
            lim = float(tp.get("limit_price") or 0)
            stp = None
            for leg in tp.get("legs") or []:
                if leg.get("stop_price"):
                    stp = float(leg["stop_price"])
            if stp is None:
                rec = (paper.read_json(STATE, {}) or {}).get("trades", {}).get(cid(sym, day, "in"), {})
                stp = rec.get("stop")
            if stp is not None and fill != stp:
                row["tp_R_from_fill"] = (lim - fill) * d / abs(fill - stp)
                if sig and box:
                    row["stop_is_box_edge"] = abs(stp - (box[1] if d > 0 else box[0])) < 0.011
                    close = sig[0]["c"]
                    row["tp_R_from_close"] = (lim - close) * d / abs(close - stp) if close != stp else None
        out.append(row)
    return out


def audit_text(rows):
    if not rows:
        return "Sin entradas de la caja ese dia."
    lines = ["Entradas de la caja contra la regla (entrar al cierre de la vela de ruptura, stop en el otro borde, 70% a 1,7R):"]
    for r in rows:
        f = lambda k, fmt: (fmt % r[k]) if r.get(k) is not None else "-"
        lines.append("%s %s: vela %s, ejecutada %s s despues de su cierre; precio %s R respecto del cierre "
                     "(negativo = peor); riesgo real %s veces el de la regla; 70%% a %s R desde la ejecucion "
                     "(%s R desde el cierre de la vela); stop en el borde de la caja: %s" % (
                         r["symbol"], "largo" if r["dir"] > 0 else "corto", r.get("bar", "-"), f("delay_s", "%d"),
                         f("slip_R", "%+.2f"), f("risk_ratio", "%.2f"), f("tp_R_from_fill", "%.2f"),
                         f("tp_R_from_close", "%.2f"), {True: "si", False: "NO"}.get(r.get("stop_is_box_edge"), "-"))
                     + ("; la orden se lleno solo en parte (el resto se cancelo)" if r.get("part") else ""))
        if r.get("best_R_from_fill") is not None:
            lines.append("    desde la entrada llego hasta %+.2f R (velas IEX); toco el precio del 70%%: %s; orden del 70%%: %s" % (
                r["best_R_from_fill"], {True: "si", False: "no"}.get(r.get("touched_tp"), "-"), r.get("tp_status", "-")))
    return "\n".join(lines)


def day_lines(acct, now_utc, bars_by_sym, state=None):
    """Why each index did or did not enter today, without prices or sizes (the CI log is public)."""
    state = state if state is not None else (paper.read_json(STATE, {}) or {})
    now_et = scan.to_eastern(now_utc)
    day = now_et.date()
    positions = acct.positions()
    lines = ["Hoy por indice (%s NY):" % now_et.strftime("%H:%M")]
    for sym in symbols():
        bars = bars_by_sym.get(sym) or []
        parts = []
        pos = positions.get(sym)
        if pos:
            e = entry_of(acct, sym)
            parts.append("posicion abierta %s del %s" % ("larga" if float(pos.get("qty") or 0) > 0 else "corta",
                                                         (e or {}).get("client_order_id", "orb-?-?").split("-")[2] if e else "?"))
        closed = closed_today_at(acct, sym, day)
        if closed:
            parts.append("una operacion anterior se cerro hoy a las %s" % closed.strftime("%H:%M"))
            if STRATEGY.get("block_after_loss") and stopped_at_loss_today(acct, sym, day):
                parts.append("toco stop con perdida: no opera mas hoy")
        box = box_of(bars, day)
        if box is None:
            parts.append("caja sin completar")
        else:
            since = _since(state, sym, day, acct)
            sig = first_signal(bars, day, box, now_et, since)
            if sig:
                parts.append("primera senal %s a las %s%s" % ("larga" if sig[1] > 0 else "corta",
                             (sig[0]["t"] + datetime.timedelta(minutes=5)).strftime("%H:%M"),
                             " (despues del cierre de las %s)" % since.strftime("%H:%M") if since else ""))
            else:
                parts.append("sin cierre fuera de la caja%s" % (" despues de las %s" % since.strftime("%H:%M") if since else ""))
        o = acct.get(cid(sym, day, "in"))
        if o is not None:
            got = _got(o)
            parts.append("orden de entrada: %s%s" % (o.get("status"), " (llena en parte)" if 0 < got < float(o.get("qty") or 0) else ""))
        else:
            parts.append("sin orden de entrada hoy")
        lines.append("  %s: %s" % (sym, "; ".join(parts)))
    return "\n".join(lines)


def status_text(acct, now_utc, bars_by_sym):
    now_et = scan.to_eastern(now_utc)
    day = now_et.date()
    lines = ["<b>%s (paper)</b> %s %s NY" % (title("Caja 09:00-10:00"), day.isoformat(), now_et.strftime("%H:%M"))]
    positions = acct.positions()
    for sym in symbols():
        bars = bars_by_sym.get(sym) or []
        box = box_of(bars, day)
        if box is None:
            lines.append("%s: caja sin completar" % sym)
            continue
        sig = first_signal(bars, day, box, now_et)
        txt = "%s: caja %.2f-%.2f (%d velas)" % (sym, box[1], box[0], box[2])
        if sig:
            txt += ", senal %s a las %s (cierre %.2f)" % ("larga" if sig[1] > 0 else "corta",
                                                         (sig[0]["t"] + datetime.timedelta(minutes=5)).strftime("%H:%M"),
                                                         sig[0]["c"])
        if sym in positions:
            p = positions[sym]
            txt += "; abierta %s %s, P&L %.2f" % (p.get("side"), p.get("qty"), float(p.get("unrealized_pl") or 0))
        lines.append(txt)
    return "\n".join(lines)


def events_text(now_utc, events):
    now_et = scan.to_eastern(now_utc)
    return "<b>%s (paper)</b> %s NY\n%s" % (title("Caja 09:00"), now_et.strftime("%Y-%m-%d %H:%M"),
                                                   "\n".join("%s: %s" % e for e in events))


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


STOPS = ("stop", "stop_limit", "trailing_stop")


def _placed(o):
    return o.get("submitted_at") or o.get("created_at") or ""


def adopt_hand_orders(by, orders):
    """Add to the box trades (by: {trade key: its orders}) the orders made by hand on Alpaca's page, which carry
    a random name: the copy of an order that was edited there (followed through "replaces"), and an exit placed
    there (a stop, a limit, Liquidate) while the trade was open. Never more shares than the trade had left."""
    rows, ours = {}, {}                                   # order id -> order / (trade key, kind)
    for o in orders:
        c = o.get("client_order_id") or ""
        key = "-".join(c.split("-")[:3]) if c.startswith("orb-") and c.count("-") >= 3 else None
        for x, leg in [(o, "")] + [(l, "-leg") for l in o.get("legs") or []]:
            if x.get("id"):
                rows[x["id"]] = (dict(x, symbol=x.get("symbol") or o.get("symbol")), None if leg == "" else o)
                if key in by:
                    ours[x["id"]] = (key, c.split("-", 3)[3] + leg)
    entries = {}
    for key, os_ in by.items():
        e = next((o for o in os_ if (o.get("client_order_id") or "").endswith("-in") and _got(o) > 0), None)
        if e is not None:
            entries[key] = e

    def origin(oid):
        """What the first order of an edited chain was: (trade key, kind), or its name when it is not ours."""
        seen = set()
        while oid in rows and oid not in seen:
            if oid in ours:
                return ours[oid]
            seen.add(oid)
            before = rows[oid][0].get("replaces")
            if not before:
                parent = rows[oid][1]
                return (parent or rows[oid][0]).get("client_order_id") or ""
            oid = before
        return ""

    hand = []
    for oid, (o, parent) in rows.items():
        if oid in ours or o.get("status") == "replaced":
            continue
        src = origin(oid)
        if isinstance(src, tuple):
            key, kind = src
            kind = "b0-tp" if kind.endswith("-tp") or kind == "tp" else "run-mano" if o.get("type") in STOPS else "man-alpaca"
        elif src.startswith(("swing-", "orb-")):
            continue
        else:
            # the box trade of that index that was open when it was placed: the last one entered before it
            when = _placed(o) or _placed(parent or {})
            keys = [k for k, e in entries.items() if k.split("-")[1] == o.get("symbol")
                    and when and (e.get("filled_at") or _placed(e) or "9") <= when]
            if not keys:
                continue
            key = max(keys, key=lambda k: entries[k].get("filled_at") or _placed(entries[k]))
            kind = "run-mano" if o.get("type") in STOPS else "man-alpaca"
        if key in entries and o.get("side") and o.get("side") != entries[key].get("side"):
            hand.append((o.get("filled_at") or "9", key, dict(o, client_order_id="%s-%s" % (key, kind))))
    left = {}
    for key, e in entries.items():
        left[key] = _got(e) - sum(_got(o) for o in by[key] if o is not e and o.get("side") != e.get("side")
                                  and o.get("status") != "replaced")
    for _, key, o in sorted(hand, key=lambda h: h[0]):
        got = min(_got(o), max(0.0, left[key]))
        if _got(o) > 0:
            if got <= 0:
                continue                                  # shares that were not this trade's
            left[key] -= got
            o["filled_qty"] = got
        by[key].append(o)
    for key, os_ in by.items():                           # a stop still listed for a trade that ended is not its own
        if left.get(key, 1) <= 1e-9:
            by[key] = [o for o in os_ if _got(o) > 0 or not (o.get("client_order_id") or "").endswith(("-run-mano", "-man-alpaca"))]


def trades_from_orders(orders):
    """The box strategy's trades, rebuilt from the paper orders (client ids orb-SYMBOL-YYYYMMDD-part), with
    the orders edited or placed by hand on Alpaca's page."""
    by = {}
    for o in orders:
        c = o.get("client_order_id") or ""
        if not c.startswith("orb-"):
            continue
        parts = c.split("-")
        if len(parts) < 4:
            continue
        key = "-".join(parts[:3])
        by.setdefault(key, []).append(o)
        for leg in o.get("legs") or []:
            by[key].append(dict(leg, client_order_id=c + "-leg"))
    adopt_hand_orders(by, orders)
    trades = []
    for key, os_ in sorted(by.items()):
        _, sym, day = key.split("-")
        entry = next((o for o in os_ if (o.get("client_order_id") or "").endswith("-in")
                      and (o.get("status") == "filled" or (_f(o.get("filled_qty")) or 0) > 0)), None)
        if entry is None:
            continue
        side = 1 if entry.get("side") == "buy" else -1
        px, qty = _f(entry.get("filled_avg_price")), _f(entry.get("filled_qty")) or _f(entry.get("qty"))
        # the trade's 1R is measured to its FIRST stop (the box edge): the runner's first order ("-run", kept by
        # Alpaca as "replaced" when it is moved), else the oldest stop; a stop moved later must not change it
        first_run = next((o for o in os_ if (o.get("client_order_id") or "") == key + "-run"
                          and _f(o.get("stop_price"))), None)
        olds = sorted([o for o in os_ if o.get("type") == "stop" and _f(o.get("stop_price"))
                       and px and abs(_f(o.get("stop_price")) - px) > 0.005],
                      key=lambda o: o.get("submitted_at") or o.get("created_at") or "")
        stop = _f(first_run.get("stop_price")) if first_run else (_f(olds[0].get("stop_price")) if olds else None)
        # every order that sold shares counts, also one cancelled after a partial fill (a trim's immediate-or-
        # cancel limit ends "canceled" with shares filled); a "replaced" order's fills go on in its new copy
        exits = [o for o in os_ if o is not entry and (_f(o.get("filled_qty")) or 0) > 0 and o.get("status") != "replaced"
                 and o.get("side") != entry.get("side")]
        out_qty = sum(_f(o.get("filled_qty")) or 0 for o in exits)
        pnl = sum(((_f(o.get("filled_avg_price")) or 0) - px) * side * (_f(o.get("filled_qty")) or 0) for o in exits)
        risk = abs(px - stop) * qty if (stop and px and qty) else None
        partial = any((o.get("client_order_id") or "").endswith("-tp") and o.get("status") == "filled" for o in os_)
        tps = sorted([o for o in os_ if (o.get("client_order_id") or "").endswith("-tp")],
                     key=lambda o: o.get("submitted_at") or o.get("created_at") or "")
        tp = tps[-1] if tps else None                     # after a trim, the newest copy
        live_stops = [{"price": _f(o.get("stop_price")), "qty": _f(o.get("qty")), "at": _placed(o) or None,
                       "kind": (o.get("client_order_id") or "").split("-", 3)[-1]}
                      for o in os_ if o.get("type") in STOPS and o.get("status") in ("new", "accepted", "held", "pending_new")
                      and _f(o.get("stop_price"))]
        trades.append({
            "id": key, "symbol": sym, "day": "%s-%s-%s" % (day[:4], day[4:6], day[6:]), "side": "largo" if side > 0 else "corto",
            "dir": side, "qty": qty, "entry": px, "stop": stop, "entry_time": entry.get("filled_at"),
            "partial_done": partial, "closed_qty": out_qty, "open": out_qty < (qty or 0) - 1e-9,
            "realized_pnl": round(pnl, 2), "realized_R": round(pnl / risk, 3) if risk else None,
            "tp_price": _f((tp or {}).get("limit_price")), "tp_status": (tp or {}).get("status"),
            "stops_now": sorted(live_stops, key=lambda x: x["price"] * side),
            "closed_at": max([o.get("filled_at") or o.get("updated_at") or "" for o in exits] or [""]) or None,
            "exits": [{"time": o.get("filled_at") or o.get("canceled_at") or o.get("updated_at"),
                       "qty": _f(o.get("filled_qty")), "price": _f(o.get("filled_avg_price")),
                       "kind": (o.get("client_order_id") or "").split("-", 3)[-1]} for o in exits]})
    return trades


EXIT_ES = {"run-r": "\u274c stop repuesto", "tp": "\u2705 70% a 1,7R", "tp-leg": "\u274c stop (70%)", "run": "\u274c stop (30%)",
           "run-be": "\u2796 breakeven (30%)", "run-be2": "\u2796 breakeven (30%)"}


def exit_name(kind):
    kind = kind or ""
    if kind.startswith("man"):
        return "\u270b cierre manual"
    if kind.startswith("run-t"):
        return "\U0001F4C8 stop en la caja anterior"
    if kind.startswith("run-m"):
        return "\U0001F6D1 stop movido a mano"
    if kind.startswith("trim"):
        return "\u2702 recorte por tamano"
    if kind[:1] == "b" and kind[1:2].isdigit() and kind.endswith("-tp-leg"):
        return EXIT_ES["tp-leg"]
    if kind[:1] == "b" and kind[1:2].isdigit() and kind.endswith("-tp"):
        return EXIT_ES["tp"]
    if kind.startswith("run-be"):
        return EXIT_ES["run-be"]
    if kind.startswith("run-b") and kind[5:6].isdigit():
        return EXIT_ES["run"]
    return EXIT_ES.get(kind, "salida")


def _usd(v):
    return ("+" if v >= 0 else "-") + "$" + "{:,.0f}".format(abs(v))


def _ny_day(stamp):
    t = _utc_of(stamp)
    return scan.to_eastern(t).date() if t else None


def report_text(acct, now_utc):
    """The box at the close: today's entries and exits, the open trades with what they banked and their stop
    now, R and dollars. For Telegram (the swing summary is paper_trader.py's)."""
    now_et = scan.to_eastern(now_utc)
    day = now_et.date()
    trades = trades_from_orders(acct.orders("all", None, 500))
    positions = acct.positions()
    open_orders = acct.orders("open", None, 200)
    lines = ["\U0001F319 <b>%s \u00b7 cierre %s</b> (paper, Alpaca)" % (title("Caja 09:00"), day.strftime("%d-%m")), ""]
    fresh = [t for t in trades if t["day"] == day.isoformat()]
    if fresh:
        lines.append("<b>Entradas de hoy (%d)</b>" % len(fresh))
        for t in fresh:
            lines.append("%s %s %s \u00b7 entrada $%.2f \u00b7 stop $%.2f" % (
                "\U0001F7E2" if t["dir"] > 0 else "\U0001F534", t["symbol"], t["side"].upper(), t["entry"] or 0, t["stop"] or 0))
    else:
        lines.append("Hoy no hubo entradas.")
    banked_R = banked_usd = 0.0
    outs = []
    for t in trades:
        risk = abs(t["entry"] - t["stop"]) if t.get("entry") and t.get("stop") else None
        for x in t.get("exits") or []:
            if _ny_day(x.get("time")) != day or x.get("price") is None:
                continue
            part = (x.get("qty") or 0) / t["qty"] if t.get("qty") else 0
            r = (x["price"] - t["entry"]) * t["dir"] / risk * part if risk else None
            usd = (x["price"] - t["entry"]) * t["dir"] * (x.get("qty") or 0)
            banked_R += r or 0
            banked_usd += usd
            outs.append("\u2022 %s \u00b7 %s \u00b7 %s \u00b7 %s" % (
                t["symbol"], exit_name(x.get("kind")), ("%+.2fR" % r) if r is not None else "-", _usd(usd)))
    if outs:
        lines += ["", "<b>Salidas de hoy (%d)</b>" % len(outs)] + outs
    live = [t for t in trades if t["open"] and t["symbol"] in positions]
    if live:
        lines += ["", "<b>Abiertas (%d)</b>" % len(live)]
        open_R = open_usd = 0.0
        for t in live:
            p = positions[t["symbol"]]
            last = _f(p.get("current_price")) or t["entry"]
            risk = abs(t["entry"] - t["stop"]) if t.get("stop") else None
            left = abs(_f(p.get("qty")) or 0)
            r_now = (last - t["entry"]) * t["dir"] / risk if risk else None
            usd = (last - t["entry"]) * t["dir"] * left
            open_usd += usd
            stop_now = None
            for o in open_orders:
                for x in [o] + list(o.get("legs") or []):
                    if (x.get("symbol") or o.get("symbol")) == t["symbol"] and x.get("type") == "stop" and x.get("stop_price"):
                        stop_now = _f(x["stop_price"])
            got = t.get("realized_R")
            age = trading_days_between(datetime.date.fromisoformat(t["day"]), day)
            lines.append("%s %s %s \u00b7 entrada $%.2f \u2192 $%.2f \u00b7 %s ahora \u00b7 %s" % (
                "\U0001F7E2" if t["dir"] > 0 else "\U0001F534", t["symbol"], t["side"].upper(), t["entry"], last,
                ("%+.2fR" % r_now) if r_now is not None else "-", _usd(usd)))
            lines.append("   %s \u00b7 stop %s \u00b7 d\u00eda %d de %d" % (
                ("cobrado %+.2fR (70%%)" % got) if t.get("partial_done") and got is not None else "70% pendiente",
                ("$%.2f%s" % (stop_now, " (breakeven)" if abs(stop_now - t["entry"]) < 0.011 else "")) if stop_now else "-",
                age, STRATEGY["max_days"]))
        lines += ["", "Resultado abierto: %s" % _usd(open_usd)]
    else:
        lines += ["", "Sin operaciones abiertas de la caja."]
    if outs:
        lines.append("Cobrado hoy: <b>%+.2fR</b> (%s)" % (banked_R, _usd(banked_usd)))
    lines += ["", "<i>Cuenta simulada: sin dinero real. No es asesor\u00eda financiera.</i>"]
    return "\n".join(lines)


def close_report_once(acct, now_utc, send):
    """After 16:00 New York, the close report once a day (the passes run every 5 minutes)."""
    now_et = scan.to_eastern(now_utc)
    if now_et.time() < datetime.time(16, 0) or not scan.trading_day(now_et.date())[0]:
        return False
    state = paper.read_json(STATE, {}) or {}
    said = state.setdefault("said", {}).setdefault(now_et.date().isoformat(), [])
    if "close-report" in said:
        return False
    send(report_text(acct, now_utc))
    said.append("close-report")
    paper.write_json(STATE, state)
    return True

def adjust(acct, now_utc, bars_by_sym, plan, above_pct, dry_run=False, sleep=time.sleep):
    """A hand adjustment of the open box trades: close part of each at the market (plan: {symbol: % of the shares
    it entered with}, taken from the rest, never from the 70% order's shares) and move every stop to a little past
    today's extreme (the high for a short, the low for a long, plus above_pct %), only where that is closer than
    the stop it has. -> [(symbol, what was done)]."""
    now_et = scan.to_eastern(now_utc)
    today, tag = now_et.date(), now_et.strftime("%H%M")
    positions = acct.positions()
    out = []
    for sym in symbols():
        pos = positions.get(sym)
        if not pos:
            continue
        entry = entry_of(acct, sym)
        if entry is None:
            out.append((sym, "posicion que no es de la caja: no se toca"))
            continue
        tday = datetime.datetime.strptime(entry["client_order_id"].split("-")[2], "%Y%m%d").date()
        d = 1 if entry.get("side") == "buy" else -1
        held = int(abs(float(pos.get("qty") or 0)))
        bought = int(_got(entry)) or held
        mine = [o for o in acct.orders("open", sym, 100) if (o.get("client_order_id") or "").startswith(cid(sym, tday, ""))]
        runner = next((o for o in mine if (o.get("client_order_id") or "").startswith(cid(sym, tday, "run"))), None)
        oco = next((o for o in mine if (o.get("client_order_id") or "").endswith("-tp")), None)
        todays = [b for b in bars_by_sym.get(sym) or [] if b["t"].date() == today and b["t"].time() >= datetime.time(9, 30)]
        new_stop = None
        if todays:
            if d < 0:
                new_stop = math.ceil(max(b["h"] for b in todays) * (1 + above_pct / 100.0) * 100) / 100.0
            else:
                new_stop = math.floor(min(b["l"] for b in todays) * (1 - above_pct / 100.0) * 100) / 100.0

        def closer(cur):
            return new_stop is not None and cur and (new_stop - cur) * d > 0.004
        want = int(round(bought * plan.get(sym, 0) / 100.0))
        free = int(float(runner.get("qty") or 0)) if runner else 0
        n_close = min(want, free) if oco is not None else min(want, max(0, held - 1))
        msgs = []
        try:
            if runner is not None:
                cur = float(runner.get("stop_price") or 0)
                keep = free - n_close
                stop_px = new_stop if closer(cur) else cur
                if keep <= 0:
                    if not dry_run:
                        acct.cancel(runner["id"])
                elif keep != free or stop_px != cur:
                    if not dry_run:
                        acct.replace(runner["id"], {"qty": str(keep), "stop_price": "%.2f" % stop_px,
                                                    "client_order_id": cid(sym, tday, "run-m" + tag)})
                if keep > 0 and stop_px != cur:
                    msgs.append("stop del resto %.2f -> %.2f" % (cur, stop_px))
                if not dry_run and n_close:
                    sleep(1.0)                            # let Alpaca free the shares the stop held
            if n_close > 0:
                if not dry_run:
                    acct.submit({"symbol": sym, "qty": str(n_close), "side": "buy" if d < 0 else "sell", "type": "market",
                                 "time_in_force": "day", "client_order_id": cid(sym, tday, "man-" + tag)})
                msgs.append("cerradas %d acciones (%.0f%% de la entrada) a mercado" % (n_close, 100.0 * n_close / bought))
            elif plan.get(sym):
                msgs.append("no hay acciones libres para cerrar el %s%%" % plan[sym])
            if oco is not None:
                leg = next((x for x in oco.get("legs") or [] if x.get("type") == "stop"), None)
                if leg is not None and closer(float(leg.get("stop_price") or 0)):
                    if not dry_run:
                        acct.replace(leg["id"], {"stop_price": "%.2f" % new_stop})
                    msgs.append("stop del 70%% %.2f -> %.2f" % (float(leg["stop_price"]), new_stop))
        except paper.PaperError as e:
            msgs.append("Alpaca rechazo un paso: %s" % e)
        if new_stop is not None and not any("stop del" in m for m in msgs):
            msgs.append("el %s de hoy %s %.2f%% (%.2f) no acerca el stop: se deja" % (
                "maximo" if d < 0 else "minimo", "+" if d < 0 else "-", above_pct, new_stop))
        out.append((sym, "; ".join(msgs) or "sin cambios"))
    return out


def last_prices(now_utc, http=None):
    """The newest IEX price of each symbol, pre-market included (5 minute bars of the last 4 days).
    -> {symbol: (price, New York time)}."""
    md = scan._marketdata()
    if md is None or not md.enabled():
        return {}
    start = now_utc - datetime.timedelta(days=4)
    raw = md.multi_bars(symbols(), "5Min", md._iso(start), md._iso(now_utc), STRATEGY["feed"], http=http)
    out = {}
    for s_ in symbols():
        b = ny_bars(raw.get(s_))
        if b:
            out[s_] = (b[-1]["c"], b[-1]["t"] + datetime.timedelta(minutes=5))
    return out


def book(acct, prices=None):
    """Each open box trade: its stops now and what they lock in, in R of the trade's own risk (entry to the
    box edge). A stop past the entry (below it on a short, above it on a long) locks profit; at the entry,
    nothing lost; before it, a loss. -> [dict]."""
    prices = prices or {}
    out = []
    positions = acct.positions()
    for sym in symbols():
        pos = positions.get(sym)
        if not pos:
            continue
        entry = entry_of(acct, sym)
        if entry is None:
            continue
        tday = datetime.datetime.strptime(entry["client_order_id"].split("-")[2], "%Y%m%d").date()
        d = 1 if entry.get("side") == "buy" else -1
        px = float(entry.get("filled_avg_price") or 0)
        held = int(abs(float(pos.get("qty") or 0)))
        rec = (paper.read_json(STATE, {}) or {}).get("trades", {}).get(entry.get("client_order_id"), {})
        stop0 = rec.get("stop")
        tp = tp_of(acct, sym, tday)
        if stop0 is None:
            first = acct.get(cid(sym, tday, "run"))           # the runner's first stop: the box edge
            stop0 = _f((first or {}).get("stop_price"))
        if stop0 is None and tp is not None:
            stop0 = next((_f(x.get("stop_price")) for x in tp.get("legs") or [] if x.get("type") == "stop"), None)
        risk = abs(px - stop0) if stop0 else None
        mine = [o for o in acct.orders("open", sym, 100) if (o.get("client_order_id") or "").startswith(cid(sym, tday, ""))]
        stops = []
        exit_side = "sell" if d > 0 else "buy"
        others = [o for o in acct.orders("open", sym, 100) if not (o.get("client_order_id") or "").startswith("orb-")
                  and o.get("type") == "stop" and o.get("side") == exit_side]
        for o in mine + others:
            if o.get("order_class") == "oco":
                for leg in o.get("legs") or []:
                    if leg.get("type") == "stop" and _f(leg.get("stop_price")):
                        stops.append((int(float(leg.get("qty") or o.get("qty") or 0)), float(leg["stop_price"])))
            elif o.get("type") == "stop" and _f(o.get("stop_price")):
                stops.append((int(float(o.get("qty") or 0)), float(o["stop_price"])))
        last = prices.get(sym, (None, None))[0] or _f(pos.get("current_price"))
        r = (lambda x: (x - px) * d / risk) if risk else (lambda x: None)
        kinds = []
        for o in acct.orders("open", sym, 100):
            k = (o.get("client_order_id") or "?")
            k = k.split("-", 3)[-1] if k.startswith("orb-") else "otra"
            kinds.append("%s %s%s %s%s" % (k, o.get("type"), "/" + o["order_class"] if o.get("order_class") else "", o.get("status"),
                                           " [" + ",".join("%s %s" % (x.get("type"), x.get("status")) for x in o.get("legs") or []) + "]"
                                           if o.get("legs") else ""))
        out.append({"symbol": sym, "dir": d, "day": tday, "entry": px, "stop0": stop0, "held": held, "orders": kinds,
                    "partial_done": _filled(tp), "stops": stops, "covered": sum(q for q, _ in stops),
                    "locked_R": [r(sp) for _, sp in stops], "price": last, "price_R": r(last) if last else None,
                    "price_at": prices.get(sym, (None, None))[1]})
    return out


def recent_closed_text(acct, now_utc, days=3):
    """The box trades that finished in the last few days, in R and by exit (no prices or dollars)."""
    cut = (scan.to_eastern(now_utc).date() - datetime.timedelta(days=days)).isoformat()
    lines = []
    for t in trades_from_orders(acct.orders("all", None, 500)):
        last = max((x.get("time") or "" for x in t["exits"]), default="")
        if t["open"] or not last or (_ny_day(last) or datetime.date.min).isoformat() < cut:
            continue
        lines.append("%s %s del %s: cerrada el %s, %s (%s)" % (
            t["symbol"], t["side"], t["day"], _ny_day(last).isoformat(),
            "%+.2fR" % t["realized_R"] if t["realized_R"] is not None else "R sin calcular",
            ", ".join(exit_name(x["kind"]) for x in sorted(t["exits"], key=lambda x: x.get("time") or ""))))
    return "Cerradas en los ultimos %d dias:\n%s" % (days, "\n".join("  " + x for x in lines) if lines else "  ninguna")


def trade_steps_text(acct, sym, day):
    """Every order of one box trade, in time order: kind, type, status, its stop or limit and its fill in R of
    the trade's risk, and the New York time (no prices or sizes)."""
    os_ = [o for o in acct.orders("all", sym, 200) if (o.get("client_order_id") or "").startswith(cid(sym, day, ""))]
    rows = []
    for o in os_:
        rows.append(o)
        for leg in o.get("legs") or []:
            rows.append(dict(leg, client_order_id=(o.get("client_order_id") or "") + "-leg"))
    entry = next((o for o in rows if (o.get("client_order_id") or "").endswith("-in")), None)
    if entry is None or not _f(entry.get("filled_avg_price")):
        return "  %s %s: sin entrada" % (sym, day.isoformat())
    px = float(entry["filled_avg_price"])
    d = 1 if entry.get("side") == "buy" else -1
    rec = (paper.read_json(STATE, {}) or {}).get("trades", {}).get(entry.get("client_order_id"), {})
    stop0 = rec.get("stop") or _f((acct.get(cid(sym, day, "run")) or {}).get("stop_price"))
    if stop0 is None:
        stop0 = next((_f(x.get("stop_price")) for x in rows if x.get("type") == "stop" and _f(x.get("stop_price"))
                      and abs(_f(x["stop_price"]) - px) > 0.005), None)
    risk = abs(px - stop0) if stop0 else None
    r = lambda x: ("%+.2fR" % ((x - px) * d / risk)) if (risk and x is not None) else "-"
    out = ["  %s %s %s (orden a orden, en R desde la entrada):" % (sym, "largo" if d > 0 else "corto", day.isoformat())]
    def when(o):
        return o.get("filled_at") or o.get("canceled_at") or o.get("updated_at") or o.get("submitted_at") or o.get("created_at") or ""
    for o in sorted(rows, key=when):
        t = _utc_of(when(o))
        k = (o.get("client_order_id") or "").split("-", 3)[-1]
        lvl = _f(o.get("stop_price")) if o.get("type") == "stop" else _f(o.get("limit_price"))
        out.append("    %s %-10s %-6s %-9s nivel %s; ejecutada %s%s" % (
            scan.to_eastern(t).strftime("%H:%M:%S") if t else "--:--:--", k, o.get("type"), o.get("status"),
            r(lvl), r(_f(o.get("filled_avg_price"))) if _f(o.get("filled_avg_price")) else "no",
            " (parte)" if _f(o.get("filled_qty")) and _f(o.get("qty")) and _f(o.get("filled_qty")) < _f(o.get("qty")) else ""))
    return "\n".join(out)


def locks_profit(row):
    """Every share of the trade has a stop past its entry, and the price is still on the right side of it."""
    if not row["stops"] or row["covered"] < row["held"] or any(x is None or x <= 0.005 for x in row["locked_R"]):
        return False
    if row["price"] is not None and any((row["price"] - sp) * row["dir"] <= 0 for _, sp in row["stops"]):
        return False
    return True


def book_text(rows, private=False):
    """R only for the public log; prices too with private=True (Telegram)."""
    if not rows:
        return "Sin operaciones de la caja abiertas."
    lines = []
    for r in rows:
        side = "largo" if r["dir"] > 0 else "corto"
        locked = ", ".join("%+.2fR" % x for x in r["locked_R"] if x is not None) or "sin stop"
        txt = "%s %s del %s: %s; stop(s) aseguran %s" % (
            r["symbol"], side, r["day"].isoformat(), "70% cobrado" if r["partial_done"] else "70% sin cobrar", locked)
        if r["covered"] < r["held"]:
            txt += " (PARTE SIN STOP)"
        if r["price_R"] is not None:
            txt += "; precio en %+.2fR%s" % (r["price_R"], (" (%s NY)" % r["price_at"].strftime("%a %H:%M")) if r["price_at"] else "")
        txt += "; %s" % ("el stop asegura ganancia" if locks_profit(r) else "NO asegura ganancia")
        txt += "; ordenes abiertas: %s" % (" | ".join(r.get("orders") or []) or "ninguna")
        if private:
            txt += "\n    entrada %.2f, stop inicial %s, stops %s, precio %s, %d acciones" % (
                r["entry"], "%.2f" % r["stop0"] if r["stop0"] else "-", ", ".join("%.2f" % sp for _, sp in r["stops"]) or "-",
                "%.2f" % r["price"] if r["price"] else "-", r["held"])
        lines.append(txt)
    return "\n".join(lines)


def close_trades(acct, now_utc, which, prices=None, dry_run=False, sleep=time.sleep):
    """Close open box trades with a market order (sent before the open, it fills at the opening price).
    which: 'todas', 'si-no-asegura' (only those whose stops do not lock profit) or 'QQQ,SPY'.
    Their stop and target orders are cancelled first (Alpaca holds the shares for them); if the close is
    refused the old stop is put back. -> [(symbol, what was done)]."""
    tag = scan.to_eastern(now_utc).strftime("%H%M")
    want = None if which in ("todas", "si-no-asegura") else {s_.strip().upper() for s_ in which.split(",") if s_.strip()}
    out = []
    for r in book(acct, prices):
        sym, tday = r["symbol"], r["day"]
        if want is not None and sym not in want:
            continue
        pending = [o for o in acct.orders("open", sym, 100) if "-man-close" in (o.get("client_order_id") or "")]
        if pending:
            out.append((sym, "ya tiene una orden de cierre pendiente: no se manda otra"))
            continue
        if which == "si-no-asegura" and locks_profit(r):
            out.append((sym, "se deja: el stop asegura ganancia (%s)" % ", ".join("%+.2fR" % x for x in r["locked_R"])))
            continue
        if dry_run:
            out.append((sym, "(prueba, sin ordenes) se cerraria a mercado"))
            continue
        exit_side = "buy" if r["dir"] < 0 else "sell"

        def holding(o):
            # the bot's own orders, and any other stop or limit on the exit side (a hand "protect" stop) that
            # would hold shares and make Alpaca refuse the close
            c = o.get("client_order_id") or ""
            return c.startswith("orb-%s-" % sym) or (o.get("side") == exit_side and o.get("type") in ("stop", "limit", "stop_limit"))
        mine = [o for o in acct.orders("open", sym, 100) if holding(o)]
        try:
            for o in mine:
                acct.cancel(o["id"])
            for _ in range(10):                               # wait for Alpaca to free the shares the stops held
                if not [o for o in acct.orders("open", sym, 100) if holding(o)]:
                    break
                sleep(1.0)
            acct.submit({"symbol": sym, "qty": str(r["held"]), "side": "buy" if r["dir"] < 0 else "sell",
                         "type": "market", "time_in_force": "day", "client_order_id": cid(sym, tday, "man-close" + tag)})
            out.append((sym, "orden a mercado para cerrar todo enviada (antes de la apertura se ejecuta a las 09:30)"))
        except paper.PaperError as e:
            msg = "Alpaca rechazo el cierre: %s" % e
            if r["stops"]:
                best = max((sp for _, sp in r["stops"]), key=lambda sp: (sp - r["entry"]) * r["dir"])
                try:
                    acct.submit({"symbol": sym, "qty": str(r["held"]), "side": "buy" if r["dir"] < 0 else "sell",
                                 "type": "stop", "time_in_force": "gtc", "stop_price": "%.2f" % best,
                                 "client_order_id": cid(sym, tday, "run-r" + tag)})
                    msg += "; se repuso el stop"
                except paper.PaperError as e2:
                    msg += "; NO se pudo reponer el stop: %s" % e2
            out.append((sym, msg))
    return out


def hand_side(bars, day, box, now_et, first):
    """The side a hand entry takes: the last completed bar's, when it closed outside the box; if it closed back
    inside, 0, or with first=True today's first breakout (the bot's own signal). -> (last close, side)."""
    done = [b for b in bars if b["t"].date() == day and b["t"] + datetime.timedelta(minutes=5) <= now_et]
    last = done[-1]["c"] if done else None
    k = 0 if last is None else 1 if last > box[0] else -1 if last < box[1] else 0
    if last is not None and not k and first:
        sig = first_signal(bars, day, box, now_et)
        k = sig[1] if sig else 0
    return last, k


def enter_now(acct, sym, now_utc, bars, state, dry_run=False, sleep=time.sleep, share=1.0, first=False):
    """A hand entry at the market in the direction of today's box breakout (the last completed bar closed
    outside the box), with the same exits as the bot: stop at the other box edge, 70% at 1.7R from the fill,
    the rest with the stop. Uses today's entry id, so the bot then manages it and never enters twice.
    share: the part of the normal size (0.5 = half the risk). -> (symbol, text)."""
    now_et = scan.to_eastern(now_utc)
    day = now_et.date()
    if sym in acct.positions():
        return sym, "ya hay una posicion abierta: no se entra"
    if acct.get(cid(sym, day, "in")) is not None:
        return sym, "el bot ya tiene una orden de entrada hoy: no se entra otra vez"
    box = box_of(bars, day)
    if box is None:
        return sym, "la caja de hoy no esta completa: no se entra"
    close, direction = hand_side(bars, day, box, now_et, first)
    if close is None:
        return sym, "sin velas de hoy: no se entra"
    if not direction:
        return sym, "la ultima vela cerro dentro de la caja: no hay ruptura, no se entra"
    p = plan(direction, close, box, acct.equity(), used=in_use(acct))
    if p is not None and share < 1:
        p["qty"] = int(p["qty"] * share)
    if p is None or p["qty"] < 2:
        return sym, "tamano menor a 2 acciones: no se entra"
    side = "buy" if direction > 0 else "sell"
    if dry_run:
        return sym, "(prueba) entraria %s %d a mercado; stop %.2f" % ("largo" if direction > 0 else "corto", p["qty"], p["stop"])
    in_id = cid(sym, day, "in")
    state.setdefault("trades", {})[in_id] = {"stop": p["stop"], "box": [box[0], box[1]], "dir": direction,
                                             "qty": p["qty"], "at": now_et.isoformat(), "hand": True}
    paper.write_json(STATE, state)
    acct.submit({"symbol": sym, "qty": str(p["qty"]), "side": side, "type": "market", "time_in_force": "day",
                 "client_order_id": in_id})
    o = wait_fill(acct, in_id, tries=15, sleep=sleep)
    got = int(_got(o))
    if got < 1:
        return sym, "orden a mercado enviada pero sin llenar todavia: el bot pone las salidas cuando se llene"
    fill = float(o.get("filled_avg_price") or close)
    part = max(1, min(got - 1, int(round(got * STRATEGY["partial_frac"])))) if got > 1 else 1
    q = {"dir": direction, "partial_qty": part, "runner_qty": got - part, "stop": p["stop"]}
    oco, run_body, target = exit_bodies(sym, day, q, fill)    # no bar close: the 1.7R is measured from the fill
    acct.submit(oco)
    if q["runner_qty"] > 0:
        acct.submit(run_body)
    state["trades"][in_id].update(fill=fill, qty=got)
    paper.write_json(STATE, state)
    return sym, "entrada a mano %s %d a %.2f; stop %.2f (borde de la caja), 70%% a %.2f (1,7R desde la entrada)" % (
        "largo" if direction > 0 else "corto", got, fill, p["stop"], target)


def add_now(acct, sym, now_utc, bars, state, dry_run=False, sleep=time.sleep):
    """Add to an open box position when today's box breaks the same way: a market order sized like a normal
    entry (1R to the other edge of today's box) and a stop for the added shares at that edge. The open trade's
    own exits are not touched. Client ids orb-SYM-YYYYMMDD-add / -addstop. -> (symbol, text)."""
    now_et = scan.to_eastern(now_utc)
    day = now_et.date()
    pos = acct.positions().get(sym)
    if pos is None:
        return sym, "no hay posicion abierta para sumar (para entrar usa entrar:)"
    if acct.get(cid(sym, day, "add")) is not None:
        return sym, "ya se sumo hoy: no se suma otra vez"
    box = box_of(bars, day)
    if box is None:
        return sym, "la caja de hoy no esta completa: no se suma"
    done = [b for b in bars if b["t"].date() == day and b["t"] + datetime.timedelta(minutes=5) <= now_et]
    if not done:
        return sym, "sin velas de hoy: no se suma"
    last = done[-1]
    direction = 1 if last["c"] > box[0] else -1 if last["c"] < box[1] else 0
    if not direction:
        return sym, "la ultima vela cerro dentro de la caja: no hay ruptura, no se suma"
    held = 1 if str(pos.get("side") or "long") == "long" else -1
    if direction != held:
        return sym, "la ruptura de hoy va contra la posicion abierta: no se suma (para darla vuelta usa invertir:)"
    p = plan(direction, last["c"], box, acct.equity(), used=in_use(acct))
    if p is None:
        return sym, "tamano menor a 2 acciones: no se suma"
    side = "buy" if direction > 0 else "sell"
    if dry_run:
        return sym, "(prueba) sumaria %d a mercado; stop %.2f" % (p["qty"], p["stop"])
    add_id = cid(sym, day, "add")
    state.setdefault("adds", {})[add_id] = {"stop": p["stop"], "box": [box[0], box[1]], "dir": direction,
                                            "qty": p["qty"], "at": now_et.isoformat()}
    paper.write_json(STATE, state)
    # one order with its stop attached (OTO): Alpaca refuses a plain buy while the open trade's sell stop rests
    # ("potential wash trade"); gtc so the stop stays overnight
    acct.submit({"symbol": sym, "qty": str(p["qty"]), "side": side, "type": "market", "time_in_force": "gtc",
                 "order_class": "oto", "stop_loss": {"stop_price": "%.2f" % p["stop"]}, "client_order_id": add_id})
    o = wait_fill(acct, add_id, tries=15, sleep=sleep)
    got = int(_got(o))
    if got < 1:
        try:
            acct.cancel(o["id"])
        except (paper.PaperError, KeyError, TypeError):
            pass
        return sym, "la orden a mercado no se lleno: se cancelo, no se sumo nada"
    fill = float(o.get("filled_avg_price") or last["c"])
    state["adds"][add_id].update(fill=fill, qty=got)
    paper.write_json(STATE, state)
    return sym, "se sumaron %d en %s a %.2f; stop de lo sumado %.2f (el otro borde de la caja de hoy)" % (
        got, "largo" if direction > 0 else "corto", fill, p["stop"])


def invert(acct, sym, now_utc, bars, state, prices=None, dry_run=False, sleep=time.sleep, share=1.0, first=False):
    """Turn an open box trade around when today's box confirms the other side: only if the last completed bar
    closed outside today's box AGAINST the open position, the position is closed at the market (its stops
    cancelled first) and, once flat, enter_now opens the new side with the bot's exits. -> [(symbol, text)]."""
    day = scan.to_eastern(now_utc).date()
    box = box_of(bars, day)
    if box is None:
        return [(sym, "la caja de hoy no esta completa: no se invierte")]
    now_et = scan.to_eastern(now_utc)
    close, k = hand_side(bars, day, box, now_et, first)
    if close is None:
        return [(sym, "sin velas de hoy: no se invierte")]
    if not k:
        return [(sym, "la ultima vela cerro dentro de la caja: no hay confirmacion, se deja como esta")]
    pos = acct.positions().get(sym)
    if pos is None:
        return [enter_now(acct, sym, now_utc, bars, state, dry_run=dry_run, sleep=sleep, share=share, first=first)]
    held = 1 if str(pos.get("side") or "long") == "long" else -1
    if held == k:
        return [(sym, "la caja confirma el mismo lado de la posicion abierta: se deja como esta")]
    if dry_run:
        return [(sym, "(prueba) cerraria el %s y entraria %s" % ("largo" if held > 0 else "corto",
                                                                "corto" if k < 0 else "largo"))]
    out = close_trades(acct, now_utc, sym, prices, dry_run=False, sleep=sleep)
    for _ in range(30):
        if sym not in acct.positions():
            break
        sleep(1.0)
    else:
        return out + [(sym, "el cierre no se lleno todavia: no se abre el otro lado (revisalo)")]
    return out + [enter_now(acct, sym, now_utc, bars, state, dry_run=False, sleep=sleep, share=share, first=first)]


def parse_plan(text):
    """'IWM=30,QQQ=15' -> {'IWM': 30.0, 'QQQ': 15.0}."""
    plan = {}
    for part in (text or "").split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            plan[k.strip().upper()] = float(v)
    return plan


def _bar_ready(bars_by_sym, now_et):
    """Alpaca already has the 5 minute bar that just closed, for every symbol with bars today."""
    start = (now_et.replace(second=0, microsecond=0) - datetime.timedelta(minutes=now_et.minute % 5 + 5))
    for bars in bars_by_sym.values():
        if bars and bars[-1]["t"].date() == now_et.date() and not any(b["t"] == start for b in bars[-3:]):
            return False
    return True


def _one_pass(acct, now, fetch, dry, send, sleep=time.sleep):
    try:
        events = run_pass(acct, now, fetch(now), dry_run=dry, sleep=sleep)
        if events:
            text = events_text(now, events)
            if send and not dry:
                send(text)
                print(log_line(events))
            else:
                print(text)
    except (paper.PaperError, OSError, ValueError) as e:
        print("Pasada con error (sigue vigilando): %s" % e, file=sys.stderr)


def watch(acct, until, dry, send=None, clock=None, fetch=None, sleep=time.sleep, offset=2, retries=15, quick=10):
    """Stay up through the entry window: one pass a few seconds after each 5 minute bar closes (instead of
    the next scheduled pass, a minute or two later), until `until` New York time. -> passes made."""
    clock, fetch = clock or paper.utc_now, fetch or fetch_bars
    end, n = _hm(until), 0
    ok, why = scan.trading_day(scan.to_eastern(clock()).date())
    if not ok:
        print("Mercado cerrado (%s): sin vigia." % why)
        return 0
    while True:
        et = scan.to_eastern(clock())
        if et.time() >= end:
            return n
        if n:
            nxt = et.replace(second=0, microsecond=0) + datetime.timedelta(minutes=5 - et.minute % 5, seconds=offset)
            if nxt.time() >= end:
                return n
            gap = (nxt - et).total_seconds()
            waiting = False
            if gap > quick + 2 and et.time() < ENTRY_CANCEL:
                try:
                    waiting = bool(resting_entries(acct, et.date()))
                except paper.PaperError:
                    waiting = False
            if waiting:                                     # a limit entry is resting: check it again soon
                sleep(quick)
                _one_pass(acct, clock(), fetch, dry, send, sleep)
                n += 1
                continue
            sleep(max(0.0, gap))
        try:
            now = clock()
            bars = fetch(now)
            for _ in range(retries):                    # the bar that just closed may take a few seconds to appear
                if _bar_ready(bars, scan.to_eastern(now)):
                    break
                sleep(1)
                now = clock()
                bars = fetch(now)
            events = run_pass(acct, now, bars, dry_run=dry, sleep=sleep)
            if events:
                text = events_text(now, events)
                if send and not dry:
                    send(text)
                    print(log_line(events))
                else:
                    print(text)
        except (paper.PaperError, OSError, ValueError) as e:
            print("Pasada con error (sigue vigilando): %s" % e, file=sys.stderr)
        n += 1


def log_line(events):
    """What the public CI log may show of a pass: the symbols and how many messages, nothing else."""
    return "%d aviso(s) enviados a Telegram: %s" % (len(events), ", ".join(sorted({e[0] for e in events})))


def telegram(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        print("(sin TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID: no se envia)")
        return
    n = paper._notify()
    for i in range(3):                                   # a dropped connection to Telegram is retried, then let go
        try:
            n.send(token, chat, text)
            return
        except Exception as e:                           # noqa: BLE001 (NotifyError lives in the loaded module)
            if i == 2:
                print("Telegram no respondio (%s): el aviso no se envio." % e, file=sys.stderr)
                return
            time.sleep(3 * (i + 1))


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description="The 09:00 box breakout on Alpaca PAPER.")
    ap.add_argument("cmd", choices=("status", "run", "report", "audit", "adjust", "stops", "close"))
    ap.add_argument("--which", default="si-no-asegura",
                    help="close: 'todas', 'si-no-asegura' (only trades whose stops do not lock profit) or 'QQQ,SPY'")
    ap.add_argument("--plan", default="", help="adjust: the part to close of each trade, e.g. IWM=30,QQQ=15")
    ap.add_argument("--stop-above", type=float, default=0.10,
                    help="adjust: stops to today's high (shorts) or low (longs) plus this %% (only where closer)")
    ap.add_argument("--dry-run", action="store_true", help="say what it would do, place nothing")
    ap.add_argument("--telegram", action="store_true", help="send the events (run) or the report to Telegram")
    ap.add_argument("--now", help="New York time for tests, e.g. '2026-11-18 10:06'")
    ap.add_argument("--watch-until", metavar="HH:MM",
                    help="run: stay up until this New York time, one pass a few seconds after each 5 minute bar closes")
    a = ap.parse_args(argv)
    now_utc = scan.parse_now(a.now) if a.now else paper.utc_now()
    now_et = scan.to_eastern(now_utc)
    try:
        acct = Account(paper.Paper())
        if a.cmd == "report":
            text = report_text(acct, now_utc)
            if a.telegram:
                telegram(text)
                print("Resumen de la caja enviado a Telegram.")
            else:
                print(text)
            return 0
        if a.cmd in ("stops", "close"):
            try:
                prices = last_prices(now_utc)
            except (paper.PaperError, OSError, ValueError) as e:
                print("Sin precios recientes (%s): se usa el de la posicion." % e, file=sys.stderr)
                prices = {}
            done = []
            if a.cmd == "close" and a.which.startswith("entrar:"):
                state = paper.read_json(STATE, {}) or {}
                bars = fetch_bars(now_utc)
                for sym in [x.strip().upper() for x in a.which.split(":", 1)[1].split(",") if x.strip()]:
                    if sym not in symbols():
                        done.append((sym, "no es un indice de la caja"))
                        continue
                    try:
                        done.append(enter_now(acct, sym, now_utc, bars.get(sym) or [], state,
                                              dry_run=a.dry_run or not paper.paper_on()))
                    except paper.PaperError as e:
                        done.append((sym, "Alpaca rechazo la orden: %s" % e))
                print(log_line(done))
                for sym_, txt in done:
                    print("%s: %s" % (sym_, re.sub(r"\d", "#", txt)))
                a.which = ""
                time.sleep(2)
            if a.cmd == "close" and a.which.startswith("sumar:"):
                state = paper.read_json(STATE, {}) or {}
                bars = fetch_bars(now_utc)
                for sym in [x.strip().upper() for x in a.which.split(":", 1)[1].split(",") if x.strip()]:
                    if sym not in symbols():
                        done.append((sym, "no es un indice de la caja"))
                        continue
                    try:
                        done.append(add_now(acct, sym, now_utc, bars.get(sym) or [], state,
                                            dry_run=a.dry_run or not paper.paper_on()))
                    except paper.PaperError as e:
                        done.append((sym, "Alpaca rechazo la orden: %s" % e))
                print(log_line(done))
                for sym_, txt in done:
                    print("%s: %s" % (sym_, re.sub(r"\d", "#", txt)))
                a.which = ""
                time.sleep(2)
            if a.cmd == "close" and a.which.startswith(("invertir:", "invertir-hoy:")):
                state = paper.read_json(STATE, {}) or {}
                bars = fetch_bars(now_utc)
                first = a.which.startswith("invertir-hoy:")      # today's first breakout counts, not only the last bar
                for item in [x.strip().upper() for x in a.which.split(":", 1)[1].split(",") if x.strip()]:
                    sym, _, part = item.partition("@")           # QQQ@0.5: half the normal size
                    share = float(part) if part else 1.0
                    if not 0 < share <= 1:
                        done.append((sym, "tamano no valido: no se hace nada"))
                        continue
                    if sym not in symbols():
                        done.append((sym, "no es un indice de la caja"))
                        continue
                    try:
                        done += invert(acct, sym, now_utc, bars.get(sym) or [], state, prices,
                                       dry_run=a.dry_run or not paper.paper_on(), share=share, first=first)
                    except paper.PaperError as e:
                        done.append((sym, "Alpaca rechazo la orden: %s" % e))
                print(log_line(done))
                for sym_, txt in done:
                    print("%s: %s" % (sym_, re.sub(r"\d", "#", txt)))
                a.which = ""
                time.sleep(2)
            if a.cmd == "close" and a.which == "reparar":
                state = paper.read_json(STATE, {}) or {}
                bars = fetch_bars(now_utc)
                events = []
                for sym, pos in acct.positions().items():
                    if sym not in symbols():
                        continue
                    try:
                        manage(acct, sym, pos, now_et, events, a.dry_run or not paper.paper_on(), state, bars.get(sym) or [])
                    except paper.PaperError as e:
                        events.append((sym, "Alpaca rechazo la orden: %s" % e))
                        print("%s: Alpaca rechazo la orden: %s" % (sym, re.sub(r"\d", "#", str(e))))
                paper.write_json(STATE, state)
                done = events
                print(log_line(events) if events else "Nada que reparar.")
                a.which = ""
                time.sleep(2)
            rows = book(acct, prices)
            print(book_text(rows))
            print(recent_closed_text(acct, now_utc))
            print("Ordenes de las operaciones de hoy y de las que se cerraron hoy:")
            shown = set()
            for sym_ in symbols():
                if acct.get(cid(sym_, now_et.date(), "in")) is not None:
                    shown.add((sym_, now_et.date()))
            for t in trades_from_orders(acct.orders("all", None, 500)):
                if any(_ny_day(x.get("time")) == now_et.date() for x in t["exits"]):
                    shown.add((t["symbol"], datetime.date.fromisoformat(t["day"])))
            for sym_, d_ in sorted(shown, key=lambda x: (x[1], x[0])):
                print(trade_steps_text(acct, sym_, d_))
            pos = acct.positions()
            for o in acct.orders("open", None, 200):
                c = o.get("client_order_id") or ""
                if o.get("symbol") in symbols() and not c.startswith("orb-"):
                    print("Orden abierta en %s que no es del bot de la caja: %s %s %s (origen: %s)" % (
                        o.get("symbol"), o.get("side"), o.get("type"), o.get("status"),
                        "swing/proteccion" if c.startswith("swing-") or c.startswith("protect") else "manual u otra"))
            for r in rows:
                extra = r["held"] - r["covered"]
                if extra > 0:
                    e_ = entry_of(acct, r["symbol"])
                    got_ = _got(e_) or 0
                    print("%s: la posicion tiene acciones de mas sin stop del bot: posicion %.2f veces la entrada de "
                          "%s; los stops del bot cubren %.0f%% de la posicion" % (
                              r["symbol"], r["held"] / got_ if got_ else 0, r["day"].isoformat(),
                              100.0 * r["covered"] / r["held"] if r["held"] else 0))
                    for o in acct.orders("closed", r["symbol"], 100):
                        if _filled(o) and not (o.get("client_order_id") or "").startswith("orb-") and \
                                _ny_day(o.get("filled_at")) and _ny_day(o.get("filled_at")) >= r["day"] - datetime.timedelta(days=3):
                            print("    orden ejecutada que no es del bot: %s %s el %s (%s)" % (
                                o.get("side"), o.get("type"), _ny_day(o.get("filled_at")).isoformat(),
                                "swing" if (o.get("client_order_id") or "").startswith("swing-") else "manual u otra"))
            if a.cmd == "close" and a.which:
                dry = a.dry_run or not paper.paper_on()
                done = close_trades(acct, now_utc, a.which, prices, dry_run=dry)
                print("\n".join("%s: %s" % x for x in done) or "Nada que cerrar.")
            if a.telegram and rows:
                text = "\U0001F6E1 <b>Stops de la caja</b>\n" + book_text(rows, private=True)
                if done:
                    text += "\n\n\u270b <b>Ordenes</b>\n" + "\n".join("%s: %s" % x for x in done)
                telegram(text)
            return 0
        if not (datetime.time(9, 55) <= now_et.time() <= datetime.time(16, 10)) and a.cmd == "run" and not a.now:
            print("Fuera del horario de la estrategia (%s NY): nada que hacer." % now_et.strftime("%H:%M"))
            return 0
        bars = fetch_bars(now_utc)
        if a.cmd == "audit":
            print(audit_text(audit_rows(acct, now_utc, bars)))
            print(day_lines(acct, now_utc, bars))
            return 0
        if a.cmd == "adjust":
            dry = a.dry_run or not paper.paper_on()
            done = adjust(acct, now_utc, bars, parse_plan(a.plan), a.stop_above, dry_run=dry)
            text = events_text(now_utc, [(s_, ("(prueba, sin ordenes) " if dry else "") + t_) for s_, t_ in done]) if done \
                else "Sin operaciones de la caja abiertas."
            if a.telegram and done:
                telegram("\u270b <b>Ajuste a mano</b>\n" + text)
                print(log_line(done))
            else:
                print(text)
            return 0
        if a.cmd == "status":
            print(status_text(acct, now_utc, bars))
            return 0
        dry = a.dry_run or not paper.paper_on()
        if dry and not a.dry_run:
            print("PAPER_TRADING no es 1: se muestra lo que haria, sin ordenes.")
        if a.cmd == "run" and a.watch_until and not a.now:
            n = watch(acct, a.watch_until, dry, telegram if a.telegram else None)
            print("Vigia terminado a las %s NY: %d pasadas." % (scan.to_eastern(paper.utc_now()).strftime("%H:%M"), n))
            return 0
        events = run_pass(acct, now_utc, bars, dry_run=dry)
        text = events_text(now_utc, events) if events else ""
        if a.telegram and events and not dry:
            telegram(text)
            print(log_line(events))
        else:
            print(text or "Sin novedades.")
        if a.telegram and not dry and close_report_once(acct, now_utc, telegram):
            print("Resumen de cierre de la caja enviado a Telegram.")
        return 0
    except paper.PaperError as e:
        print("Error: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
