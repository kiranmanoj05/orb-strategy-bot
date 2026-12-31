"""A model that decides whether to take each breakout, and on which side.

It predicts the trade's result after costs, in units of risk (R), and trades
only when that is above zero. Predicting R instead of win/lose matters: ORB
profit comes from a few big winners, so a high win rate can still lose money.
"""

from collections import Counter
from dataclasses import dataclass, replace
from itertools import product

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from orb.backtest import DayResult, simulate_signal
from orb.features import LOOKBACK, features
from orb.market import Contract, Day
from orb.strategy import Settings, find_signals

# Small on purpose: every extra combination is another chance to get lucky.
# A 10R target almost never fills, so it means "hold until the close".
GRID = tuple({"range_minutes": r, "target_r": t, "stop": s}
             for r, t, s in product((5, 15, 30), (2.0, 10.0), ("midpoint", "opposite")))

MODELS = {
    "linear": lambda: make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(0, 5, 11))),
    "boosted trees": lambda: HistGradientBoostingRegressor(
        max_depth=2, learning_rate=0.03, max_iter=120, min_samples_leaf=40, l2_regularization=10, random_state=0),
}


@dataclass(frozen=True)
class Candidate:
    inputs: list[float]
    result: DayResult
    r: float  # profit after costs divided by the risk budget


@dataclass(frozen=True)
class Choice:
    settings: Settings
    model_name: str | None  # None means no model: take the first breakout


def candidates(days, contract: Contract, settings: Settings) -> list[list[Candidate]]:
    """Every breakout for every day, with what was known and what then happened."""
    out = []
    for i, day in enumerate(days):
        found = []
        if i >= LOOKBACK:
            for signal in find_signals(day, settings):
                result = simulate_signal(day, signal, contract, settings)
                if result.trade:
                    found.append(Candidate(features(day, days[i - LOOKBACK:i], signal, settings), result,
                                           result.pnl / settings.risk_dollars))
        out.append(found)
    return out


def train(model_name: str, table: list[list[Candidate]]):
    rows = [c for day in table for c in day]
    if len(rows) < 100:
        raise ValueError("not enough breakouts to train a model")
    return MODELS[model_name]().fit(np.array([c.inputs for c in rows]), np.array([c.r for c in rows]))


def trade(days, table, model) -> list[DayResult]:
    """One trade a day at most: the first breakout the model expects to pay."""
    rows = [c.inputs for day in table for c in day]
    scores = iter(model.predict(np.array(rows)) if model is not None and rows else [1.0] * len(rows))
    out = []
    for day, found in zip(days, table, strict=True):
        # Score every candidate before choosing, so the iterator stays in step.
        scored = [(next(scores), c) for c in found]
        out.append(next((c.result for score, c in scored if score > 0), DayResult(day.date, None, "no trade")))
    return out


@dataclass(frozen=True)
class WalkForward:
    first_test_day: int
    fixed: list[DayResult]  # the standard rule, never tuned
    tuned: list[DayResult]  # settings picked from the past, no model
    model: list[DayResult]  # settings and model picked from the past
    choices: list[Choice]

    def after(self, day_index: int) -> "WalkForward":
        cut = max(0, day_index - self.first_test_day)
        return replace(self, first_test_day=self.first_test_day + cut, fixed=self.fixed[cut:],
                       tuned=self.tuned[cut:], model=self.model[cut:])

    def before(self, day_index: int) -> "WalkForward":
        keep = max(0, day_index - self.first_test_day)
        return replace(self, fixed=self.fixed[:keep], tuned=self.tuned[:keep], model=self.model[:keep])


def build_tables(days, contract: Contract, base: Settings, grid=GRID) -> dict[Settings, list[list[Candidate]]]:
    return {s: candidates(days, contract, s) for s in (replace(base, **g) for g in grid)}


def choose(days, tables, end: int) -> tuple[Choice, Choice]:
    """Pick settings using only days before `end`.

    Each option trains on the older three quarters and is scored on the newer
    quarter. Returns the best option without a model and the best with one.
    """
    split = LOOKBACK + (end - LOOKBACK) * 3 // 4
    plain, learned = [], []
    for settings, table in tables.items():
        score = lambda model: sum(r.pnl for r in trade(days[split:end], table[split:end], model))
        plain.append((score(None), Choice(settings, None)))
        for name in MODELS:
            learned.append((score(train(name, table[:split])), Choice(settings, name)))
    best = lambda options: max(options, key=lambda option: option[0])[1]
    return best(plain), best(learned)


def walk_forward(days, contract: Contract, base: Settings, *, tables=None, first: int = 500, step: int = 126) -> WalkForward:
    """Repeat: learn from the past, trade the next six months, move on.

    Every reported trade comes from days the model had not seen. Trades close
    the same day, so no result leaks across the boundary.
    """
    if len(days) < first + 20:
        raise ValueError(f"the model needs at least {first + 20} trading days, about two years")
    tables = tables or build_tables(days, contract, base)
    standard = tables.get(base) or candidates(days, contract, base)
    fixed, tuned, learned, choices = [], [], [], []
    for start in range(first, len(days), step):
        end = min(start + step, len(days))
        plain, smart = choose(days, tables, start)
        model = train(smart.model_name, tables[smart.settings][:start])
        block = days[start:end]
        fixed += trade(block, standard[start:end], None)
        tuned += trade(block, tables[plain.settings][start:end], None)
        learned += trade(block, tables[smart.settings][start:end], model)
        choices.append(smart)
    return WalkForward(first, fixed, tuned, learned, choices)


def daily_edge(model: list[DayResult], other: list[DayResult]) -> tuple[float, float, float]:
    """Average extra dollars a day against another method, with a rough 95% range."""
    gap = np.array([a.pnl - b.pnl for a, b in zip(model, other, strict=True)])
    margin = 1.96 * gap.std(ddof=1) / np.sqrt(len(gap))
    return gap.mean(), gap.mean() - margin, gap.mean() + margin


def describe(choices: list[Choice]) -> list[str]:
    counted = Counter(choices)
    return [f"{n}x {c.model_name}, {c.settings.range_minutes} min range, {c.settings.target_r:g}R target, {c.settings.stop} stop"
            for c, n in counted.most_common(4)]
