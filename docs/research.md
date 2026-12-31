# Research notes

What published tests say about opening range breakouts (ORB), and how that shaped this bot.
December 2026. Based on the replication pages themselves, and on abstracts and summaries of the papers.

## Does ORB work?

| Source | Tested on | Finding |
|---|---|---|
| [Zarattini & Aziz](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4416622) | QQQ, 2016 to early 2023 | Strong profits from a 5-minute range with a 10R target, before slippage |
| [Zarattini, Barbon & Aziz](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4729284) | 7,000+ US stocks | Works best on stocks with unusually high opening volume |
| [Kruger replication](https://kruegeralgorithms.com/en/research/opening-range-breakout-paper-replication) | Five index CFDs, 2015 to 2026 | Nasdaq: +0.13R a trade before costs, about zero after |
| [QQQ replication](https://github.com/giovannibrusco/zarattini-2023-orb-qqq) | QQQ, 2016 to 2023 | Breaks even at about 2.2 cents a share of slippage |
| [Trading Edge Journal](https://tradingedgejournal.com/blog/opening-range-breakout-futures-backtest/) | ES and NQ futures, 2010 to 2026 | 480 variants tested, none survived |
| [NQ and TQQQ study](https://github.com/dantecoderr/orb-strategy-research) | 2019 to 2025 | The best 10 of 1,799 trades made about 84% of the points |

**My reading:** the opening move may carry a small amount of information, but costs use up most
of it, and what remains comes from a few big trend days. The honest starting assumption is that
simple ORB has no edge after costs.

## First round: which settings matter

| Setting | Options tested here | Why |
|---|---|---|
| Opening range | 5, 15, 30 minutes | The papers favour 5; many traders use 15 or 30 |
| Target | 2R, or 10R (in effect, hold to the close) | A 2R cap cuts off the rare big days that make the money |
| Stop | Middle of the range, or the far side | A tighter stop makes costs a bigger share of each trade |
| Direction | Long and short, decided per trade | The papers trade both ways |

That's 12 combinations, kept small on purpose. Trying hundreds nearly guarantees a lucky winner.

## First round: which model

The job is a small table: a few thousand
breakouts, each with 12 facts known at the time. For data of this kind:

- **Boosted trees** are a strong default. [Grinsztajn et al.](https://arxiv.org/abs/2207.08815) found tree models still beat deep learning on tables of around 10,000 rows.
- **A linear model** is the sanity check. If it does as well, the simpler one is better.
- **Deep learning and reinforcement learning** need far more examples than one or two breakouts a day can give.

The first version trained both and kept whichever did better on recent past data. It made $40,283 on
development days and $1,863 in its final test, against $7,813 for the same rules without a model.
Its code has been replaced by the second round below, and remains in the git history.
Here is its [final test sheet](final-results.svg).

The design follows [meta-labelling](https://en.wikipedia.org/wiki/Meta-Labeling): the rule finds
the breakout, and the model decides whether to act. It predicts profit in R instead of win or lose,
because a strategy with few big winners can have a low win rate and still make money.

**A warning from the evidence:** the NQ and TQQQ study above tried a tree-based filter on this
strategy, and it failed on unseen data in nearly every year. The first version went the same way.

## How the model is kept honest

1. It learns from the past, trades the next six months unseen, then moves forward and repeats.
2. Settings are also chosen using only the past.
3. It must beat the same rules without a model, not just make money.
4. The most recent 20% of days never affect which version is chosen.
5. Tests check that changing the future never changes an earlier decision.

## Second round: being selective

After the first model failed its final test, I looked for better models and for ways to sit out weak days.

| Source | What it suggests | What I did |
|---|---|---|
| [Krauss et al.](https://www.iwf.rw.fau.de/files/2016/03/03-2016.pdf) | Compares forests, boosted trees, neural networks and their average on S&P 500 stocks, trading only the strongest predictions | Tested all of these, their average, and four levels of pickiness |
| [Gu, Kelly & Xiu](https://nber.org/papers/w25398) | Trees and neural networks did best at predicting returns | Included both |
| [Bansal & Gangwani](https://arxiv.org/pdf/2512.00888v2) | Tree ensembles matched newer table "foundation models" on four datasets | Left foundation models out: large downloads, little expected gain |
| [Selective stock rankers](https://arxiv.org/pdf/2603.13252) | Model uncertainty doesn't reliably warn when the whole market changes | Don't treat confidence as protection |
| [Bailey & Lopez de Prado](https://papers.ssrn.com/abstract=2460551) | Trying many versions inflates the best result | Count every version and run White's Reality Check |

These were read as search summaries, not in full.

**Rules set before the first run:** seven models and their average, four levels of pickiness, a 5 or
15 minute range, either stop, and winners held to the close. After the first run on development days
I made one change: the auto picker, which re-chooses a version every six months, needs at least 30
past trades before it can judge one.

**Targets, checked afterwards:** I reran the average of all seven with five targets, on development
days only, with the 5 minute range and midpoint stop. The bot already used 10R, so nothing changed.

| Target | Trades | Won | Profit | Every breakout, no model |
|---|---|---|---|---|
| 1R | 282 | 52% | $1,925 | -$16,771 |
| 2R | 46 | 37% | $794 | -$4,421 |
| 3R | 129 | 29% | $2,170 | -$2,070 |
| 5R | 398 | 26% | $21,124 | $17,617 |
| 10R | 687 | 25% | $46,415 | $37,243 |

**Weekdays, also checked afterwards:** the bot can be limited to Monday, Wednesday and Friday, or to
Tuesday and Thursday. The models still learn from every day.

| Days | Before Oct 2024 | Average trade | After | Average trade |
|---|---|---|---|---|
| Every day | $46,415 | $67.56 | $16,012 | $57.39 |
| Mon, Wed, Fri | $30,122 | $74.19 | $12,522 | $75.43 |
| Tue, Thu | $16,293 | $57.98 | $3,490 | $30.88 |

Shuffling the weekdays gives a gap in average trade at least this big 48% of the time, so this isn't
evidence that some days are better. Every day stays the default.

**A quirk worth knowing:** the support vector model predicts the typical trade, which loses, so it
almost never trades. In the average it acts as a pessimist and raises the bar for the others. That
is a large part of why the average is selective.

**The next honest test is new days.** Both periods have now been looked at. More tuning on them would
only fit the past better.
