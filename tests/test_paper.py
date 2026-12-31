"""A fake Alpaca account. These tests never touch the network."""

import json
from dataclasses import replace
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest

from orb.alpaca import PAPER_URL, Alpaca, AlpacaError
from orb.cli import main
from orb.market import CONTRACTS, session
from orb.paper import PaperDay, Plan, live_days, load_plan, run, save_plan
from orb.strategy import Settings

DAY = date(2026, 10, 9)
OPEN, LENGTH = session(DAY)
QQQ = CONTRACTS["QQQ"]
SETTINGS = Settings(fee_per_side=0)


class Broker:
    def __init__(self, breakout=20, side=1):
        self.now = OPEN + timedelta(minutes=breakout + 1, seconds=5)
        self.orders, self.sent, self.held, self.fail = {}, [], 0, []
        self.bars = {}
        for m in range(LENGTH):
            p = 700.0 if m < breakout else 700.0 + 2 * side
            self.bars[m] = (p, 701.0, 699.0, p) if m < 15 else (p, p, p, p)
        self.lag, self.equity, self.shorting, self.price = 0, 100_000, True, 702.0

    def __call__(self, method, url, headers, body):
        parts = urlsplit(url)
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        if self.fail and (action := self.fail.pop(0)):
            if action != "lost reply":
                raise AlpacaError("failed", action if isinstance(action, int) else None)
            self.answer(method, parts.path, query, body)
            raise AlpacaError("no reply")
        if parts.path.endswith("/bars"):
            last = int((self.now - OPEN).total_seconds() // 60) - self.lag
            rows = [{"t": (OPEN + timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                     "o": o, "h": h, "l": l, "c": c, "v": 5} for m, (o, h, l, c) in self.bars.items() if m < last]
            return json.dumps({"bars": rows}).encode()
        assert url.startswith(PAPER_URL)
        reply = self.answer(method, parts.path, query, body)
        return json.dumps(reply).encode() if reply is not None else b""

    def answer(self, method, path, query, body):
        if path == "/v2/clock":
            return {"timestamp": self.now.isoformat()}
        if path == "/v2/account":
            return {"equity": str(self.equity), "shorting_enabled": self.shorting}
        if path.startswith("/v2/positions/"):
            if not self.held:
                raise AlpacaError("none", 404)
            return {"qty": str(self.held)}
        if path == "/v2/orders:by_client_order_id":
            if query["client_order_id"] not in self.orders:
                raise AlpacaError("none", 404)
            return self.orders[query["client_order_id"]]
        if method == "DELETE":
            for o in self.flat():
                if o["id"] == path.rsplit("/", 1)[1]:
                    o["status"] = "canceled"
            return None
        if method == "POST":
            order = json.loads(body)
            if order["client_order_id"] in self.orders:
                raise AlpacaError("duplicate", 422)
            self.sent.append(order)
            name = order["client_order_id"]
            sign = 1 if order["side"] == "buy" else -1
            self.held += sign * int(order["qty"])
            filled = {"status": "filled", "filled_qty": order["qty"], "filled_avg_price": str(self.price)}
            leg = lambda kind: {"id": name + kind, "client_order_id": "leg" + kind, "status": "new", "filled_qty": "0",
                                "side": "sell" if sign > 0 else "buy"}
            self.orders[name] = {"id": name, "client_order_id": name, "side": order["side"], "created_at": self.now.isoformat(),
                                 **filled, "legs": [leg("tp"), leg("sl")] if "take_profit" in order else None}
            return self.orders[name]
        wanted = [o for o in self.orders.values()]
        if query["status"] == "open":
            return [{**o, "legs": None} for o in self.flat() if o["status"] == "new"]
        return wanted

    def flat(self):
        return [x for o in self.orders.values() for x in (o, *(o.get("legs") or ()))]


def start(broker, plan=Plan(SETTINGS), **options):
    log = []
    return PaperDay(Alpaca("k", "s", send=broker, sleep=lambda _: None), QQQ, plan, log=log.append, **options), log


def finish(broker, day):
    def wait(seconds):
        broker.now += timedelta(seconds=seconds)
        # Skip the quiet middle of the day.
        if broker.held and broker.now < OPEN + timedelta(minutes=LENGTH - 6):
            broker.now = OPEN + timedelta(minutes=LENGTH - 6)
    run(day, sleep=wait)


def test_whole_day_enters_with_protection_and_ends_flat():
    broker = Broker()
    day, log = start(broker)
    broker_price_at_exit = 705.0
    day.step()
    broker.price = broker_price_at_exit
    finish(broker, day)
    entry, close = broker.sent
    assert (entry["side"], entry["order_class"], entry["stop_loss"], entry["take_profit"]) == (
        "buy", "bracket", {"stop_price": "700.00"}, {"limit_price": "706.00"})
    assert int(entry["qty"]) == 123  # $250 / (2.00 stop + 2c slippage)
    assert close["side"] == "sell" and close["qty"] == entry["qty"] and broker.held == 0
    assert log[-1] == f"Finished flat. Paper result before fees: ${123 * 3:,.2f}"


def test_short_trade_is_mirrored():
    broker = Broker(side=-1)
    broker.price = 698.0
    day, _ = start(broker)
    finish(broker, day)
    assert [o["side"] for o in broker.sent] == ["sell", "buy"] and broker.held == 0
    assert broker.sent[0]["stop_loss"] == {"stop_price": "700.00"}


def test_lost_reply_never_doubles_the_trade():
    broker = Broker()
    day, _ = start(broker)
    real = broker.answer
    def losing(method, path, query, body):
        reply = real(method, path, query, body)
        if method == "POST" and len(broker.sent) == 1:
            raise AlpacaError("no reply")
        return reply
    broker.answer = losing
    with pytest.raises(AlpacaError):
        day.step()
    broker.answer = real
    finish(broker, day)
    assert len([o for o in broker.sent if "take_profit" in o]) == 1 and broker.held == 0


def test_network_outage_does_not_stop_the_end_of_day_exit():
    # The old bot gave up after one error and could hold a position overnight.
    broker = Broker()
    day, log = start(broker)
    day.step()
    broker.fail = [None] + ["down"] * 9
    finish(broker, day)
    assert any("Trying again" in line for line in log) and broker.held == 0


def test_late_price_bar_is_waited_for():
    # The old bot shut down for the day when the 09:44 bar arrived late.
    broker = Broker(breakout=15)
    broker.now, broker.lag = OPEN + timedelta(minutes=15, seconds=2), 1
    day, log = start(broker)
    assert day.step() is False and "catch up" in log[-1]
    broker.now, broker.lag = OPEN + timedelta(minutes=16, seconds=20), 0
    day.step()
    assert len(broker.sent) == 1


def test_restart_continues_the_same_trade():
    broker = Broker()
    start(broker)[0].step()
    finish(broker, start(broker)[0])
    assert len(broker.sent) == 2 and broker.held == 0


def test_missing_exit_orders_close_the_trade():
    broker = Broker()
    day, _ = start(broker)
    day.step()
    for leg in broker.flat()[1:]:
        leg["status"] = "canceled"
    day.step(), day.step()
    assert broker.held == 0


@pytest.mark.parametrize("change,message", [
    (dict(now=OPEN + timedelta(minutes=24)), "before the bot could act"),
    (dict(held=5), "didn't make"),
    (dict(now=OPEN + timedelta(minutes=LENGTH)), "closed"),
    (dict(equity=10), "too far"),
])
def test_reasons_not_to_trade(change, message):
    broker = Broker()
    vars(broker).update(change)
    day, log = start(broker)
    assert day.step() is True and message in log[-1] and not broker.sent


def test_no_shorting_and_refused_orders():
    broker = Broker(side=-1)
    broker.shorting = False
    day, log = start(broker)
    assert day.step() and "short" in log[-1]
    broker = Broker()
    real = broker.answer
    def refuse(method, *rest):
        if method == "POST":
            raise AlpacaError("bad", 422)
        return real(method, *rest)
    broker.answer = refuse
    day, log = start(broker)
    assert day.step() and "refused" in log[-1]


def test_dry_run_sends_nothing():
    broker = Broker()
    day, log = start(broker, dry_run=True)
    assert day.step() and "DRY RUN" in log[-1] and not broker.sent


class Always:
    def __init__(self, score):
        self.score = score

    def predict(self, rows):
        return [self.score] * len(rows)


def test_model_can_refuse_a_trade(tmp_path):
    for score, expected in ((-1, 0), (1, 1)):
        path = tmp_path / "m.joblib"
        save_plan(path, Plan(SETTINGS, Always(score)), "QQQ", DAY, "test")
        broker = Broker()
        day, _ = start(broker, load_plan(path, "QQQ")["plan"])
        day.history = live_days([{"t": (session(d)[0] + timedelta(minutes=m)).isoformat(), "o": 700, "h": 701, "l": 699, "c": 700, "v": 5}
                                 for d in (DAY - timedelta(n) for n in range(1, 35)) if session(d) for m in range(20)], QQQ)
        day.step()
        assert len(broker.sent) == expected
        with pytest.raises(ValueError):
            load_plan(path, "SPY")


def test_quiet_minutes_on_the_live_feed_repeat_the_last_price():
    raw = [{"t": (OPEN + timedelta(minutes=m)).isoformat(), "o": 700, "h": 701, "l": 699, "c": 700.5, "v": 5} for m in (0, 3)]
    bars = live_days(raw, QQQ)[0].bars
    assert [b.minute for b in bars] == [0, 1, 2, 3] and bars[1][1:] == (70050,) * 4 + (0,)


def test_paper_command_needs_keys(monkeypatch, capsys):
    monkeypatch.delenv("APCA_API_KEY_ID", raising=False)
    with pytest.raises(SystemExit):
        main(["paper", "QQQ"])
    assert "APCA_API_KEY_ID" in capsys.readouterr().err


def test_day_preset_decides_whether_to_trade():  # DAY is a Friday
    for name, trades in (("mwf", True), ("tth", False)):
        broker = Broker()
        day, log = start(broker, Plan(replace(SETTINGS, days=name)))
        assert day.step() is not trades
        assert bool(broker.sent) is trades
    assert "Friday isn't one of your trading days" in log[-1]


def test_day_preset_never_abandons_an_open_trade():
    broker = Broker()
    start(broker)[0].step()
    assert broker.held
    day, _ = start(broker, Plan(replace(SETTINGS, days="tth")))
    finish(broker, day)
    assert broker.held == 0
