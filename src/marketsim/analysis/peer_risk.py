"""Test pair risk on future returns, conditional on issuer frequencies and sector mixing."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim.analysis.edge_check import Links, shuffle
from marketsim.graph.api import load_graph
from marketsim.graph.firm50 import returns


def sector_controls(edges: Links, sectors: list[str], seed: int, n: int) -> Iterator[Links]:
    """Accept switches only when the two sources or two targets share a sector."""
    rng = np.random.default_rng(seed)
    seen = {frozenset(edges)}
    for _ in range(10 * n):
        trial = edges.copy()
        pairs = set(edges)
        for i, j in rng.integers(len(edges), size=(30 * len(edges), 2)):
            (p, u), (q, v) = trial[i], trial[j]
            if sectors[p] != sectors[q] and sectors[u] != sectors[v]:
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
    raise ValueError("Too few distinct sector controls")


def risk(cov: np.ndarray, edges: Links) -> float:
    """Root mean pair variance, in annual percentage points."""
    a, b = np.asarray(edges).T
    return 100 * np.sqrt(252 * np.mean((cov[a, a] + cov[b, b] + 2 * cov[a, b]) / 4))


def quartet_weights(edges: Links, n: int) -> np.ndarray:
    """One equally weighted basket per target, with its three incoming peers."""
    w = np.eye(n)
    a, b = np.asarray(edges).T
    w[b, a] = 1
    if not (w.sum(axis=1) == 4).all():
        raise ValueError("Each issuer must have three distinct peers")
    return w / 4


def quartet_risk(cov: np.ndarray, edges: Links) -> float:
    w = quartet_weights(edges, len(cov))
    return 100 * np.sqrt(252 * np.mean(np.sum((w @ cov) * w, axis=1)))


def block_intervals(
    daily: pd.DataFrame, controls: dict[str, list[Links]], out: Path, prefix: str = ""
) -> None:
    """Paired circular block bootstrap of test days, holding graph selection fixed."""
    n = len(daily)
    rng = np.random.default_rng(7403)
    weights = {}
    for kind, samples in controls.items():
        w = np.array([quartet_weights(links, len(daily.columns)) for links in samples])
        weights[kind] = (w.transpose(0, 2, 1) @ w).mean(axis=0) / w.shape[1]
    # The diagonals cancel because the marginal frequency of each ticker is fixed.
    for h in weights.values():
        np.testing.assert_allclose(np.diag(h), np.diag(weights["peer"]))
    x = daily.to_numpy()
    results = []
    for length in (5, 20, 60):
        start = rng.integers(n, size=(5000, (n + length - 1) // length))
        ix = ((start[:, :, None] + np.arange(length)) % n).reshape(len(start), -1)[:, :n]
        # Center each draw using its own sample means, without materializing price cubes.
        counts = np.asarray([np.bincount(row, minlength=n) for row in ix])
        means = counts @ x / n
        values = {}
        for k, h in weights.items():
            raw = counts @ ((x @ h) * x).sum(axis=1)
            corrected = raw - n * ((means @ h) * means).sum(axis=1)
            values[k] = 100 * np.sqrt(252 * corrected / (n - 1))
        cov = daily.cov().to_numpy()
        point = {k: 100 * np.sqrt(252 * (cov * h).sum()) for k, h in weights.items()}
        for k in ("degree", "sector"):
            lo, hi = np.quantile(values["peer"] - values[k], [0.025, 0.975])
            results.append(
                {
                    "block": length,
                    "control": k,
                    "peer": point["peer"],
                    "reference": point[k],
                    "difference": point["peer"] - point[k],
                    "lo": lo,
                    "hi": hi,
                }
            )
    pd.DataFrame(results).to_csv(out / f"{prefix}quartet_bootstrap.csv", index=False)


def holdout_returns(out: Path, names: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load complete months only. Prioritize the original vendor for overlapping files."""
    import json

    from marketsim import paths
    from marketsim.data import api, schemas

    sources = json.loads((paths.mapping_dir() / "firm50_holdout.json").read_text())
    observed = {}
    reverse = {}
    diagnostics = []
    for folder, source in sources.items():
        for symbol in source["files"]:
            p = api.read_table(schemas.STOCKS_CLOSE_ADJ, path=paths.raw_dir() / folder / f"{symbol}.csv")[
                symbol
            ]
            if (
                len(p) != 230
                or not np.isfinite(p).all()
                or (p <= 0).any()
                or p.index[0] != pd.Timestamp("2025-12-31")
                or p.index[-1] != pd.Timestamp("2026-11-30")
            ):
                raise ValueError(f"Bad holdout data for {symbol}")
            r = p.pct_change(fill_method=None).iloc[1:]
            reverse[symbol] = r
            if symbol in observed:
                diagnostics.append(
                    {
                        "ticker": symbol,
                        "corr": r.corr(observed[symbol]),
                        "max_diff": (r - observed[symbol]).abs().max(),
                    }
                )
            else:
                observed[symbol] = r
    daily = pd.DataFrame(observed)[names]
    if daily.shape != (229, 50) or daily.isna().any().any():
        raise ValueError("Incomplete holdout panel")
    pd.DataFrame(diagnostics).to_csv(out / "holdout_check.csv", index=False)
    return daily, pd.DataFrame(reverse)[names]


