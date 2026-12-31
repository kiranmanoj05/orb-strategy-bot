"""Trade one day on an Alpaca PAPER account.

The broker is the only source of truth: every few seconds the bot asks what
exists and works out the next step from that. A crash, restart or network
failure therefore can't make it forget a position or send an entry twice.
"""

import json
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import joblib

from orb.alpaca import Alpaca, AlpacaError
from orb.data import _ticks
from orb.features import LOOKBACK, NAMES, features
from orb.market import NEW_YORK, Bar, Contract, Day, session
from orb.strategy import DAYS, Settings, find_signals, position_size

FRESH = timedelta(seconds=90)  # never chase an older breakout
EVERY = 10  # seconds between checks


@dataclass(frozen=True)
class Plan:
    """What to trade with. Without a model, the first breakout is taken."""
    settings: Settings
    model: object = None

    def accepts(self, today: Day, history: list[Day], signal) -> bool:
        if self.model is None:
            return True
        return self.model.predict([features(today, history, signal, self.settings)])[0] > 0


def save_plan(path: Path, plan: Plan, root: str, trained_to: date, verdict: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"plan": plan, "root": root, "inputs": NAMES, "trained_to": trained_to, "verdict": verdict}, path)


def load_plan(path: Path, root: str) -> dict:
    """Only open model files you made yourself: loading one can run code."""
    saved = joblib.load(path)
    if saved["root"] != root or saved["inputs"] != NAMES:
        raise ValueError(f"{path} was trained for something else; run `orb compare ... --save {path}` again")
    return saved


