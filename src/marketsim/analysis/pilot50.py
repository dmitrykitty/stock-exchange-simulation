"""Paired pilot diagnostic: mean absolute log-price differences by distance from NVDA."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim.analysis.runs import daily
from marketsim.graph.api import load_graph
from marketsim.sim.log_schema import load_run


def summarize(directory: Path) -> pd.DataFrame:
    """Compare the pilot shock and its same-seed control at the next two closes."""
    graph = load_graph("pilot50")
    distance = {"NVDA": 0}
    for depth in range(1, len(graph.companies())):
        for edge in graph.edges:
            if edge.w_full and distance.get(edge.parent) == depth - 1:
                distance.setdefault(edge.child, depth)
    prices = {}
    for meta in sorted(directory.glob("*/meta.json")):
        log = load_run(meta.parent)
        config = log.meta["config"]
        shock = config["agents"]["company_shock"]
        key = (log.meta["seed"], shock["change"])
        if (
            key in prices
            or config["graph"] != "pilot50"
            or shock["asset"] != "NVDA"
            or shock["time"] != 20
            or shock["change"] not in (0, -0.25)
        ):
            raise ValueError(f"Unexpected pilot configuration: {meta}")
        prices[key] = daily(log)[0]
    if not prices:
        raise ValueError("No runs found")
    rows = []
    for seed in sorted({s for s, _ in prices}):
        if (seed, 0) not in prices or (seed, -0.25) not in prices:
            raise ValueError(f"Missing pair for seed {seed}")
        control, shocked = prices[seed, 0], prices[seed, -0.25]
        if not control.iloc[:20].equals(shocked.iloc[:20]):
            raise ValueError(f"Pre-shock paths differ for seed {seed}")
        gap = (100 * np.log(shocked / control)).abs().loc[[21, 22]].T
        gap["distance"] = [str(distance.get(c, "unreachable")) for c in gap.index]
        rows.append(gap.groupby("distance").mean())
    result = pd.concat(rows).groupby(level=0).mean()
    result.insert(0, "assets", gap["distance"].value_counts())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(summarize(parser.parse_args().directory))
