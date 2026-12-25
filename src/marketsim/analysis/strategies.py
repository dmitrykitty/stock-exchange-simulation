"""Strategy study: how much every strategy earns, and what knowing the dependency graph is worth.

``python -m marketsim.analysis.strategies CELLS.yaml OUT.csv [--calibration] [--seeds 4] [--workers 10]``

A cells file maps a cell name to overrides ``{agents: {...}, news: {...}, graph: name}`` of configs/strategies/base.yaml. Every
cell is run on every historical window (120 trading days that do not overlap) with every seed; the windows are the
independent observations, seeds only average out the noise inside a window.

Profit of an investor = final wealth minus the value its starting portfolio would have had if it had never traded, both
at final market prices, in percent of the starting wealth. Trading only moves money between participants, so the
profits of all of them, market makers included, add up to zero; that is asserted in every run. ``real_*`` is the same
profit with the shares held at the end counted at their true value instead of the simulated price. ``net_*`` is the
profit after a commission on every trade; market makers do not pay it. With young companies (``news.young``)
``young_*`` and ``old_*`` split the profit between them and the other companies. gaps_OUT.csv gets the distance of prices from
values after every session.
"""

from __future__ import annotations

import argparse
import copy
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from marketsim import paths
from marketsim.experiments.config import RunConfig
from marketsim.graph.api import load_graph
from marketsim.graph.report50 import History, history
from marketsim.sim.news import CONTROLS, NewsSettings, NewsSimulation
from marketsim.sim.settings import AgentSettings

# 97.5% quantiles of Student's t for 1..12 degrees of freedom (windows - 1).
T975 = (12.7062, 4.3027, 3.1824, 2.7764, 2.5706, 2.4469, 2.3646, 2.3060, 2.2622, 2.2281, 2.2010, 2.1788)
BASE = paths.PROJECT_ROOT / "configs" / "strategies" / "base.yaml"


@lru_cache(maxsize=2)
def market(name: str = "supply50") -> tuple:
    graph = load_graph(name)
    return graph, history(graph.companies())


def windows(h: History, sessions: int, calibration: bool) -> list[int]:
    """First days of the non-overlapping windows before (calibration) or after the cutoff of the graph."""
    days = np.flatnonzero(h.build if calibration else ~h.build)
    return list(range(int(days[0]), int(days[-1]) - sessions + 2, sessions))


def prepare(overrides: dict, seed: int, first_day: int, backend: str = "cpp") -> NewsSimulation:
    raw = copy.deepcopy(yaml.safe_load(BASE.read_text(encoding="utf-8")))
    for part in ("agents", "news"):
        raw[part].update(overrides.get(part, {}))
    name = overrides.get("graph", "supply50")
    config = RunConfig(name="strategies", exchange_backend=backend, graph=name, external="real",
                       use_market_index=True, n_sessions=overrides.get("n_sessions", raw["n_sessions"]),
                       warmup_sessions=0, sample_dt=0.25, agents=raw["agents"]).validate()
    graph, h = market(name)
    return NewsSimulation(config, AgentSettings.from_dict(raw["agents"], graph_mode=True), seed, graph,
                          NewsSettings(**raw["news"]), h, first_day)


def simulate(overrides: dict, seed: int, first_day: int, backend: str = "cpp") -> NewsSimulation:
    simulation = prepare(overrides, seed, first_day, backend)
    simulation.execute()
    return simulation


def profits(sim: NewsSimulation) -> pd.DataFrame:
    """One row per participant: strategy, starting wealth, profit, profit at true values and value traded (cents)."""
    price = np.array([h[-1] for h in sim._history_prices], dtype=np.int64)
    start = np.array(sim.start_ticks, dtype=np.int64)
    shares, cash = sim.population.shares, sim.population.cash
    end = [sim.gateway.portfolio(a) for a in range(len(sim.strategy))]
    gained = np.array([p.cash_available + p.cash_reserved for p in end]) - cash + sim.fees  # before the commission
    bought = np.array([p.shares_available + p.shares_reserved for p in end]) - shares
    profit = gained + bought @ price
    if profit.sum() != 0:
        raise AssertionError("trading created or destroyed money")
    traded = np.zeros(len(sim.strategy))
    fills = sim.recorder.rows["trades"].frame()
    value = (fills.price * fills.qty).to_numpy(dtype=float)
    for side in ("taker_owner", "maker_owner"):
        np.add.at(traded, fills[side].to_numpy(), value)
    return pd.DataFrame({"strategy": sim.strategy, "wealth": cash + shares @ start, "profit": profit,
                         "real": gained + bought @ (start * np.exp(sim.true_ln[-1])), "traded": traded})


def flows(sim: NewsSimulation) -> tuple[list[str], np.ndarray, np.ndarray]:
    """Strategies, and the shares and cash they got from trades in every session: (sessions, strategies, companies)."""
    names = sorted(set(sim.strategy))
    group = np.array([names.index(s) for s in sim.strategy])
    fills = sim.recorder.rows["trades"].frame()
    session = np.minimum(fills.t.to_numpy().astype(int), sim.config.n_sessions - 1)
    asset, qty, side = fills.asset.to_numpy(), fills.qty.to_numpy(), fills.taker_side.to_numpy()
    shares = np.zeros((sim.config.n_sessions, len(names), len(sim.assets)))
    cash = np.zeros((sim.config.n_sessions, len(names), len(sim.assets)))
    for owner, sign in ((fills.taker_owner.to_numpy(), side), (fills.maker_owner.to_numpy(), -side)):
        np.add.at(shares, (session, group[owner], asset), sign * qty)
        np.add.at(cash, (session, group[owner], asset), -sign * qty * fills.price.to_numpy())
    return names, shares, cash


