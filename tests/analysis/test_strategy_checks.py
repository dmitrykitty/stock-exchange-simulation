"""The series added after the review: who changes places, who gets whose wealth, and what a day and a night add up to."""

import numpy as np
import pandas as pd
import pytest
import yaml

from marketsim.analysis import strategy_checks as checks
from marketsim.analysis.strategies import market, prepare, profits, simulate, windows
from marketsim.analysis.strategy_details import response
from marketsim.graph.report50 import raw_dir
from marketsim.sim.news import OLD, arrival, graph_estimates

pytestmark = pytest.mark.skipif(not (raw_dir() / "prices" / "SPY.json").exists(), reason="raw prices are not in the repository")


@pytest.fixture(scope="module")
def first_day():
    return windows(market()[1], 120, False)[5]


def test_peers_are_as_many_as_the_links_of_the_graph(first_day):
    sim = prepare({"n_sessions": 5, "news": {"control": "peers"}}, 1, first_day)
    graph, peers = sim.linked["graph"], sim.linked["peers"]
    assert (peers.sum(axis=1) == graph.sum(axis=1)).all() and not peers.diagonal().any()
    assert 100 * (peers & graph).sum() / graph.sum() == pytest.approx(74.8, abs=0.05)  # as in the review
    strongest = np.argmax(np.where(peers, 1, 0), axis=1)
    assert peers[np.arange(50), strongest].all()


def test_swap_only_exchanges_the_two_groups(first_day):
    a, b = (prepare({"n_sessions": 5, "news": {"control": "peers", "swap": s}}, 1, first_day) for s in (False, True))
    other = {"graph": "peers", "peers": "graph"}
    assert b.strategy == [other.get(k, k) for k in a.strategy] and a.strategy != b.strategy
    for key, known in a._known.items():
        assert (known == b._known[key]).all()


def test_partners_results_and_the_rest_of_their_news_together_are_the_whole_graph(first_day):
    values = {}
    for control in ("reports", "no_reports"):
        sim = prepare({"n_sessions": 30, "news": {"control": control}}, 1, first_day)
        values[control], values["graph"], values["news"] = (sim._known[k, 0, 1] for k in (control, "graph", "news"))
    assert (values["no_reports"] != values["reports"]).any()
    differs = values["no_reports"] != values["graph"]
    assert 0 < differs.mean() < 0.5  # results are rare
    assert (values["reports"] != values["news"])[~differs].mean() < (values["graph"] != values["news"])[~differs].mean()


def test_trend_followers_can_look_back_differently(first_day):
    sim = prepare({"n_sessions": 5, "news": {"trend_horizons": [10, 40]}}, 1, first_day)
    agents = [a for a, k in enumerate(sim.strategy) if k == "trend"][:2]
    sim._history_times = [float(t) for t in range(-60, 1)]
    level = np.exp(np.linspace(0, 0.6, 61))  # 1% a session
    sim._history_prices = [level * 1000 for _ in sim.assets]
    views = [sim._views(a, np.full(50, level[-1] * 1000), 0.0)[0] for a in agents]
    back = [[10, 40][a % 2] for a in agents]
    s = sim.settings
    assert views == pytest.approx([s.gamma / s.trend_scale * 0.01 * b / np.sqrt(b / s.trend_lookback) for b in back])


def test_wealth_changes_hands_without_changing_the_mix(first_day):
    sim = prepare({"n_sessions": 5}, 1, first_day)
    kind, before = np.array(sim.strategy), checks.wealth(sim)
    trend, noise = np.flatnonzero(kind == "trend"), np.flatnonzero(kind == "noise")
    extra = (0.16 - checks.share_of(sim, "trend")) * before[kind != "market_maker"].sum()
    checks.move(sim, noise, trend, extra)
    after = checks.wealth(sim)
    assert checks.share_of(sim, "trend") == pytest.approx(0.16, abs=1e-4)
    others = ~np.isin(kind, ("trend", "noise"))
    assert (after[others] == before[others]).all() and after.sum() == before.sum()
    cash = sim.gateway._cash_avail
    assert cash[trend].sum() / after[trend].sum() == pytest.approx(cash[noise].sum() / after[noise].sum(), abs=0.002)


def test_every_window_has_seeds_of_its_own():
    days = windows(market()[1], 120, False)
    seeds = [checks.own_seed(w, days[0], k) for w in days for k in range(2)]
    assert len(set(seeds)) == len(seeds) == 16
    spec = yaml.safe_load((checks.CONFIGS / "information.yaml").read_text(encoding="utf-8"))
    jobs = checks._information_jobs()
    assert len(jobs) == sum(8 * c["seeds"] * len(c["graphs"]) for c in spec.values())


def test_the_second_market_is_the_one_of_the_main_study():
    assert checks.cells()["rich_trend_16"] == checks.with_market("rich_", {"agents": {"trend": 130, "noise": 70}})


