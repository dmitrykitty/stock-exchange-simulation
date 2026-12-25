# How much is knowing company links worth?

[Polish paper](interim_report.pdf) · [Slides](presentation/slides.pdf) · [LaTeX source](strategy_latex.zip) ·
[Result tables](strategy_tables.zip)

A discrete-event stock exchange with 50 order books and 500 investors. Company values follow real prices of
2023–2026. One group of investors knows who sells to whom: a graph of 45 customer-supplier links read in annual
reports filed in 2022. The paper measures what every strategy earns and what the graph adds.

## Build the paper

Run `bash docs/report/build.sh` from the repository root (`bash report/build.sh` in the source archive). Set
`TECTONIC` to the path of a Tectonic executable if it is not on the `PATH`.

## Build the slides

`presentation/slides.tex` is a 17-minute Beamer deck in the AGH theme (19 slides in the order of the paper, then spare ones for questions); `presentation/skrypt.md` is the text of the talk
(`notatki.pdf` is its printable version). Both are in Polish.

    python docs/report/presentation/make_data.py                    # numbers, charts and the graph from the results
    (cd docs/report/presentation && python make_notes.py)           # skrypt.md -> notatki.tex
    bash docs/report/presentation/build.sh                          # slides.pdf and notatki.pdf

## Reproduce the results

The study plan, with every change made to it, is in `docs/plans/strategies_protocol.md`.

    python -m marketsim.graph.supply50      # downloads prices and filing dates, builds the graph
    python -m marketsim.analysis.strategies configs/strategies/calibration.yaml runs/strategies/calibration.csv --calibration --seeds 1
    bash scripts/run_strategy_study.sh               # every other simulation; finished tables are skipped
    python -m marketsim.analysis.strategy_figures    # the graph and its test on report days
    python -m marketsim.analysis.strategy_results    # figures with the results
    python scripts/pack_strategy_study.py            # both archives, checksums and package versions

The simulations need the C++ exchange (`pip install -e cpp/`) and take about ten hours on 12 cores. The downloaded prices
and filing dates cannot be shared; `raw_inputs.csv` has their dates and checksums. Yahoo Finance corrects old prices from time to time,
so a later download may differ slightly.

## Tables

- `graph_links.csv`: customer, supplier and the customer's share of the supplier's sales; `sic.csv`: industry codes.
- `graph_candidates.csv`: the same 140 links with the reason why each is in a graph or not, its strength (the lower of the correlations in two halves of 2018–2022) and
  the annual report it comes from: SEC accession number, filing date, end of the fiscal year, file name, checksum of the text, last item heading of the 10-K before the passage
  (financial statements printed at the end come under 15 or 16) and a short passage with the customer's name (`found` = share: the share is in the passage; name: it is computed from amounts, taken from a table or not given).
- `filing_times.csv`: results of 2023–2026 per company by the time EDGAR accepted them: before the opening, during trading, after the close.
- `calibration.csv`, `main.csv`, `knowledge.csv`, `links.csv` (the same estimate without the links), `stability.csv`, `rich_makers.csv`
  (the stability runs with the second price rule), `replication.csv` (47 other companies), `young.csv` (25 companies with a short price history), `commission.csv`: one row per run with
  the profit (% of starting wealth) and turnover of every strategy and properties of the simulated prices. `real_*` values the final
  shares at their true value, `net_*` is the profit after the commission. `window` is the index of the first trading day.
- `gaps_*.csv`: distance of prices from values (%) after every session of the same runs.
- `details_runs.csv`: the same columns for the cells that were run with one seed (two times changed together, halved and doubled parameters).
- `details_wealth.csv`: share of the investors' wealth (%) held by every group after each session of the runs with a wave (seed 101).
- `details_transfer.csv`: runs in which the trend followers (`arm` = trend) or the noise traders (`arm` = switcher) lose the wealth the trend followers gained,
  in which orders are only withdrawn (`cancel`), or nothing is done (`none`); `s1`…`s120` is the distance of prices from values.
- Added after an independent review (`src/marketsim/analysis/strategy_checks.py`), not counted in the 1792 runs of the study: `information.csv` (the graph against
  as many partners chosen from prices, more investors who know the graph, one strategy alone; the cells `other_*` are the 47 other companies) and `response_information.csv`
  (how much of the news is in the price); `tempo.csv` and `response_tempo.csv` (the same with news that reaches everybody within 2, 5 or 10 sessions); `placebo.csv` and `response_placebo.csv` (190 investors use the graph on today's moves or on moves 20 to 250 sessions old); `fees.csv` and `response_fees.csv` (a commission of 0.4% taken from the wallets during the run, with and without leaving out trades that do not pay); `capital.csv` (number and wealth of the trend followers changed separately); `horizons.csv`; `long.csv` (240 sessions); `composition.csv` (no contrarians or no trend followers); `horizon.csv` (one run of 960 sessions: distance of prices from values and share of the wealth of every group after each session);
  `opening.csv` (real prices: suppliers before and after the opening of the exchange and on the `next` day).
- Other `details_*.csv`: extra measurements inside the runs, described in `src/marketsim/analysis/strategy_details.py`.
- `report_day_test.csv`: the test of the graph on report days, by kind of link; `report_day_industry.csv`: the same against 10,000 swaps of companies inside their industry,
  for the 50 and for the 47 companies.
- `inputs.sha256`: checksums of the code, configs and data behind the tables; `raw_inputs.csv`: first and last day, length and checksum of every downloaded series;
  `versions.txt`: versions of Python and the packages.
- `summary.csv`: mean, 95% interval over windows and number of windows with a positive mean, for every cell.

The previous version of the paper (portfolio risk in a 50-company network) is kept in `firm50.pdf`,
`firm50_latex.zip` and `firm50_tables.zip`.
