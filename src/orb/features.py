"""What the model is allowed to know at the moment of a breakout."""

from statistics import mean

from orb.market import Day
from orb.strategy import Settings, Signal

LOOKBACK = 20  # full earlier days needed before the model may be used

NAMES = (
    "side",  # +1 long, -1 short
    "minute",  # how long after the open the breakout came
    "range_width",  # opening range, relative to a normal day's range
    "opening_volume",  # opening volume, relative to the last 14 days
    "breakout_volume",  # breakout bar, relative to opening range bars
    "breakout_distance",  # how far price closed beyond the range
    "opening_drive",  # move during the opening range, in the trade's direction
    "gap",  # overnight move, in the trade's direction
    "vwap_distance",  # distance from today's average traded price
    "yesterday",  # yesterday's open-to-close move, in the trade's direction
    "trend",  # yesterday's close against its 20-day average
    "volatility_change",  # last 5 days' range against the last 20
)


def features(day: Day, earlier: list[Day], signal: Signal, settings: Settings) -> list[float]:
    """Uses only completed earlier days and today's bars up to the signal.

    Distances are divided by the average daily range so that 2016 and 2026
    prices are comparable. `earlier` must be in date order.
    """
    past = earlier[-LOOKBACK:]
    if len(past) < LOOKBACK:
        raise ValueError(f"need {LOOKBACK} earlier days")
    ranges = [d.spread for d in past]
    normal = max(1.0, mean(ranges))
    seen = [b for b in day.bars if b.minute <= signal.minute]
    opening = [b for b in seen if b.minute < settings.range_minutes]
    high, low = max(b.high for b in opening), min(b.low for b in opening)
    bar, side, last = seen[-1], signal.side, past[-1]
    edge = high if side > 0 else low

    traded = sum(b.volume for b in seen)
    vwap = sum((b.high + b.low + b.close) / 3 * b.volume for b in seen) / traded if traded else bar.close
    # A new futures expiry starts at a different price; that is not a real gap.
    gap = day.bars[0].open - last.bars[-1].close if day.symbol == last.symbol else 0
    return [
        side,
        signal.minute,
        (high - low) / normal,
        sum(b.volume for b in opening) / max(1.0, mean(d.opening_volume[settings.range_minutes] for d in past[-14:])),
        bar.volume / max(1.0, mean(b.volume for b in opening)),
        (bar.close - edge) * side / normal,
        (opening[-1].close - opening[0].open) * side / normal,
        gap * side / normal,
        (bar.close - vwap) * side / normal,
        (last.bars[-1].close - last.bars[0].open) * side / normal,
        (last.bars[-1].close - mean(d.bars[-1].close for d in past)) * side / normal,
        mean(ranges[-5:]) / normal,
    ]
