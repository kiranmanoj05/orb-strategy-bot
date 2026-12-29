# ORB futures bot

**Would this trading bot pass a prop firm challenge, or just get lucky?**

This project tests an opening range breakout (ORB) strategy on the Nasdaq and S&P 500, one
minute at a time. It takes off realistic costs, runs the results through prop firm challenge
rules, trains a model to pick the trades, and can paper trade the result on Alpaca.

**The answer so far: promising, not proven.** The first model failed its final test. A pickier
second version did much better, but on days that had already been looked at once, so it still has
to prove itself in paper trading.

![Selective model, month by month](docs/comparison.svg)

## Second attempt: only trade when it's worth it

`orb compare` tests seven kinds of model and their average, each at four levels of pickiness and
four range and stop settings: 128 versions. The winner is chosen on days up to October 2024 only.
It averages all seven models and takes about half of the breakouts.

| QQQ, $250 risked per trade | Jan 2019 to Oct 2024 | Later: Oct 2024 to Dec 2026 |
|---|---:|---:|
| Every breakout, same settings | $37,243 | $4,202 |
| **Selective model** | $46,415 | **$16,012** |
| Its trades | 687 | 279 |
| Its average trade | $67.56 | $57.39 |
| Its worst drop | $5,125 | $3,963 |
| Months that made money | 46 of 70 | 18 of 27 |
| Challenge pass rate | 65% | 47% |

**For it:** random picks from the same breakouts did as well only 0.2% of the time on later days.
If all 128 versions were useless, the best would look this good about 2.5% of the time.

**Against it:**

- The later days had already been used to judge the first model, so this isn't a clean final test.
- The later average trade could still be zero: its 95% range is -$0.03 to $114.81.
- The best 20 of 279 later trades made more than the whole profit. The other 259 lost money overall.
- With 2 cents of slippage instead of 1, development profit falls from $46,415 to $19,819. With 3 cents it is $4,271.
- Six of the seven models inside the average were not clearly profitable by themselves on later days.

```bash
orb compare data/QQQ.csv.gz --contract QQQ                 # choose on development days
orb compare data/QQQ.csv.gz --contract QQQ --later --save results/selective.joblib
orb paper QQQ --model results/selective.joblib --dry-run   # the test that counts
```

## First attempt: failed its final test

QQQ one-minute prices, $250 risked per trade, positions up to $100,000, and 1 cent a share of
slippage. Every day below was unseen by the model that traded it.

| | Development: Dec 2017 to Oct 2024 | Final test: Oct 2024 to Dec 2026 |
|---|---:|---:|
| Original rule (15 minutes, 2R) | $4,790 | $1,367 |
| Tuned settings, no model | $37,745 | $7,813 |
| Machine learning model | $40,283 | **$1,863** |
| Model's average trade | $34.08 | $4.76 |
| Model's challenge pass rate | 42% | 12% |

The final test was run once, on 29 December 2026, with nothing changed beforehand.

- **The model added nothing reliable.** In the final test it made $10.78 a day less than the tuned rules, a gap small enough to be chance.
- **Holding winners to the close mattered most.** Tuned rules beat the original in both periods, though their final-test profit could also be luck.
- **The warning signs were there.** In development, the best 20 of 1,182 model trades made about 97% of its profit.

## Try it

