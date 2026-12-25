"""Loss of stability and recovery, read from paths of the distance between prices and values."""

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("matplotlib")

from marketsim.analysis import strategy_results as results


@pytest.fixture
def paths(monkeypatch):
    calm = np.full(20, 2.0)
    short, long, wave = calm.copy(), calm.copy(), calm.copy()
    short[3:7] = 12.0  # four sessions only
    long[8:] = 12.0  # from session 9 to the end
    wave[5:14] = 15.0
    wave[14:] = [9.0, 4.0, 4.0, 3.0, 2.0, 2.0]  # the wave ends with session 10, the distance is small again from session 16
    touch = np.full(20, 15.0)
    touch[12:15] = 2.0  # small for three sessions only
    late, twice = calm.copy(), calm.copy()
    late[12:] = 12.0  # only after the wave
    twice[5:10] = twice[15:] = 12.0  # during the wave, and once more after five calm sessions
    rows = {("base", 0, 1): calm, ("base", 1, 1): calm, ("late", 0, 1): late, ("late", 1, 1): twice, ("short", 0, 1): short, ("long", 0, 1): long, ("wave", 0, 1): wave,
            ("wave", 1, 1): touch}
    frame = pd.DataFrame(rows, index=[f"s{k}" for k in range(1, 21)]).T.rename_axis(["cell", "window", "seed"])
    monkeypatch.setattr(results, "gap_paths", lambda: frame)


def test_a_market_is_unstable_after_five_sessions_in_a_row(paths):
    state = results.instability()
    assert state.unstable.to_dict() == {("base", 0, 1): False, ("base", 1, 1): False, ("late", 0, 1): True, ("late", 1, 1): True, ("short", 0, 1): False, ("long", 0, 1): True,
                                        ("wave", 0, 1): True, ("wave", 1, 1): True}
    assert state["first"].loc[("long", 0, 1)] == 9 and np.isnan(state["first"].loc[("short", 0, 1)])
    assert state.largest.loc[("short", 0, 1)] == 12


def test_recovery_counts_sessions_after_the_wave(paths):
    back = results.recovery("wave", 10, on=0)
    assert back.lost.all()
    assert back.back.loc[(0, 1)] == 6 and np.isnan(back.back.loc[(1, 1)])  # session 16 is the sixth after the wave


def test_a_first_return_need_not_last(paths):
    state = results.recovery("late", 10, on=0)
    assert state.lost.tolist() == [False, True]  # what starts after the wave is not its first effect
    assert state.back.loc[(1, 1)] == 1 and state.again.tolist() == [False, True]
    assert not state.end.any() and state.calm_end.all()
    wave = results.recovery("wave", 10, on=0)
    assert not wave.again.any() and wave.end.tolist() == [True, False]
    assert wave.calm_end.all()
    assert wave.stayed.tolist() == [True, False] and not state.stayed.any()


def test_a_loss_before_the_wave_is_not_its_effect(paths):
    whole = results.recovery("wave", 10, on=0)
    first = results.instability().loc["wave"]["first"].max()  # the last run to leave its values
    assert whole.lost.all() and not results.recovery("wave", 10, on=int(first)).lost.any()


def test_a_market_that_never_left_its_values_does_not_come_back(paths):
    state = results.recovery("short", 10, on=0)
    assert not state.lost.any() and state.back.isna().all()


def test_a_session_without_mispriced_companies_counts_as_zero_and_has_no_owners(tmp_path, monkeypatch):
    groups = {"graph": 1.0, "news": 2.0, "wrong_graph": 3.0, "trend": 30.0, "switcher": 40.0}
    none = dict.fromkeys(groups, 0.0)
    rows = [{"session": s, "side": "above", "companies": n, **(groups if n else none), "cell": "wave", "window": w, "seed": 1}
            for s, n, w in ((1, 0, 0), (1, 0, 1), (2, 4, 0), (2, 0, 1))]
    pd.DataFrame(rows).to_csv(tmp_path / "details_holders.csv", index=False)
    monkeypatch.setattr(results, "RUNS", tmp_path)
    o = results.owners("wave", "above")
    assert o.companies.to_dict() == {1: 0, 2: 2}
    assert o.loc[1, ["informed", "trend", "wave", "others"]].isna().all()
    assert o.loc[2, ["informed", "trend", "wave", "others"]].tolist() == [6, 30, 40, 24]


