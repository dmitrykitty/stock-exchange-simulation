"""Incremental explanatory power of observed parent returns, conditional on five external factors."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim import paths
from marketsim.data import api
from marketsim.graph.api import load_graph

Links = list[tuple[int, int]]


def shuffle(edges: Links, seed: int, n: int, types: list[bool] | None = None) -> Iterator[Links]:
    """Distinct degree-preserving double-edge switches without loops or duplicate edges."""
    rng = np.random.default_rng(seed)
    seen = {frozenset(edges)}
    for _ in range(10 * n):
        trial = edges.copy()
        pairs = set(trial)
        for i, j in rng.integers(len(trial), size=(30 * len(edges), 2)):
            (p, u), (q, v) = trial[i], trial[j]
            if types is not None and (types[p] != types[q] or types[u] != types[v]):
                continue
            if p == v or q == u or (p, v) in pairs or (q, u) in pairs:
                continue
            pairs.remove((p, u))
            pairs.remove((q, v))
            trial[i], trial[j] = (p, v), (q, u)
            pairs.update([trial[i], trial[j]])
        key = frozenset(pairs)
        if key not in seen:
            seen.add(key)
            yield trial
            if len(seen) == n + 1:
                return
    raise ValueError("Insufficient distinct rewired graphs")


def evaluate(
    sample: pd.DataFrame, names: list[str], factors: list[str], graphs: list[Links], lag: int
) -> np.ndarray:
    """Relative test SSE reduction per target vs the same-day factor-only model."""
    sample = sample[names + factors]
    parents = sample[names].shift(lag)
    valid = sample.notna().all(axis=1) & parents.notna().all(axis=1)
    sample = sample.loc[valid]
    train = sample.index.year <= 2023
    x = np.column_stack([np.ones(len(sample)), sample[factors], parents.loc[valid]])
    y = sample[names].to_numpy()
    offset = len(factors) + 1
    targets = sorted({c for _, c in graphs[0]})
    cache = {}

    def error(child: int, cols: tuple[int, ...]) -> float:
        key = child, cols
        if key not in cache:
            design = x[:, [*range(offset), *(i + offset for i in cols)]]
            b = np.linalg.lstsq(design[train], y[train, child], rcond=None)[0]
            residual = y[~train, child] - design[~train] @ b
            cache[key] = float(residual @ residual)
        return cache[key]

    base = np.array([error(i, ()) for i in targets])
    scores = []
    for edges in graphs:
        incoming = {t: [] for t in targets}
        for p, c in edges:
            incoming[c].append(p)
        loss = np.array([error(i, tuple(sorted(incoming[i]))) for i in targets])
        scores.append(100 * (1 - loss / base))
    return np.array(scores)


def compare(
    out: Path, seed: int = 7401, *, variants: tuple[str, ...] = ("real_v1", "pilot50", "pilot50_matched")
) -> None:
    out.mkdir(exist_ok=True, parents=True)
    daily = api.load_returns_daily().join(np.log1p(api.load_ff49()).add_prefix("FF_")).loc["2021":"2025"]
    results = []
    for key in variants:
        graph = load_graph(key.removesuffix("_matched"))
        names = graph.companies()
        pos = {name: i for i, name in enumerate(names)}
        edges = [(pos[e.parent], pos[e.child]) for e in graph.edges if e.parent in pos]
        types = [x.startswith("FF_") for x in names] if key.endswith("_matched") else None
        graphs = [edges, *shuffle(edges, seed, 200, types)]
        targets = [names[i] for i in sorted({c for _, c in edges})]
        for lag in (0, 1):
            values = evaluate(daily, names, graph.externals(), graphs, lag)
            means = values.mean(axis=1)
            pd.DataFrame(values, columns=targets).to_csv(
                out / f"edges_{key}_{lag}.csv", index_label="graph_id"
            )
            results.append(
                {
                    "graph": key,
                    "lag": lag,
                    "targets": len(targets),
                    "gain": means[0],
                    "better_targets": int((values[0] > 0).sum()),
                    "null_mean": means[1:].mean(),
                    "null95": np.quantile(means[1:], 0.95),
                    "matched_or_better": int((means[1:] >= means[0]).sum()),
                }
            )
    pd.DataFrame(results).to_csv(out / "edge_check.csv", index=False)


if __name__ == "__main__":
    compare(paths.runs_dir() / "risk" / "analysis")
