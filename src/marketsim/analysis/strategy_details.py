"""Why the results of the strategy study look the way they do: extra measurements inside every run.

``python -m marketsim.analysis.strategy_details configs/strategies/details.yaml runs/strategies/details [--seed 101]``

With ``--knowledge`` nothing is simulated: ``_knowledge.csv`` gets the average distance between known and true values for
every combination of news speed and analysis time in ``GRID``, and ``_known.csv`` for every cell of the given file; both
for ``KNOWLEDGE_SEEDS`` orders of the news. With ``--holders`` only ``_holders.csv`` is written: who owns the companies
whose price is far above or below their value, after every session.

Writes six tables that start with the given prefix:

- ``_runs.csv``       the columns of the main study, the average distance of known from true values, event counts,
- ``_response.csv``   how much of a company's news is in its price after every quarter of a session,
- ``_paths.csv``      profit of every strategy after every session,
- ``_companies.csv``  profit of every strategy on every company,
- ``_prices.csv``     average price and value level after every session, and one company as an example,
- ``_people.csv``     spread of the profit between investors of one strategy.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from marketsim.analysis.strategies import (
    BASE,
    closes,
    flows,
    gaps,
    market,
    prepare,
    profits,
    simulate,
    summary,
    windows,
)
from marketsim.sim.news import NewsSimulation

QUARTERS = 40  # ten sessions after the news, in steps of the price record
QUANTILES = (0.05, 0.25, 0.5, 0.75, 0.95)
EXAMPLE = "APTV"
AWAY = 0.10  # log distance of a price from the value
KNOWLEDGE_SEEDS = 3
GRID = {1: (0.5,), 2: (0.5, 1), 5: (0, 0.5, 1, 2, 3), 10: (0.5, 1, 2, 3, 5), 20: (0.5, 1, 2, 3, 5)}  # sessions


def response(sim: NewsSimulation, first_day: int, kind: str = "graph") -> pd.DataFrame:
    """Share of the news in the price: slopes of the price change after k quarters on the own move of the day.

    The own move is split into the part that investors of this ``kind`` can infer from the partners' moves of the same
    day and the rest. Days with the company's own results are left out: everybody knows those at once. Investors of the
    kind ``old_graph`` infer it from the moves of an earlier day; the difference of the two slopes is then what their
    trades alone do to the price, the own move being equal.
    """
    graph, h = market(sim.config.graph)
    sessions = sim.config.n_sessions
    days = np.arange(first_day, first_day + sessions)
    own, report = h.own[days], h.report[days]
    linked, cov = sim.linked[kind], np.cov(h.own[h.build].T)
    seen = days - sim.back if kind == "old_graph" else days
    scaled, inferred = h.own[seen] * np.where(h.report[seen], float(graph.meta["transfer"]), 1.0), np.zeros_like(own)
    for i in range(own.shape[1]):
        j = np.flatnonzero(linked[i])
        inferred[:, i] = scaled[:, j] @ np.linalg.solve(cov[np.ix_(j, j)], cov[i, j])
    ln_p = np.log(np.array(sim._history_prices, dtype=float))[:, 1:].T  # (time in quarters, companies), from time 0
    market_part = np.cumsum(np.outer(h.market[days], h.beta), axis=0)
    last = sessions - QUARTERS // 4
    use = ~report[:last]
    x = np.column_stack([inferred[:last][use], (own - inferred)[:last][use]])
    start = 4 * np.arange(last)
    before = np.vstack([np.zeros(own.shape[1]), market_part])[:last]
    rows = []
    for q in range(1, QUARTERS + 1):
        y = ln_p[start + q] - ln_p[start] - (market_part[np.arange(last) + (q - 1) // 4] - before)
        rows.append((q / 4, *np.linalg.lstsq(x - x.mean(0), y[use] - y[use].mean(), rcond=None)[0]))
    return pd.DataFrame(rows, columns=["sessions", "inferred", "rest"])


def paths(sim: NewsSimulation, frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Profit of every strategy (% of its starting wealth), rebuilt from the trades: by session and by company."""
    names, shares, cash = flows(sim)
    price = closes(sim)
    wealth = frame.groupby("strategy").wealth.sum()[names].to_numpy()
    profit = 100 * (np.cumsum(cash, axis=0) + np.cumsum(shares, axis=0) * price[:, None]) / wealth[:, None]
    by_session = pd.DataFrame(profit.sum(axis=2), columns=names).assign(session=np.arange(1, len(profit) + 1))
    by_company = pd.DataFrame(profit[-1].T, columns=names).assign(company=market()[0].companies())
    return (by_session.melt("session", var_name="strategy", value_name="profit"),
            by_company.melt("company", var_name="strategy", value_name="profit"))


def holders(sim: NewsSimulation) -> pd.DataFrame:
    """Who owns the companies whose price is more than ``AWAY`` above or below their value, after every session."""
    names, shares, _ = flows(sim)
    group = np.array([names.index(s) for s in sim.strategy])
    start = np.zeros(shares.shape[1:])
    np.add.at(start, group, sim.population.shares)
    owned, away = start + np.cumsum(shares, axis=0), np.log(closes(sim) / sim.start_ticks) - sim.true_ln
    out = []
    for side, chosen in (("above", away > AWAY), ("below", away < -AWAY)):
        part = (owned * chosen[:, None]).sum(axis=2) / np.maximum(1, (start.sum(axis=0) * chosen).sum(axis=1))[:, None]
        out.append(pd.DataFrame(100 * part, columns=names).assign(session=np.arange(1, len(part) + 1), side=side, companies=chosen.sum(axis=1)))
    return pd.concat(out)[["session", "side", "companies", *names]]


