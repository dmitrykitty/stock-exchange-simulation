"""Shock-propagation study: step scenarios, graph reactions, path lengths, pairing and the reaction table."""

import math

import numpy as np
import pandas as pd
import pytest
import yaml

from marketsim.analysis import propagation as pr
from marketsim.data.api import load_external
from marketsim.experiments import step_scenarios as ss
from marketsim.experiments.run import run_experiment
from marketsim.graph.api import load_graph
from marketsim.graph.reference import reference_path


def test_step_levels_move_one_signal_from_the_shock_session_on():
    base = load_external("frozen_2024")
    levels = ss.step_levels(base, "gold", 0.05, session=4)
    assert list(levels.index) == [0, 1, 2, 3, 4]
    assert (levels.drop(columns=["date", "gold"]).nunique() == 1).all()
    assert levels.gold.iloc[3] == base.gold.iloc[0]
    assert levels.gold.iloc[4] == pytest.approx(1.05 * base.gold.iloc[0])
    assert ss.scenario_name("wti", 0.15) == "step_wti_up15"
    assert ss.scenario_name("sp500", -0.25) == "step_sp500_down25"
    with pytest.raises(ValueError):
        ss.scenario_name("wti", 0.051)


def test_path_lengths_take_the_longest_chain():
    g = load_graph("real_v1")
    wti = pr.path_lengths(g, "wti")
    assert (wti["COP"], wti["VLO"], wti["DAL"]) == (1, 2, 3)       # WTI -> COP -> VLO -> DAL
    assert wti["NEM"] is None and wti["NVDA"] is None
    nvda = pr.path_lengths(g, "NVDA")
    assert nvda["NVDA"] == 0 and nvda["GOOGL"] == nvda["META"] == 1
    assert sum(v is None for v in nvda.values()) == 15
    sp500 = pr.path_lengths(g, "sp500")
    assert sp500["JPM"] == 1 and sp500["DAL"] == 3 and None not in sp500.values()


def test_graph_reactions_follow_the_reference_path_and_the_weights():
    g = load_graph("real_v1")
    base = load_external("frozen_2024").drop(columns="date").iloc[0]
    full = pr.external_reaction(g, base, "wti", 0.05)
    levels = pd.DataFrame([base, base * np.where(base.index == "wti", 1.05, 1.0)])
    path = reference_path(g, levels[g.externals()])
    assert full["VLO"] == pytest.approx(100 * math.log(path.VLO.iloc[1] / path.VLO.iloc[0]))
    assert full["NEM"] == 0.0 and full["COP"] > 0
    news = pr.company_reaction(g, "NVDA", -0.5)
    w = g.parents("GOOGL", "full")["NVDA"]
    assert news["NVDA"] == pytest.approx(100 * math.log(0.5))
    assert news["GOOGL"] == pytest.approx(w * 100 * math.log(0.5))
    assert news["JPM"] == 0.0
    direct = pr.company_reaction(g, "NVDA", -0.5, mode="direct")
    assert direct["GOOGL"] == 0.0 and direct["NVDA"] == news["NVDA"]


def test_classify_separates_lag_overshoot_and_reactions_without_a_path():
    row = {"reference": 2.0, "path_length": 1, "mean": 1.0, "t_low": 0.8, "t_high": 1.2, "d_low": -1.2, "d_high": -0.8}
    assert pr.classify(pd.Series(row)) == "opóźnienie"
    assert pr.classify(pd.Series(row | {"mean": 3.0, "d_low": 0.8, "d_high": 1.2})) == "przestrzelenie"
    assert pr.classify(pd.Series(row | {"d_low": -0.5, "d_high": 0.3})) == "zgodna z grafem"
    assert pr.classify(pd.Series(row | {"t_low": -0.5, "t_high": -0.1})) == "kierunek przeciwny"
    assert pr.classify(pd.Series(row | {"path_length": None, "t_low": 0.1})) == "reakcja bez ścieżki"
    assert pr.classify(pd.Series(row | {"path_length": None, "t_low": -0.1})) == "brak reakcji (brak ścieżki)"


def test_boot_keeps_the_columns_of_a_seed_together():
    m = pd.DataFrame({"a": [1.0, 2.0, 3.0, 4.0], "b": [1.0, 2.0, 3.0, 4.0]})
    out = pr.boot(m, np.random.default_rng(0), draws=500)
    assert out.loc["a", "mean"] == 2.5 and out.loc["a", "pairs"] == 4
    assert out.loc["a", "ci_low"] == out.loc["b", "ci_low"]  # same resampled seeds for both columns


