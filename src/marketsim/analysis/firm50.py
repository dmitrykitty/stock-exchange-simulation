"""Reproduce the 50-company paper's historical controls and seed statistics."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim import paths
from marketsim.analysis.edge_check import evaluate, shuffle
from marketsim.analysis.market50 import analyze, estimate
from marketsim.analysis.peer_risk import run as pair_risk
from marketsim.graph.api import load_graph
from marketsim.graph.firm50 import returns

ROOT = paths.runs_dir() / "firm50"
OUT = ROOT / "tables"


def historical(out: Path = OUT) -> None:
    out.mkdir(exist_ok=True, parents=True)
    g = load_graph("firm50")
    names = g.companies()
    sample = returns().loc["2021":"2025"]
    pos = {name: i for i, name in enumerate(names)}
    links = [(pos[e.parent], pos[e.child]) for e in g.edges if e.parent in pos]
    targets = [names[t] for t in sorted({c for _, c in links})]
    graphs = [links, *shuffle(links, 7401, 200)]
    rows = []
    for lag in (0, 1):
        values = evaluate(sample, names, g.externals(), graphs, lag)
        scores = values.mean(axis=1)
        pd.DataFrame(values, columns=targets).to_csv(out / f"edges_{lag}.csv", index_label="graph_id")
        rows.append(
            {
                "lag": lag,
                "targets": len(targets),
                "gain": scores[0],
                "positive": int(sum(values[0] > 0)),
                "null_mean": scores[1:].mean(),
                "null95": np.quantile(scores[1:], 0.95),
                "matched_or_better": int(sum(scores[1:] >= scores[0])),
            }
        )
    pd.DataFrame(rows).to_csv(out / "history.csv", index=False)
    r = sample[names]
    pd.DataFrame(
        {
            "n": r.count(),
            "annualized_sd": r.std() * np.sqrt(252),
            "max_abs_log_return": r.abs().max(),
            "max_day": r.abs().idxmax(),
        }
    ).to_csv(out / "diagnostics.csv", index_label="ticker")


def comparisons(out: Path = OUT) -> None:
    frame = pd.read_csv(out / "pairs.csv")
    assets = pd.read_csv(out / "assets.csv")
    rng = np.random.default_rng(8101)
    results = []
    for day, part in frame.groupby("day"):
        wide = part.pivot(index="seed", columns=["network", "share"], values="spill")
        gaps = wide["clustered"] - wide["shuffled"]
        for low, high in [(0, 0.5), (0.5, 1), (0, 1)]:
            results.append(
                {
                    "day": day,
                    "comparison": f"{high:g} minus {low:g}",
                    **estimate((gaps[high] - gaps[low]).to_numpy(), rng),
                }
            )
        no = part[part.share == 0].groupby("seed").mean(numeric_only=True)
        for key in ["abs_near", "abs_far"]:
            results.append(
                {
                    "day": day,
                    "comparison": key + " minus abs_spill",
                    **estimate((no[key] - no.abs_spill).to_numpy(), rng),
                }
            )
        for (key, share), group in part.groupby(["network", "share"]):
            results.append(
                {
                    "day": day,
                    "comparison": f"tail4 minus tail1 {key} {share:g}",
                    **estimate((group.tail4 - group.tail1).to_numpy(), rng),
                }
            )
    pd.DataFrame(results).to_csv(out / "contrasts.csv", index=False)
    # Within each seed contrast unreachable stocks with and without initial common owners.
    sub = assets[(assets.network == "clustered") & (assets.distance == -1) & (assets.day == 5)]
    group = sub.groupby(["seed", "share", sub.common.gt(0)]).gap.mean().unstack()
    group.columns = ["none", "some"]
    group["difference"] = group.some - group.none
    group.to_csv(out / "overlap.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history-only", action="store_true")
    args = parser.parse_args()
    historical()
    pair_risk(OUT)
    if not args.history_only:
        analyze(ROOT, OUT, companies=True)
        comparisons()
