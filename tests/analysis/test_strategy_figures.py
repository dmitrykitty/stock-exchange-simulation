"""The test of the graph against swaps of companies inside their industry."""

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("matplotlib")

from marketsim.analysis import strategy_figures as figures


def test_swaps_stay_inside_an_industry(monkeypatch):
    names, industry = list("abcd"), np.array([0, 0, 1, 1])
    monkeypatch.setattr(figures, "same_industry", lambda _: (industry[:, None] == industry) & ~np.eye(4, dtype=bool))
    # a follows c in every case; nobody follows anybody else
    pairs = [(i, j) for i in range(4) for j in range(4) if i != j]
    rows = [(i, j, 1.0, 1.0 if (i, j) == (0, 2) else -1.0) for i, j in pairs]
    monkeypatch.setattr(figures, "report_day_test", lambda *_: pd.DataFrame(rows, columns=["child", "parent", "predicted", "actual"]))
    link = np.zeros((4, 4), dtype=bool)
    link[0, 2] = True
    out = figures.within_industry(None, names, {"link": link}, None, 0.0, draws=2000).loc["link"]
    assert out.real == 100 and out.as_good == 20 * out["mean"]  # a swap is right only if it finds the same pair
    assert abs(out["mean"] - 25) < 3  # one of the four pairs between the two industries
