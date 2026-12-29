"""Compare several kinds of model, each at several levels of pickiness.

Models predict a trade's result after costs, in units of risk (R), not win or
lose: ORB profit comes from a few big winners, so a high win rate can still
lose money.

Every score comes from a model trained only on earlier days. The "auto picker"
then chooses a version using only results that were already known at the time.
Trying many versions always produces a lucky winner, so `luck_check` asks how
good the best one would look if none of them had any edge.
"""

import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from itertools import product
from typing import NamedTuple

import numpy as np
from sklearn.ensemble import BaggingRegressor, ExtraTreesRegressor, HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import RidgeCV
from sklearn.neighbors import KNeighborsRegressor
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR
from threadpoolctl import threadpool_limits

from orb.backtest import DayResult, simulate_signal
from orb.features import LOOKBACK, features
from orb.market import Contract
from orb.strategy import Settings, find_signals

# Fixed before looking at any result. Winners are held to the close throughout.
SETUPS = tuple({"range_minutes": r, "target_r": 10.0, "stop": s} for r, s in product((5, 15), ("midpoint", "opposite")))
KEEP = (1.0, 0.5, 0.25, 0.1)  # share of breakouts a version aims to take

_forest = dict(n_estimators=200, max_depth=4, min_samples_leaf=40, max_features=0.5, random_state=0)
LEARNERS = {
    "linear": lambda: make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(0, 5, 11))),
    "boosted trees": lambda: HistGradientBoostingRegressor(
        max_depth=2, learning_rate=0.03, max_iter=120, min_samples_leaf=40, l2_regularization=10, random_state=0),
    "random forest": lambda: RandomForestRegressor(**_forest),
    "extra trees": lambda: ExtraTreesRegressor(**_forest),
    "nearest neighbours": lambda: make_pipeline(StandardScaler(), KNeighborsRegressor(100)),
    "support vectors": lambda: make_pipeline(StandardScaler(), SVR(C=0.1, epsilon=0.1)),
    "neural network": lambda: make_pipeline(StandardScaler(), BaggingRegressor(
        MLPRegressor(hidden_layer_sizes=(8,), alpha=10.0, learning_rate_init=0.003, max_iter=60, early_stopping=True), 8, random_state=0)),
}
BLEND = "average of all"
FIRST_SCORE, FIRST_TRADE, STEP = 250, 500, 126
ENOUGH = 30  # trades needed before a version can be judged at all


class Candidate(NamedTuple):
    inputs: list[float]
    result: DayResult
    r: float  # profit after costs divided by the risk budget


class Version(NamedTuple):
    model: str
    keep: float
    settings: Settings


@dataclass(frozen=True)
class Comparison:
    first: int  # index of the first traded day
    versions: dict[Version, list[DayResult]]
    plain: dict[Settings, list[DayResult]]  # every first breakout taken, no model
    auto: list[DayResult]
    picks: list[Version]
    bars: dict[Version, float]  # score a breakout must beat after the last day


class Committee:
    """Averages several trained models and subtracts the bar, so above zero means trade."""

    def __init__(self, models, bar: float):
        self.models, self.bar = models, bar

    def predict(self, rows):
        return np.mean([m.predict(np.asarray(rows)) for m in self.models], axis=0) - self.bar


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


def _scores(job) -> np.ndarray:
    """Walk forward: each block is scored by a model fitted on earlier days only."""
    name, x, y, day = job
    out = np.full(len(y), np.nan)
    with threadpool_limits(1):
        for start in range(FIRST_SCORE, int(day.max()) + 1, STEP):
            past, block = day < start, (day >= start) & (day < start + STEP)
            if block.any():
                out[block] = LEARNERS[name]().fit(x[past], y[past]).predict(x[block])
    return out


def _bar(scores, day, start: int, keep: float) -> float:
    """The score needed from day `start`, set by the two years of scores before it."""
    recent = scores[(day >= max(FIRST_SCORE, start - 504)) & (day < start)]
    return max(0.0, float(np.quantile(recent, 1 - keep))) if keep < 1 else 0.0