def test_a_prediction_is_compared_with_the_group_that_has_the_knowledge(tmp_path, monkeypatch):
    unknown = {"unknown_news": 1.0, "unknown_graph": 0.9, "unknown_control": 0.8, "useful_graph": 15.0, "useful_control": 25.0}
    names = ("base", "trend_100", "history_60", "graph_history_60", "other_companies")
    pd.DataFrame([{"cell": c, "window": w, "seed": 1, **unknown} for c in names for w in (0, 1)]).to_csv(tmp_path / "details_known.csv", index=False)
    profit = {"profit_news": 1.0, "profit_graph": 3.0, "profit_history": 4.0, "profit_graph_history": 6.0, "profit_trend": 50.0}
    runs = {c: pd.DataFrame([{"window": w, "seed": 1, **profit} for w in (0, 1)]) for c in names}
    monkeypatch.setattr(results, "RUNS", tmp_path)
    monkeypatch.setattr(results, "cells", lambda: runs)
    monkeypatch.setattr(results, "PREDICTED", {c: results.PREDICTED.get(c, 0.0) for c in names})
    p = results.predictions()
    assert p.who.to_dict() == {"base": "graph", "trend_100": "graph", "history_60": "history", "graph_history_60": "graph_history",
                               "other_companies": "graph"}
    assert p.uncovered.round(6).to_dict() == {"base": 10, "trend_100": 10, "history_60": 20, "graph_history_60": 20, "other_companies": 10}
    assert p.useful.to_dict() == {"base": 15, "trend_100": 15, "history_60": 25, "graph_history_60": 25, "other_companies": 15}
    assert p["mean"].to_dict() == {"base": 2, "trend_100": 2, "history_60": 3, "graph_history_60": 5, "other_companies": 2}
    assert p.predicted["history_60"] == 5.1
    assert set(results.new_window().window) == {0, 1}


def test_what_the_graph_adds_is_measured_separately_for_young_and_old_companies(monkeypatch):
    def runs(who, young, old):
        rows = [{"window": w, "seed": s, "young_news": 1.0, "old_news": 1.0, f"young_{who}": 1 + young + w, f"old_{who}": 1 + old + w}
                for w in (0, 1) for s in (1, 2)]
        return pd.DataFrame(rows)

    monkeypatch.setattr(results, "cells", lambda: {"young_prices": runs("empty_history", 1.0, 3.0), "young_best": runs("history", 2.0, 3.0),
                                                   "young_graph": runs("graph_history", 2.5, 3.25)})
    g = {k: v[0] for k, v in results.by_age().items()}
    assert {k[1]: v for k, v in g.items() if k[0] == "young"} == {"best": 2.5, "prices": 1.5, "graph": 3.0, "added": 0.5, "links": 1.5}
    assert {k[1]: v for k, v in g.items() if k[0] == "old"} == {"best": 3.5, "prices": 3.5, "graph": 3.75, "added": 0.25, "links": 0.25}
    assert g["difference", "added"] == 0.25 and g["difference", "links"] == 1.25


def test_a_second_loss_must_start_after_the_given_session():
    away = [1.0] * 10 + [20.0] * 5 + [1.0] * 15
    path = pd.DataFrame([away], columns=[f"s{k}" for k in range(1, 31)])
    assert results.lost(path).tolist() == [True]
    assert results.lost(path, 11).tolist() == [False]  # only four sessions of it are left


def test_each_network_is_measured_on_its_own_moves(monkeypatch, tmp_path):
    rows = [(cell, w, seed, 2.0, part, inferred, 0.1)
            for w in (0, 1) for seed in (1, 2) for cell, part, inferred in
            (("few", "graph", 0.2), ("few", "peers", 0.3), ("many", "graph", 0.4), ("many", "peers", 0.6))]
    rows.append(("few", 0, 3, 2.0, "graph", 9.0, 0.1))  # a seed without its pair
    pd.DataFrame(rows, columns=["cell", "window", "seed", "sessions", "part", "inferred", "rest"]).to_csv(tmp_path / "response_information.csv", index=False)
    monkeypatch.setattr(results, "RUNS", tmp_path)
    assert results.quicker("few", "many").difference.tolist() == pytest.approx([20, 20])
    assert results.quicker("few", "many", "peers").difference.tolist() == pytest.approx([30, 30])


