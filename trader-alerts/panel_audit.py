#!/usr/bin/env python3
"""Audit of the dashboard (GitHub Pages) against the paper account. Standard library only. READ ONLY.

    python3 trader-alerts/panel_audit.py            # in Actions: ALPACA keys, DASHBOARD_KEY, GITHUB_REPOSITORY

Three views of the same account, compared:
  Alpaca      the positions and orders right now (the truth)
  fresh       what the panel's data builder (dashboard_data.py) makes from it now
  published   what the published page holds (data/private*.json, decrypted with DASHBOARD_KEY) and how old it is

The CI log is public: it prints symbols, statuses, times and R, never prices, sizes or dollars.
It never places, changes or cancels an order.
"""

import datetime
import importlib.util
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


dash = _load("audit_dashboard_data", "trader-alerts/dashboard_data.py")
orb, paper, scan = dash.orb, dash.paper, dash.scan

OPEN = ("new", "accepted", "held", "pending_new", "partially_filled")


def pages_url(repo):
    owner, name = repo.split("/", 1)
    return "https://%s.github.io/%s/data/" % (owner.lower(), name)


def published(base, name, key, get=None):
    """The published file, decrypted. -> doc or None."""
    get = get or (lambda u: urllib.request.urlopen(urllib.request.Request(u, headers={"Cache-Control": "no-cache"}),
                                                   timeout=20).read())
    try:
        raw = json.loads(get(base + name + "?t=%d" % int(time.time())))
        return dash.decrypt(raw, key)
    except Exception as e:                          # noqa: BLE001 (missing file, network, wrong key)
        print("  no se pudo leer %s publicado: %s" % (name, type(e).__name__))
        return None


