"""Would this strategy have passed a prop firm challenge?"""

from collections import Counter
from dataclasses import dataclass
from datetime import date
from statistics import median

from orb.backtest import DayResult


@dataclass(frozen=True)
class Rules:
    name: str
    target: float
    max_loss: float  # trails the best end-of-day balance, then locks at the start balance
    daily_loss: float  # stops trading for the day; does not fail the account
    consistency: float  # best day may be at most this share of the profit target


# Topstep Trading Combine, checked December 2026. Firms change rules often:
# https://help.topstep.com/en/articles/8284197-trading-combine-parameters
TOPSTEP_50K = Rules("Topstep $50K", 3000, 2000, 1000, 0.55)


@dataclass(frozen=True)
class Attempt:
    start: date
    outcome: str  # "passed", "failed" or "unfinished"
    days: int
    profit: float


def attempt(results: list[DayResult], rules: Rules) -> Attempt:
    """Run one challenge from the first day given until it passes, fails or data ends."""
    if not results:
        raise ValueError("a challenge needs at least one day")
    profit = best_day = 0.0
    floor = -rules.max_loss
    for number, day in enumerate(results, 1):
        pnl, worst = day.pnl, day.worst
        if worst <= -rules.daily_loss:  # firm closes the trade at the daily limit
            pnl = worst = -rules.daily_loss
        if profit + worst <= floor:  # open losses count, not just closed ones
            return Attempt(results[0].date, "failed", number, floor)
        profit += pnl
        best_day = max(best_day, pnl)
        # One huge day raises the target instead of winning the challenge outright.
        if profit >= max(rules.target, best_day / rules.consistency):
            return Attempt(results[0].date, "passed", number, profit)
        floor = min(0.0, max(floor, profit - rules.max_loss))
    return Attempt(results[0].date, "unfinished", len(results), profit)


@dataclass(frozen=True)
class ChallengeReport:
    rules: Rules
    attempts: tuple[Attempt, ...]

    @property
    def counts(self) -> Counter:
        return Counter(a.outcome for a in self.attempts)

    @property
    def pass_rate(self) -> float | None:
        """Share of FINISHED attempts that passed."""
        finished = self.counts["passed"] + self.counts["failed"]
        return self.counts["passed"] / finished if finished else None

    def typical_days(self, outcome: str) -> int | None:
        days = [a.days for a in self.attempts if a.outcome == outcome]
        return round(median(days)) if days else None


def run_challenges(results: list[DayResult], rules: Rules = TOPSTEP_50K) -> ChallengeReport:
    """Start a fresh challenge on every trading day in the data.

    Neighbouring attempts share most of their trades, so 400 attempts are NOT
    400 independent pieces of evidence.
    """
    return ChallengeReport(rules, tuple(attempt(results[i:], rules) for i in range(len(results))))
