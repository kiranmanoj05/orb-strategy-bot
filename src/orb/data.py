"""Turn one-minute CSV data into clean trading days, or invent some for a demo."""

import csv
import gzip
import random
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from orb.market import NEW_YORK, Bar, Contract, Day, session

MAX_MISSING_MINUTES = 5


@dataclass(frozen=True)
class Dataset:
    label: str
    days: tuple[Day, ...]
    skipped: tuple[tuple[date, str], ...]
    synthetic: bool = False


def _timestamp(text: str) -> datetime:
    """Accept nanosecond integers or ISO text. Both mark the start of the minute."""
    if text.isdigit():
        return datetime.fromtimestamp(int(text) // 1_000_000_000, timezone.utc)
    stamp = datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", text.replace("Z", "+00:00")))
    if stamp.tzinfo is None:
        raise ValueError(f"timestamp needs a timezone: {text}")
    return stamp


def _ticks(text: str, contract: Contract) -> int:
    price = float(text)
    if price > 10_000_000:  # Databento's raw format stores prices multiplied by 1e9
        price /= 1e9
    ticks = round(price / contract.tick_size)
    # Stocks can trade at fractions of a cent, so round them. Futures never can.
    if ticks <= 0 or (not contract.is_stock and abs(ticks * contract.tick_size - price) > 1e-6):
        raise ValueError(f"{text} is not a valid {contract.root} price")
    return ticks


def load_csv(path: str | Path, contract: Contract) -> Dataset:
    """Load one-minute CSV (plain or .gz) from `orb fetch` or Databento ohlcv-1m.

    Needs ts_event, open, high, low, close, volume and symbol columns. Files may
    hold several expiries: each day trades the one with the most volume on the
    PREVIOUS day, so contract changeovers never use information from the future.
    """
    path = Path(path)
    expiry = "" if contract.is_stock else r"([FGHJKMNQUVXZ]\d{1,2}|\.[cvn]\.0)"
    outright = re.compile(rf"^{contract.root}{expiry}$")
    books: dict[date, dict[str, dict[int, Bar]]] = defaultdict(lambda: defaultdict(dict))
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = {"ts_event", "open", "high", "low", "close", "volume", "symbol"} - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path.name} is missing columns: {', '.join(sorted(missing))}")
        for line, row in enumerate(reader, 2):
            if not outright.match(row["symbol"]):
                continue  # calendar spreads and other products
            try:
                stamp = _timestamp(row["ts_event"])
                day = stamp.astimezone(NEW_YORK).date()
                hours = session(day)
                if hours is None:
                    continue
                minute, extra = divmod((stamp - hours[0]).total_seconds(), 60)
                if not 0 <= minute < hours[1]:
                    continue
                if extra:
                    raise ValueError("bar does not start on a minute")
                o, h, l, c = (_ticks(row[k], contract) for k in ("open", "high", "low", "close"))
                if h < max(o, c) or l > min(o, c):
                    raise ValueError("high/low do not contain open/close")
                book = books[day][row["symbol"]]
                if int(minute) in book:
                    raise ValueError("duplicate minute")
                book[int(minute)] = Bar(int(minute), o, h, l, c, int(row["volume"]))
            except ValueError as error:
                raise ValueError(f"{path.name} line {line}: {error}") from None
    if not books:
        raise ValueError(f"no regular-hours {contract.root} data found in {path.name}")

    days, skipped, previous = [], [], None
    current, last = min(books), max(books)
    while current <= last:
        hours = session(current)
        if hours:
            symbols = books.get(current, {})
            if not symbols:
                skipped.append((current, "no data"))
            else:
                front = previous if previous in symbols else None
                if front is None and len(symbols) == 1:
                    front = next(iter(symbols))
                if front is None:
                    skipped.append((current, "used only to pick the active contract"))
                else:
                    bars = symbols[front]
                    gaps = hours[1] - len(bars)
                    if any(m not in bars for m in range(30)):
                        skipped.append((current, "gap in the first 30 minutes"))
                    elif gaps > MAX_MISSING_MINUTES:
                        skipped.append((current, f"{gaps} missing minutes"))
                    else:
                        days.append(Day(current, front, tuple(bars[m] for m in sorted(bars)), hours[1]))
                previous = max(symbols, key=lambda s: (sum(b.volume for b in symbols[s].values()), s))
        current += timedelta(days=1)
    if not days:
        raise ValueError("no usable trading days after data checks")
    return Dataset(path.name, tuple(days), tuple(skipped))


def synthetic(count: int = 500, seed: int = 7, planted_edge: bool = False) -> Dataset:
    """Pure coin-flip prices. Nothing can have an edge here, which is the point.

    With planted_edge, busy mornings (high opening volume) keep going the way
    they started and quiet ones reverse, so a model has something real to find.
    """
    rng = random.Random(seed)
    days, current, price = [], date(2024, 1, 2), 80_000
    while len(days) < count:
        hours = session(current)
        if hours:
            bars, start = [], price
            busy = planted_edge and rng.random() < 0.3
            drift = 0
            for minute in range(hours[1]):
                if planted_edge and minute == 15:
                    drift = (1 if price > start else -1) * (1 if busy else -1)
                path = [price]
                for _ in range(12):
                    path.append(path[-1] + rng.choice((-10, -6, -3, 3, 6, 10)))
                path[-1] += drift
                bars.append(Bar(minute, path[0], max(path), min(path), path[-1], 2500 if busy else 1000))
                price = path[-1]
            days.append(Day(current, "SYNTHETIC", tuple(bars), hours[1]))
        current += timedelta(days=1)
    return Dataset("invented prices with a planted edge" if planted_edge else "invented random prices", tuple(days), (), synthetic=True)