def test_night_and_session_add_up_to_the_own_move():
    h = market()[1]
    night, session = checks.day_and_night("supply50")
    assert night + session == pytest.approx(h.own)
    frame = checks.opening("supply50")
    assert (frame.customer_night >= 3).all() and frame.supplier.ne(frame.customer).all()
    row = frame.iloc[0]
    t, i = np.flatnonzero(h.days == row.day)[0], h.names.index(row.supplier)
    assert abs(row.night + row.session) == pytest.approx(100 * abs(h.own[t, i]))


def test_observations_of_one_day_count_as_one():
    x = pd.DataFrame({"day": list("aabb"), "v": [1.0, 1.0, 3.0, 3.0]})
    assert checks.clustered(x, "v") == (2.0, pytest.approx(1.0))


def test_a_run_with_moved_wealth_still_sums_to_zero(first_day):
    pytest.importorskip("lob_core")
    sim = simulate({"n_sessions": 4, "news": {"control": "no_reports", "swap": True}}, 1, first_day)
    assert profits(sim).profit.sum() == 0


def test_old_hints_come_at_the_usual_times_from_moves_long_known(first_day):
    seed, sessions = 3, 40
    sim = prepare({"n_sessions": sessions, "news": {"control": "old_graph"}}, seed, first_day)
    (graph, h), days = market(), np.arange(first_day, first_day + sessions)
    assert OLD[0] <= sim.back <= OLD[1] and OLD[0] > sim.news.diffusion
    lags = arrival(h.report[days], sim.news.diffusion, np.random.default_rng(np.random.SeedSequence([seed, 51])))
    scale = np.where(h.report[days - sim.back], float(graph.meta["transfer"]), 1.0)
    linked, cov = sim.linked["graph"], np.cov(h.own[h.build].T)
    for g, lag in enumerate(lags):
        old, true, news = (sim._known[k, g, 1] for k in ("old_graph", "graph", "news"))
        assert old - news == pytest.approx(graph_estimates(cov, linked, h.own[days - sim.back], lag, 1, scale))
        assert ((old != news) == (true != news)).mean() > 0.99  # the same companies at the same times
    assert abs(np.corrcoef((old - news).ravel(), (true - news).ravel())[0, 1]) < 0.2


def test_pressure_of_old_hints_is_their_slope_when_the_own_move_is_equal(first_day):
    pytest.importorskip("lob_core")
    sim = simulate({"n_sessions": 14, "news": {"control": "old_graph"}}, 1, first_day)
    (graph, h), days = market(), np.arange(first_day, first_day + 4)
    seen, cov = days - sim.back, np.cov(h.own[h.build].T)
    moves = h.own[seen] * np.where(h.report[seen], float(graph.meta["transfer"]), 1.0)
    hint = np.column_stack([moves[:, j] @ np.linalg.solve(cov[np.ix_(j, j)], cov[i, j])
                            for i, j in enumerate(map(np.flatnonzero, sim.linked["graph"]))])
    use, ln_p = ~h.report[days], np.log(np.array(sim._history_prices, dtype=float))[:, 1:].T
    y = (ln_p[4 * np.arange(4) + 1] - ln_p[4 * np.arange(4)] - np.outer(h.market[days], h.beta))[use]
    x = np.column_stack([hint[use], h.own[days][use], np.ones(use.sum())])
    row = response(sim, first_day, "old_graph").iloc[0]
    assert row.inferred - row.rest == pytest.approx(np.linalg.lstsq(x, y, rcond=None)[0][0])


def test_commission_leaves_the_wallets_of_everybody_but_market_makers(first_day):
    pytest.importorskip("lob_core")
    sim = simulate({"n_sessions": 5, "news": {"commission": 0.004, "charged": True}}, 1, first_day)
    frame, maker = profits(sim), np.array(sim.strategy) == "market_maker"
    sim.gateway.check_invariants()
    owed = sim.fees + sim._due
    trades = len(sim.recorder.rows["trades"].frame())
    assert not owed[maker].any() and owed[~maker].sum() == pytest.approx(0.004 * frame.traded[~maker].sum(), abs=trades)
    assert sim._due.sum() < 0.01 * sim.fees.sum()


def test_without_thrift_a_commission_charged_afterwards_changes_no_trade(first_day):
    pytest.importorskip("lob_core")
    free, blind = (profits(simulate({"n_sessions": 5, "news": n}, 1, first_day)) for n in ({}, {"commission": 0.004, "thrifty": False}))
    pd.testing.assert_frame_equal(free, blind)


@pytest.mark.parametrize("part", ["placebo", "fees"])
def test_new_series_have_the_seeds_named_in_the_protocol(part):
    first = windows(market()[1], 120, False)[0]
    k = {s - 500 - 10 * ((w - first) // 120) for _, _, w, s in checks._information_jobs(part)}
    assert k == ({4, 5} if part == "placebo" else {0})
    assert len(checks._information_jobs(part)) == (96 if part == "placebo" else 64)