def closes(sim: NewsSimulation) -> np.ndarray:
    """(sessions, companies): price at the end of every session. The history starts with the start price and the price
    at time 0 and goes on every quarter of a session; the last entry is the end of the run."""
    return np.array(sim._history_prices, dtype=float)[:, 5::4].T


def gaps(sim: NewsSimulation) -> np.ndarray:
    """Average distance of price from value (%) at the end of every session."""
    return 100 * np.abs(np.log(closes(sim) / sim.start_ticks) - sim.true_ln).mean(axis=1)


def market_facts(sim: NewsSimulation) -> dict[str, float]:
    """How close prices stay to real values, and basic properties of simulated daily returns."""
    ln_p, true = np.log(closes(sim) / sim.start_ticks), sim.true_ln
    r = np.diff(ln_p, axis=0)
    real = np.diff(true, axis=0)
    z = (r - r.mean(0)) / r.std(0)
    return {"gap_pct": 100 * float(np.abs(ln_p - true).mean()), "vol_ratio": float(r.std() / real.std()),
            "excess_kurtosis": float((z ** 4).mean() - 3),
            "autocorr1": float(np.mean([np.corrcoef(x[1:], x[:-1])[0, 1] for x in r.T])),
            "corr_with_real": float(np.corrcoef(r.ravel(), real.ravel())[0, 1])}


def _job(job: tuple) -> dict:
    name, overrides, seed, first_day = job
    sim = simulate(overrides, seed, first_day)
    key = {"cell": name, "window": first_day, "seed": seed}
    return {**key, **summary(sim, profits(sim))}, {**key, **{f"s{k}": g for k, g in enumerate(gaps(sim), 1)}}


def summary(sim: NewsSimulation, frame: pd.DataFrame) -> dict[str, float]:
    """Market facts of one run, and profit and turnover of every strategy in % and multiples of starting wealth."""
    total = frame.groupby("strategy")[["profit", "real", "wealth", "traded"]].sum()
    row = market_facts(sim)
    row |= {f"profit_{s}": 100 * v.profit / v.wealth for s, v in total.iterrows()}
    row |= {f"real_{s}": 100 * v.real / v.wealth for s, v in total.iterrows()}
    if sim.news.young:
        names, shares, cash = flows(sim)
        by_company = cash.sum(axis=0) + shares.sum(axis=0) * closes(sim)[-1]
        for s, gained in zip(names, by_company):
            row |= {f"young_{s}": 100 * gained[sim.young].sum() / total.wealth[s],
                    f"old_{s}": 100 * gained[~sim.young].sum() / total.wealth[s]}
    row |= {f"turnover_{s}": v.traded / v.wealth for s, v in total.iterrows()}
    fee = sim.news.commission
    row |= {f"net_{s}": 100 * (v.profit - fee * v.traded * (s != "market_maker")) / v.wealth for s, v in total.iterrows()}
    return row


def interval(frame: pd.DataFrame, value: pd.Series) -> tuple[float, float, float, int, int]:
    """Mean, 95% t-interval over window means, and the number of windows with a positive mean."""
    by_window = value.groupby(frame["window"]).mean().to_numpy()
    mean, n = float(by_window.mean()), len(by_window)
    half = float(T975[n - 2] * by_window.std(ddof=1) / np.sqrt(n)) if n > 1 else float("nan")
    return mean, mean - half, mean + half, int((by_window > 0).sum()), n


def report(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for cell, part in frame.groupby("cell", sort=False):
        values = {c.removeprefix("profit_"): part[c] for c in part if c.startswith("profit_") and part[c].notna().all()}
        if "graph" in values:
            values["graph - news"] = part.profit_graph - part.profit_news
            for control in sorted(set(CONTROLS) & set(values)):
                values[f"graph - {control}"] = part.profit_graph - part[f"profit_{control}"]
        for name, value in values.items():
            rows.append((cell, name, *interval(part, value)))
    return pd.DataFrame(rows, columns=["cell", "quantity", "mean", "low", "high", "positive", "windows"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cells", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--calibration", action="store_true")
    parser.add_argument("--seeds", type=int, default=4)
    parser.add_argument("--first-seed", type=int, default=1)
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    cells = yaml.safe_load(args.cells.read_text(encoding="utf-8"))
    sessions = yaml.safe_load(BASE.read_text(encoding="utf-8"))["n_sessions"]
    jobs = [(name, o or {}, seed, w) for name, o in cells.items()
            for seed in range(args.first_seed, args.first_seed + args.seeds)
            for w in windows(market((o or {}).get("graph", "supply50"))[1], sessions, args.calibration)]
    with ProcessPoolExecutor(args.workers) as pool:
        rows, paths_of_gaps = zip(*pool.map(_job, jobs))
    frame = pd.DataFrame(rows)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(args.out, index=False)
    pd.DataFrame(paths_of_gaps).to_csv(args.out.with_name(f"gaps_{args.out.name}"), index=False, float_format="%.4f")
    print(report(frame).round(3).to_string(index=False))
    print(frame.groupby("cell", sort=False)[["gap_pct", "vol_ratio", "excess_kurtosis", "autocorr1",
                                               "corr_with_real"]].mean().round(3).to_string())


if __name__ == "__main__":
    main()
