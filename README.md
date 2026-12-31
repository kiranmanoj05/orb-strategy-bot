# ORB trading bot

I wanted to know if a simple trading bot could pass a prop firm challenge, or if the ones being
sold online just get lucky. So I built one and tried to prove it wrong.

It trades the **opening range breakout** (ORB): mark the high and low of the first few minutes
after the US market opens, then trade in whichever direction the price breaks out.

**Where it stands: promising, but not proven.** My first machine learning model failed its final
test. My second is much pickier and did far better, but I still wouldn't put real money on it.

![Profit for every month, 2019 to 2026](docs/comparison.svg)

There's also an animated [results page](docs/index.html). Download the repo, open it in a browser and scroll.

## How I got here

**I made the test the main part.** The bot replays each day minute by minute, takes off
costs, and runs the results through the rules of a $50,000 Topstep challenge.

**Then I tested it on nothing.** I ran it on 40 sets of random prices, where no strategy can have
an edge. It lost money on average, but still passed about 21% of finished challenges. That changed
how I see screenshots of passed challenges: one pass proves very little.

**My first model looked great, then failed.** On real prices it made $40,283 over nearly seven years it
hadn't trained on. I had also kept the most recent two years hidden. On those, it made $1,863.

**So I made it pickier.** It didn't need to trade every breakout, only the good ones. I compared
seven kinds of model, plus the average of all seven, and let each one sit days out.

## The results

These are real QQQ prices, risking $250 a trade, after costs. I chose the winning model using days
up to October 2024 only.

| | Jan 2019 to Oct 2024 | Later: Oct 2024 to Dec 2026 |
|---|---:|---:|
| Take every breakout | $37,243 | $4,202 |
| **Picky model** | $46,415 | **$16,012** |
| Trades | 687 | 279 |
| Average trade | $67.56 | $57.39 |
| Worst drop | $5,125 | $3,963 |
| Months that made money | 46 of 70 | 18 of 27 |
| Challenge attempts passed | 65% | 47% |

Choosing the same number of breakouts at random did as well only 0.2% of the time on the later
days, so the model does seem to be picking better trades.

### Why I don't trust it yet

- **It wasn't a clean test.** I had already used those later days to judge my first model.
- **It could still be luck.** The 95% range for the later average trade is -$0.03 to $114.81.
- **I tried 128 versions.** If they were all useless, the best would still look this good about 2.5% of the time.
- **A few trades carry it.** Without its best 20 later trades, it lost money.
- **Costs matter a lot.** At 2 cents of slippage a share instead of 1, the $46,415 becomes $19,819.

I could keep adjusting it until every month looked good, but then I'd only be fitting the past.
The next real test is new days, through paper trading.

## Decisions I made

**QQQ instead of futures.** Prop firms trade futures, but good futures data costs money. Alpaca gives
free one-minute QQQ prices back to 2016, and QQQ follows the same Nasdaq index as the MNQ future.

**Hold winners until the close.** Most trades lose. The profit comes from a few big days, and a fixed
target of twice the risk cuts those short.

**Predict profit, not wins.** The picky model wins only about 26% of its trades. A model built to win
more often could easily earn less.

**Average the models.** I didn't want to bet on one kind of model, so the bot averages boosted trees,
two kinds of forest, a small neural network and three simpler models. It only trades when that average
expects a profit.

**Assume bad luck.** If one minute touches both the stop and the target, I count it as a loss. Entries
use the next minute's price, never the one that gave the signal.

**Never look ahead.** Each model learns from the past, trades the next six months, then learns again.
A test scrambles future prices and checks that no earlier trade changes.

**Paper money only.** The code doesn't contain Alpaca's real-money address.

The studies behind these choices are in my [research notes](docs/research.md).

## Try it

You need Python 3.11 or later. The demo uses made-up prices, so it needs no account.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
orb demo
```

If your Mac syncs its Desktop to iCloud, keep the environment somewhere else, such as `~/.venvs/orb`.
iCloud can hide files that Python needs, which caught me out.

For real prices, make a free [Alpaca](https://alpaca.markets) account and use its **paper** keys:

```bash
export APCA_API_KEY_ID=your-paper-key
export APCA_API_SECRET_KEY=your-paper-secret
orb fetch QQQ
orb test data/QQQ.csv.gz --contract QQQ
orb compare data/QQQ.csv.gz --contract QQQ --later --save results/selective.joblib
```

`orb test` runs the simple rule: a 15-minute range, a stop at the middle and a target of twice the
risk. `orb compare` tests the models and draws the chart above.

`orb site data/QQQ.csv.gz` refreshes the numbers behind the results page.

To trade with fake money, start this before 09:30 New York time and keep the computer awake:

```bash
orb paper QQQ --model results/selective.joblib --dry-run   # only watch
orb paper QQQ --model results/selective.joblib             # place paper trades
```

Add `--days mwf` to trade only Monday, Wednesday and Friday, or `--days tth` for Tuesday and Thursday.
Without it, the bot can trade every day. `orb test` takes the same option.

Each trade has a stop held by Alpaca. If the bot crashes, run the same command and it carries on
without entering twice. It closes everything five minutes before the market does.

## What it can't do

- It hasn't placed a paper trade yet, so live behaviour is tested only against a fake broker.
- It can't trade futures or connect to a prop firm.
- One-minute prices hide what happened inside each minute.
- Live prices come from one exchange, while the history covers all of them, so signals can differ slightly.
- Challenge attempts overlap, so the pass rates are a guide, not a promise.
- Topstep's rules were checked in December 2026 and [may change](https://help.topstep.com/en/articles/8284197-trading-combine-parameters).

This is a research project, not financial advice.

## The code

| File | What it does |
|---|---|
| `alpaca.py`, `data.py`, `market.py` | Download prices and check them |
| `strategy.py`, `backtest.py` | The trading rules, and replaying them |
| `challenge.py` | The prop firm rules |
| `features.py`, `compare.py` | What the models see, and how they're compared |
| `paper.py` | Paper trading |
| `charts.py`, `report.py`, `cli.py` | Charts and commands |
| `site.py`, `docs/` | The results page, in plain JavaScript |

I built this with help from [Claude Code](https://claude.com/claude-code).
