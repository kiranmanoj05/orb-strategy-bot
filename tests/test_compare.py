import xml.etree.ElementTree as ET
from datetime import date, timedelta

import numpy as np
import pytest

from orb.backtest import DayResult, Trade
from orb.charts import monthly
from orb.cli import main
from orb.compare import (ENOUGH, FIRST_TRADE, KEEP, Version, _select, best_version, candidates, compare,
                         luck_check, random_picks, train_version)
from orb.data import synthetic
from orb.market import CONTRACTS, Bar, Day
from orb.strategy import Settings

MNQ, BASE = CONTRACTS["MNQ"], Settings()
# The planted pattern combines two inputs, which trees can learn and a linear model cannot.
OPTIONS = dict(setups=({"target_r": 10.0},), learners=("linear", "boosted trees"), workers=2)


def results(pnls, start=date(2024, 1, 1)):
    return [DayResult(start + timedelta(i), Trade(1, 1, 0, 1, 1, 1, "x", float(p), 0.0) if p is not None else None, "x")
            for i, p in enumerate(pnls)]


@pytest.fixture(scope="module")
def planted():
    days = synthetic(1000, 3, planted_edge=True).days
    return days, compare(days, MNQ, BASE, **OPTIONS)


def test_picky_versions_trade_less_and_find_a_planted_edge(planted):
    _, found = planted
    average = {}
    for keep in KEEP:
        traded = [r.pnl for r in found.versions[Version("boosted trees", keep, next(iter(found.plain)))] if r.trade]
        average[keep] = (np.mean(traded), len(traded))
    assert average[0.1][1] < average[0.25][1] < average[1.0][1]
    assert average[0.25][0] > np.mean([r.pnl for r in next(iter(found.plain.values())) if r.trade])
    assert luck_check(list(found.versions.values()), 300) < 0.05


def test_later_days_never_change_earlier_trades_or_picks(planted):
    days, found = planted
    cut = found.first + 126
    ruined = tuple(Day(d.date, d.symbol, tuple(Bar(b.minute, 200_000 - b.open, 200_000 - b.low, 200_000 - b.high,
                                                   200_000 - b.close, b.volume) for b in d.bars), d.minutes)
                   if i >= cut else d for i, d in enumerate(days))
    again = compare(ruined, MNQ, BASE, **OPTIONS)
    assert all(again.versions[v][:126] == found.versions[v][:126] for v in found.versions)
    assert again.auto[:126] == found.auto[:126] and again.picks[:2] == found.picks[:2]
    assert again.auto[126:] != found.auto[126:]


def test_saved_version_agrees_with_its_parts(planted):
    days, found = planted
    settings = next(iter(found.plain))
    model = train_version(days, MNQ, Version("linear", 0.1, settings), 0.5)
    row = [[1.0] * 12]
    assert model.predict(row)[0] == pytest.approx(model.models[0].predict(np.array(row))[0] - 0.5)


def test_version_with_a_handful_of_lucky_trades_is_not_picked():
    lucky, steady = Version("a", 1.0, BASE), Version("b", 1.0, BASE)
    few = [100, 101, 99] + [None] * 97
    many = [30, -20] * 50
    assert ENOUGH > 3 and best_version({lucky: results(few), steady: results(many)}) == steady


def test_luck_check_is_not_fooled_by_many_useless_versions():
    rng = np.random.default_rng(1)
    noise = rng.normal(0, 100, (60, 500))
    assert luck_check([results(row) for row in noise], 300) > 0.05
    noise[0] += 30
    assert luck_check([results(row) for row in noise], 300) < 0.05


def test_random_picks_and_months():
    everything = results([10, -10] * 50)
    assert random_picks(results([10] * 50 + [None] * 50), everything, 500) < 0.01
    assert random_picks(results([10, -10] * 25 + [None] * 50), everything, 500) > 0.3
    assert monthly(results([1] * 32)) == {(2024, 1): 31.0, (2024, 2): 1.0}


def test_compare_command_writes_a_chart_and_a_model(tmp_path, monkeypatch, capsys):
    import orb.cli as cli
    days = synthetic(1100, 5).days
    monkeypatch.setattr(cli, "load_csv", lambda *_: type("D", (), {"days": days, "label": "test"})())
    monkeypatch.setattr(cli, "compare", lambda d, c, s: compare(d, c, s, **OPTIONS))
    chart, model = tmp_path / "c.svg", tmp_path / "m.joblib"
    assert main(["compare", "x.csv", "--later", "--output", str(chart), "--save", str(model)]) == 0
    assert "Later, best version" in capsys.readouterr().out
    ET.parse(chart)
    assert cli.load_plan(model, "MNQ")["plan"].model is not None


def test_model_can_skip_the_first_breakout_and_take_the_second():
    days = synthetic(700, 5).days
    table = candidates(days, MNQ, BASE)
    rows = [(d, c) for d, found in enumerate(table) for c in found]
    shorts_only = np.array([-c.inputs[0] for _, c in rows])
    taken = _select(days, table, shorts_only, np.array([d for d, _ in rows]), 1.0)
    assert len(taken) == len(days) - FIRST_TRADE  # never more than one result a day
    assert {r.trade.side for r in taken if r.trade} == {-1}
    assert any(r.trade and found[0].inputs[0] == 1 for r, found in zip(taken, table[FIRST_TRADE:]))


def test_needs_enough_history():
    with pytest.raises(ValueError, match="trading days"):
        compare(synthetic(100).days, MNQ, BASE)
