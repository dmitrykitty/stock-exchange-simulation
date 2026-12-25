# How much is it worth to know who supplies whom?

On 21 October 2025 General Motors reported good results, and its shares rose 13.9% on top of the move of the whole market. Aptiv, which sells wiring and electronics to GM, said nothing, yet its shares rose too, by 2.6%. An investor who knows that Aptiv depends on GM can expect this before Aptiv publishes anything.

This project measures what such knowledge earns. We build a **graph of customers and suppliers** from annual reports, put it into an **artificial stock exchange** with 500 investors, and give it to only some of them. Then we change one thing at a time: how many investors know the graph, how fast news spreads, how long the analysis takes, and how many people simply follow the trend.

![General Motors reports, its suppliers are silent; who knows about the move and when](docs/figures/strategy_example.png)

*(a) What the graph says about five silent suppliers of GM, next to their real moves. (b) How much of Aptiv's move an average investor knows in the model: with the graph after half a session, without it only when the news arrives.*

**The short answer.** When news needs five days to reach everybody, investors who know the graph earn 6.6 percentage points (pp) more in half a year than those who only follow the news. If everybody hears the news at once, the graph is worth nothing. The more people know it, the less each of them earns, because their own trades carry the knowledge into prices.

This is a course project for *Symulacja systemów dyskretnych* (Discrete Systems Simulation) at AGH. The full story is in the [report](docs/report/interim_report.pdf) (in Polish).

## The graph

US companies must disclose when one customer brings them at least 10% of revenue, and many of them name it. We read the annual reports filed in 2022, found 140 such pairs and kept the strongest ones, until they covered 50 companies. This gives **45 links from a customer to a supplier** (blue). Two suppliers of the same customer, or two customers of the same supplier, are also connected, although no report says so. This adds **60 hidden pairs** (orange).

<p align="center"><img src="docs/figures/strategy_graph.png" width="760" alt="Graph of 50 companies: customers, suppliers and hidden links"></p>

Does the graph tell the truth? We checked it on real prices of 2023–2026, which were not used to build it. When a customer moved by more than 3% on its results, the silent supplier went the same way in **65%** of 444 cases. In graphs with companies swapped at random it was 53% on average.

![Correct directions on report days, by year, and the estimated against the real move](docs/figures/strategy_report_days.png)

## The market

The market is a discrete-event simulation. Investors wake up at random times, about twice a day, and send orders to 50 order books. The program always takes the earliest event from a queue, moves the clock to it and updates the market. One run covers 120 trading days and more than a million events.

**Nobody sets the prices: they come only from trades.** What we do set is the *value* of each company, which follows its real price from 2023–2026, and the moment when each investor hears about a change. Results of a company are known to everybody at once. Other news spreads: each day it reaches another fifth of the investors, so after five days everybody knows it.

| Strategy | Investors | What they do |
|---|---:|---|
| Follow news only | 150 | buy what is cheap according to the news they have heard |
| **Know the graph** | 50 | the same, and also estimate the moves of linked companies |
| Relabelled graph | 50 | the same with companies swapped in the graph (control group) |
| Trend | 50 | buy what has risen in the last 20 days |
| Contrarian | 50 | buy what has fallen in the last 5 days |
| Constant mix | 50 | keep the starting share of every company |
| Random | 100 | trade for no reason |

Another 50 market makers quote prices on both sides of every order book.

![One company in one run, the distance of prices from values, and how news enters the price](docs/figures/strategy_run.png)

*The simulated price of Aptiv follows its value (a), and prices stay about 2% from values on average (b).*

## What we found

Every variant of the main study was run in eight separate half-year periods from January 2023 to October 2026. The study has 1792 runs, and 906 more check the explanations. Ranges in brackets are 95% intervals over the eight periods.

### 1. Who earns and who loses?

Investors who know the graph earn the most, 9.3% in half a year. Trend followers earn 6.9%, but very unevenly: from −2.5% to 20.4% depending on the period. Contrarians lose 18.7%, about half of it because they buy falling companies while the bad news is still spreading. Others live off them: without them, following the news alone earns almost nothing (0.1%), while the advantage of the graph stays (7.3 pp).