def test_pairs_of_a_company_shock_agree_before_the_news(tmp_path):
    base = {"name": "news", "exchange_backend": "python", "graph": "graph_chain", "external": "oil_shock",
            "use_market_index": True, "n_sessions": 10, "warmup_sessions": 2, "sample_dt": 0.05,
            "agents": {"valuers_myopic": 8, "valuers_network": 8, "trend": 4, "noise": 4, "n_funds": 2,
                       "total_cash_cents": 6_000_000, "total_shares": 2_400, "position_sizing": "target",
                       "herding": {"h": 0.0}, "company_shock": {"asset": "COP", "change": 0.0, "time": 4.0}}}
    config = tmp_path / "news.yaml"
    config.write_text(yaml.safe_dump({"base": base, "seeds": [1, 2], "grid": {
        "agents.company_shock.change": [0.0, -0.3]}}), encoding="utf-8")
    run_experiment(config, tmp_path / "runs")
    runs = pr.scan([tmp_path / "runs"])
    pairs = pr.pair_runs(runs)
    assert len(runs) == 4 and len(pairs) == 2
    assert all(s.seed == c.seed and c.source is None and s.source == "COP" for s, c in pairs)
    table = pr.reaction_table([tmp_path / "runs"])
    assert set(table.horizon) == {0, 1, 2, 3, 5}                  # session 4 + 5 = 9, the last one
    cop = table.loc[(table.company == "COP") & (table.horizon == 5)]
    assert np.allclose(cop.reference, 100 * math.log(0.7))
    assert (table.loc[table.company == "VLO", "path_length"] == 1).all()
    assert table.deviation.equals(table.trading - table.reference)
    status = pr.status(table, seeds=(1, 2))
    assert (status.loc[status.source == "wti", "status"] == "missing").all()


def test_p4_compares_every_market_variant_with_the_mixed_market():
    rows = []
    for composition, h in pr.P4_CELLS:
        scale = 1.5 if composition == "100/100/200/100" else 1.0
        for seed in (1, 2, 3):
            for company in ("COP", "EOG", "VLO", "MPC", "JPM"):
                for horizon in (0, 5):
                    rows.append({"source": "wti", "change": 0.05, "h": h, "composition": composition, "seed": seed,
                                 "company": company, "horizon": horizon, "reference": 2.0,
                                 "trading": 2.0 * scale + 0.1 * seed})
    out = pr.p4_tables(pd.DataFrame(rows), np.random.default_rng(0))
    trend = out.loc[(out.cell == "40% trendowych") & out.contrast & (out.horizon == 5)]
    assert len(trend) == 2 and np.allclose(trend["mean"], 0.5)          # 1.5x the graph against 1.0x
    base = out.loc[(out.cell == pr.P4_CELLS[(pr.BASE, 0.0)])]
    assert not base.contrast.any() and np.allclose(base["mean"], 1.1)    # (2.0 + 0.2) / 2.0 on average


def test_stress_shocks_are_temporary_and_balanced():
    try:
        real = load_external("real_2024_2025")
    except FileNotFoundError as exc:  # processed data are not in the repository
        pytest.skip(str(exc))
    levels = ss.stress_levels(real, 0.25)
    factor = (levels.wti / real.wti).to_numpy()
    signs = ss.stress_signs()
    assert sorted(signs) == [-1] * 6 + [1] * 6
    for start, sign in zip(ss.STRESS_STARTS, signs):
        window = factor[start:start + ss.STRESS_LENGTH]
        assert np.allclose(window, 1.25 ** sign)
    assert np.allclose(factor[ss.STRESS_STARTS[-1] + ss.STRESS_LENGTH:], 1.0)     # the data again after the series
    assert np.allclose(factor[:ss.STRESS_STARTS[0]], 1.0)
    assert (levels.drop(columns=["date", "wti"]) == real.drop(columns=["date", "wti"])).all().all()


def test_explorer_labels_and_page():
    from marketsim.viz import shock_explorer as ex

    assert ex.scenario_label("wti", 0.05, 0.0, pr.BASE) == ("P1", "Ropa WTI +5%")
    assert ex.scenario_label("NVDA", -0.01, 0.6, pr.BASE)[1] == "Placebo NVDA −1% (h = 0,6)"
    assert ex.scenario_label("wti", 0.05, 0.0, "200/200/0/100") == ("P4", "Ropa WTI +5%: bez trendowych")
    page = ex.render({"graph": ex.graph_payload(), "scenarios": [], "stress": None})
    assert "/*PAYLOAD*/" not in page and page.startswith("<!doctype html>")
