from datetime import date, timedelta

import pytest

from orb.backtest import DayResult, Trade
from orb.challenge import TOPSTEP_50K, attempt, run_challenges


def days(*pnls):
    """Each item is a day's profit, or (profit, worst open loss)."""
    out = []
    for i, item in enumerate(pnls):
        pnl, worst = item if isinstance(item, tuple) else (item, min(item, 0))
        out.append(DayResult(date(2026, 1, 1) + timedelta(i), Trade(1, 1, 16, 20, 1, 1, "t", pnl, worst), "t"))
    return out


def outcome(*pnls):
    result = attempt(days(*pnls), TOPSTEP_50K)
    return result.outcome, result.days


def test_passes_at_the_target():
    assert outcome(1000, 1000, 999) == ("unfinished", 3)
    assert outcome(1000, 1000, 1000) == ("passed", 3)


def test_fails_when_the_loss_limit_is_touched():
    assert outcome(-900, -900, -199) == ("unfinished", 3)
    assert outcome(-900, -900, -200) == ("failed", 3)


def test_loss_limit_trails_the_best_day_end_balance():
    # Up 1500 lifts the floor from -2000 to -500.
    assert outcome(1500, -900, -900, -199) == ("unfinished", 4)
    assert outcome(1500, -900, -900, -200) == ("failed", 4)


def test_loss_limit_locks_at_the_starting_balance():
    # Up 2800: the floor would be +800 without the lock.
    assert outcome(1400, 1400, -900, -900, -900) == ("unfinished", 5)
    assert outcome(1400, 1400, -900, -900, -999, -1) == ("failed", 6)


def test_open_losses_count_even_if_the_trade_recovers():
    assert outcome(-900, -900, (500, -200)) == ("failed", 3)


def test_daily_limit_ends_the_day_but_not_the_challenge():
    result = attempt(days((600, -1200)), TOPSTEP_50K)
    assert result.outcome == "unfinished" and result.profit == -1000


def test_one_huge_day_raises_the_target():
    # Topstep's own example: a $2,200 best day moves the target to $4,000.
    assert outcome(2200, 900) == ("unfinished", 2)
    assert outcome(2200, 900, 899)[0] == "unfinished"
    assert outcome(2200, 900, 901)[0] == "passed"


def test_pass_rate_ignores_unfinished_attempts():
    report = run_challenges(days(1000, 1000, 1000, 500), TOPSTEP_50K)
    assert dict(report.counts) == {"passed": 1, "unfinished": 3}
    assert report.pass_rate == 1.0
    assert run_challenges(days(1, 1), TOPSTEP_50K).pass_rate is None


def test_needs_data():
    with pytest.raises(ValueError):
        attempt([], TOPSTEP_50K)
