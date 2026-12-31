"""Writes the numbers behind the results dashboard in `docs/`.

Only the bot's own trades and scores are written, never market prices.
"""

import json
from dataclasses import replace
from itertools import accumulate
from pathlib import Path

from orb.backtest import DayResult, only, summarise
from orb.challenge import run_challenges
from orb.charts import monthly
from orb.compare import BLEND, KEEP, Version, best_version, compare, luck_check, random_picks
from orb.market import Contract
from orb.strategy import DAYS, Settings

SLIPPAGE = (1, 2, 3)  # cents a share on QQQ
TARGETS = (1.0, 2.0, 3.0, 5.0, 10.0)  # profit target as a multiple of the risk
EVERY = 6  # days between points on the model curves


def _stats(results: list[DayResult]) -> dict:
    s, report, months = summarise(results), run_challenges(results), monthly(results).values()
    return {"net": round(s.net), "trades": s.trades, "days": s.days, "average": round(s.expectancy, 2),
            "low": round(s.low, 2), "high": round(s.high, 2), "winRate": round(s.win_rate, 4), "drop": round(s.drawdown),
            "monthsUp": sum(m > 0 for m in months), "months": len(months), "passRate": report.pass_rate}


def _pair(results: list[DayResult], cut: int) -> dict:
    return {"early": _stats(results[:cut]), "later": _stats(results[cut:])}


def build(days, split: int, contract: Contract, base: Settings, **options) -> dict:
    """Choose a version on the days before `split`, then describe it on every day."""
    found = compare(days, contract, replace(base, slippage_ticks=SLIPPAGE[0]), **options)
    cut = split - found.first
    early = {v: r[:cut] for v, r in found.versions.items()}
    best = best_version(early)
    chosen, everything = found.versions[best], found.plain[best.settings]

    models = {}
    for name in dict.fromkeys(v.model for v in found.versions):
        models[name] = []
        for keep in KEEP:
            traded = [[r.pnl for v, rs in found.versions.items() if v[:2] == (name, keep) for r in rs[part] if r.trade]
                      for part in (slice(None, cut), slice(cut, None))]
            models[name].append({"keep": keep, **{
                part: {"average": round(sum(p) / len(p), 2) if p else 0, "trades": round(len(p) / len(found.plain))}
                for part, p in zip(("early", "later"), traded)}})

    # Each model's running total under the chosen settings, thinned out for drawing.
    curves = {}
    for name in models:
        total = list(accumulate(r.pnl for r in found.versions[Version(name, best.keep, best.settings)]))
        curves[name] = [round(v) for v in [0, *total[EVERY - 1:-1:EVERY], total[-1]]]

    costs = []
    for ticks in SLIPPAGE:  # the same version throughout, retrained on the dearer trades
        settings = replace(best.settings, slippage_ticks=ticks)
        again = found if ticks == SLIPPAGE[0] else compare(
            days, contract, replace(base, slippage_ticks=ticks),
            **{**options, "setups": ({"range_minutes": settings.range_minutes, "target_r": settings.target_r, "stop": settings.stop},)})
        result = again.versions[Version(best.model, best.keep, settings)]
        costs.append({"cents": ticks, "early": round(sum(r.pnl for r in result[:cut])), "later": round(sum(r.pnl for r in result[cut:]))})

    # Shown for comparison only: the target was fixed before any of these were run.
    setup = {"range_minutes": best.settings.range_minutes, "stop": best.settings.stop}
    others = compare(days, contract, replace(base, slippage_ticks=SLIPPAGE[0]),
                     **{**options, "setups": tuple({**setup, "target_r": t} for t in TARGETS if t != best.settings.target_r)})
    targets = []
    for t in TARGETS:
        source = found if t == best.settings.target_r else others
        result = source.versions[Version(best.model, best.keep, replace(best.settings, target_r=t))]
        targets.append({"target": t, "used": source is found, "days": {name: _pair(only(result, name), cut) for name in DAYS}})

    return {
        "symbol": contract.root, "risk": base.risk_dollars, "cut": cut, "versions": len(found.versions),
        "best": {"model": best.model, "keep": best.keep, "range": best.settings.range_minutes, "stop": best.settings.stop, "blend": best.model == BLEND},
        "dates": [r.date.isoformat() for r in chosen],
        "chosen": [round(r.pnl, 2) for r in chosen], "worst": [round(r.worst, 2) for r in chosen],
        "everything": [round(r.pnl, 2) for r in everything],
        "trades": [[i, r.trade.side] for i, r in enumerate(chosen) if r.trade],
        "days": {name: _pair(only(chosen, name), cut) for name in DAYS},
        "stats": {"chosen": _pair(chosen, cut), "everything": _pair(everything, cut)},
        "curves": curves, "models": models, "costs": costs, "targets": targets,
        "luck": round(luck_check(list(early.values())), 4), "random": round(random_picks(chosen[cut:], everything[cut:]), 4),
    }


def write(path: Path, content: dict) -> None:
    """A script rather than plain JSON, so the page also opens straight from disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"window.ORB = {json.dumps(content, separators=(',', ':'))};\n")