def prices(sim: NewsSimulation) -> pd.DataFrame:
    """Average log price and value (start = 0) of the companies and their distance, and dollars of the example."""
    price, start = closes(sim), np.array(sim.start_ticks, dtype=float)
    ln_p, j = np.log(price / start), market()[0].companies().index(EXAMPLE)
    return pd.DataFrame({"session": np.arange(1, len(price) + 1), "price": ln_p.mean(1), "value": sim.true_ln.mean(1),
                         "gap_pct": gaps(sim), "example_price": price[:, j] / 100,
                         "example_value": start[j] * np.exp(sim.true_ln[:, j]) / 100})


def knowledge(sim: NewsSimulation) -> dict[str, float]:
    """By strategy, also separately for young and old companies if there are any: ``unknown`` is the average distance (%)
    between the value an investor knows about and the true one, ``useful`` how far (%) an estimate goes on average in the
    direction of the move the news has not told yet, relative to the other companies (100: the whole move)."""
    out = {}
    parts = {"": np.ones(len(sim.assets), dtype=bool)}
    if sim.news.young:
        parts |= {"young_": sim.young, "old_": ~sim.young}
    for kind in {k for k, _, _ in sim._known}:
        for part, chosen in parts.items():
            error = right = moves = 0.0
            for (k, g, wait), known in sim._known.items():
                if k != kind:
                    continue
                share = sim._fraction if wait > sim._whole else 1 - sim._fraction
                error += share * np.abs(known - sim.true_ln)[:, chosen].mean()
                news = sim._known["news", g, wait]
                estimate, move = ((x - news) - (x - news).mean(axis=1, keepdims=True) for x in (known, sim.true_ln))
                right += share * (estimate * move)[:, chosen].mean()
                moves += share * (move ** 2)[:, chosen].mean()
            out[f"{part}unknown_{kind}"] = 100 * float(error) / sim.news.diffusion
            out[f"{part}useful_{kind}"] = 100 * float(right / moves) if moves else np.nan  # nothing is unknown when news is instant
    return out


def _knowledge_job(job: tuple) -> dict:
    key, overrides, seed, first_day = job
    sim = prepare(overrides, seed, first_day)
    known = knowledge(sim)
    return {**key, "window": first_day, "seed": seed, **known, **{f"{x}_control": known[f"{x}_{sim.news.control}"] for x in ("unknown", "useful")}}


def _holders_job(job: tuple) -> pd.DataFrame:
    name, overrides, seed, first_day = job
    return holders(simulate(overrides, seed, first_day)).assign(cell=name, window=first_day, seed=seed)


def _all_knowledge(cells: dict, first_seed: int, workers: int, out: Path) -> None:
    sessions = yaml.safe_load(BASE.read_text(encoding="utf-8"))["n_sessions"]
    grid = [({"diffusion": z, "processing": t}, {"news": {"diffusion": z, "processing": t}}) for z, ts in GRID.items() for t in ts]
    for name, table in (("knowledge", grid), ("known", [({"cell": c}, o or {}) for c, o in cells.items()])):
        jobs = [(key, o, seed, w) for key, o in table for seed in range(first_seed, first_seed + KNOWLEDGE_SEEDS)
                for w in windows(market(o.get("graph", "supply50"))[1], sessions, False)]
        with ProcessPoolExecutor(workers) as pool:
            pd.DataFrame(pool.map(_knowledge_job, jobs)).to_csv(f"{out}_{name}.csv", index=False)


def _job(job: tuple) -> tuple:
    name, overrides, seed, first_day = job
    sim = simulate(overrides, seed, first_day)
    frame = profits(sim)
    key = {"cell": name, "window": first_day, "seed": seed}
    percent = 100 * frame.profit / frame.wealth
    people = percent.groupby(frame.strategy).quantile(QUANTILES).unstack()
    people.columns = [f"q{round(100 * q):02d}" for q in QUANTILES]
    people["positive_pct"] = 100 * (percent > 0).groupby(frame.strategy).mean()
    counts = {f"n_{t}": sim.recorder.rows[t].frame().shape[0] for t in ("orders", "trades", "signals")}
    tables = (response(sim, first_day), *paths(sim, frame), prices(sim), people.reset_index())
    return {**key, **summary(sim, frame), **knowledge(sim), **counts}, *(t.assign(**key) for t in tables)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cells", type=Path)
    parser.add_argument("out", type=Path, help="prefix of the output tables")
    parser.add_argument("--seed", type=int, default=101)
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--knowledge", action="store_true")
    parser.add_argument("--holders", action="store_true")
    args = parser.parse_args()
    cells = yaml.safe_load(args.cells.read_text(encoding="utf-8"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.knowledge:
        _all_knowledge(cells, args.seed, args.workers, args.out)
        return
    first_days = windows(market()[1], yaml.safe_load(BASE.read_text(encoding="utf-8"))["n_sessions"], False)
    jobs = [(name, o or {}, args.seed, w) for name, o in cells.items() for w in first_days]
    if args.holders:
        with ProcessPoolExecutor(args.workers) as pool:
            pd.concat(pool.map(_holders_job, jobs)).to_csv(f"{args.out}_holders.csv", index=False, float_format="%.4f")
        return
    done: list[tuple] = []
    with ProcessPoolExecutor(args.workers) as pool:
        for n, result in enumerate(pool.map(_job, jobs), 1):
            done.append(result)
            if n % 8 == 0:  # a finished cell; the tables can be read while the rest is running
                print(jobs[n - 1][0], flush=True)
                pd.DataFrame([d[0] for d in done]).to_csv(f"{args.out}_runs.csv", index=False)
                for k, name in enumerate(("response", "paths", "companies", "prices", "people"), 1):
                    pd.concat([d[k] for d in done]).to_csv(f"{args.out}_{name}.csv", index=False)


if __name__ == "__main__":
    main()
