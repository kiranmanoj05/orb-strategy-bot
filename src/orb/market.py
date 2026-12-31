"""Contracts, bars and trading days. Prices are whole ticks, so maths is exact."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import cached_property, lru_cache
from typing import NamedTuple
from zoneinfo import ZoneInfo

import exchange_calendars as xcals

NEW_YORK = ZoneInfo("America/New_York")


@dataclass(frozen=True)
class Contract:
    root: str
    tick_size: float
    tick_value: float  # dollars per tick, per contract
    max_contracts: int  # Topstep $50K limit
    fee: float = 0.75  # assumed dollars per contract per side
    max_notional: float | None = None  # shares only: never borrow to trade

    @property
    def is_stock(self) -> bool:
        return self.max_notional is not None


CONTRACTS = {c.root: c for c in (
    Contract("MNQ", 0.25, 0.50, 50),
    Contract("NQ", 0.25, 5.00, 5),
    Contract("MES", 0.25, 1.25, 50),
    Contract("ES", 0.25, 12.50, 5),
    # Funds that track the same indexes and can be paper traded on Alpaca.
    Contract("QQQ", 0.01, 0.01, 100_000, fee=0.0, max_notional=100_000),
    Contract("SPY", 0.01, 0.01, 100_000, fee=0.0, max_notional=100_000),
)}


class Bar(NamedTuple):
    """One completed minute. `minute` counts from the 09:30 New York open."""
    minute: int
    open: int
    high: int
    low: int
    close: int
    volume: int


@dataclass(frozen=True)
class Day:
    date: date
    symbol: str
    bars: tuple[Bar, ...]
    minutes: int  # 390, or fewer on early-close days

    # Worked out once per day because the model asks for them thousands of times.
    @cached_property
    def spread(self) -> int:
        return max(b.high for b in self.bars) - min(b.low for b in self.bars)

    @cached_property
    def opening_volume(self) -> dict[int, int]:
        return {m: sum(b.volume for b in self.bars if b.minute < m) for m in (5, 15, 30)}


@lru_cache(maxsize=1)
def _calendar():
    return xcals.get_calendar("XNYS", start="2010-01-01", end="2030-12-31")


@lru_cache(maxsize=None)
def session(day: date) -> tuple[datetime, int] | None:
    """Return (09:30 open, length in minutes), or None when US markets are shut."""
    calendar = _calendar()
    if not calendar.is_session(day.isoformat()):
        return None
    opens = calendar.session_open(day.isoformat()).to_pydatetime()
    closes = calendar.session_close(day.isoformat()).to_pydatetime()
    if opens.astimezone(NEW_YORK).time() != time(9, 30):
        return None
    return opens, int((closes - opens) / timedelta(minutes=1))
