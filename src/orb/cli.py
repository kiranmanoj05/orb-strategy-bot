"""Command line: `orb demo`, `orb fetch QQQ`, `orb test FILE`, `orb ml FILE`, `orb compare FILE`, `orb paper QQQ`."""

import argparse
from dataclasses import replace
from datetime import date
from pathlib import Path

from orb.alpaca import Alpaca, download
from orb.backtest import backtest, summarise
from orb.charts import monthly, render_comparison
from orb.challenge import run_challenges
from orb.compare import KEEP, best_version, compare, luck_check, random_picks, train_version
from orb.data import Dataset, load_csv, synthetic
from orb.market import CONTRACTS
from orb.model import build_tables, choose, daily_edge, describe, train, walk_forward
from orb.paper import PaperDay, Plan, load_plan, logger, run, save_plan
from orb.report import money, render, verdict
from orb.strategy import Settings

HOLDOUT_SHARE = 0.2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="orb", description="Test an opening range breakout bot against prop firm challenge rules.")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="run on invented random prices, no data needed")
    fetch = commands.add_parser("fetch", help="download real one-minute prices from Alpaca")
    fetch.add_argument("symbol", choices=[c.root for c in CONTRACTS.values() if c.is_stock])
    fetch.add_argument("--start", type=date.fromisoformat, default=date(2016, 1, 4))
    fetch.add_argument("--end", type=date.fromisoformat, help="last day to include (default: yesterday)")
    fetch.add_argument("--output", type=Path, help="default: data/SYMBOL.csv.gz")
    test = commands.add_parser("test", help="run on real one-minute data")
    test.add_argument("csv", type=Path, help="CSV from `orb fetch`, or Databento ohlcv-1m")
    test.add_argument("--final", action="store_true",
                      help="score the held-back recent months; do this once, when your settings are fixed")
    ml = commands.add_parser("ml", help="train the model and compare it with the fixed rule on unseen days")
    ml.add_argument("csv", type=Path, nargs="?", help="CSV from `orb fetch`; leave out with --demo")
    ml.add_argument("--demo", choices=("edge", "random"), help="invented prices with, or without, something to learn")
    ml.add_argument("--final", action="store_true", help="score only the held-back recent days; do this once")
    ml.add_argument("--contract", choices=CONTRACTS, default="MNQ")
    ml.add_argument("--risk", type=float, default=Settings().risk_dollars, help="dollars risked per trade")
    ml.add_argument("--output", type=Path, default=Path("results/ml-results.svg"))
    ml.add_argument("--save", type=Path, help="also train on every day used and save the model for `orb paper`")
    many = commands.add_parser("compare", help="compare eight kinds of model at four levels of pickiness")
    many.add_argument("csv", type=Path, help="CSV from `orb fetch`, or Databento ohlcv-1m")
    many.add_argument("--contract", choices=CONTRACTS, default="MNQ")
    many.add_argument("--risk", type=float, default=Settings().risk_dollars, help="dollars risked per trade")
    many.add_argument("--slippage", type=int, default=Settings().slippage_ticks, help="ticks per market order")
    many.add_argument("--later", action="store_true", help="also score the most recent 20%% of days, which never affect the choice")
    many.add_argument("--save", type=Path, help="train the best version on every day used and save it for `orb paper`")
    many.add_argument("--output", type=Path, default=Path("results/comparison.svg"))
    paper = commands.add_parser("paper", help="trade today on your Alpaca paper account (fake money)")
    paper.add_argument("symbol", choices=[c.root for c in CONTRACTS.values() if c.is_stock])
    paper.add_argument("--model", type=Path, help="model saved by `orb ml --save`; without it the fixed rule is used")
    paper.add_argument("--risk", type=float, default=Settings().risk_dollars, help="dollars risked per trade (ignored with --model)")
    paper.add_argument("--dry-run", action="store_true", help="watch the market but send no orders")
    defaults = Settings()
    for command in (demo, test):
        command.add_argument("--contract", choices=CONTRACTS, default="MNQ")
        command.add_argument("--range", type=int, choices=(5, 15, 30), default=defaults.range_minutes)
        command.add_argument("--target", type=float, default=defaults.target_r, help="profit target as a multiple of risk")
        command.add_argument("--stop", choices=("midpoint", "opposite"), default=defaults.stop)
        command.add_argument("--direction", choices=("both", "long", "short"), default=defaults.direction)
        command.add_argument("--risk", type=float, default=defaults.risk_dollars, help="dollars risked per trade")
        command.add_argument("--fee", type=float, help="dollars per contract or share, per side")
        command.add_argument("--slippage", type=int, default=defaults.slippage_ticks, help="ticks per market order (1 tick is 1 cent on QQQ/SPY)")
        command.add_argument("--output", type=Path, default=Path("results/results.svg"))
    return parser


