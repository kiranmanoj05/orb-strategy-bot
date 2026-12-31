# Research notes

What published tests say about opening range breakouts (ORB), and how that shaped this bot.
December 2026. I read the replication pages; for the papers I used abstracts and summaries.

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

## Which settings matter

| Setting | Options tested here | Why |
|---|---|---|
| Opening range | 5, 15, 30 minutes | The papers favour 5; many traders use 15 or 30 |
| Target | 2R, or 10R (in effect, hold to the close) | A 2R cap cuts off the rare big days that make the money |
| Stop | Middle of the range, or the far side | A tighter stop makes costs a bigger share of each trade |
| Direction | Long and short, decided per trade | The papers trade both ways |

That's 12 combinations, kept small on purpose. Trying hundreds nearly guarantees a lucky winner.

## Which model

There was **no machine learning** in this project before. The job is a small table: a few thousand
breakouts, each with 12 facts known at the time. For data of this kind:

- **Boosted trees** are a strong default. [Grinsztajn et al.](https://arxiv.org/abs/2207.08815) found tree models still beat deep learning on tables of around 10,000 rows.
- **A linear model** is the sanity check. If it does as well, the simpler one is better.
- **Deep learning and reinforcement learning** need far more examples than one or two breakouts a day can give.

The bot trains both models and picks whichever did better on recent past data. No model can be
called "the best" in advance, so the walk-forward test decides.

The design follows [meta-labelling](https://en.wikipedia.org/wiki/Meta-Labeling): the rule finds
the breakout, and the model decides whether to act. It predicts profit in R instead of win or lose,
because a strategy with few big winners can have a low win rate and still make money.

**A warning from the evidence:** the NQ and TQQQ study above tried a tree-based filter on this
strategy, and it failed on unseen data in nearly every year. Expect the same until real results say otherwise.

## How the model is kept honest

1. It learns from the past, trades the next six months unseen, then moves forward and repeats.
2. Settings are also chosen using only the past.
3. It must beat the same rules without a model, not just make money.
4. The most recent 20% of days stay untouched until `--final`.
5. Tests check that changing the future never changes an earlier decision.