def _select(days, table, scores, day, keep: float) -> list[DayResult]:
    """Trade the first breakout each day whose score beats the bar."""
    bar = {start: _bar(scores, day, start, keep) for start in range(FIRST_TRADE, len(days), STEP)}
    out, i = [], int(np.searchsorted(day, FIRST_TRADE))
    for d in range(FIRST_TRADE, len(days)):
        limit, taken = bar[FIRST_TRADE + (d - FIRST_TRADE) // STEP * STEP], None
        for candidate in table[d]:
            if taken is None and scores[i] > limit:
                taken = candidate.result
            i += 1
        out.append(taken or DayResult(days[d].date, None, "no trade"))
    return out


def quality(pnl) -> float:
    """Average daily profit against its noise. Above 2 is interesting for ONE test."""
    pnl = np.asarray(pnl, float)
    spread = pnl.std(ddof=1) if len(pnl) > 1 else 0.0
    return float(pnl.mean() / spread * np.sqrt(len(pnl))) if spread else 0.0


def best_version(results: dict[Version, list[DayResult]]) -> Version:
    judged = [v for v, r in results.items() if sum(x.trade is not None for x in r) >= ENOUGH]
    return max(judged or results, key=lambda v: quality([x.pnl for x in results[v]]))


def _table(job):
    return candidates(*job)


def compare(days, contract: Contract, base: Settings, *, setups=SETUPS, learners=tuple(LEARNERS), workers=None) -> Comparison:
    if len(days) < FIRST_TRADE + STEP:
        raise ValueError(f"the comparison needs at least {FIRST_TRADE + STEP} trading days")
    settings = [replace(base, **s) for s in setups]
    workers = workers or min(8, max(1, (os.cpu_count() or 2) - 2))
    with ProcessPoolExecutor(workers) as pool:
        tables = list(pool.map(_table, [(days, contract, s) for s in settings]))
        jobs, index = [], []
        for table in tables:
            rows = [(d, c) for d, found in enumerate(table) for c in found]
            x, y = np.array([c.inputs for _, c in rows]), np.array([c.r for _, c in rows])
            index.append(np.array([d for d, _ in rows]))
            jobs += [(name, x, y, index[-1]) for name in learners]
        scored = list(pool.map(_scores, jobs))
    versions, plain, bars = {}, {}, {}
    for k, (s, table, day) in enumerate(zip(settings, tables, index)):
        mine = dict(zip(learners, scored[k * len(learners):]))
        if len(learners) > 1:
            mine[BLEND] = np.mean(list(mine.values()), axis=0)
        for (name, values), keep in product(mine.items(), KEEP):
            versions[Version(name, keep, s)] = _select(days, table, values, day, keep)
            bars[Version(name, keep, s)] = _bar(values, day, len(days), keep)
        plain[s] = [found[0].result if found else DayResult(days[d].date, None, "no breakout")
                    for d, found in enumerate(table)][FIRST_TRADE:]
    # The first year of trades only teaches the picker, so its record starts later.
    auto, picks = [], []
    for start in range(2 * STEP, len(days) - FIRST_TRADE, STEP):
        best = best_version({v: r[:start] for v, r in versions.items()})
        picks.append(best)
        auto += versions[best][start:start + STEP]
    first = FIRST_TRADE + 2 * STEP
    return Comparison(first, {v: r[2 * STEP:] for v, r in versions.items()},
                      {s: r[2 * STEP:] for s, r in plain.items()}, auto, picks, bars)


def train_version(days, contract: Contract, version: Version, bar: float) -> Committee:
    """Fit one version on every day given, ready for paper trading."""
    rows = [c for found in candidates(days, contract, version.settings) for c in found]
    x, y = np.array([c.inputs for c in rows]), np.array([c.r for c in rows])
    names = tuple(LEARNERS) if version.model == BLEND else (version.model,)
    return Committee([LEARNERS[n]().fit(x, y) for n in names], bar)


def luck_check(results: list[list[DayResult]], draws: int = 2000, block: int = 10, seed: int = 0) -> float:
    """White's Reality Check, on noise-adjusted profit.

    Removes every version's average profit, reshuffles history in ten-day
    blocks, and returns how often the best version still looks as good as the
    real best. Below 5% would be unusual luck.
    """
    pnl = np.array([[r.pnl for r in version] for version in results]).T
    spread = pnl.std(axis=0, ddof=1)
    pnl, spread = pnl[:, spread > 0], spread[spread > 0]
    n, rng = len(pnl), np.random.default_rng(seed)
    best = (pnl.mean(axis=0) / spread).max()
    flat, wins = (pnl - pnl.mean(axis=0)) / spread, 0
    for _ in range(draws):
        starts = rng.integers(0, n, -(-n // block))
        rows = ((starts[:, None] + np.arange(block)) % n).ravel()[:n]
        wins += flat[rows].mean(axis=0).max() >= best
    return (wins + 1) / (draws + 1)


def random_picks(chosen: list[DayResult], everything: list[DayResult], draws: int = 5000, seed: int = 0) -> float:
    """How often random days, with the same number of trades, earn at least as much."""
    pool = np.array([r.pnl for r in everything if r.trade])
    count, target = min(len(pool), sum(r.trade is not None for r in chosen)), sum(r.pnl for r in chosen)
    rng = np.random.default_rng(seed)
    wins = sum(rng.choice(pool, count, replace=False).sum() >= target for _ in range(draws))
    return (wins + 1) / (draws + 1)
