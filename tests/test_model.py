from dataclasses import replace

import pytest

from orb.backtest import summarise
from orb.data import synthetic
from orb.features import LOOKBACK, NAMES, features
from orb.market import CONTRACTS, Bar, Day
from orb.model import build_tables, daily_edge, trade, walk_forward
from orb.strategy import Settings, find_signals

MNQ, BASE = CONTRACTS["MNQ"], Settings()
GRID = ({"target_r": 10.0},)


def run(planted, count=460, seed=3):
    days = synthetic(count, seed, planted_edge=planted).days
    tables = build_tables(days, MNQ, BASE, GRID)
    return days, tables, walk_forward(days, MNQ, BASE, tables=tables, first=300, step=80)


@pytest.fixture(scope="module")
def planted():
    return run(True, count=900)


def test_model_finds_a_planted_edge_that_the_rules_miss(planted):
    walk = planted[2]
    assert summarise(walk.model).low > 0
    assert daily_edge(walk.model, walk.tuned)[1] > 0


def test_model_finds_nothing_reliable_in_random_prices():
    assert summarise(run(False)[2].model).low < 0


def test_later_days_never_change_earlier_decisions(planted):
    days, _, walk = planted
    # Turn everything after day 380 upside down; days 300-379 must not move.
    ruined = tuple(Day(d.date, d.symbol, tuple(Bar(b.minute, 200_000 - b.open, 200_000 - b.low, 200_000 - b.high,
                                                   200_000 - b.close, b.volume) for b in d.bars), d.minutes)
                   if i >= 380 else d for i, d in enumerate(days))
    again = walk_forward(ruined, MNQ, BASE, tables=build_tables(ruined, MNQ, BASE, GRID), first=300, step=80)
    assert again.model[:80] == walk.model[:80] and again.tuned[:80] == walk.tuned[:80]
    assert again.model[80:] != walk.model[80:]


def test_features_ignore_bars_after_the_signal():
    days = synthetic(60).days
    checked = 0
    for i in range(LOOKBACK, 60):
        for signal in find_signals(days[i], BASE):
            cut = replace(days[i], bars=tuple(b for b in days[i].bars if b.minute <= signal.minute))
            full = features(days[i], list(days[:i]), signal, BASE)
            assert full == features(cut, list(days[:i]), signal, BASE) and len(full) == len(NAMES)
            checked += 1
    assert checked > 20


def test_contract_change_is_not_mistaken_for_a_gap():
    days = list(synthetic(30).days)
    signal = find_signals(days[25], BASE)[0]
    changed = replace(days[25], symbol="NEXT")
    assert features(changed, days[:25], signal, BASE)[NAMES.index("gap")] == 0


def test_at_most_one_trade_a_day_and_it_can_skip_the_first(planted):
    days, tables, _ = planted
    table = next(iter(tables.values()))

    class ShortsOnly:
        def predict(self, rows):
            return -rows[:, 0]

    results = trade(days, table, ShortsOnly())
    assert len(results) == len(days)
    assert {r.trade.side for r in results if r.trade} == {-1}
    assert any(r.trade and found[0].inputs[0] == 1 for r, found in zip(results, table))


def test_needs_enough_history():
    with pytest.raises(ValueError, match="trading days"):
        walk_forward(synthetic(100).days, MNQ, BASE)
