"""Series added after the independent review of the strategy study, and the runs behind its last two figures.

``python -m marketsim.analysis.strategy_checks PART OUT.csv [--workers 10]`` with one of these parts:

- ``information``  the cells of configs/strategies/information.yaml: the graph against as many companies chosen from
  prices, and what speeds prices up when more investors know the graph. Every window has seeds of its own, so its news
  arrive in an order of its own. The second table, ``response_OUT.csv``, has the price responses of
  ``strategy_details.response``, also (``part`` = peers, old_graph) for the moves these controls can infer.
- ``tempo``        the cells of configs/strategies/tempo.yaml: when prices speed up the most if the news spreads faster or
  more slowly. Same two tables, seeds of its own.
- ``placebo``      the cells of configs/strategies/placebo.yaml: investors who use the graph on what the partners did long
  ago, against those who use it on today's moves. Same two tables, seeds of its own.
- ``fees``         the cells of configs/strategies/fees.yaml: the commission taken from the wallets during the run, with and
  without investors who leave out trades that do not pay. Same two tables, first seed of ``information``.
- ``capital``      trend followers: their number and their share of the wealth changed separately.
- ``horizons``     trend followers who look back 10, 20 or 40 sessions instead of all 20.
- ``long``         the wave followed for 240 sessions instead of 120 (the windows overlap).
- ``transfer``     after the wave the trend followers lose what they gained (``ARMS``).
- ``wealth``       share of the investors' wealth held by every strategy, session by session.
- ``horizon``      the same in one uninterrupted run over all windows (960 sessions), with 5 or 10% trend followers.
- ``opening``      real prices, no simulation: how a silent supplier moves before and after the opening of the
  exchange when its customer has published results.

All parts but the first four use the seeds of the main study and are compared with its runs. Expectations written before
the runs are in docs/plans/strategies_protocol.md.
"""

from __future__ import annotations

import argparse
import copy
import json
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from marketsim import paths
from marketsim.analysis.strategies import gaps, market, prepare, profits, simulate, summary, windows
from marketsim.analysis.strategy_details import response
from marketsim.graph.report50 import raw_dir, slopes
from marketsim.graph.supply50 import layers
from marketsim.sim.news import NewsSimulation

CONFIGS = paths.PROJECT_ROOT / "configs" / "strategies"
SESSIONS, SEEDS = 120, (101, 102, 103)
MARKETS = {"": {}, "rich_": {"agents": {"one_sided": "last", "market_maker_spread_ticks": 70,
                                        "market_maker_cash_cents": 4_000_000_000}}}
# Who gives in the middle of the calm after the wave. The value is the same in both transfers; orders are withdrawn in
# all arms but the last.
ARMS = ("trend", "switcher", "cancel", "none")
GET = ("graph", "news", "wrong_graph", "contrarian", "constant_mix")
CAPITAL = {"many_poor": (80, 0.10), "few_rich": (50, 0.16)}  # number of trend followers, share of the wealth
HORIZONS = (10, 20, 40)
FIRST_SEED = {"information": 0, "tempo": 2, "placebo": 4, "fees": 0}  # of a window, see own_seed
UNSTABLE_WINDOWS = (1978, 1498)  # the windows that did not stay calm after the wave


@lru_cache(maxsize=1)
def cells() -> dict[str, dict]:
    files = [CONFIGS / f"{name}.yaml" for name in ("main", "stability", "rich_makers")]
    return {k: v or {} for f in files for k, v in yaml.safe_load(f.read_text(encoding="utf-8")).items()}


def with_market(prefix: str, overrides: dict) -> dict:
    """The same change on the base market or, with ``rich_``, under the second price rule."""
    out = copy.deepcopy(overrides)
    out["agents"] = {**MARKETS[prefix].get("agents", {}), **out.get("agents", {})}
    return out