def _run(args) -> None:
    contract = CONTRACTS[args.contract]
    settings = Settings(range_minutes=args.range, target_r=args.target, stop=args.stop, direction=args.direction,
                        risk_dollars=args.risk, fee_per_side=contract.fee if args.fee is None else args.fee, slippage_ticks=args.slippage)
    if args.output.suffix != ".svg":
        raise ValueError("--output must end in .svg")
    data: Dataset = synthetic() if args.command == "demo" else load_csv(args.csv, contract)
    days, part = data.days, "trading days"
    if not data.synthetic:
        split = int(len(days) * (1 - HOLDOUT_SHARE))
        if split < 1:
            raise ValueError("not enough days to hold any back")
        days, part = (days[split:], "held-back days") if args.final else (days[:split], "development days")

    results = backtest(days, contract, settings)
    stats = summarise(results)
    stressed = summarise(backtest(days, contract, replace(
        settings, fee_per_side=settings.fee_per_side * 2, slippage_ticks=settings.slippage_ticks * 2)))
    report = run_challenges(results)
    counts, rate = report.counts, report.pass_rate

    print(f"\n  {contract.root} opening range breakout: {data.label}")
    if data.synthetic:
        print("  DEMO: prices are invented coin flips, so no strategy can have an edge here.")
    print(f"  {days[0].date} to {days[-1].date}, {len(days)} {part}, {len(data.skipped)} skipped")
    for day, reason in data.skipped[:5]:
        print(f"    skipped {day}: {reason}")
    if len(data.skipped) > 5:
        print(f"    ...and {len(data.skipped) - 5} more")
    print(f"""
  {report.rules.name} challenge
    Pass rate        {'n/a' if rate is None else f'{rate:.0%}'} of finished attempts
    Passed / failed  {counts['passed']} / {counts['failed']} ({counts['unfinished']} unfinished)

  Strategy, after costs
    Net profit       {money(stats.net)} from {stats.trades} trades
    Average trade    {money(stats.expectancy, 2)} (95% range {money(stats.low, 2)} to {money(stats.high, 2)})
    Win rate         {stats.win_rate:.0%}
    Worst drop       {money(stats.drawdown)}
    Losing streak    {stats.losing_streak}
    If costs double  {money(stressed.net)}

  Verdict: {verdict(stats, stressed)}""")
    if not data.synthetic and not args.final:
        print("  The most recent 20% of days are held back. Use --final once your settings are fixed.")
    subtitle = f"{contract.root}  |  {days[0].date} to {days[-1].date}  |  {len(days)} {part}"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render("Opening range breakout bot", subtitle, results, stats, stressed, report, data.synthetic))
    print(f"\n  Results sheet: {args.output}\n")


