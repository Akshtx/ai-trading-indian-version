#!/usr/bin/env python3
"""Review, acknowledge, and record preview-only FYERS NSE cash-equity tickets.

This tool never connects to FYERS and never submits orders. A local risk PASS
is not broker approval; users must separately verify and submit through their
own official FYERS interface. No FYERS paper-trading endpoint is configured.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from trader_common import india_market


FYERS_FIELDS = ("symbol", "qty", "type", "side", "productType", "limitPrice", "stopPrice", "validity",
                "disclosedQty", "offlineOrder", "stopLoss", "takeProfit", "orderTag", "isSliceOrder")
YES_WORDS = ("yes", "y")
BATCH_WORDS = {"all", "every", "everything", "rest", "remaining", "them", "both", "batch", "each"}
DOUBT_WORDS = {"no", "not", "dont", "don't", "wait", "cancel", "stop", "but", "maybe", "later",
               "hold", "unless", "if"}


class TicketError(Exception):
    """A ticket operation failed or its input was invalid."""


def parse_now(text):
    return india_market.parse_now(text, TicketError)


def ist_iso(now_utc):
    local = india_market.to_ist(now_utc).replace(microsecond=0)
    return local.isoformat() + "+05:30"


def read_json(path, what, required=True):
    if not path or not os.path.exists(path):
        if required:
            raise TicketError("no %s at %s" % (what, path))
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise TicketError("could not read %s at %s: %s" % (what, path, exc))


def write_json(path, data):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    temp = path + ".tmp"
    try:
        with open(temp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
            fh.write("\n")
        os.replace(temp, path)
    except OSError as exc:
        try:
            os.remove(temp)
        except OSError:
            pass
        raise TicketError("could not write %s: %s" % (path, exc))


def fingerprint(order):
    """Match trader-risk's fingerprint over the actual FYERS v3 payload fields."""
    core = {key: order[key] for key in FYERS_FIELDS if key in order and order[key] is not None}
    blob = json.dumps(core, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def tool_input(order):
    """Return only exact FYERS API fields; omit local explanation and plan metadata."""
    return {key: order[key] for key in FYERS_FIELDS if key in order and order[key] is not None}


def _f(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _money(value):
    return "-" if value is None else "₹{:,.2f}".format(float(value))


def _price(value):
    return "-" if value is None else "₹%.2f" % float(value)


def _bare_symbol(value):
    try:
        return india_market.nse_symbol(value)
    except ValueError:
        return str(value or "").upper()


def _side(order):
    return {1: "buy", -1: "sell"}.get(order.get("side"), str(order.get("side") or "").lower())


def is_bracket(order):
    return (_f(order.get("stopLoss")) or 0) > 0 and (_f(order.get("takeProfit")) or 0) > 0


def max_loss(order):
    plan = order.get("plan") if isinstance(order.get("plan"), dict) else {}
    loss = _f(plan.get("max_loss"))
    stop = _f(plan.get("stop"))
    if loss is not None:
        return round(loss, 2), stop
    qty = _f(order.get("qty"))
    entry = _f(order.get("limitPrice"))
    stop_loss = _f(order.get("stopLoss"))
    if qty is None or entry is None or stop_loss is None or qty <= 0 or stop_loss <= 0:
        return None, stop
    stop = entry - stop_loss if _side(order) == "buy" else entry + stop_loss
    return round(qty * stop_loss, 2), stop


def plain(order):
    symbol = order.get("symbol", "?")
    side = _side(order).upper()
    qty = order.get("qty", "?")
    typ = {1: "limit", 2: "market"}.get(order.get("type"), str(order.get("type", "unknown")))
    if is_bracket(order):
        plan = order.get("plan") if isinstance(order.get("plan"), dict) else {}
        entry = _f(order.get("limitPrice"))
        stop = _f(plan.get("stop"))
        target = _f(plan.get("target"))
        if stop is None and entry is not None:
            stop = entry - _f(order.get("stopLoss")) if side == "BUY" else entry + _f(order.get("stopLoss"))
        if target is None and entry is not None:
            target = entry + _f(order.get("takeProfit")) if side == "BUY" else entry - _f(order.get("takeProfit"))
        loss, loss_stop = max_loss(order)
        return ("%s %s %s, %s at %s, stop-loss %s, take-profit %s, max loss %s at stop %s"
                % (side, qty, symbol, typ, _price(entry), _price(stop), _price(target),
                   _money(loss), _price(loss_stop)))
    if typ == "limit":
        return "%s %s %s, limit at %s" % (side, qty, symbol, _price(order.get("limitPrice")))
    return "%s %s %s, market order" % (side, qty, symbol)


def amount_numbers(order):
    nums = []
    for key in ("qty", "limitPrice", "stopLoss", "takeProfit"):
        value = _f(order.get(key))
        if value is not None:
            nums.append(value)
    loss, _ = max_loss(order)
    if loss is not None:
        nums.append(loss)
    return nums


def parse_yes(reply, order, batch_symbols=()):
    """Require an unconditional, single-order yes; return (accepted, explanation)."""
    raw = (reply or "").strip()
    if not raw:
        return False, "the reply is empty"
    if "?" in raw:
        return False, "the reply is a question, not a yes"
    words = re.findall(r"[a-z']+", raw.lower())
    if not words or words[0] not in YES_WORDS:
        return False, "only a reply that starts with yes counts"
    if BATCH_WORDS & set(words):
        return False, "one yes covers one order, not a batch"
    if DOUBT_WORDS & set(words[1:]):
        return False, "the reply has a condition or doubt; ask again"
    symbol = str(order.get("symbol", "")).upper()
    tokens = set(re.findall(r"[A-Z][A-Z.\-]{0,20}", raw.upper()))
    named_others = {str(item).upper() for item in batch_symbols} - {symbol}
    if tokens & named_others:
        return False, "the reply names another order's symbol"
    numbers = [float(item.replace(",", "")) for item in re.findall(r"\d[\d,]*(?:\.\d+)?", raw)]
    if numbers and not any(abs(number - expected) < 0.005
                           for number in numbers for expected in amount_numbers(order)):
        return False, "the reply's numbers do not match this order"
    return True, "explicit yes for %s" % plain(order)


def _rec_day(record):
    return str(record.get("date") or str(record.get("at", ""))[:10])


def _load_state(path):
    return read_json(path, "broker state", required=False) or {"orders": []}


def _latest(state, fp, today):
    found = None
    for record in state.get("orders", []):
        if record.get("fingerprint") == fp and _rec_day(record) == today:
            found = record
    return found


def risk_verdict(risk, fp, today):
    if not risk:
        return None, "trader-risk has not checked this order"
    if risk.get("date") != today:
        return None, "the risk check is from %s, not today" % risk.get("date")
    for result in risk.get("results", []):
        if result.get("fingerprint") == fp:
            return result, None
    return None, "this exact order was not in today's risk check"


def status_of(order, risk, state, today):
    result, error = risk_verdict(risk, fingerprint(order), today)
    if result is None:
        return False, "NOT CHECKED: " + error, None
    if result.get("verdict") != "PASS":
        return False, "BLOCKED by trader-risk: " + "; ".join(result.get("reasons", [])), result
    record = _latest(state, fingerprint(order), today)
    if record:
        status = record.get("status")
        if status == "approved":
            return False, "ACKNOWLEDGED by you at %s; no order was sent" % record.get("at"), result
        return False, "RECORDED: %s at %s" % (status, record.get("at")), result
    return True, "PREVIEW: local risk checks passed; no order is submitted by this tool", result


def ticket_json(order, index, risk, state, today):
    ready, label, result = status_of(order, risk, state, today)
    return {
        "index": index,
        "risk_passed": bool(result and result.get("verdict") == "PASS"),
        "status": label,
        "execution_enabled": False,
        "preview": plain(order),
        "fingerprint": fingerprint(order),
        "payload": tool_input(order),
        "why": order.get("why", ""),
        "bracket": is_bracket(order),
        "max_loss": max_loss(order)[0],
        "acknowledgement_available": ready,
    }


def render(order, index, total, risk, state, today):
    ready, label, result = status_of(order, risk, state, today)
    lines = ["ORDER %d of %d - FYERS PREVIEW ONLY" % (index, total), "  " + plain(order), "  " + label]
    if order.get("why"):
        lines.append("  reason: " + str(order["why"]))
    for warning in (result or {}).get("warnings", []):
        lines.append("  note: " + warning)
    lines.append("  Exact FYERS v3 payload for manual review:")
    lines.extend("    " + line for line in json.dumps(tool_input(order), indent=2).splitlines())
    lines.append("  This pack has no FYERS order connection or verified paper endpoint; nothing is sent.")
    if ready:
        lines.append("  Reply yes only to record acknowledgment; it will not submit this order.")
    return "\n".join(lines), ready


def apply_fill(portfolio_path, cfg, symbol, side, qty, price, date):
    portfolio = read_json(portfolio_path, "portfolio", required=False)
    if portfolio is None:
        budget = cfg.get("budget")
        if not budget:
            raise TicketError("no portfolio and no budget configured")
        portfolio = {"cash": float(budget), "positions": []}
    symbol = india_market.nse_symbol(symbol)
    qty, price = float(qty), float(price)
    if qty <= 0 or price <= 0:
        raise TicketError("a fill needs positive shares and price")
    cost = round(qty * price, 2)
    position = next((p for p in portfolio.setdefault("positions", [])
                     if _bare_symbol(p.get("ticker") or p.get("symbol")) == symbol), None)
    if side == "buy":
        if position is None:
            position = {"ticker": symbol, "shares": 0.0, "lots": []}
            portfolio["positions"].append(position)
        lots = position.setdefault("lots", [])
        lots.append({"id": "%s-%d" % (symbol, len(lots) + 1), "date": date, "shares": qty, "cost": cost})
        position["shares"] = round(float(position.get("shares", 0)) + qty, 6)
        portfolio["cash"] = round(float(portfolio.get("cash", 0)) - cost, 2)
    else:
        if position is None or float(position.get("shares", 0)) + 1e-9 < qty:
            held = position.get("shares", 0) if position else 0
            raise TicketError("cannot sell %s shares of %s: portfolio holds %s" % (qty, symbol, held))
        left = qty
        for lot in sorted(position.get("lots", []), key=lambda item: item.get("date", "")):
            if left <= 1e-9:
                break
            lot_shares = float(lot.get("shares", 0))
            take = min(left, lot_shares)
            per_share = float(lot.get("cost", 0)) / lot_shares if lot_shares else 0
            lot["shares"] = round(lot_shares - take, 6)
            lot["cost"] = round(float(lot.get("cost", 0)) - per_share * take, 2)
            left -= take
        position["lots"] = [lot for lot in position.get("lots", []) if float(lot["shares"]) > 1e-9]
        position["shares"] = round(float(position.get("shares", 0)) - qty, 6)
        if position["shares"] <= 1e-9:
            portfolio["positions"].remove(position)
        portfolio["cash"] = round(float(portfolio.get("cash", 0)) + cost, 2)
    write_json(portfolio_path, portfolio)
    return portfolio


def _clock(args):
    now = parse_now(getattr(args, "now", None))
    today = getattr(args, "today", None) or india_market.to_ist(now).date().isoformat()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", today):
        raise TicketError("--today wants an ISO date like 2026-12-04")
    return now, today


def _load(args):
    doc = read_json(args.orders, "orders file")
    orders = doc.get("orders", doc) if isinstance(doc, dict) else doc
    if not isinstance(orders, list) or not orders:
        raise TicketError("no orders in %s" % args.orders)
    risk = read_json(args.risk, "risk check", required=False)
    state = _load_state(args.state)
    now, today = _clock(args)
    return orders, risk, state, today, now


def _pick(orders, index):
    if index is None or not 1 <= index <= len(orders):
        raise TicketError("choose a valid --index from 1 to %d" % len(orders))
    return orders[index - 1]


def cmd_show(args):
    orders, risk, state, today, _ = _load(args)
    picks = [(args.index, _pick(orders, args.index))] if args.index else list(enumerate(orders, 1))
    if args.json:
        output = [ticket_json(order, index, risk, state, today) for index, order in picks]
        print(json.dumps(output[0] if args.index else output, indent=2))
        return 0 if any(item["risk_passed"] for item in output) else 1
    blocks, checked = [], False
    for index, order in picks:
        text, ready = render(order, index, len(orders), risk, state, today)
        blocks.append(text)
        checked = checked or ready
    print("\n\n".join(blocks))
    print("\nPreview only. Education and tooling, not financial advice.")
    return 0 if checked else 1


def cmd_approve(args):
    orders, risk, state, today, now = _load(args)
    order = _pick(orders, args.index)
    ready, label, result = status_of(order, risk, state, today)
    if not ready:
        raise TicketError("order %d is not eligible for acknowledgment: %s" % (args.index, label))
    accepted, why = parse_yes(args.reply, order, [item.get("symbol", "") for item in orders])
    if not accepted:
        print("Not recorded: %s." % why)
        return 1
    loss, stop = max_loss(order)
    record = {
        "at": ist_iso(now), "date": today, "index": args.index,
        "fingerprint": fingerprint(order), "symbol": _bare_symbol(order.get("symbol")),
        "side": _side(order), "qty": order.get("qty"), "kind": result.get("kind"),
        "max_loss": loss, "stop": stop, "plain": plain(order),
        "status": "approved", "reply": args.reply, "broker": "fyers",
        "execution": "not submitted",
    }
    state.setdefault("orders", []).append(record)
    write_json(args.state, state)
    print("Recorded acknowledgment for order %d. No order was submitted." % args.index)
    return 0


def cmd_decline(args):
    orders, _, state, today, now = _load(args)
    order = _pick(orders, args.index)
    state.setdefault("orders", []).append({
        "at": ist_iso(now), "date": today, "index": args.index,
        "fingerprint": fingerprint(order), "symbol": _bare_symbol(order.get("symbol")),
        "side": _side(order), "plain": plain(order), "status": "declined",
        "reply": args.reply or "no", "execution": "not submitted",
    })
    write_json(args.state, state)
    print("Recorded decline. Nothing was submitted.")
    return 0


def cmd_result(args):
    orders, _, state, today, now = _load(args)
    order = _pick(orders, args.index)
    fp = fingerprint(order)
    previous = _latest(state, fp, today)
    if not previous or previous.get("status") != "approved":
        raise TicketError("this order has no acknowledgment recorded today")
    record = {
        "at": ist_iso(now), "date": today, "index": args.index, "fingerprint": fp,
        "symbol": previous["symbol"], "side": previous["side"], "plain": previous["plain"],
        "status": args.status, "execution": "reported by user",
    }
    if args.broker_id:
        record["broker_order_id"] = args.broker_id
    if args.note:
        record["note"] = args.note
    state.setdefault("orders", []).append(record)
    write_json(args.state, state)
    print("Recorded the user-reported FYERS outcome as %s; the tool did not submit it." % args.status)
    if args.status == "placed" and args.filled_qty and args.filled_price:
        apply_fill(args.portfolio, read_json(args.config, "config", required=False) or {},
                   previous["symbol"], previous["side"], args.filled_qty, args.filled_price, today)
        print("Recorded the reported fill in %s." % args.portfolio)
    return 0


def cmd_fill(args):
    config = read_json(args.config, "config", required=False) or {}
    now, today = _clock(args)
    date = args.date or today
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
        raise TicketError("--date wants an ISO date like 2026-12-04")
    portfolio = apply_fill(args.portfolio, config, args.symbol, args.side, args.qty, args.price, date)
    state = _load_state(args.state)
    state.setdefault("orders", []).append({
        "at": ist_iso(now), "date": date, "status": "filled",
        "symbol": india_market.nse_symbol(args.symbol), "side": args.side,
        "qty": float(args.qty), "price": float(args.price), "kind": "manual fill",
    })
    write_json(args.state, state)
    print("Recorded %s %s %s at %s on %s. Cash: %s." %
          (args.side.upper(), args.qty, india_market.nse_symbol(args.symbol),
           _money(args.price), date, _money(portfolio["cash"])))
    return 0


def cmd_flatten(args):
    config = read_json(args.config, "config", required=False) or {}
    symbol = india_market.nse_symbol(args.symbol)
    now, today = _clock(args)
    if args.qty is not None:
        qty = _f(args.qty)
    else:
        portfolio = read_json(args.portfolio, "portfolio", required=False) or {}
        qty = sum(_f(position.get("shares", position.get("qty"))) or 0
                  for position in portfolio.get("positions", [])
                  if _bare_symbol(position.get("ticker") or position.get("symbol")) == symbol)
    if qty is None or qty <= 0 or not qty.is_integer():
        raise TicketError("flatten requires a positive whole-share quantity")
    plan = read_json(args.plan, "plan", required=False) or {}
    flat_by = plan.get("flat_by") if _bare_symbol(plan.get("symbol")) == symbol else None
    flat_by = flat_by or config.get("flat_by") or "15:25"
    order = {
        "symbol": india_market.fyers_symbol(symbol), "qty": int(qty), "type": 2, "side": -1,
        "productType": "INTRADAY", "limitPrice": 0, "stopPrice": 0, "validity": "DAY",
        "disclosedQty": 0, "offlineOrder": False, "stopLoss": 0, "takeProfit": 0,
        "isSliceOrder": False, "why": "close %s by %s IST; quantity supplied by the user/portfolio"
        % (symbol, flat_by),
    }
    write_json(args.orders, {
        "created_by": "trader-broker", "created_at": ist_iso(now), "status": "proposed",
        "execution_enabled": False, "note": "FYERS preview only; not submitted.",
        "source": "manual flatten for %s on %s" % (symbol, today), "orders": [order],
    })
    print("FYERS flatten preview: %s (flat by %s IST). Nothing was submitted." % (plain(order), flat_by))
    print("Check the open position in FYERS, then run trader-risk and review the exact payload.")
    return 0


def cmd_log(args):
    state = _load_state(args.state)
    _, today = _clock(args)
    rows = [record for record in state.get("orders", []) if args.all or _rec_day(record) == today]
    if not rows:
        print("No decisions recorded%s." % ("" if args.all else " today"))
        return 1
    for record in rows:
        print("%s  %-9s %s" % (record.get("at", ""), record.get("status", ""),
                              record.get("plain") or record.get("symbol", "")))
    print("Entries are user-reported records only; this tool does not send orders.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Review preview-only FYERS tickets. Never submits orders.")
    sub = parser.add_subparsers(dest="cmd")

    def clock(command):
        command.add_argument("--now", help="ISO timestamp; a naive value means IST")
        command.add_argument("--today", help="ISO date (default: current IST date)")

    def common(command):
        command.add_argument("--orders", default="trader/orders.json")
        command.add_argument("--risk", default="trader/state/risk.json")
        command.add_argument("--state", default="trader/state/broker.json")
        clock(command)

    command = sub.add_parser("show", help="render preview tickets")
    common(command)
    command.add_argument("--index", type=int)
    command.add_argument("--json", action="store_true")
    command = sub.add_parser("approve", help="record one explicit acknowledgment; does not submit")
    common(command)
    command.add_argument("--index", type=int, required=True)
    command.add_argument("--reply", required=True, help="the user's exact reply")
    command = sub.add_parser("decline", help="record a decline")
    common(command)
    command.add_argument("--index", type=int, required=True)
    command.add_argument("--reply")
    command = sub.add_parser("result", help="record a user-reported external outcome")
    common(command)
    command.add_argument("--index", type=int, required=True)
    command.add_argument("--status", choices=("placed", "denied", "failed"), required=True)
    command.add_argument("--broker-id")
    command.add_argument("--note")
    command.add_argument("--filled-qty")
    command.add_argument("--filled-price")
    command.add_argument("--portfolio", default="trader/portfolio.json")
    command.add_argument("--config", default="trader/config.json")
    command = sub.add_parser("fill", help="record a user-reported fill in the portfolio")
    command.add_argument("--symbol", required=True)
    command.add_argument("--side", choices=("buy", "sell"), required=True)
    command.add_argument("--qty", required=True)
    command.add_argument("--price", required=True)
    command.add_argument("--date")
    command.add_argument("--now")
    command.add_argument("--portfolio", default="trader/portfolio.json")
    command.add_argument("--config", default="trader/config.json")
    command.add_argument("--state", default="trader/state/broker.json")
    command = sub.add_parser("flatten", help="create a preview to close a position")
    command.add_argument("--symbol", required=True)
    command.add_argument("--qty", help="whole shares held; otherwise read from portfolio")
    command.add_argument("--orders", default="trader/orders.json")
    command.add_argument("--portfolio", default="trader/portfolio.json")
    command.add_argument("--plan", default="trader/plan.json")
    command.add_argument("--config", default="trader/config.json")
    clock(command)
    command = sub.add_parser("log", help="show today's acknowledgments and reported outcomes")
    command.add_argument("--state", default="trader/state/broker.json")
    command.add_argument("--all", action="store_true")
    clock(command)

    args = parser.parse_args(argv)
    if not args.cmd:
        parser.print_help()
        return 1
    actions = {
        "show": cmd_show, "approve": cmd_approve, "decline": cmd_decline,
        "result": cmd_result, "fill": cmd_fill, "flatten": cmd_flatten, "log": cmd_log,
    }
    try:
        return actions[args.cmd](args)
    except (TicketError, ValueError, OSError) as exc:
        print("ticket: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
