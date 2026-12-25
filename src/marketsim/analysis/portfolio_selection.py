"""F17: select fixed-weight baskets on 2021-23 data, then hold through 2024-25."""

from __future__ import annotations

from collections.abc import Iterator
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim import paths
from marketsim.graph.api import DependencyGraph, GraphError
from marketsim.validation.reality import Reality, graph_from_structure, load_reality, real_pairs


def baskets(n: int, k: int) -> np.ndarray:
    """All equally weighted subsets, one per row."""
    indices = np.array(list(combinations(range(n), k)))
    result = np.zeros((len(indices), n))
    result[np.arange(len(indices))[:, None], indices] = 1 / k
    return result


def drawdowns(paths: np.ndarray) -> np.ndarray:
    """Maximum loss from a preceding peak, percent, for each column."""
    return 100 * (1 - paths / np.maximum.accumulate(paths, axis=0)).max(axis=0)


def exposure(graph: DependencyGraph, mode: str) -> np.ndarray:
    names, weights = graph.company_weight_matrix(mode)
    direct = [[graph.parents(c, mode).get(e, 0) for e in graph.externals()] for c in names]
    return np.linalg.solve(np.eye(len(names)) - weights, direct)


def controls(reality: Reality, n: int, seed: int) -> Iterator[DependencyGraph]:
    """Shuffle only corporate edges, retaining all direct commodity links and node degrees."""
    rng = np.random.default_rng(seed)
    pairs, kinds = real_pairs(reality.graph)
    fixed = [(p, c) for p, c in pairs if p in reality.graph.externals()]
    original = [(p, c) for p, c in pairs if p in reality.tickers]
    seen = {frozenset(original)}
    for _ in range(10 * n):
        edges = original.copy()
        for i, j in rng.integers(len(edges), size=(400, 2)):
            (a, b), (c, d) = edges[i], edges[j]
            if a != d and c != b and (a, d) not in edges and (c, b) not in edges:
                edges[i], edges[j] = (a, d), (c, b)
        key = frozenset(edges)
        if key in seen:
            continue
        try:
            graph = graph_from_structure(reality, fixed + edges, kinds, reality.train)
        except GraphError:
            continue
        seen.add(key)
        yield graph
        if len(seen) == n + 1:
            return
    raise ValueError("Too few distinct stable control graphs")


def network_covariance(graph: DependencyGraph, train: pd.DataFrame, mode: str) -> np.ndarray:
    """Propagate both external factors and independent firm-specific residual shocks."""
    names, weights = graph.company_weight_matrix(mode)
    external = graph.externals()
    sample = train[names + external].dropna()
    b = exposure(graph, mode)
    a = np.eye(len(names)) - weights
    shocks = (sample[names].to_numpy() - sample[external].to_numpy() @ b.T) @ a.T
    innovation = np.diag(shocks.var(axis=0, ddof=1))
    inverse = np.linalg.inv(a)
    return b @ sample[external].cov().to_numpy() @ b.T + inverse @ innovation @ inverse.T


def select(out: Path, seed: int = 7301) -> None:
    data = load_reality()
    graph = data.graph
    weights = baskets(len(data.tickers), 4)
    factors = data.train[graph.externals()].dropna().cov().to_numpy()
    historical = data.train[data.tickers].dropna().cov().to_numpy()
    sectors = np.array([graph.nodes[c].bea_code for c in data.tickers])
    distinct = np.array([len(set(sectors[w > 0])) == 4 for w in weights])

    def choose(cov: np.ndarray, restrict: bool = False) -> int:
        risk = ((weights @ cov) * weights).sum(axis=1)
        if restrict:
            risk[~distinct] = np.inf
        return int(risk.argmin())

    def predicted(cov: np.ndarray) -> np.ndarray:
        return 100 * np.sqrt(252 * ((weights @ cov) * weights).sum(axis=1))

    predictions = {"historical": predicted(historical)}
    for mode in ("full", "direct"):
        b = exposure(graph, mode)
        predictions[mode] = predicted(b @ factors @ b.T)
        predictions[mode + "_residual"] = predicted(network_covariance(graph, data.train, mode))
    chosen = {name: int(v.argmin()) for name, v in predictions.items()}
    chosen["distinct_bea"] = choose(historical, True)
    shuffled, residual = [], []
    for g in controls(data, 200, seed):
        b = exposure(g, "full")
        shuffled.append(choose(b @ factors @ b.T))
        residual.append(predicted(network_covariance(g, data.train, "full")))
    shuffled_residual = [int(v.argmin()) for v in residual]
    # Only now evaluate the selected baskets, without rebalancing or transaction costs.
    prices = data.prices.to_numpy()
    paths_test = (prices / prices[0]) @ weights.T
    returns = np.diff(np.log(paths_test), axis=0)
    scores = pd.DataFrame(
        {
            "basket": [" ".join(np.array(data.tickers)[w > 0]) for w in weights],
            "vol": 100 * np.std(returns, axis=0, ddof=1) * np.sqrt(252),
            "mdd": drawdowns(paths_test),
            "return_pct": 100 * (paths_test[-1] - 1),
        }
    )
    rows = []
    for label, idx in chosen.items():
        rows.append({"strategy": label, **scores.loc[idx].to_dict()})
    for label, frame in [
        ("rewired", scores.iloc[shuffled]),
        ("rewired_residual", scores.iloc[shuffled_residual]),
        ("all", scores),
    ]:
        rows.append({"strategy": label, "basket": "mean", **frame.mean(numeric_only=True).to_dict()})
    out.mkdir(parents=True, exist_ok=True)
    ranks = scores.vol.rank()

    def agreement(v: np.ndarray) -> float:
        return float(pd.Series(v).rank().corr(ranks))

    scores.iloc[shuffled_residual].assign(rank_corr=[agreement(v) for v in residual]).to_csv(
        out / "rewired_residual.csv", index=False
    )
    for name, values in predictions.items():
        scores[name] = values
    for row in rows:
        if row["strategy"] in predictions:
            row["rank_corr"] = agreement(predictions[row["strategy"]])
    scores.to_csv(out / "baskets.csv", index=False)
    scores.iloc[shuffled].to_csv(out / "rewired.csv", index=False)
    pd.DataFrame(rows).to_csv(out / "selection.csv", index=False)


if __name__ == "__main__":
    select(paths.runs_dir() / "risk" / "analysis")
