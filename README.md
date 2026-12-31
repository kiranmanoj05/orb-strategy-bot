# ORB trading bot

I was learning about prop firms, which give you a funded trading account if you pass a challenge.
People sell bots that claim to pass them. I wanted to know if that could really work, so I built my
own and tried to prove it wrong.

**The short version:** on past prices it made $62,427 over eight years, risking $250 a trade. I still
wouldn't put real money on it, and this page explains why.

![Profit over time, my bot against taking every breakout](docs/images/profit.svg)

## How it trades

![How one trade works](docs/images/trade.svg)

The strategy is called the **opening range breakout** (ORB). The bot trades QQQ, a fund that follows
the Nasdaq 100.

1. Mark the high and low of the first five minutes after the US market opens.
2. Wait for the price to break out of that range before 11:00 New York time.
3. Ask seven machine learning models how much the trade should make, and average their answers.
4. If the average expects a profit, buy a break upwards or short a break downwards.
5. Put the stop in the middle of the range, and hold until just before the close.

It loses about three trades in four. The winners are around four times bigger than the losers, and
that's where the profit comes from.

## The results

I picked the settings using days up to October 2024, then checked them on the days after.

| | Jan 2019 to Oct 2024 | Test: Oct 2024 to Dec 2026 |
|---|---:|---:|
| Take every breakout | $37,243 | $4,202 |
| **My bot** | **$46,415** | **$16,012** |
| Trades | 687 | 279 |
| Average trade | $67.56 | $57.39 |
| Worst drop | $5,125 | $3,963 |
| Prop firm challenges passed | 65% | 47% |

These are simulated trades on real prices, after 1 cent a share of slippage on each market order.

### Why I don't trust it yet

- **A few trades carry it.** Without its 20 best trades, the test period loses $12,607.
- **It could still be luck.** The average test trade could really be worth anything from about $0 to $115.
- **Costs matter a lot.** If slippage doubled, the test profit would drop to $8,978.
- **The test wasn't completely fresh.** I had already used those days to judge my first version, which made only $1,863 on them.
- **It hasn't traded live.** The next step is paper trading, with fake money.

## The models

![Profit from each of the seven models and their average](docs/images/models.svg)

The seven are a linear model, boosted trees, a random forest, extra trees, nearest neighbours,
support vectors and a small neural network, all from scikit-learn. The bot uses their average.
Two models made slightly more on their own, but I didn't want to bet on one that might have got lucky.

They predict profit instead of win or lose. Most trades lose, so a model built to win often could
easily earn less. The papers behind these choices are in my [research notes](docs/research.md).

## How I tested it

![Every retrain, with the days it learned from and the days it traded](docs/images/testing.svg)

Every six months the models retrain on all the days so far, then trade the next six months without having
seen them. One of my tests changes future prices and checks that no earlier trade moves.

## What I learned

**Passing a challenge proves very little.** I ran a simple version of the bot on random prices, where
nothing can work. It still passed about 21% of the challenges it finished.

**A great backtest can mean nothing.** My first version made $40,283 on the earlier days, then almost
nothing on the test days.

**Trying more versions makes luck look like skill.** I compared 128. If they were all useless, the best
one would still look this good about 2.5% of the time.

## See the results page

Download the repo and open `docs/index.html` in a browser. It has the full dashboard, a prop challenge
you can start on any day, and a technical guide to how everything works.

## Run it

You need Python 3.11 or later. The demo uses made-up prices, so it needs no account.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
orb demo
```

<details>
<summary><b>Use real prices</b></summary>

Make a free [Alpaca](https://alpaca.markets) account and use its **paper** keys:

```bash
export APCA_API_KEY_ID=your-paper-key
export APCA_API_SECRET_KEY=your-paper-secret
orb fetch QQQ
orb test data/QQQ.csv.gz --contract QQQ
orb compare data/QQQ.csv.gz --contract QQQ --later --save results/selective.joblib
```

`orb test` runs a simple version with no models. `orb compare` tests all the models and saves the best
one. `orb site data/QQQ.csv.gz` refreshes the numbers on the results page.

If your Mac syncs its Desktop to iCloud, keep the environment somewhere else, such as `~/.venvs/orb`.
iCloud can hide files that Python needs, which caught me out.

</details>

<details>
<summary><b>Trade with fake money</b></summary>

Start this before 09:30 New York time and keep the computer awake:

```bash
orb paper QQQ --model results/selective.joblib --dry-run   # only watch
orb paper QQQ --model results/selective.joblib             # place paper trades
```

Add `--days mwf` to trade only Monday, Wednesday and Friday, or `--days tth` for Tuesday and Thursday.
`orb test` takes the same option.

Alpaca holds the stop for each trade. If the bot crashes, run the same command and it carries on
without entering twice. The code doesn't contain Alpaca's real-money address.

</details>

<details>
<summary><b>Find your way around the code</b></summary>

| File in `src/orb/` | What it does |
|---|---|
| `alpaca.py`, `data.py`, `market.py` | Download prices and check them |
| `strategy.py`, `backtest.py` | The trading rules, and replaying them |
| `challenge.py` | The prop firm rules |
| `features.py`, `compare.py` | What the models see, and how they're compared |
| `paper.py` | Paper trading |
| `charts.py`, `report.py`, `site.py`, `cli.py` | Charts, the page's numbers and commands |

The results page is in `docs/`, in plain JavaScript. `docs/figures.py` draws
the figures on this page. Run the 74 tests with `pytest`.

</details>

## Limits

- It trades QQQ, but prop firms trade futures. Good futures data costs money, and QQQ follows the same index.
- One-minute prices hide what happened inside each minute, so I assume the worse outcome.
- Challenge attempts overlap, so the pass rates are a guide.
- Topstep's rules were checked in December 2026 and [may change](https://help.topstep.com/en/articles/8284197-trading-combine-parameters).

This is a research project, not financial advice. Built with help from [Claude Code](https://claude.com/claude-code).