Needs Python 3.11 or later. The demo needs no data or accounts.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
orb demo
```

On a Mac that syncs Desktop to iCloud, create the environment outside it, for example
`python3 -m venv ~/.venvs/orb`. iCloud can hide files that Python needs.

## Test it on real trading days

Prices come from [Alpaca](https://alpaca.markets), whose free plan includes one-minute history
back to 2016. QQQ tracks the same Nasdaq index as the MNQ future, so it's a free stand-in.

Set your **paper** keys in the terminal. Never put them in a file you commit.

```bash
export APCA_API_KEY_ID=your-paper-key
export APCA_API_SECRET_KEY=your-paper-secret
orb fetch QQQ
orb test data/QQQ.csv.gz --contract QQQ
```

Real futures data works too: pass a Databento `ohlcv-1m` CSV that includes the `symbol` column.

## The strategy

1. Record the high and low from 09:30 to 09:45 New York time.
2. Before 11:00, buy when a one-minute bar closes above the high, or sell short when one closes below the low.
3. Stop at the middle of the range. Target twice the risk.
4. One trade a day, always closed five minutes before the stock market close.

`orb test --help` lists the settings: range length, target, stop, direction, risk and costs.

## The machine learning model

The model looks at each breakout and decides **whether to take it, and on which side**. It uses 12
facts known at that moment, such as opening volume, range size, the overnight gap and the trend.
It also picks the range length, target and stop from what worked in the past.

```bash
orb ml --demo edge                                # invented prices with a pattern to find
orb ml --demo random                              # invented prices with nothing to find
orb ml data/QQQ.csv.gz --contract QQQ             # real prices
```

It compares boosted trees with a linear model, and is only ever scored on days it hasn't seen.
With a planted pattern it beats the simple rules. On random prices it says *"The model has no
proven edge. Don't trade it."* See the [research notes](docs/research.md) for why it's built this way.

## Paper trading

This trades QQQ or SPY live with **fake money** on an Alpaca paper account. The code contains no
real-money address. Start it before 09:30 New York time, and leave the window open and the
computer awake until it says the day is finished.

```bash
orb paper QQQ --dry-run                           # watch only, send nothing
orb paper QQQ                                     # trade the fixed rule
orb ml data/QQQ.csv.gz --contract QQQ --save results/model.joblib
orb paper QQQ --model results/model.joblib        # let the model decide
```

- Every entry carries a stop and a target held by Alpaca.
- It asks Alpaca what exists before each step, so a crash or lost connection can't cause a second entry. Run the same command to carry on.
- It closes the trade five minutes before the market shuts, and keeps trying through outages.
- Everything it does is saved in `results/paper-QQQ.jsonl`.

Use a paper account just for this bot. The free live feed covers one exchange, so live signals can
differ slightly from the backtest, which uses prices from all of them.

## Why the results can be trusted

- **No peeking ahead.** Entries use the next bar's open. A test cuts off the future and checks the signal stays the same.
- **Pessimistic fills.** If one bar touches both stop and target, the stop counts. Price must trade through a target, not just touch it.
- **Costs included.** Fees and slippage are on by default, and every run shows what happens if they double.
- **Recent data held back.** The latest 20% of days stay hidden until you run with `--final`.
- **Bad data is reported.** Days with gaps are skipped and listed. Contract changeovers use only the previous day's volume.

## What I learned from random prices

I ran the bot on 40 sets of coin-flip prices, where no strategy can have an edge. On average
it lost money, yet it still **passed about 21% of finished challenges**, and as many as 76% in
one lucky set. So one passed challenge, or even a good pass rate, doesn't prove a bot works.

## Challenge rules

Modelled on the Topstep $50K Trading Combine, checked in December 2026: $3,000 target,
$2,000 trailing loss limit, $1,000 daily loss limit, and a best day of at most 55% of the
target. Firms change their rules, so check [Topstep's page](https://help.topstep.com/en/articles/8284197-trading-combine-parameters).

## Limits

- The final test period has now been used. Any new idea needs fresh data, such as paper trading.
- Real results cover QQQ shares, not futures.
- It can't trade futures or connect to a prop firm yet. Paper trading uses QQQ or SPY shares.
- This is a research project, not financial advice.
- Futures fees default to $0.75 per contract per side, which is an assumption. Shares default to no fee and 1 cent of slippage.
- One-minute bars hide the exact order of prices within each minute.
- Challenge attempts start on every trading day, so they overlap and aren't independent.

## Code

| File | Job |
|---|---|
| `market.py` | Contracts, bars and market hours |
| `data.py`, `alpaca.py` | Downloads, loads and checks data |
| `strategy.py` | Entry rules and position size |
| `backtest.py` | Simulates trades and measures results |
| `features.py`, `model.py` | What the model sees, how it learns and how it is tested |
| `compare.py`, `charts.py` | Compares many models, checks for luck and draws every month |
| `challenge.py` | Applies the prop firm rules |
| `paper.py` | Trades a day on an Alpaca paper account |
| `report.py`, `cli.py` | Results sheet and commands |
