"""Offline checks for the extended graph and the separate stock quote cache."""

import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from marketsim.graph import universe50 as universe
from marketsim.graph.api import load_graph


def test_pilot_shape_and_response() -> None:
    base = load_graph("real_v1")
    graph = load_graph("pilot50")
    assert len(graph.companies()) == 50
    assert graph.companies()[:18] == base.companies()
    assert graph.companies()[18:] == ["FF_" + sector for _, _, sector in universe.EXPANSION]
    assert graph.externals() == base.externals()
    assert set(graph.parents("JPM")) == {"sp500"}
    assert {(e.parent, e.child) for e in graph.edges if e.parent in base.nodes and e.child in base.nodes} == {
        (e.parent, e.child) for e in base.edges
    }
    assert universe.transmission(base)["2"]["pairs"] == 6
    stats = universe.transmission(graph)
    assert stats.keys() == graph.meta["company_transmission"].keys()
    assert stats["1"]["pairs"] == 90
    assert stats["8"]["pairs"] == 2
    for hops, row in stats.items():
        assert row == pytest.approx(graph.meta["company_transmission"][hops])


def test_cache(monkeypatch, tmp_path) -> None:
    dates = pd.date_range("2024-01-01", periods=3, name="date")
    names = [name for name, _, _ in universe.EXPANSION]
    assert len(set(names)) == 32
    prices = pd.DataFrame(np.arange(1, 4)[:, None] * np.ones((3, 32)), index=dates, columns=names)
    quotes = {"Adj Close": prices, "Close": prices * 2}
    monkeypatch.setattr(universe.paths, "processed_dir", lambda: tmp_path)
    monkeypatch.setattr(universe.api, "load_calendar", lambda: pd.DataFrame(index=dates))
    monkeypatch.setitem(sys.modules, "yfinance", SimpleNamespace(download=lambda *a, **kw: quotes))
    returns, start = universe._quotes(True)
    assert np.allclose(returns.iloc[1], np.log(2))
    assert (start == 4).all()
    quotes["Close"] = prices.iloc[:, 1:]
    with pytest.raises(ValueError, match="Incomplete"):
        universe._quotes(True)
    cached, levels = universe._quotes(False)
    pd.testing.assert_frame_equal(cached, returns, check_freq=False)
    pd.testing.assert_series_equal(levels, start)


def test_candidate_links_match_pilot_structure() -> None:
    import json

    path = universe.paths.graph_dir() / "stocks50_candidates.json"
    candidates = json.loads(path.read_text(encoding="utf-8"))
    rename = {"FF_" + sector: ticker for ticker, _, sector in universe.EXPANSION}
    pilot = load_graph("pilot50")
    assert list(candidates["industries"]) == [rename.get(c, c) for c in pilot.companies()]
    assert {(e["parent"], e["child"]) for e in candidates["edges"]} == {
        (rename.get(e.parent, e.parent), rename.get(e.child, e.child)) for e in pilot.edges
    }