def live_days(raw, contract: Contract) -> list[Day]:
    """Build days from the free live feed, which only sees one exchange (IEX).

    A minute with no trade there is normal, so it repeats the last price.
    """
    grouped: dict[date, dict[int, Bar]] = defaultdict(dict)
    for b in raw:
        stamp = datetime.fromisoformat(b["t"].replace("Z", "+00:00"))
        day = stamp.astimezone(NEW_YORK).date()
        hours = session(day)
        if hours and 0 <= (minute := int((stamp - hours[0]).total_seconds() // 60)) < hours[1]:
            o, h, l, c = (_ticks(str(b[k]), contract) for k in "ohlc")
            grouped[day][minute] = Bar(minute, o, h, l, c, int(b["v"]))
    days = []
    for day, found in sorted(grouped.items()):
        price, bars = found[min(found)].open, []
        for minute in range(max(found) + 1):
            bar = found.get(minute) or Bar(minute, price, price, price, price, 0)
            bars.append(bar)
            price = bar.close
        days.append(Day(day, contract.root, tuple(bars), session(day)[1]))
    return days


class PaperDay:
    def __init__(self, client: Alpaca, contract: Contract, plan: Plan, *, dry_run=False, log=print):
        self.client, self.contract, self.plan, self.dry_run, self.log = client, contract, plan, dry_run, log
        self.history: list[Day] = []
        self.unprotected = 0

    def _orders(self, **query) -> list[dict]:
        orders = self.client.account("GET", "/v2/orders", {"symbols": self.contract.root, "limit": 500, "nested": "true", **query})
        return orders + [leg for order in orders for leg in order.get("legs") or ()]

    def _position(self) -> int:
        held = self.client.account("GET", f"/v2/positions/{self.contract.root}", missing=True)
        return int(float(held["qty"])) if held else 0

    def step(self) -> bool:
        """Do the next right thing. Returns True once the day is finished."""
        clock = self.client.account("GET", "/v2/clock")
        now = datetime.fromisoformat(clock["timestamp"]).astimezone(timezone.utc)
        today = now.astimezone(NEW_YORK).date()
        hours = session(today)
        if hours is None or now >= hours[0] + timedelta(minutes=hours[1]):
            self.log("US market is closed for today.")
            return True
        resting = today.weekday() not in DAYS[self.plan.settings.days]
        if now < hours[0] and not resting:
            self.log("Waiting for the market to open at 09:30 New York time.")
            return False

        name = f"orb-{self.contract.root}-{today}"
        entry = self.client.account("GET", "/v2/orders:by_client_order_id", {"client_order_id": name}, missing=True)
        flatten = now >= hours[0] + timedelta(minutes=hours[1] - self.plan.settings.flatten_before_close)
        if entry:
            return self._manage(name, flatten, now)
        if resting:
            self.log(f"No trade today: {today:%A} isn't one of your trading days.")
            return True
        if flatten:
            self.log("No trade today.")
            return True
        return self._look_for_entry(name, today, hours[0], now)

    def _look_for_entry(self, name: str, today: date, opens: datetime, now: datetime) -> bool:
        settings = self.plan.settings
        if now < opens + timedelta(minutes=settings.range_minutes):
            self.log(f"Measuring the {settings.range_minutes}-minute opening range.")
            return False
        if self.plan.model is not None and not self.history:
            raw = self.client.minutes(self.contract.root, now - timedelta(days=LOOKBACK * 2 + 10), opens - timedelta(hours=1), "iex")
            self.history = live_days(raw, self.contract)
        found = live_days(self.client.minutes(self.contract.root, opens, now, "iex"), self.contract)
        # Ignore the minute still in progress. If the newest one is late, the next check gets it.
        done = int((now - opens).total_seconds() // 60)
        bars = tuple(b for b in found[-1].bars if b.minute < done) if found and found[-1].date == today else ()
        if len(bars) < settings.range_minutes:
            self.log("Waiting for the price feed to catch up.")
            return False
        day = Day(today, self.contract.root, bars, session(today)[1])
        signal = next((s for s in find_signals(day, settings) if self.plan.accepts(day, self.history, s)), None)
        if signal is None:
            if done > settings.cutoff_minute:
                self.log("No trade today: the entry window closed at 11:00.")
                return True
            self.log("Watching for a breakout.")
            return False
        if now - (opens + timedelta(minutes=signal.minute + 1)) > FRESH:
            self.log("No trade today: the breakout happened before the bot could act.")
            return True
        return self._enter(name, day, signal)

    def _enter(self, name: str, day: Day, signal) -> bool:
        account = self.client.account("GET", "/v2/account")
        if account.get("trading_blocked") or account.get("account_blocked"):
            raise ValueError("Alpaca has blocked trading on this account")
        if signal.side < 0 and not account.get("shorting_enabled"):
            self.log("No trade today: this account can't sell short.")
            return True
        if self._position() or self._orders(status="open"):
            self.log(f"No trade today: the account already has {self.contract.root} positions or orders the bot didn't make.")
            return True
        settings, price = self.plan.settings, day.bars[-1].close
        risk = (price - signal.stop) * signal.side
        size = position_size(price, signal.stop, self.contract, settings) if risk > 0 else 0
        size = min(size, int(float(account["equity"]) // (price * self.contract.tick_size)))
        if size <= 0:
            self.log("No trade today: the stop is too close or too far away.")
            return True
        cents = lambda ticks: f"{ticks * self.contract.tick_size:.2f}"
        target = price + signal.side * round(risk * settings.target_r)
        order = {"symbol": self.contract.root, "qty": str(size), "side": "buy" if signal.side > 0 else "sell",
                 "type": "market", "time_in_force": "day", "order_class": "bracket", "client_order_id": name,
                 "take_profit": {"limit_price": cents(target)}, "stop_loss": {"stop_price": cents(signal.stop)}}
        text = f"{order['side']} {size} {self.contract.root} near {cents(price)}, stop {cents(signal.stop)}, target {cents(target)}"
        if self.dry_run:
            self.log(f"DRY RUN, nothing sent: {text}")
            return True
        try:
            self.client.account("POST", "/v2/orders", order)
        except AlpacaError as error:
            if error.status is not None and error.status < 500 and error.status != 429:
                self.log(f"No trade today: Alpaca refused the order ({error}).")
                return True
            raise  # Unknown result. The next check looks the order up by name.
        self.log(f"Sent paper order: {text}")
        return False

    def _manage(self, name: str, flatten: bool, now: datetime) -> bool:
        held = self._position()
        working = self._orders(status="open")
        closing = [o for o in working if o["client_order_id"].startswith(f"{name}-close")]
        if not held and not working:
            self._report(name)
            return True
        # Held shares with no exit order: allow one check for the broker to catch up.
        self.unprotected = self.unprotected + 1 if held and not working else 0
        if not flatten and self.unprotected < 2:
            self.log("Trade is open; the stop and target are held by the broker." if held else "Waiting for the order to fill.")
            return False
        if closing:
            self.log("Closing the position.")
            return False
        if working:
            for order in working:
                self.client.account("DELETE", f"/v2/orders/{order['id']}", missing=True)
            self.log("End of day: cancelling the stop and target before closing.")
            return False
        self.client.account("POST", "/v2/orders", {
            "symbol": self.contract.root, "qty": str(abs(held)), "side": "sell" if held > 0 else "buy",
            "type": "market", "time_in_force": "day", "client_order_id": f"{name}-close-{now:%H%M%S}"})
        self.log("Closing the position.")
        return False

    def _report(self, name: str) -> None:
        parent = self.client.account("GET", "/v2/orders:by_client_order_id", {"client_order_id": name, "nested": "true"})
        everything = {o["id"]: o for o in [*self._orders(status="all", after=parent["created_at"]), parent, *(parent.get("legs") or ())]}
        ours = {parent["id"], *(leg["id"] for leg in parent.get("legs") or ())}
        cash = 0.0
        for key, order in everything.items():
            if (key in ours or order["client_order_id"].startswith(f"{name}-close")) and float(order.get("filled_qty") or 0):
                cash += float(order["filled_qty"]) * float(order["filled_avg_price"]) * (1 if order["side"] == "sell" else -1)
        self.log("The order ended without filling." if not float(parent.get("filled_qty") or 0)
                 else f"Finished flat. Paper result before fees: ${cash:,.2f}")


def run(day: PaperDay, sleep=time.sleep) -> None:
    """Keep going until the day is finished. Outages are logged and retried."""
    day.client.account("GET", "/v2/account")  # fail straight away if the keys are wrong
    while True:
        try:
            if day.step():
                return
        except AlpacaError as error:
            day.log(f"{error}. Trying again.")
        sleep(EVERY)


def logger(path: Path):
    """Print each new message once and keep a permanent record."""
    path.parent.mkdir(parents=True, exist_ok=True)
    last = [None]

    def log(message: str) -> None:
        if message == last[0]:
            return
        last[0] = message
        stamp = datetime.now(timezone.utc)
        print(f"  {stamp.astimezone(NEW_YORK):%H:%M:%S} NY  {message}", flush=True)
        with path.open("a") as handle:
            handle.write(json.dumps({"at": stamp.isoformat(timespec="seconds"), "message": message}) + "\n")
    return log