![Average profit of every strategy and the spread between single investors](docs/figures/strategy_profits.png)

### 2. How much does the graph add, and can something cheaper replace it?

The graph adds **6.6 pp** (3.3 to 9.8) and helps in all eight periods. A graph with swapped companies adds only 0.2 pp, so the content matters and not the way of trading. On 47 other companies with weaker links the gain is 2.4 pp.

It can be replaced, though. The same number of partners chosen from five years of prices works slightly better (by 0.2 pp, and by 0.6 pp on the other companies). The graph is most useful when a company has a short price history.

![Gain by the kind of links, on other companies, and with halved and doubled parameters](docs/figures/strategy_sources.png)

### 3. What happens when more investors know it?

The gain of one investor falls from 7.6 to 3.9 pp when the share of those who know the graph grows from 2% to 38%. Prices then react faster, but only to what can be read from the graph: after two days 63% of such a move is in the price instead of 37%. The rest of the news is not faster at all.

Speed alone does not prove knowledge. Hints computed from old, long-known moves push prices almost as strongly for a few days. Only current hints bring prices closer to values.

![Gain of one investor and of the group, speed of prices, and faster or slower news](docs/figures/strategy_crowd.png)

### 4. How fast does the knowledge get old, and who pays for it?

Very fast. An instant analysis earns 8.0 pp, half a day 6.6 pp, two days 1.7 pp and three days 0.4 pp. The profit is taken mostly from other *informed* investors, who want to buy the same shares but come later. Random traders lose almost nothing on it.

![Gain against the time of analysis, what the graph still uncovers, and whose profit falls](docs/figures/strategy_time.png)

### 5. When do trend followers break the market?

Up to 10% of trend followers, prices stay close to values for the whole half-year. At 16% the market loses its balance in more than half of the runs, and from 20% almost always: buying raises the price, and the higher price brings more buyers. Their wealth matters more than their number: 10% of investors who hold 16% of the money break the market about as often as 16% of investors do.

![Runs that lose balance, distance from values, paper and real profit, and one company in a bubble](docs/figures/strategy_bubble.png)

*"Loses its balance" means that prices are on average more than 10% away from values for five days in a row. The second scenario is a market with a different price rule, a wider spread and richer market makers.*

The calm does not last forever. If the market runs on without a restart every half-year, it loses its balance even with 5% or 10% of trend followers, after 600 to 863 days. We did not expect this for 5%, and we have not isolated the cause.

![One uninterrupted run of 960 sessions and who holds the money](docs/figures/strategy_horizon.png)

## What this does not show

- **It is not a forecast of profit on a real exchange.** The slow spread of news is an assumption taken from the literature. On the real prices of these 50 companies, more than three quarters of a supplier's reaction is already in the opening price.
- There are only eight periods, so the size of the gain is uncertain, although its sign is the same in all of them.
- The market is simplified: no short selling, no credit, and investors do not guess from prices that somebody knows more. The threshold for trend followers belongs to these rules.

## Run it yourself

Python 3.11+ is enough for the tests:

```bash
python -m venv .venv && source .venv/bin/activate && pip install -e ".[dev,data]" && pytest
```

The study also needs the exchange written in C++ (a C++20 compiler and CMake) and matplotlib for the figures:

```bash
pip install -e cpp/ matplotlib
```

[Reproduction guide](docs/report/README.md) gives every step from downloading prices to the finished report. All simulations take about ten hours on 12 cores. Downloaded prices are not in the repository, so the tests that need them are skipped.

## More

- [Report](docs/report/interim_report.pdf), [slides](docs/report/presentation/slides.pdf) (Polish) and [tables with all results](docs/report/strategy_tables.zip)
- [Study protocol](docs/plans/strategies_protocol.md) (Russian): what we expected before the runs and what came out
- [Earlier study](docs/model/explainer.md) (Russian): how an oil shock travels through a graph of 18 companies. Its code is still here and runs.
- [Rules for contributors](AGENTS.md) and [interfaces between the parts](docs/model/contracts.md)
