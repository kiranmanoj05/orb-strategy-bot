"""Replay the strategy one bar at a time and measure the results after costs."""

from dataclasses import dataclass
from datetime import date
from math import sqrt
from statistics import mean, stdev

from orb.market import Contract, Day
from orb.strategy import DAYS, Settings, Signal, find_signal, position_size


@dataclass(frozen=True)
class Trade:
    side: int
    contracts: int
    entry_minute: int
    exit_minute: int
    entry: int  # ticks, including slippage
    exit: int
    reason: str
    pnl: float
    worst: float  # lowest open profit/loss while in the trade


@dataclass(frozen=True)
class DayResult:
    date: date
    trade: Trade | None
    note: str

    @property
    def pnl(self) -> float:
        return self.trade.pnl if self.trade else 0.0

    @property
    def worst(self) -> float:
        return self.trade.worst if self.trade else 0.0


def simulate_day(day: Day, contract: Contract, settings: Settings) -> DayResult:
    signal = find_signal(day, settings)
    if signal is None:
        return DayResult(day.date, None, "no breakout")
    return simulate_signal(day, signal, contract, settings)


def simulate_signal(day: Day, signal: Signal, contract: Contract, settings: Settings) -> DayResult:
    """Fill rules lean pessimistic:

    - enter at the next bar's open, never the signal price
    - slippage on entries, stops and end-of-day exits
    - price must trade THROUGH the target, not just touch it
    - if one bar could have hit both stop and target, the stop wins
    """
    flatten = day.minutes - settings.flatten_before_close
    held = [b for b in day.bars if b.minute > signal.minute]
    if not held or held[0].minute != signal.minute + 1 or held[0].minute >= flatten:
        return DayResult(day.date, None, "no bar to enter on")
    side, slip, opening = signal.side, settings.slippage_ticks, held[0].open
    risk = (opening - signal.stop) * side
    if risk <= 0:
        return DayResult(day.date, None, "price already past the stop")
    size = position_size(opening, signal.stop, contract, settings)
    if size == 0:
        return DayResult(day.date, None, "stop too wide for the risk budget")
    entry = opening + side * slip
    # Measured from the raw open, so extra slippage can never improve a result.
    target = opening + side * max(1, round(risk * settings.target_r))
    fees = 2 * settings.fee_per_side * size

    def dollars(price: int) -> float:
        return (price - entry) * side * contract.tick_value * size - fees

    worst = dollars(entry)
    for bar in held:
        adverse, best = (bar.low, bar.high) if side > 0 else (bar.high, bar.low)
        if bar.minute >= flatten:
            price, reason = bar.open - side * slip, "end of day"
        elif (bar.open - signal.stop) * side <= 0:
            price, reason = bar.open - side * slip, "stop"
        elif (adverse - signal.stop) * side <= 0:
            price, reason = signal.stop - side * slip, "stop"
        elif (best - target) * side > 0:
            price, reason = target, "target"
            worst = min(worst, dollars(adverse))
        else:
            worst = min(worst, dollars(adverse))
            continue
        pnl = dollars(price)
        return DayResult(day.date, Trade(side, size, held[0].minute, bar.minute, entry, price, reason,
                                         pnl, min(worst, pnl)), reason)
    last = held[-1]
    price = last.close - side * slip
    return DayResult(day.date, Trade(side, size, held[0].minute, last.minute, entry, price, "end of data",
                                     dollars(price), min(worst, dollars(price))), "end of data")


def only(results: list[DayResult], days: str) -> list[DayResult]:
    """The same results with every trade outside the chosen weekdays left out."""
    return [r if r.date.weekday() in DAYS[days] else DayResult(r.date, None, "not a trading day") for r in results]


def backtest(days, contract: Contract, settings: Settings) -> list[DayResult]:
    return only([simulate_day(day, contract, settings) for day in days], settings.days)


@dataclass(frozen=True)
class Stats:
    days: int
    trades: int
    net: float
    win_rate: float
    expectancy: float
    low: float  # rough 95% range for the average trade
    high: float
    profit_factor: float | None
    drawdown: float
    losing_streak: int


def summarise(results: list[DayResult]) -> Stats:
    pnls = [r.pnl for r in results if r.trade]
    equity = peak = drawdown = 0.0
    streak = longest = 0
    for pnl in pnls:
        equity += pnl
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
        streak = streak + 1 if pnl < 0 else 0
        longest = max(longest, streak)
    average = mean(pnls) if pnls else 0.0
    margin = 1.96 * stdev(pnls) / sqrt(len(pnls)) if len(pnls) > 1 else float("inf")
    losses = -sum(p for p in pnls if p < 0)
    return Stats(len(results), len(pnls), sum(pnls),
                 sum(p > 0 for p in pnls) / len(pnls) if pnls else 0.0,
                 average, average - margin, average + margin,
                 sum(p for p in pnls if p > 0) / losses if losses else None, drawdown, longest)