def age(doc, now_utc):
    try:
        t = datetime.datetime.strptime(doc["updated"], "%Y-%m-%dT%H:%M:%SZ")
    except (KeyError, TypeError, ValueError):
        return "?"
    return "%s NY (hace %d min)" % (scan.to_eastern(t).strftime("%Y-%m-%d %H:%M"), (now_utc - t).total_seconds() // 60)


def box_audit(positions, fresh, pub):
    """-> lines and the number of mismatches."""
    syms = set(orb.symbols())
    real = {s for s in positions if s in syms}
    f_open = {t["symbol"] for t in fresh["trades"] if t.get("open")}
    p_open = {t["symbol"] for t in (pub or {}).get("trades", []) if t.get("open")} if pub else None
    lines, bad = [], 0
    for s in sorted(real | f_open | (p_open or set())):
        a, b, c = s in real, s in f_open, (s in p_open) if p_open is not None else None
        ok = a == b and (c is None or a == c)
        bad += 0 if ok else 1
        lines.append("  %s %s: Alpaca %s | datos nuevos %s | publicado %s" % (
            "OK " if ok else "!! ", s, "abierta" if a else "cerrada", "abierta" if b else "cerrada",
            "-" if c is None else ("abierta" if c else "cerrada")))
    f_closed = {t["id"] for t in fresh["trades"] if not t.get("open")}
    p_closed = {t["id"] for t in (pub or {}).get("trades", []) if not t.get("open")} if pub else set()
    missing = sorted(f_closed - p_closed) if pub else []
    if missing:
        bad += len(missing)
        lines.append("  !! cerradas que el panel publicado todavia no muestra: %s" % ", ".join(missing))
    shown = {t["id"]: t for t in (pub or {}).get("trades", [])}
    for t in fresh["trades"]:                             # the stop in force, in R from the entry (no prices)
        if t.get("open") and t["id"] in shown:
            a, b = _stops_r(t), _stops_r(shown[t["id"]])
            ok = a == b
            bad += 0 if ok else 1
            lines.append("  %s %s: stop en vigor %s | publicado %s | ultima orden de stop %s NY" % (
                "OK " if ok else "!! ", t["symbol"], a or "ninguno", b or "ninguno", _last_stop(t)))
    was = {t["id"]: t.get("realized_R") for t in (pub or {}).get("trades", []) if not t.get("open")} if pub else {}
    for t in fresh["trades"]:                             # the same closed trade must be worth the same
        r, q = t.get("realized_R"), was.get(t["id"])
        if not t.get("open") and t["id"] in was and (r is None) != (q is None) or (
                r is not None and q is not None and not t.get("open") and abs(r - q) > 0.005):
            bad += 1
            lines.append("  !! %s: R distinto, %s ahora y %s publicado" % (t["id"], r, q))
    lines.append("  operaciones cerradas: %d en Alpaca, %s publicadas" % (len(f_closed), len(p_closed) if pub else "-"))
    return lines, bad


def _stops_r(t):
    risk = abs((t.get("entry") or 0) - (t.get("stop") or 0))
    return ", ".join("%+.2fR" % (((x["price"] - t["entry"]) * t["dir"] / risk) + 0.0) for x in t.get("stops_now") or []) if risk else ""


def _last_stop(t):
    at = max([x.get("at") or "" for x in t.get("stops_now") or []] or [""])
    u = orb._utc_of(at) if at else None
    return scan.to_eastern(u).strftime("%m-%d %H:%M:%S") if u else "?"


def _kind(cid_):
    """An order's origin for the log: the orb part after orb-SYM-DAY, or swing / protect / other."""
    c = cid_ or ""
    if c.startswith("orb-"):
        parts = c.split("-", 3)
        return "orb %s %s" % (parts[2] if len(parts) > 2 else "?", parts[3] if len(parts) > 3 else "?")
    for p in ("swing-", "protect-"):
        if c.startswith(p):
            return p[:-1]
    return "otra (sin id del bot)"


def box_shares(positions, trades, orders, now_utc, days=10):
    """Per index: Alpaca's position (side, % of the open trades' entries) against what the panel's trades say is
    still open, and every filled order of the last days that is not an orb order (it moves shares the panel does
    not count). Quantities only as % of the trade's entry. -> lines, mismatches."""
    lines, bad = [], 0
    since = now_utc - datetime.timedelta(days=days)
    for s in orb.symbols():
        opens = [t for t in trades if t["symbol"] == s and t.get("open")]
        want = sum(t["dir"] * ((t.get("qty") or 0) - (t.get("closed_qty") or 0)) for t in opens)
        pos = positions.get(s)
        real = _f(pos.get("qty")) if pos else 0.0
        if pos and str(pos.get("side") or "long") == "short" and real > 0:
            real = -real
        base = max([t.get("qty") or 0 for t in opens] + [abs(real), 1.0])
        ok = abs(real - want) < 0.5
        bad += 0 if ok else 1
        lines.append("  %s %s: Alpaca %s | el panel cuenta %s%s" % (
            "OK " if ok else "!! ", s, _side(real, base), _side(want, base),
            "" if ok else " -> diferencia %+.0f%% de la entrada" % (100.0 * (real - want) / base)))
        for t in opens:
            q = t.get("qty") or 0
            lines.append("      abierta en el panel: %s %s, entro %s, sale %.0f%%, queda %.0f%%, salidas: %s" % (
                t["id"], t["side"], (t.get("entry_time") or "")[:16],
                100.0 * (t.get("closed_qty") or 0) / q if q else 0, 100.0 * (q - (t.get("closed_qty") or 0)) / q if q else 0,
                ", ".join("%s %.0f%%" % (x.get("kind"), 100.0 * (x.get("qty") or 0) / q if q else 0)
                          for x in t.get("exits") or []) or "ninguna"))
            lines.append("        stops en vigor segun el panel: %s" % (", ".join("%s %.0f%%" % (
                x.get("kind"), 100.0 * (x.get("qty") or 0) / q if q else 0) for x in t.get("stops_now") or []) or "!! ninguno"))
            for o in orders:
                c = o.get("client_order_id") or ""
                if not c.startswith(t["id"] + "-") or c.endswith("-in"):
                    continue
                for x in [o] + [dict(leg, client_order_id=c + "-leg") for leg in o.get("legs") or []]:
                    lines.append("        orden %s: %s %s %s, pedida %.0f%%, llena %.0f%%" % (
                        _kind(x.get("client_order_id")).split(" ", 2)[-1], x.get("side"), x.get("type"), x.get("status"),
                        100.0 * (_f(x.get("qty")) or 0) / q if q else 0, 100.0 * (_f(x.get("filled_qty")) or 0) / q if q else 0))
        for o in orders:
            if str(o.get("symbol") or "").upper() != s or (o.get("client_order_id") or "").startswith("orb-"):
                continue
            got = _f(o.get("filled_qty")) or 0
            t = orb._utc_of(o.get("filled_at")) if o.get("filled_at") else None
            if got <= 0 or t is None or t < since:
                continue
            lines.append("      !! orden llena que no es del bot de la caja: %s %s %s %s, %s NY, %.0f%% de la entrada" % (
                _kind(o.get("client_order_id")), o.get("side"), o.get("type"), o.get("status"),
                scan.to_eastern(t).strftime("%m-%d %H:%M"), 100.0 * got / base))
    return lines, bad


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _side(q, base):
    if abs(q) < 0.5:
        return "sin posicion"
    return "%s %.0f%%" % ("largo" if q > 0 else "corto", 100.0 * abs(q) / base)


def swing_audit(positions, orders, state, fresh, pub):
    syms = set(orb.symbols())
    real = {s for s in positions if s not in syms}
    pending = {str(o.get("symbol") or "").upper() for o in orders
               if (o.get("client_order_id") or "").startswith("swing-") and o.get("status") in OPEN
               and o.get("order_class") in ("bracket", "oto") and str(o.get("symbol") or "").upper() not in positions}
    st = {}
    for t in (state.get("trades") or {}).values():
        if t.get("status") in ("submitted", "open", "closing"):
            st[str(t.get("symbol") or "").upper()] = t["status"]
    f = {str(t.get("symbol") or "").upper(): t.get("status") for t in fresh["trades"]
         if t.get("status") in ("submitted", "open", "closing")}
    p = ({str(t.get("symbol") or "").upper(): t.get("status") for t in pub.get("trades", [])
          if t.get("status") in ("submitted", "open", "closing")} if pub else None)
    lines, bad = [], 0
    for s in sorted(real | pending | set(st) | set(f) | set(p or {})):
        truth = "abierta" if s in real else "orden de entrada esperando" if s in pending else "cerrada"
        want = {"abierta": "open", "orden de entrada esperando": "submitted", "cerrada": None}[truth]
        okf = f.get(s) == want or (want == "open" and f.get(s) == "closing")
        okp = p is None or p.get(s) == want or (want == "open" and p.get(s) == "closing")
        bad += 0 if (okf and okp) else 1
        lines.append("  %s %s: Alpaca %s | estado del bot %s | datos nuevos %s | publicado %s" % (
            "OK " if okf and okp else "!! ", s, truth, st.get(s, "cerrada/ninguna"), f.get(s, "cerrada"),
            "-" if p is None else p.get(s, "cerrada")))
        t = next((x for x in fresh["trades"] if str(x.get("symbol") or "").upper() == s and x.get("status") == "open"), None)
        if s in real and t and _f(t.get("risk_per_share")) and _f(t.get("entry_fill")):
            d, risk = (1 if t.get("side") == "buy" else -1), _f(t["risk_per_share"])
            r = lambda x: "%+.2fR" % ((x - _f(t["entry_fill"])) * d / risk)
            rows = [x for o in orders if str(o.get("symbol") or "").upper() == s for x in [o] + list(o.get("legs") or [])]
            live = {x.get("id"): x for x in rows if x.get("type") in orb.STOPS and x.get("status") in OPEN and _f(x.get("stop_price"))}
            seen = _f(t.get("stop_now") or t.get("stop"))
            same = bool(live) and seen is not None and any(abs(_f(x["stop_price"]) - seen) < 0.011 for x in live.values())
            bad += 0 if same else 1
            lines.append("      %s stop en Alpaca %s | en el panel %s" % ("OK " if same else "!! ", ", ".join(
                r(_f(x["stop_price"])) for x in live.values()) or "ninguno", r(seen) if seen is not None else "ninguno"))
        if s in real and s not in st:
            lines.append("      (el bot del swing aun no lo sincroniza: lo hace antes de abrir y despues del cierre)")
    return lines, bad


def main(argv=None):
    now_utc = paper.utc_now()
    key = os.environ.get("DASHBOARD_KEY") or ""
    repo = os.environ.get("GITHUB_REPOSITORY") or ""
    acct = orb.Account(paper.Paper())
    positions = acct.positions()
    orders = acct.orders("all", None, 500)
    orb_state = paper.read_json(orb.STATE, {}) or {}
    swing_state = paper.read_json(paper.STATE, {}) or {}
    fresh_box = dash.private_doc(acct, now_utc, orb_state)
    fresh_swing = dash.swing_doc(acct.api, now_utc, swing_state)
    pub_box = pub_swing = None
    if len(key) >= 12 and repo:
        base = pages_url(repo)
        pub_box = published(base, "private.json", key)
        pub_swing = published(base, "private_swing.json", key)
    else:
        print("Sin DASHBOARD_KEY o GITHUB_REPOSITORY: solo Alpaca contra los datos nuevos.")
    print("Auditoria del panel, %s NY" % scan.to_eastern(now_utc).strftime("%Y-%m-%d %H:%M"))
    print("Panel publicado: caja leida %s; swing leido %s" % (age(pub_box, now_utc) if pub_box else "-",
                                                           age(pub_swing, now_utc) if pub_swing else "-"))
    lb, bb = box_audit(positions, fresh_box, pub_box)
    print("\nCaja de las 09:00:")
    print("\n".join(lb))
    print("  " + orb.recent_closed_text(acct, now_utc).replace("\n", "\n  "))
    lq, bq = box_shares(positions, fresh_box["trades"], orders, now_utc)
    print("\nCaja, acciones por indice (Alpaca contra lo que el panel da por abierto, en % de la entrada):")
    print("\n".join(lq))
    bb += bq
    ls, bs = swing_audit(positions, orders, swing_state, fresh_swing, pub_swing)
    print("\nSwing:")
    print("\n".join(ls) or "  sin operaciones")
    other = sorted(s for s in positions if s not in set(orb.symbols()) and not any(
        str(t.get("symbol") or "").upper() == s for t in (swing_state.get("trades") or {}).values()))
    if other:
        print("\nPosiciones que no son de ninguna estrategia: %s" % ", ".join(other))
    print("\nDiferencias: %d (caja %d, swing %d)" % (bb + bs, bb, bs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
