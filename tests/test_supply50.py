"""Graph supply50 and the portfolio rule of the strategy study."""

import numpy as np
import pytest

from marketsim.graph.api import load_graph
from marketsim.graph.report50 import raw_dir
from marketsim.graph.supply50 import disclosed_links, layers, same_industry


@pytest.fixture(scope="module")
def graph():
    return load_graph("supply50")


def test_links_come_from_the_table_of_disclosed_customers(graph):
    table = {(r["customer"], r["supplier"]): r["share_pct"] for r in disclosed_links()}
    links = graph.meta["links"]
    assert len(links) == 45 and len(graph.companies()) == 50
    assert all(table[r["customer"], r["supplier"]] == r["share_pct"] for r in links)
    assert {r[k] for r in links for k in ("customer", "supplier")} == set(graph.companies())


def test_layers(graph):
    names = graph.companies()
    layer = layers(names, graph.meta["links"])
    at = names.index
    assert layer["sells"][at("APTV"), at("GM")] and not layer["sells"][at("GM"), at("APTV")]
    assert layer["customer"][at("HXL"), at("ATRO")] and not layer["hidden"][at("HXL"), at("LEA")]
    assert layer["supplier"][at("GM"), at("F")] and not layer["supplier"][at("PEP"), at("WMT")]  # PepsiCo sells to Walmart
    assert (layer["hidden"] == layer["hidden"].T).all()
    assert layer["customer"].sum() == 2 * 55 and layer["supplier"].sum() == 2 * 5 and layer["hidden"].sum() == 2 * 60
    linked = layer["sells"] | layer["sells"].T | layer["hidden"]
    assert (linked == (graph.company_weight_matrix("full")[1] != 0)).all()


def test_replication_graph_shares_no_company(graph):
    other = load_graph("supply50b")
    assert not set(other.companies()) & set(graph.companies())
    assert len(other.companies()) == 47 and len(other.meta["links"]) == 46


def test_same_industry_is_a_plain_grouping(graph):
    pairs = same_industry(graph.companies())
    assert (pairs == pairs.T).all() and not pairs.diagonal().any()
    both = pairs | np.eye(len(pairs), dtype=bool)
    assert ((both.astype(int) @ both) > 0).astype(bool).tolist() == both.tolist()  # transitive


def test_target_keeps_the_share_of_stocks_and_never_borrows():
    pytest.importorskip("lob_core")
    if not (raw_dir() / "prices" / "SPY.json").exists():
        pytest.skip("raw prices are not in the repository")
    from marketsim.analysis.strategies import market, simulate, windows

    _, h = market()
    sim = simulate({"n_sessions": 2}, 1, windows(h, 120, True)[0])
    price = np.array([sim._price(j) for j in range(50)], dtype=float)
    for agent in range(0, sim.investors, 25):
        neutral = sim._neutral[agent]
        signal, target, _ = sim._target(agent, neutral, price, 1.0)
        assert (target >= 0).all() and target.sum() <= 1 + 1e-9 and np.abs(signal).max() <= 1
        assert neutral == pytest.approx(sim._neutral[0], rel=0.3)  # whole shares


def test_costly_trading_is_left_out():
    pytest.importorskip("lob_core")
    if not (raw_dir() / "prices" / "SPY.json").exists():
        pytest.skip("raw prices are not in the repository")
    from marketsim.analysis.strategies import market, profits, simulate, summary, windows

    first = windows(market()[1], 120, True)[0]
    free, costly = (simulate({"n_sessions": 4, "news": {"commission": c}}, 1, first) for c in (0.0, 0.01))
    a, b = (summary(sim, profits(sim)) for sim in (free, costly))
    assert b["turnover_graph"] < 0.7 * a["turnover_graph"]
    assert a["net_graph"] == pytest.approx(a["profit_graph"])
    assert b["net_graph"] == pytest.approx(b["profit_graph"] - b["turnover_graph"])
    assert b["net_market_maker"] == pytest.approx(b["profit_market_maker"])
