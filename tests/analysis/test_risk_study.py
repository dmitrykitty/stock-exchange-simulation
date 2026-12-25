"""Small deterministic tests for F13-F17."""

import numpy as np
import pandas as pd
import pytest

from marketsim.analysis.common_owners import common_owners
from marketsim.analysis.portfolio_selection import baskets, drawdowns, exposure, network_covariance
from marketsim.experiments.config import ConfigError
from marketsim.graph.api import load_graph
from marketsim.sim.ownership import assign_holdings, thresholds
from marketsim.sim.settings import AgentSettings, identity_dict


def test_portfolio_risk() -> None:
    w = baskets(18, 4)
    assert w.shape == (3060, 18)
    assert (w.sum(axis=1) == 1).all()
    assert np.unique(w, axis=0).shape == w.shape
    p = np.array([[10, 10], [20, 10], [12, 12], [15, 9]])
    np.testing.assert_allclose(drawdowns(p), [40, 25])


def test_ownership_switches() -> None:
    funds = np.arange(360) % 4 == 0
    kinds = ["a"] * 180 + ["b"] * 180

    def make(topology: str) -> np.ndarray:
        follows = np.zeros((360, 18), dtype=bool)
        assign_holdings(follows, kinds, funds, 4, topology, np.random.default_rng(42), 13)
        return follows

    a, b = make("clustered"), make("shuffled")
    assert np.array_equal(b, make("shuffled"))
    assert not np.array_equal(a, b)
    assert np.array_equal(a[:, 13], b[:, 13])
    assert (a.sum(axis=1) == 4).all() and (b.sum(axis=1) == 4).all()
    for kind in set(kinds):
        for fund in [True, False]:
            rows = (np.array(kinds) == kind) & (funds == fund)
            np.testing.assert_array_equal(a[rows].sum(axis=0), b[rows].sum(axis=0))
    assert np.count_nonzero(a[a[:, 13]].any(axis=0)) == 6
    assert np.count_nonzero(b[b[:, 13]].any(axis=0)) == 18


def test_limits() -> None:
    eligible = np.array([True, False, True, True])
    v = thresholds(eligible, 0.05, 0.02, np.random.default_rng(1))
    np.testing.assert_allclose(sorted(v[eligible]), [0.03, 0.05, 0.07])
    assert "ownership" not in identity_dict(AgentSettings())
    assert "risk_limit_span" not in identity_dict(AgentSettings())
    with pytest.raises(ConfigError, match="risk limits"):
        AgentSettings.from_dict(
            {"valuers_network": 100, "n_funds": 5, "risk_limit": 0.01, "risk_limit_span": 0.02}, True
        )


def test_common_owners() -> None:
    a = common_owners([[0, 1], [0, 2], [0, 2]], ["A", "B", "C"])
    assert a.loc["A", "B"] == 1
    assert a.loc["B", "A"] == pytest.approx(1 / 3)
    assert a.loc["B", "C"] == 0


def test_structural_exposure() -> None:
    graph = load_graph("real_v1")
    names, weights = graph.company_weight_matrix()
    b = exposure(graph, "full")
    expected = [[graph.parents(c).get(e, 0) for e in graph.externals()] for c in names]
    np.testing.assert_allclose((np.eye(len(names)) - weights) @ b, expected, atol=1e-10)
    train = pd.DataFrame(
        np.random.default_rng(17).normal(size=(200, len(graph.nodes))), columns=list(graph.nodes)
    )
    cov = network_covariance(graph, train, "full")
    assert np.linalg.eigvalsh(cov).min() > 0


def test_matched_rewiring() -> None:
    from collections import Counter

    from marketsim.analysis.edge_check import shuffle

    graph = load_graph("pilot50")
    pos = {name: i for i, name in enumerate(graph.companies())}
    edges = [(pos[e.parent], pos[e.child]) for e in graph.edges if e.parent in pos]
    types = [c.startswith("FF_") for c in graph.companies()]

    def signature(links: list[tuple[int, int]]) -> tuple[Counter, Counter]:
        return Counter((p, types[c]) for p, c in links), Counter((types[p], c) for p, c in links)

    candidates = list(shuffle(edges, 7401, 4, types))
    assert len({frozenset(x) for x in [edges, *candidates]}) == 5
    for links in candidates:
        assert signature(links) == signature(edges)
        assert not any(a == b for a, b in links)
        assert len(set(links)) == len(edges)


def test_parent_return_timing() -> None:
    from marketsim.analysis.edge_check import evaluate

    rng = np.random.default_rng(42)
    frame = pd.DataFrame(
        rng.normal(size=(500, 3)),
        columns=["a", "b", "factor"],
        index=pd.date_range("2023-01-01", periods=500),
    )
    frame["b"] = frame.a.shift(1)
    same = evaluate(frame, ["a", "b"], ["factor"], [[(0, 1)]], 0)
    lagged = evaluate(frame, ["a", "b"], ["factor"], [[(0, 1)]], 1)
    assert lagged.item() == pytest.approx(100)
    assert same.item() < 5


def test_exact_sign_tail() -> None:
    from marketsim.analysis.confirmation import sign_tail

    assert sign_tail(0, 0) == 1
    assert sign_tail(3, 4) == 5 / 16
    assert sign_tail(16, 16) == 1 / 65536
