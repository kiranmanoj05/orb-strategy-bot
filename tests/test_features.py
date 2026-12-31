from dataclasses import replace

from orb.data import synthetic
from orb.features import LOOKBACK, NAMES, features
from orb.strategy import Settings, find_signals

BASE = Settings()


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
