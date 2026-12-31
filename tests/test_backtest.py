from dataclasses import replace

import pytest

from orb.backtest import backtest, simulate_day, summarise
from orb.data import synthetic
from orb.market import CONTRACTS, Day
from orb.strategy import Settings, find_signal, position_size
from helpers import make_day

MNQ = CONTRACTS["MNQ"]
FREE = Settings(fee_per_side=0, slippage_ticks=0)
LONG_BREAK = {20: (1000, 1012, 1000, 1012)}
SHORT_BREAK = {20: (1000, 1000, 988, 988)}


def test_long_trade_worked_by_hand_with_costs():
    # Stop 1000, enter at 1012 open: risk 12 ticks, target 1036.
    # Loss per contract: (12 + 2 slippage) * $0.50 + $1.50 fees = $8.50 -> 29 contracts on $250.
    trade = simulate_day(make_day(LONG_BREAK | {30: (1012, 1040, 1012, 1040)}), MNQ, Settings()).trade
    assert (trade.side, trade.contracts, trade.entry, trade.exit, trade.reason) == (1, 29, 1013, 1036, "target")
    assert trade.pnl == pytest.approx((1036 - 1013) * 0.5 * 29 - 1.5 * 29)


def test_short_trade_is_the_mirror_image():
    long = simulate_day(make_day(LONG_BREAK | {30: (1012, 1040, 1012, 1040)}), MNQ, Settings()).trade
    short = simulate_day(make_day(SHORT_BREAK | {30: (988, 988, 960, 960)}), MNQ, Settings()).trade
    assert short.side == -1 and short.reason == "target"
    assert (short.pnl, short.contracts, short.worst) == (long.pnl, long.contracts, long.worst)


def test_full_stop_loss_stays_inside_the_risk_budget():
    trade = simulate_day(make_day(LONG_BREAK | {30: (1012, 1012, 1000, 1000)}), MNQ, Settings()).trade
    assert trade.reason == "stop" and -250 <= trade.pnl < 0 and trade.worst == trade.pnl


def test_gap_through_stop_fills_at_the_worse_open():
    trade = simulate_day(make_day(LONG_BREAK | {30: (980, 985, 975, 980)}), MNQ, FREE).trade
    assert trade.exit == 980 and trade.pnl < -250


def test_stop_wins_when_one_bar_hits_both():
    trade = simulate_day(make_day(LONG_BREAK | {30: (1012, 1050, 995, 1040)}), MNQ, FREE).trade
    assert trade.reason == "stop"


def test_touching_the_target_is_not_a_fill():
    moves = LONG_BREAK | {30: (1012, 1036, 1012, 1012)}
    assert simulate_day(make_day(moves), MNQ, FREE).trade.reason == "end of day"
    moves[30] = (1012, 1037, 1012, 1012)
    assert simulate_day(make_day(moves), MNQ, FREE).trade.reason == "target"


@pytest.mark.parametrize("minutes", [390, 210])
def test_always_flat_five_minutes_before_the_close(minutes):
    trade = simulate_day(make_day(LONG_BREAK, minutes), MNQ, FREE).trade
    assert trade.reason == "end of day" and trade.exit_minute == minutes - 5


def test_entry_cutoff_counts_when_the_bar_completes():
    assert find_signal(make_day({88: (1000, 1012, 1000, 1012)}), FREE).minute == 88
    assert find_signal(make_day({89: (1000, 1012, 1000, 1012)}), FREE) is None


def test_no_lookahead_changing_the_future_never_changes_the_signal():
    for day in synthetic(40).days:
        signal = find_signal(day, FREE)
        if signal:
            cut = Day(day.date, day.symbol, tuple(b for b in day.bars if b.minute <= signal.minute), day.minutes)
            assert find_signal(cut, FREE) == signal


def test_more_slippage_never_helps_a_trade():
    for day in synthetic(150).days:
        per_contract = []
        for ticks in (0, 1, 2, 5):
            trade = simulate_day(day, MNQ, replace(FREE, slippage_ticks=ticks, risk_dollars=5000)).trade
            if trade:
                per_contract.append(trade.pnl / trade.contracts)
        assert per_contract == sorted(per_contract, reverse=True)


def test_random_prices_do_not_show_a_reliable_edge():
    stats = summarise(backtest(synthetic(600).days, MNQ, Settings()))
    assert stats.trades > 300 and stats.low < 0


def test_sizing_respects_budget_and_contract_limit():
    assert position_size(1012, 1000, MNQ, replace(FREE, risk_dollars=5)) == 0
    assert position_size(1012, 1000, MNQ, replace(FREE, risk_dollars=1e6)) == 50


def test_direction_filter_waits_for_the_allowed_side():
    day = make_day(SHORT_BREAK | {21: (988, 1015, 988, 1015)})
    assert find_signal(day, replace(FREE, direction="long")).minute == 21


def test_drawdown_and_streak():
    days = [make_day(LONG_BREAK | {30: move}) for move in
            ((1012, 1040, 1012, 1040), (1012, 1012, 1000, 1000), (1012, 1012, 1000, 1000))]
    results = backtest(days, MNQ, FREE)
    stats = summarise(results)
    assert stats.losing_streak == 2 and stats.drawdown == -2 * results[1].pnl


def test_day_presets_split_the_week_without_changing_any_trade():
    days, settings = synthetic(120).days, Settings()
    everyday = backtest(days, CONTRACTS["MNQ"], settings)
    mwf, tth = (backtest(days, CONTRACTS["MNQ"], replace(settings, days=name)) for name in ("mwf", "tth"))
    assert {r.date.weekday() for r in mwf if r.trade} == {0, 2, 4}
    assert {r.date.weekday() for r in tth if r.trade} == {1, 3}
    assert [a.trade or b.trade for a, b in zip(mwf, tth)] == [r.trade for r in everyday]
    with pytest.raises(ValueError):
        Settings(days="weekend")
