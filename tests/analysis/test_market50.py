"""Integrity checks for the single-graph report."""

from collections import Counter
from itertools import product

import numpy as np

from marketsim import paths
from marketsim.analysis.market50 import distances, estimate
from marketsim.analysis.portfolio_selection import baskets
from marketsim.experiments.config import expand, load_config
from marketsim.graph.api import load_graph
from marketsim.sim.ownership import assign_holdings


def test_reachability_and_full_design() -> None:
    g = load_graph("pilot50")
    d = distances(g)
    assert Counter(d.values()) == {-1: 22, 0: 1, 1: 5, 2: 1, 3: 5, 4: 3, 5: 5, 6: 4, 7: 2, 8: 2}
    assert d["AMD"] == -1 and d["COP"] == 3
    assert np.count_nonzero(g.company_weight_matrix()[1]) == 90
    specs = list(expand(load_config(paths.PROJECT_ROOT / "configs/market50/cascade50.yaml")))
    assert len(specs) == 144
    keys = set()
    for spec in specs:
        assert spec.config.graph == "pilot50"
        a = spec.config.agents
        assert a["company_shock"]["asset"] == "NVDA" and a["company_shock"]["time"] == 10
        assert a["risk_limit"] == 0.05
        keys.add((spec.seed, a["ownership"], a["risk_limit_share"], a["company_shock"]["change"]))
    assert keys == set(product(range(8101, 8113), ["clustered", "shuffled"], [0, 0.5, 1.0], [0, -0.5]))


def test_five_equal_ownership_groups_and_switches() -> None:
    kinds = ["a"] * 750 + ["b"] * 710
    funds = np.arange(1460) % 5 == 0

    def make(key: str) -> np.ndarray:
        a = np.zeros((1460, 50), dtype=bool)
        assign_holdings(a, kinds, funds, 4, key, np.random.default_rng(8101), 13)
        return a

    x, y = make("clustered"), make("shuffled")
    assert np.array_equal(x[:, 13], y[:, 13])
    assert np.array_equal(y, make("shuffled"))
    assert np.all(x.sum(axis=1) == 4) and np.all(y.sum(axis=1) == 4)
    for k, f in product(["a", "b"], [False, True]):
        rows = (np.array(kinds) == k) & (funds == f)
        np.testing.assert_array_equal(x[rows].sum(axis=0), y[rows].sum(axis=0))
    assert x[x[:, 13]].any(axis=0).sum() == 7
    assert y[y[:, 13]].any(axis=0).sum() == 50


def test_portfolio_tail_and_seed_resampling() -> None:
    w = baskets(22, 4)
    assert w.shape == (7315, 22)
    v = np.zeros(22)
    v[0] = -40
    gap = w @ v
    assert np.isclose(gap.mean(), v.mean())
    assert np.count_nonzero(gap == -10) == 1330
    stats = estimate(np.full(12, -10.0), np.random.default_rng(8101))
    assert stats == {"mean": -10, "lo": -10, "hi": -10, "positive": 0}
