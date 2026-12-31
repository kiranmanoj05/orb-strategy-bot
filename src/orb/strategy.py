"""The trading rules: one opening range breakout per day, long or short."""

from dataclasses import dataclass
from typing import NamedTuple

from orb.market import Contract, Day

DAYS = {"all": (0, 1, 2, 3, 4), "mwf": (0, 2, 4), "tth": (1, 3)}  # Monday is 0
DAY_NAMES = {"all": "Every day", "mwf": "Mon, Wed, Fri", "tth": "Tue, Thu"}


@dataclass(frozen=True)
class Settings:
    range_minutes: int = 15
    cutoff_minute: int = 90  # no entries from 11:00 New York
    flatten_before_close: int = 5
    target_r: float = 2.0
    stop: str = "midpoint"  # or "opposite" side of the range
    direction: str = "both"  # or "long" / "short"
    risk_dollars: float = 250.0
    fee_per_side: float = 0.75  # dollars per contract; an assumption, check your broker
    slippage_ticks: int = 1  # per market or stop order
    days: str = "all"  # which weekdays may be traded, from DAYS

    def __post_init__(self):
        if self.range_minutes not in (5, 15, 30):
            raise ValueError("range must be 5, 15 or 30 minutes")
        if self.stop not in ("midpoint", "opposite") or self.direction not in ("both", "long", "short"):
            raise ValueError("unknown stop or direction")
        if self.days not in DAYS:
            raise ValueError(f"days must be one of {', '.join(DAYS)}")
        if self.target_r <= 0 or self.risk_dollars <= 0 or self.fee_per_side < 0 or self.slippage_ticks < 0:
            raise ValueError("target and risk must be positive; costs cannot be negative")


class Signal(NamedTuple):
    minute: int  # the breakout bar; the order goes in on the next one
    side: int  # +1 long, -1 short
    stop: int


def find_signals(day: Day, settings: Settings) -> list[Signal]:
    """First close above the range and first close below it, in time order.

    The fixed rule trades whichever comes first. The model may turn that one
    down and wait for the other side.
    """
    found: list[Signal] = []
    opening = [b for b in day.bars if b.minute < settings.range_minutes]
    high, low = max(b.high for b in opening), min(b.low for b in opening)
    for bar in day.bars:
        if bar.minute < settings.range_minutes:
            continue
        if bar.minute + 1 >= settings.cutoff_minute:
            break
        side = 1 if bar.close > high else -1 if bar.close < low else 0
        if not side or any(s.side == side for s in found) or (settings.direction != "both" and side != (1 if settings.direction == "long" else -1)):
            continue
        if settings.stop == "opposite":
            stop = low if side > 0 else high
        else:  # round to a whole tick, away from the entry
            stop = (high + low) // 2 if side > 0 else -(-(high + low) // 2)
        found.append(Signal(bar.minute, side, stop))
        if len(found) == 2:
            break
    return found


def find_signal(day: Day, settings: Settings) -> Signal | None:
    signals = find_signals(day, settings)
    return signals[0] if signals else None


def position_size(entry: int, stop: int, contract: Contract, settings: Settings) -> int:
    """Whole contracts whose loss at the stop, after costs, fits the risk budget."""
    ticks = abs(entry - stop) + 2 * settings.slippage_ticks
    loss = ticks * contract.tick_value + 2 * settings.fee_per_side
    size = min(int(settings.risk_dollars // loss), contract.max_contracts)
    if contract.max_notional is not None:
        size = min(size, int(contract.max_notional // (entry * contract.tick_size)))
    return size
