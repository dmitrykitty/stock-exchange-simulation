"""Extra measurements of the strategy study on a short real run."""

import numpy as np
import pytest

from marketsim.analysis import strategy_details as details
from marketsim.analysis.strategies import market, prepare, profits, simulate, windows
from marketsim.graph.report50 import raw_dir

pytestmark = pytest.mark.skipif(not (raw_dir() / "prices" / "SPY.json").exists(), reason="raw prices are not in the repository")
SESSIONS = 11


@pytest.fixture(scope="module")
def first_day():
    return windows(market()[1], 120, False)[0]


@pytest.fixture(scope="module")
def run(first_day):
    pytest.importorskip("lob_core")
    return simulate({"n_sessions": SESSIONS}, 1, first_day)


def test_profit_rebuilt_from_trades_sums_to_zero_and_agrees_between_tables(run):
    frame = profits(run)
    by_session, by_company = details.paths(run, frame)
    wealth = frame.groupby("strategy").wealth.sum()
    last = by_session[by_session.session == SESSIONS].set_index("strategy").profit
    assert float((last * wealth[last.index]).sum()) / wealth.sum() == pytest.approx(0, abs=1e-9)
    total = frame.groupby("strategy")[["profit", "wealth"]].sum()
    assert last.to_numpy() == pytest.approx((100 * total.profit / total.wealth)[last.index].to_numpy())
    assert by_company.groupby("strategy").profit.sum()[last.index].to_numpy() == pytest.approx(last.to_numpy())


def test_every_share_of_a_mispriced_company_has_an_owner(run, monkeypatch):
    monkeypatch.setattr(details, "AWAY", 0.0)  # every company is on one side of its value
    h = details.holders(run)
    names = [c for c in h if c not in ("session", "side", "companies")]
    assert h.groupby("session").companies.sum().tolist() == [50] * SESSIONS
    assert h.loc[h.companies > 0, names].sum(axis=1).to_numpy() == pytest.approx(100)


def test_news_enters_the_price_little_by_little(run, first_day):
    r = details.response(run, first_day)
    assert len(r) == details.QUARTERS and np.isfinite(r.to_numpy()).all()


def test_graph_investors_know_more_unless_news_reaches_everybody_at_once(first_day):
    slow, instant = (details.knowledge(prepare({"n_sessions": 40, "news": {"diffusion": z}}, 1, first_day)) for z in (5, 1))
    assert slow["unknown_graph"] < slow["unknown_news"] < slow["unknown_wrong_graph"]
    assert instant["unknown_graph"] == pytest.approx(0) == pytest.approx(instant["unknown_news"])
    assert abs(slow["useful_wrong_graph"]) < slow["useful_graph"] < 100 and slow["useful_news"] == 0
    assert np.isnan(instant["useful_graph"])  # there is no move left to estimate