def test_the_shift_compares_how_long_the_speed_up_still_grows(monkeypatch, tmp_path):
    late = {2: {1: 0.3, 2: 0.1, 4: 0.0}, 5: {1: 0.1, 2: 0.3, 4: 0.1}, 10: {1: 0.0, 2: 0.1, 4: 0.3}}  # extra response by session
    rows = [(f"{cell}_{z}", w, 1, float(t), "graph", 0.2 + (extra + 0.01 * w * t if cell == "many" else 0), 0.1)
            for z, curve in late.items() for t, extra in curve.items() for w in (0, 1) for cell in ("few", "many")]
    pd.DataFrame(rows, columns=["cell", "window", "seed", "sessions", "part", "inferred", "rest"]).to_csv(tmp_path / "response_tempo.csv", index=False)
    monkeypatch.setattr(results, "RUNS", tmp_path)
    found = results.shift()
    assert found[2, 5][0] == pytest.approx(40)  # (0.3 - 0.1) - (0.1 - 0.3)
    assert found[5, 10][0] == pytest.approx(40)  # (0.3 - 0.1) - (0.1 - 0.3)


def test_information_and_pressure_of_the_same_number_of_investors_are_told_apart(monkeypatch, tmp_path):
    slope = {"old": (0.2, 0.0), "old_many_graph": (0.5, 0.0), "old_many": (0.2, 0.3)}  # for true hints, for old hints
    rows = [(cell, w, 1, t, part, 0.4 + extra * (t == 2.0 or part == "graph") + 0.01 * w * (cell != "old"), 0.4)
            for cell, both in slope.items() for part, extra in zip(("graph", "old_graph"), both) for w in (0, 1) for t in (2.0, 6.0)]
    pd.DataFrame(rows, columns=["cell", "window", "seed", "sessions", "part", "inferred", "rest"]).to_csv(tmp_path / "response_placebo.csv", index=False)
    pd.DataFrame([(c, w, 1, gap + w, 1.0, 2.0) for c, gap in (("old", 2.0), ("old_many_graph", 1.8), ("old_many", 2.1)) for w in (0, 1)],
                 columns=["cell", "window", "seed", "gap_pct", "profit_old_graph", "profit_news"]).to_csv(tmp_path / "placebo.csv", index=False)
    monkeypatch.setattr(results, "RUNS", tmp_path)
    found = {k: round(v[0], 6) for k, v in results.placebo().items()}
    assert found == {"true instead of old hints": 30, "true hints, more old ones": 0.5, "pressure of old hints": 30.5,
                     "pressure after 6 sessions": 0.5, "distance from values": -0.3, "gain of old hints": -1}


def test_commission_during_the_run_is_compared_with_the_same_seed(monkeypatch, tmp_path):
    columns = ["cell", "window", "seed", "profit_graph", "profit_news", "turnover_graph", "turnover_news"]
    fees = [(f"{c}_{k}", w, 1, 10.0 + w - (c == "many"), 4.0, 5.0, 5.0) for c in ("few", "many") for k in ("charged", "both") for w in (0, 1)]
    old = [(f"{c}{k}", w, s, 9.0 + w + 50 * (s == 2), 4.0, 10.0, 5.0) for c in ("few", "many") for k in ("", "_fee") for w in (0, 1) for s in (1, 2)]
    pd.DataFrame(fees, columns=columns).to_csv(tmp_path / "fees.csv", index=False)
    pd.DataFrame(old, columns=columns).to_csv(tmp_path / "information.csv", index=False)
    pd.DataFrame([(f"{c}_{k}", w, 1, 2.0, 0.3 + 0.2 * (c == "many"), 0.1) for c in ("few", "many") for k in ("charged", "both") for w in (0, 1)],
                 columns=["cell", "window", "seed", "sessions", "inferred", "rest"]).to_csv(tmp_path / "response_fees.csv", index=False)
    monkeypatch.setattr(results, "RUNS", tmp_path)
    found = results.wallets()
    assert found["blind, few: during - afterwards"][0] == pytest.approx(3)  # 6 against 5 - 0.4 * 5; the second seed has no pair
    assert found["thrifty: premium, many - few"][0] == pytest.approx(-1)
    assert found["blind: response"][0] == pytest.approx(20)


def test_an_uninterrupted_run_reports_when_it_first_loses_its_balance(monkeypatch, tmp_path):
    short, long = [2.0] * 3 + [12.0] * 4 + [2.0] * 5, [2.0] * 6 + [12.0] * 6  # four sessions are not enough
    rows = [{"cell": "base", "seed": seed, "session": s, "gap": gap, "price_trend": 10.0 + seed}
            for seed, path in ((1, short), (2, long)) for s, gap in enumerate(path, 1)]
    pd.DataFrame(rows).to_csv(tmp_path / "horizon.csv", index=False)
    monkeypatch.setattr(results, "RUNS", tmp_path)
    gap, share, first = results.one_run("base")
    assert first == [None, 7]
    assert gap.shape == (12, 2)
    assert (share.trend == 11.5).all()