def own_seed(window: int, first_day: int, k: int) -> int:
    """Seed ``k`` of a window; no two windows share one. The variants of a cells file share them."""
    return 500 + 10 * ((window - first_day) // SESSIONS) + k


# ----- moving wealth ------------------------------------------------------------------------------------------
def wealth(sim: NewsSimulation) -> np.ndarray:
    """Wealth of every participant now, at market prices (cents)."""
    g, price = sim.gateway, np.array([sim._price(j) for j in range(len(sim.assets))], dtype=np.int64)
    return g._cash_avail + g._cash_resv + (g._shares_avail + g._shares_resv) @ price


def _split(total: int, weight: np.ndarray) -> np.ndarray:
    out = np.floor(weight / weight.sum() * total).astype(np.int64)
    out[np.argsort(-weight)[:int(total - out.sum())]] += 1
    return out


def move(sim: NewsSimulation, donors: np.ndarray, receivers: np.ndarray, value: float) -> None:
    """Take cash and shares worth ``value`` from the donors, each in proportion to what it has, and give them to the
    receivers in proportion to their wealth. Nobody involved may have open orders."""
    g, now = sim.gateway, wealth(sim)
    part, weight = value / now[donors].sum(), now[receivers].astype(float)
    before = g._cash_avail.sum(), g._shares_avail.sum()
    cash = np.floor(g._cash_avail[donors] * part).astype(np.int64)
    g._cash_avail[donors] -= cash
    g._cash_avail[receivers] += _split(int(cash.sum()), weight)
    for j in range(len(sim.assets)):
        has = g._shares_avail[donors, j]
        given = np.minimum(_split(round(has.sum() * part), has.astype(float) + 1e-9), has)
        g._shares_avail[donors, j] -= given
        g._shares_avail[receivers, j] += _split(int(given.sum()), weight)
    if before != (g._cash_avail.sum(), g._shares_avail.sum()):
        raise AssertionError("the transfer created or destroyed something")
    g.check_invariants()


def share_of(sim: NewsSimulation, strategy: str) -> float:
    """Share of the investors' wealth held by one strategy."""
    kind, now = np.array(sim.strategy), wealth(sim)
    return float(now[kind == strategy].sum() / now[kind != "market_maker"].sum())


# ----- parts --------------------------------------------------------------------------------------------------
def _key(cell: str, window: int, seed: int) -> dict:
    return {"cell": cell, "window": window, "seed": seed}


def _path(sim: NewsSimulation) -> dict[str, float]:
    return {f"s{k}": g for k, g in enumerate(gaps(sim), 1)}


def _information(job: tuple) -> tuple[dict, pd.DataFrame]:
    cell, overrides, window, seed = job
    sim = simulate(overrides, seed, window)
    parts = ["graph"] + [sim.news.control] * (sim.news.control in ("peers", "old_graph"))
    answer = pd.concat([response(sim, window, kind).assign(part=kind) for kind in parts])
    return {**_key(cell, window, seed), **summary(sim, profits(sim))}, answer.assign(**_key(cell, window, seed))


def _capital(job: tuple) -> dict:
    prefix, cell, window, seed = job
    count, target = CAPITAL[cell]
    sim = prepare(with_market(prefix, {"agents": {"trend": 50 + count, "noise": 150 - count}}), seed, window)
    kind = np.array(sim.strategy)
    trend, noise = np.flatnonzero(kind == "trend"), np.flatnonzero(kind == "noise")
    extra = (target - share_of(sim, "trend")) * wealth(sim)[kind != "market_maker"].sum()
    move(sim, *((noise, trend) if extra > 0 else (trend, noise)), abs(extra))
    sim.population.cash[:], sim.population.shares[:] = sim.gateway._cash_avail, sim.gateway._shares_avail
    start = 100 * share_of(sim, "trend")
    sim.execute()
    return {**_key(prefix + cell, window, seed), "trend_start": start, **summary(sim, profits(sim)), **_path(sim)}


def _plain(job: tuple) -> dict:
    cell, overrides, window, seed = job
    sim = simulate(overrides, seed, window)
    return {**_key(cell, window, seed), **summary(sim, profits(sim)), **_path(sim)}


def _transfer(job: tuple) -> dict:
    """At session 90 the excess of the trend followers over their share of wealth at session 30 changes hands. Orders
    of all groups that could be touched are withdrawn first."""
    cell, window, seed, arm = job
    sim = prepare(cells()[cell], seed, window)
    sim.start()
    sim.advance(30.0)
    share, info = share_of(sim, "trend"), {}
    sim.advance(90.0)
    if arm != "none":
        kind = np.array(sim.strategy)
        for a in np.flatnonzero(np.isin(kind, (*GET, "trend", "switcher"))):
            for order in sorted(sim._open[a]):
                sim._withdraw(int(a), order, 90.0, "order_cancelled")
        now, before = wealth(sim), 100 * share_of(sim, "trend")
        total = now[kind != "market_maker"].sum()
        extra = max(0.0, now[kind == "trend"].sum() - share * total)
        info = {"trend_before": before, "trend_after": before, "moved_pct": 0.0, "moved_real": 0.0}
        if arm != "cancel":
            donors = np.flatnonzero(kind == arm)
            move(sim, donors, np.flatnonzero(np.isin(kind, GET)), extra)
            info |= {"trend_after": 100 * share_of(sim, "trend"), "moved_pct": 100 * extra / total,
                     "moved_real": 100 * (now[donors].sum() - wealth(sim)[donors].sum()) / total}
    sim.advance(float(SESSIONS))
    sim.finish()
    return {**_key(cell, window, seed), "arm": arm, "trend_30": 100 * share, **info, **_path(sim)}


def _wealth(job: tuple) -> pd.DataFrame:
    """Shares of the investors' wealth (%) by strategy after every session, at prices and at values."""
    cell, window, seed, sessions = job
    sim = prepare({**cells()[cell], "n_sessions": sessions}, seed, window)
    kind, rows = np.array(sim.strategy), []
    investor, g = kind != "market_maker", sim.gateway
    sim.start()
    for t in range(1, sessions + 1):
        sim.advance(float(t))
        price = np.array([sim._price(j) for j in range(len(sim.assets))], dtype=float)
        value = np.array(sim.start_ticks) * np.exp(sim.true_ln[t - 1])
        cash, shares = g._cash_avail + g._cash_resv, g._shares_avail + g._shares_resv
        row = {**_key(cell, window, seed), "session": t}
        for name, at in (("price", price), ("value", value)):
            now = cash + shares @ at
            row |= {f"{name}_{k}": 100 * now[kind == k].sum() / now[investor].sum() for k in sorted(set(kind))}
        rows.append(row)
    sim.finish()
    return pd.DataFrame(rows).assign(gap=gaps(sim))


def day_and_night(name: str) -> tuple[np.ndarray, np.ndarray]:
    """(days, companies): own moves from the last close to the opening and from the opening to the close (log)."""
    h = market(name)[1]
    parts = {}
    for t in [*h.names, "SPY"]:
        data = json.loads((raw_dir() / "prices" / f"{t}.json").read_text())["chart"]["result"][0]
        day = pd.to_datetime(data["timestamp"], unit="s", utc=True).tz_convert("America/New_York").strftime("%Y-%m-%d")
        quote = data["indicators"]["quote"][0]
        moved = pd.Series(np.log(np.array(quote["close"], dtype=float) / np.array(quote["open"], dtype=float)), index=day)
        parts[t] = moved[~moved.index.duplicated()].reindex(h.days).to_numpy()
    session = np.column_stack([parts[t] - b * parts["SPY"] for t, b in zip(h.names, h.beta)])
    return h.own - session, session


def opening(name: str, min_move: float = 0.03) -> pd.DataFrame:
    """One row per silent supplier on a day after 2022 on which a customer opened at least ``min_move`` away from its
    last close (own move) because of its results. Moves of both in the direction of the customer's, in %; ``next`` is the
    supplier's whole move on the next day."""
    graph, h = market(name)
    sells, slope = layers(h.names, graph.meta["links"])["sells"], slopes(h)
    night, session = day_and_night(name)
    rows = []
    for t in np.flatnonzero(~h.build):
        for j in np.flatnonzero(h.report[t] & (np.abs(night[t]) >= min_move)):
            sign = np.sign(night[t, j])
            for i in np.flatnonzero(sells[:, j] & ~h.report[t]):
                rows.append({"graph": name, "day": h.days[t], "customer": h.names[j], "supplier": h.names[i],
                             "expected": 100 * slope[i, j] * night[t, j] * sign,
                             "customer_night": 100 * night[t, j] * sign, "customer_session": 100 * session[t, j] * sign,
                             "night": 100 * night[t, i] * sign, "session": 100 * session[t, i] * sign,
                             "next": 100 * h.own[t + 1, i] * sign if t + 1 < len(h.days) else np.nan})
    return pd.DataFrame(rows)


def clustered(frame: pd.DataFrame, column: str, by: str = "day") -> tuple[float, float]:
    """Mean and its standard error; observations of one day (or of one customer) are not independent."""
    x = frame[column]
    groups, n = (x - x.mean()).groupby(frame[by]).sum(), frame[by].nunique()
    return float(x.mean()), float(np.sqrt((groups ** 2).sum() * n / (n - 1)) / len(x))


# ----- command ------------------------------------------------------------------------------------------------
def _run(work: Callable, jobs: list[tuple], workers: int) -> list:
    out = []
    with ProcessPoolExecutor(workers, max_tasks_per_child=4) as pool:
        for n, result in enumerate(pool.map(work, jobs), 1):
            out.append(result)
            if n % 16 == 0 or n == len(jobs):
                print(f"{n} of {len(jobs)}", flush=True)
    return out


def _information_jobs(part: str = "information") -> list[tuple]:
    jobs, used = [], FIRST_SEED[part]
    for cell, spec in yaml.safe_load((CONFIGS / f"{part}.yaml").read_text(encoding="utf-8")).items():
        for name, prefix in (("supply50", ""), ("supply50b", "other_")):
            if name in spec["graphs"]:
                first = windows(market(name)[1], SESSIONS, False)
                overrides = {"graph": name, "agents": spec.get("agents", {}), "news": spec.get("news", {})}
                jobs += [(prefix + cell, overrides, w, own_seed(w, first[0], k)) for k in range(used, used + spec["seeds"]) for w in first]
    return jobs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("part", choices=(*FIRST_SEED, "capital", "horizons", "long", "transfer", "wealth", "horizon", "opening"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    days = windows(market()[1], SESSIONS, False)
    if args.part == "opening":
        pd.concat(map(opening, ("supply50", "supply50b"))).to_csv(args.out, index=False, float_format="%.4f")
    elif args.part in FIRST_SEED:
        rows, answers = zip(*_run(_information, _information_jobs(args.part), args.workers))
        pd.DataFrame(rows).to_csv(args.out, index=False)
        pd.concat(answers).to_csv(args.out.with_name(f"response_{args.out.name}"), index=False)
    elif args.part == "wealth":
        jobs = [(c, w, SEEDS[0], SESSIONS) for c in ("pulse_30", "base", "rich_pulse_30") for w in days]
        pd.concat(_run(_wealth, jobs, args.workers)).to_csv(args.out, index=False)
    elif args.part == "horizon":
        jobs = [(c, days[0], s, SESSIONS * len(days)) for c in ("base", "trend_5") for s in SEEDS]
        pd.concat(_run(_wealth, jobs, args.workers)).to_csv(args.out, index=False)
    else:
        if args.part == "capital":
            work, jobs = _capital, [(p, c, w, s) for p in MARKETS for c in CAPITAL for s in SEEDS for w in days]
        elif args.part == "horizons":
            crowd = {f"horizons_{x // 5}": {"agents": {"trend": 50 + x, "noise": 150 - x}, "news": {"trend_horizons": HORIZONS}}
                     for x in (80, 100, 125)}
            work, jobs = _plain, [(p + c, with_market(p, o), w, SEEDS[0]) for p in MARKETS for c, o in crowd.items() for w in days]
        elif args.part == "long":
            n, total = 2 * SESSIONS, len(market()[1].days)
            work, jobs = _plain, [(f"long_{c}", {**cells()[c], "n_sessions": n}, w, SEEDS[0]) for c in
                                  ("base", "pulse_30", "rich_base", "rich_pulse_30") for w in days if w + n <= total]
        else:
            seeds = {UNSTABLE_WINDOWS[0]: (*SEEDS, 401, 402, 403, 404), UNSTABLE_WINDOWS[1]: SEEDS}
            work, jobs = _transfer, [(c, w, s, a) for w in seeds for a in ARMS for c in ("pulse_30", "rich_pulse_30") for s in seeds[w]]
        pd.DataFrame(_run(work, jobs, args.workers)).to_csv(args.out, index=False)


if __name__ == "__main__":
    main()