def _run_ml(args) -> None:
    if bool(args.csv) == bool(args.demo):
        raise ValueError("give either a CSV file or --demo")
    if args.output.suffix != ".svg":
        raise ValueError("--output must end in .svg")
    contract = CONTRACTS[args.contract]
    data = load_csv(args.csv, contract) if args.csv else synthetic(900, planted_edge=args.demo == "edge")
    base = Settings(risk_dollars=args.risk, fee_per_side=contract.fee)
    split = int(len(data.days) * (1 - HOLDOUT_SHARE))
    # Held-back days are not even loaded into the model until --final.
    days = data.days if args.final else data.days[:split]
    print(f"\n  Training on {contract.root}: {data.label}. This can take a few minutes on ten years of data.", flush=True)
    tables = build_tables(days, contract, base)
    walk = walk_forward(days, contract, base, tables=tables)
    if args.final:
        walk = walk.after(split)
    rows = (("Fixed rule", walk.fixed), ("Tuned, no model", walk.tuned), ("Model", walk.model))
    print(f"  Unseen days: {walk.model[0].date} to {walk.model[-1].date} ({len(walk.model)} days)\n")
    print(f"  {'':17}{'Net profit':>12}{'Trades':>8}{'Average':>10}{'Worst drop':>12}{'Challenge':>11}")
    for name, results in rows:
        s, rate = summarise(results), run_challenges(results).pass_rate
        print(f"  {name:17}{money(s.net):>12}{s.trades:>8}{money(s.expectancy, 2):>10}{money(s.drawdown):>12}"
              f"{'n/a' if rate is None else f'{rate:.0%}':>11}")
    stats = summarise(walk.model)
    print()
    lows = []
    for name, other in rows[:2]:
        gain, low, high = daily_edge(walk.model, other)
        lows.append(low)
        print(f"  Model against {name.lower() + ':':18}{money(gain, 2)} a day (95% range {money(low, 2)} to {money(high, 2)})")
    print("  Settings the model chose:")
    for line in describe(walk.choices):
        print(f"    {line}")
    if stats.trades < 100:
        answer = "Not enough trades to judge"
    elif stats.low <= 0:
        answer = "The model has no proven edge. Don't trade it."
    elif min(lows) <= 0:
        answer = "Profitable here, but not clearly better than simple rules"
    else:
        answer = "The model beat the simple rules on unseen days"
    print(f"\n  Verdict: {answer}")
    if data.synthetic:
        print("  These prices are invented. This only checks that the software works.")
    if args.save:
        final = choose(days, tables, len(days))[1]
        save_plan(args.save, Plan(final.settings, train(final.model_name, tables[final.settings])),
                  contract.root, days[-1].date, answer)
        print(f"  Saved model: {args.save}")
    subtitle = f"{contract.root}  |  {walk.model[0].date} to {walk.model[-1].date}  |  {len(walk.model)} unseen days"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render("ORB bot with trained model", subtitle, walk.model, stats, None,
                                  run_challenges(walk.model), data.synthetic, answer))
    print(f"\n  Results sheet: {args.output}\n")