def run(out: Path) -> None:
    g = load_graph("firm50")
    names = g.companies()
    sectors = [g.nodes[name].bea_code[:2] for name in names]
    edges = [(names.index(e.parent), names.index(e.child)) for e in g.edges if e.parent in names]
    controls = {
        "peer": [edges],
        "degree": list(shuffle(edges, 7401, 200)),
        "sector": list(sector_controls(edges, sectors, 7402, 200)),
    }
    # Rebalance equal dollar weights each day. Retain both occurrences of reciprocal pairs.
    daily = np.expm1(returns().loc["2024":"2025", names].dropna())
    block_intervals(daily, controls, out)
    holdout, alternate = holdout_returns(out, names)
    holdout.cov().to_csv(out / "holdout_covariance.csv", index_label="ticker")
    pd.DataFrame(
        [
            (kind, idx, names[a], names[b])
            for kind, samples in controls.items()
            for idx, links in enumerate(samples)
            for a, b in links
        ],
        columns=["kind", "graph", "source", "target"],
    ).to_csv(out / "risk_links.csv", index=False)
    block_intervals(holdout, controls, out, "holdout_")
    block_intervals(alternate, controls, out, "alternate_")
    portfolios = []
    for j, name in enumerate(names):
        stocks = [name, *[names[i] for i, t in edges if t == j]]
        portfolios.append(
            {
                "target": name,
                "peers": " ".join(stocks[1:]),
                "holdout_volatility": 100 * np.sqrt(252) * holdout[stocks].mean(axis=1).std(),
                "volatility": 100 * np.sqrt(252) * daily[stocks].mean(axis=1).std(),
            }
        )
    pd.DataFrame(portfolios).to_csv(out / "quartets.csv", index=False)
    rows = []
    for period, frame in [
        ("2024", daily.loc["2024"]),
        ("2025", daily.loc["2025"]),
        ("both", daily),
        ("2026", holdout),
    ]:
        cov = frame.cov().to_numpy()
        for kind, samples in controls.items():
            for idx, links in enumerate(samples):
                rows.append(
                    {
                        "period": period,
                        "days": len(frame),
                        "kind": kind,
                        "graph": idx,
                        "risk": risk(cov, links),
                        "quartet": quartet_risk(cov, links),
                    }
                )
    pd.DataFrame(rows).to_csv(out / "pair_risk.csv", index=False)
    pairs = Counter(tuple(sorted((names[a], names[b]))) for a, b in edges)
    pd.DataFrame(
        [
            {
                "stock_a": a,
                "stock_b": b,
                "multiplicity": m,
                "volatility": 100 * np.sqrt(252) * ((daily[a] + daily[b]) / 2).std(),
            }
            for (a, b), m in sorted(pairs.items())
        ]
    ).to_csv(out / "linked_pairs.csv", index=False)
