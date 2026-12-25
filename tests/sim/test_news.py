"""Who learns what and when in the market with company news."""

from types import SimpleNamespace

import numpy as np
import pytest

from marketsim.graph.api import load_graph
from marketsim.sim.news import (
    NewsSimulation,
    arrival,
    graph_estimates,
    known_values,
    relabel,
    shrunk,
    with_graph,
    with_young,
)

T, Z = 12, 4
COV = np.array([[4.0, 2.0, 0.0], [2.0, 4.0, 1.0], [0.0, 1.0, 1.0]]) * 1e-4
LINKED = np.array([[0, 1, 0], [1, 0, 0], [0, 0, 0]], dtype=bool)


def _inputs():
    own = np.zeros((T, 3))
    own[2, 0] = 0.10   # company 0 moves on day 2 without results of its own
    own[3, 1] = -0.05  # company 1 publishes its results on day 3
    report = np.zeros((T, 3), dtype=bool)
    report[3, 1] = True
    return own, report


def test_news_reaches_one_group_per_session_and_own_results_everybody_at_once():
    own, report = _inputs()
    paths = [known_values(np.zeros((T, 3)), own, lag) for lag in arrival(report, Z, np.random.default_rng(1))]
    first = sorted(int(np.flatnonzero(p[:, 0] != 0)[0]) for p in paths)
    assert first == [2, 3, 4, 5]
    for p in paths:
        assert p[2, 1] == 0 and p[3, 1] == pytest.approx(-0.05)
        assert p[-1] == pytest.approx([0.10, -0.05, 0])


def test_order_of_the_news_is_random_for_every_pair_of_companies():
    lag = arrival(np.zeros((4000, 3), dtype=bool), Z, np.random.default_rng(1))
    assert (np.sort(lag, axis=0) == np.arange(Z)[:, None, None]).all()  # one group a session
    for i, j in ((0, 1), (0, 2), (1, 2)):  # no pair hears always, or never, at the same time
        assert (lag[0, :, i] == lag[0, :, j]).mean() == pytest.approx(1 / Z, abs=0.03)


@pytest.mark.parametrize("wait", [0, 1, 2, 4])
def test_estimate_lives_from_the_partners_news_plus_analysis_to_the_news_itself(wait):
    own, _ = _inputs()
    lag = np.zeros((T, 3), dtype=int)
    lag[2] = [3, 1, 0]
    own[2, 1] = 0.04
    out = graph_estimates(COV, LINKED, own, lag, wait, np.ones((T, 3)))
    for s in range(T):
        assert out[s, 0] == pytest.approx(0.02 if 3 + wait <= s < 5 else 0.0)  # slope 2/4 of the partner's 0.04
    assert not out[:, 2].any()  # no partners


def test_report_day_moves_are_scaled():
    own, report = _inputs()
    lag = np.where(report, 0, 2)
    out = graph_estimates(COV, LINKED, own, lag, 0, np.where(report, 0.3, 1.0))
    assert out[3, 0] == pytest.approx(0.5 * 0.3 * -0.05)


def test_market_part_is_known_at_once():
    path = known_values(np.full((T, 3), 0.01), np.zeros((T, 3)), np.ones((T, 3), dtype=int))
    assert path[:, 0] == pytest.approx(0.01 * np.arange(1, T + 1))


def test_relabelled_company_never_gets_real_partners():
    linked = load_graph("supply50").company_weight_matrix("full")[1] != 0
    for seed in range(20):
        q = relabel(linked, np.random.default_rng(seed))
        assert sorted(q) == list(range(50))
        assert not any(linked[q[i], i] or (linked[q[i]] & linked[i]).any() for i in range(50))


def test_all_companies_without_links_give_the_same_regression():
    rng = np.random.default_rng(2)
    own, lag = rng.normal(0, 0.02, (T, 3)), rng.integers(0, Z, (T, 3))
    everybody = ~np.eye(3, dtype=bool)
    fast = graph_estimates(COV, everybody, own, lag, 1, np.ones((T, 3)))
    slow = np.zeros((T, 3))
    for d, i in np.ndindex(T, 3):
        for s in range(d + 1, min(d + lag[d, i], T)):
            j = [k for k in range(3) if lag[d, k] + 1 <= s - d]
            if j:
                slow[s, i] += np.linalg.solve(COV[np.ix_(j, j)], COV[i, j]) @ own[d, j]
    assert fast == pytest.approx(slow)


def test_covariances_from_a_short_history():
    rng = np.random.default_rng(3)
    own = rng.normal(0, 0.02, (20, 30))  # fewer days than companies
    linked = np.zeros((30, 30), dtype=bool)
    linked[0, 1] = linked[1, 0] = True
    for c in (shrunk(own), with_graph(own, linked)):
        assert np.linalg.eigvalsh(c).min() > 0
        assert np.sqrt(np.diag(c)) == pytest.approx(own.std(axis=0))
    free = with_graph(own, np.zeros((30, 30), dtype=bool))
    assert with_graph(own, linked)[0, 1] > free[0, 1] + 0.2 * own[:, 0].std() * own[:, 1].std()


def test_a_young_company_is_known_only_through_the_days_it_was_listed():
    rng = np.random.default_rng(4)
    own = rng.normal(0, 0.02, (250, 6))
    own[:, 5] += own[:, 0]
    young, none = np.arange(6) >= 4, np.zeros((6, 6), dtype=bool)
    long = with_graph(own, none)
    out = with_young(young, with_graph(own[-20:], none), long)
    assert out[:4, :4] == pytest.approx(long[:4, :4])  # old companies keep their long history
    assert out == pytest.approx(out.T) and np.linalg.eigvalsh(out).min() > 0
    before = own.copy()
    before[:-20, 4:] = rng.normal(0, 0.09, (230, 2))  # moves nobody could see
    assert with_young(young, with_graph(before[-20:], none), with_graph(before, none)) == pytest.approx(out)
    assert with_young(young, long, long) == pytest.approx(long)  # equally long histories change nothing


@pytest.mark.parametrize("control", ["history", "empty_history", "graph_history"])
def test_no_control_sees_the_days_before_a_young_company_was_listed(control):
    rng = np.random.default_rng(5)
    own = rng.normal(0, 0.02, (250, 6))
    own[:, 1:] += 0.7 * own[:, :1]
    young, linked = np.arange(6) >= 4, np.zeros((6, 6), dtype=bool)
    linked[0, 4] = linked[4, 0] = True
    sim = SimpleNamespace(young=young, news=SimpleNamespace(control=control, history=250, young=2, young_history=20))
    graph = SimpleNamespace(companies=lambda: list("ABCDEF"))
    changed = own.copy()
    changed[:-20, young] = rng.normal(0, 0.1, (230, 2))
    a, b = (NewsSimulation._control(sim, graph, linked, np.eye(6), SimpleNamespace(own=x), 250, rng)[1] for x in (own, changed))
    assert a == pytest.approx(b, rel=1e-12)