def _run_compare(args) -> None:
    if args.output.suffix != ".svg":
        raise ValueError("--output must end in .svg")
    contract = CONTRACTS[args.contract]
    data = load_csv(args.csv, contract)
    split = int(len(data.days) * (1 - HOLDOUT_SHARE))
    days = data.days if args.later else data.days[:split]
    print(f"\n  Comparing models on {contract.root}: {data.label}. This takes about a minute.", flush=True)
    found = compare(days, contract, Settings(risk_dollars=args.risk, fee_per_side=contract.fee, slippage_ticks=args.slippage))
    cut = split - found.first
    early = {v: r[:cut] for v, r in found.versions.items()}
    best = best_version(early)  # chosen without looking at later days
    luck = luck_check(list(early.values()))
    table = {}
    print(f"  Development days: {early[best][0].date} to {early[best][-1].date}. {len(early)} versions tried.\n")
    print(f"  Average trade (trades){'':4}" + "".join(f"{'any profit' if k == 1 else f'best {k:.0%}':>16}" for k in KEEP))
    for name in dict.fromkeys(v.model for v in early):
        for keep in KEEP:
            traded = [r.pnl for v, rs in early.items() if v.model == name and v.keep == keep for r in rs if r.trade]
            table[name, keep] = (sum(traded) / len(traded) if traded else 0.0, len(traded) / len(found.plain))
        print(f"  {name:26}" + "".join(f"{f'{money(a)} ({n:.0f})':>16}" for a, n in (table[name, k] for k in KEEP)))
    s = best.settings
    picky = "any trade it expects to profit" if best.keep == 1 else f"best {best.keep:.0%} of breakouts"
    print(f"\n  Best on development days: {best.model}, {picky}, {s.range_minutes} min range, {s.stop} stop, held to the close")
    print(f"  Chance that the best of {len(early)} useless versions looks this good: {luck:.1%}\n")
    print(f"  {'':34}{'Net profit':>11}{'Trades':>8}{'Average':>10}{'Worst drop':>12}{'Months up':>11}{'Challenge':>11}")
    parts = [("Development", slice(None, cut))] + ([("Later", slice(cut, None))] if args.later else [])
    for part, piece in parts:
        for name, results in (("best version", found.versions[best]), ("every breakout", found.plain[s]), ("auto picker", found.auto)):
            r = results[piece]
            t, rate, months = summarise(r), run_challenges(r).pass_rate, monthly(r).values()
            print(f"  {part + ', ' + name:34}{money(t.net):>11}{t.trades:>8}{money(t.expectancy, 2):>10}{money(t.drawdown):>12}"
                  f"{f'{sum(m > 0 for m in months)}/{len(months)}':>11}{'n/a' if rate is None else f'{rate:.0%}':>11}")
    if args.later:
        late, plain = found.versions[best][cut:], found.plain[s][cut:]
        t, chance = summarise(late), random_picks(late, plain)
        print(f"\n  Later average trade: 95% range {money(t.low, 2)} to {money(t.high, 2)}")
        print(f"  Chance that random picks from the same breakouts do as well: {chance:.1%}")
        good = t.low > 0 and chance < 0.05
        answer = "Held up on later days" if good else "Not proven on later days. Don't trade real money on it."
    else:
        answer = "Chosen on development days. Check it on later days."
    print(f"\n  Verdict: {answer}")
    if args.save:
        save_plan(args.save, Plan(s, train_version(days, contract, best, found.bars[best])), contract.root, days[-1].date, answer)
        print(f"  Saved model: {args.save}")
    end = found.versions[best]
    subtitle = f"{contract.root}  |  {end[0].date} to {end[-1].date}  |  {best.model.replace("average of all", "average of seven models")}, {s.range_minutes} minute range, {s.stop} stop, held to the close"
    note = f"Best of {len(early)} versions. If none had an edge, the best would still look this good {luck:.1%} of the time on development days."
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render_comparison("Selective ORB model", subtitle, end, found.plain[s], table,
                                             days[split].date if args.later else None, f"Verdict: {answer}", note))
    print(f"\n  Chart: {args.output}\n")


def _run_paper(args) -> None:
    contract = CONTRACTS[args.symbol]
    client = Alpaca.from_environment()
    plan = Plan(Settings(risk_dollars=args.risk, fee_per_side=contract.fee))
    print(f"\n  Paper trading {contract.root} (fake money). Keep this window open and your computer awake.")
    if args.model:
        saved = load_plan(args.model, contract.root)
        plan = saved["plan"]
        print(f"  Model trained to {saved['trained_to']}. Test verdict: {saved['verdict']}")
    try:
        run(PaperDay(client, contract, plan, dry_run=args.dry_run, log=logger(Path(f"results/paper-{contract.root}.jsonl"))))
    except KeyboardInterrupt:
        print("\n  Stopped. If a trade is open it will NOT be closed at the end of the day."
              "\n  Run the same command again to carry on, or close it in Alpaca.\n")


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "fetch":
            output = args.output or Path("data") / f"{args.symbol}.csv.gz"
            count = download(Alpaca.from_environment(), args.symbol, args.start, args.end, output)
            print(f"\n  Saved {count:,} minutes to {output}")
            print(f"  Next: orb test {output} --contract {args.symbol}\n")
        elif args.command == "ml":
            _run_ml(args)
        elif args.command == "compare":
            _run_compare(args)
        elif args.command == "paper":
            _run_paper(args)
        else:
            _run(args)
    except (ValueError, OSError) as error:
        parser.exit(2, f"orb: {error}\n")
    return 0
