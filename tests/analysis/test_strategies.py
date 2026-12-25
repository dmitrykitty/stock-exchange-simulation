"""Time grid, start prices and changing strategies of the strategy study, on short real runs."""

import numpy as np
import pytest

from marketsim.analysis.strategies import closes, gaps, market, prepare, profits, simulate, summary, windows
from marketsim.graph.report50 import raw_dir

pytestmark = pytest.mark.skipif(not (raw_dir() / "prices" / "SPY.json").exists(), reason="raw prices are not in the repository")
SESSIONS = 6


@pytest.fixture(scope="module")
def first_day():
    return windows(market()[1], 120, False)[5]


@pytest.fixture(scope="module")
def run(first_day):
    pytest.importorskip("lob_core")
    return simulate({"n_sessions": SESSIONS, "news": {"switchers": 50, "switch_on": 2, "switch_off": 4}}, 1, first_day)


def test_a_close_is_the_price_at_the_end_of_its_session(run):
    times = np.array(run._history_times)
    assert times[5::4].tolist() == list(range(1, SESSIONS + 1))
    assert closes(run).shape == (SESSIONS, 50) and len(gaps(run)) == SESSIONS


def test_companies_start_at_the_real_price_of_the_day_before(run, first_day):
    _, h = market()
    assert np.array(run.start_ticks) / 100 == pytest.approx(h.price[first_day - 1], abs=0.006)
    value = np.array(run.start_ticks) / 100 * np.exp(run.true_ln[0])
    assert np.median(np.abs(value / h.price[first_day] - 1)) < 0.001  # dividends and rounding only


def test_profit_uses_the_last_close_and_sums_to_zero(run):
    frame = profits(run)
    assert frame.profit.sum() == 0
    assert frame.real.sum() == pytest.approx(0, abs=1)
    assert set(frame.strategy) >= {"switcher", "noise", "trend"} and (frame.strategy == "switcher").sum() == 50


def test_switchers_are_noise_traders_outside_their_time(run):
    agent = run.strategy.index("switcher")
    price, weight = closes(run)[-1], run._neutral[agent]
    changed = [int((run._target(agent, weight, price, now)[1] != weight).sum()) for now in (1.0, 3.0, 5.0)]
    assert changed[0] <= run.news.noise_choices and changed[2] <= run.news.noise_choices < changed[1]


def test_every_quarter_has_a_report():
    later = ~market()[1].build
    for name, missing in (("supply50", 0), ("supply50b", 3)):  # LCUT and CCI report twice within 40 trading days
        _, h = market(name)
        assert max(np.diff(np.flatnonzero(r)).max() for r in h.report.T) <= 110  # trading days, never two quarters
        assert (16 - h.report[later].sum(axis=0)).clip(0).sum() == missing


def test_partners_count_only_on_their_report_days_in_the_control(first_day):
    sim = prepare({"n_sessions": 60, "news": {"control": "reports"}}, 1, first_day)
    size = {k: np.mean([np.abs(sim._known[k, g, 0] - sim._known["news", g, 0]).mean() for g in range(5)]) for k in ("graph", "reports")}
    assert 0 < size["reports"] < 0.2 * size["graph"]


def test_profit_on_young_and_old_companies_adds_up(first_day):
    pytest.importorskip("lob_core")
    news = {"control": "graph_history", "history": 250, "young": 25}
    sim = simulate({"n_sessions": SESSIONS, "news": news}, 1, first_day)
    row = summary(sim, profits(sim))
    assert sim.young.sum() == 25 and (sim.young != prepare({"news": news}, 2, first_day).young).any()
    for s in set(sim.strategy):
        assert row[f"young_{s}"] + row[f"old_{s}"] == pytest.approx(row[f"profit_{s}"])
