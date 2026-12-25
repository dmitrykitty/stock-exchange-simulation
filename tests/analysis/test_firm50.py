"""Consistency of the company graph, matched design and passive portfolios."""

import json
from collections import Counter
from itertools import product

import numpy as np
import pandas as pd

from marketsim import paths
from marketsim.analysis.market50 import distances
from marketsim.analysis.peer_risk import quartet_risk, quartet_weights, sector_controls
from marketsim.analysis.portfolio_selection import baskets
from marketsim.experiments.config import expand, load_config
from marketsim.graph.api import load_graph
from marketsim.graph.firm50 import EXTRA, OVERLAP, select_peers


def test_company_universe() -> None:
    g = load_graph("firm50")
    base = set(load_graph("real_v1").companies())
    manifest = json.loads((paths.mapping_dir() / "firm50_sources.json").read_text())
    assert set(manifest["files"]) == set(EXTRA) | set(OVERLAP)
    assert set(OVERLAP) <= base
    assert len(g.companies()) == 50
    assert set(g.companies()) == base | set(EXTRA)
    assert not any(c.startswith("FF") for c in g.companies())
    assert Counter(distances(g).values()) == {-1: 34, 0: 1, 1: 6, 2: 7, 3: 1, 4: 1}
    edges = [(e.parent, e.child) for e in g.edges if e.parent in g.companies()]
    assert len(set(edges)) == len(edges) == 150
    assert all(a != b for a, b in edges)
    assert np.count_nonzero(g.company_weight_matrix()[1]) == 150


def test_matched_design() -> None:
    specs = list(expand(load_config(paths.PROJECT_ROOT / "configs/firm50/cascade50.yaml")))
    assert len(specs) == 144
    keys = set()
    for spec in specs:
        assert spec.config.graph == "firm50"
        a = spec.config.agents
        shock = a["company_shock"]
        assert shock["asset"] == "NVDA" and shock["time"] == 10
        assert a["risk_limit"] == 0.05
        keys.add((spec.seed, a["ownership"], a["risk_limit_share"], shock["change"]))
    assert keys == set(product(range(8101, 8113), ["clustered", "shuffled"], [0, 0.5, 1], [0, -0.5]))


def test_all_passive_portfolios() -> None:
    n = list(distances(load_graph("firm50")).values()).count(-1)
    w = baskets(n, 4)
    assert w.shape == (46376, 34)
    assert np.all((w > 0).sum(axis=0) == 5456)
    assert np.all(w.sum(axis=1) == 1)
    v = np.arange(n) - 13
    assert np.isclose((w @ v).mean(), v.mean())


def test_training_window_is_isolated() -> None:
    rng = np.random.default_rng(99)
    idx = pd.bdate_range("2021-01-01", "2025-12-31")
    sample = pd.DataFrame(rng.normal(size=(len(idx), 6)), index=idx, columns=list("ABCDEm"))
    sample["B"] += 2 * sample["A"]
    selected = select_peers(sample, list("ABCDE"), ["m"])
    assert ("B", "A") in selected
    sample.loc["2024":, "B"] = -1000 * sample.loc["2024":, "A"]
    assert select_peers(sample, list("ABCDE"), ["m"]) == selected
    assert select_peers(sample, list("EDCBA"), ["m"]) == selected


def test_sector_switches_and_annual_risk() -> None:
    g = load_graph("firm50")
    names = g.companies()
    sector = [g.nodes[c].bea_code[:2] for c in names]
    links = [(names.index(e.parent), names.index(e.child)) for e in g.edges if e.parent in names]
    controls = list(sector_controls(links, sector, 7402, 4))
    assert len({frozenset(edges) for edges in [links, *controls]}) == 5
    for edges in controls:
        assert len(set(edges)) == 150
        assert all(i != j for i, j in edges)
        assert Counter(i for i, j in edges) == Counter(i for i, j in links)
        assert Counter(j for i, j in edges) == Counter(j for i, j in links)
        assert Counter((sector[i], sector[j]) for i, j in edges) == Counter(
            (sector[i], sector[j]) for i, j in links
        )
        w = quartet_weights(edges, 50)
        assert np.all(w.sum(axis=1) == 1)
        assert np.array_equal(w.sum(axis=0), quartet_weights(links, 50).sum(axis=0))
        data = np.random.default_rng(93).normal(size=(80, 50))
        expected = 100 * np.sqrt(252 * (data @ w.T).var(axis=0, ddof=1).mean())
        assert np.isclose(quartet_risk(np.cov(data.T), edges), expected)


def test_holdout_coverage_and_frozen_graph() -> None:
    import hashlib

    folder = paths.graph_dir() / "firm50"
    digest = hashlib.sha256(
        b"".join((folder / f).read_bytes() for f in ["nodes.csv", "edges.csv"])
    ).hexdigest()
    assert digest in (paths.PROJECT_ROOT / "docs/plans/firm50_validation.md").read_text()
    sources = json.loads((paths.mapping_dir() / "firm50_holdout.json").read_text())
    first, second = [set(src["files"]) for src in sources.values()]
    assert len(first & second) == 32
    assert first | second == set(load_graph("firm50").companies())
