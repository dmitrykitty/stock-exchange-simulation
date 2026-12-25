"""One market, two networks. Paired event study for the 50-asset report."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim import paths
from marketsim.analysis.common_owners import common_owners
from marketsim.analysis.portfolio_selection import baskets
from marketsim.analysis.runs import daily
from marketsim.experiments.config import expand, load_config
from marketsim.graph.api import DependencyGraph, load_graph
from marketsim.sim.api import run_id
from marketsim.sim.log_schema import load_run

ROOT = paths.runs_dir() / "market50"
OUT = ROOT / "tables"


def distances(graph: DependencyGraph) -> dict[str, int]:
    """Shortest directed distance from NVDA. -1 denotes no path."""
    dist = {"NVDA": 0}
    for depth in range(1, len(graph.companies())):
        for edge in graph.edges:
            if edge.w_full and dist.get(edge.parent) == depth - 1:
                dist.setdefault(edge.child, depth)
    return {c: dist.get(c, -1) for c in graph.companies()}


def estimate(values: np.ndarray, rng: np.random.Generator) -> dict[str, float]:
    """Resample whole seeds, never individual assets."""
    if len(values) != 12 or not np.isfinite(values).all():
        raise ValueError("Expected 12 finite seed statistics")
    means = rng.choice(values, (10000, len(values))).mean(axis=1)
    lo, hi = np.quantile(means, [0.025, 0.975])
    return {"mean": values.mean(), "lo": lo, "hi": hi, "positive": int((values > 0).sum())}


def summarize(frame: pd.DataFrame, out: Path) -> None:
    rng = np.random.default_rng(8101)
    rows = []
    for (day, share), sample in frame.groupby(["day", "share"]):
        for metric in [
            "spill",
            "near",
            "abs_near",
            "abs_far",
            "abs_spill",
            "far",
            "origin",
            "floor",
            "secondary",
            "portfolio",
            "breadth",
            "tail1",
            "tail4",
            "loss10",
            "exposed",
        ]:
            wide = sample.pivot(index="seed", columns="network", values=metric)
            wide["difference"] = wide.clustered - wide.shuffled
            for key, series in wide.items():
                rows.append(
                    dict(day=day, share=share, metric=metric, network=key, **estimate(series.to_numpy(), rng))
                )
    pd.DataFrame(rows).to_csv(out / "summary.csv", index=False)


def analyze(root: Path = ROOT, out: Path = OUT, *, companies: bool = False) -> None:
    graph_name = "firm50" if companies else "pilot50"
    graph = load_graph(graph_name)
    names = graph.companies()
    dist = distances(graph)
    nodes = pd.Series(dist, name="distance")
    other = nodes[nodes == -1].index
    if len(names) != 50 or len(other) != (34 if companies else 22):
        raise ValueError("Unexpected graph")
    out.mkdir(exist_ok=True, parents=True)
    nodes.to_csv(out / "distances.csv", index_label="asset")
    family = "firm50" if companies else "market50"
    cfg = load_config(paths.PROJECT_ROOT / "configs" / family / "cascade50.yaml")
    expected = [run_id(s.config, s.seed) for s in expand(cfg)]
    directory = root / "cascade50"
    if (
        json.loads((directory / "experiment.json").read_text())["runs"] != expected
        or len(set(expected)) != 144
    ):
        raise ValueError("Wrong run set")
    weights = baskets(len(other), 4)
    invariant = {}
    controls = {}
    rows = []
    assets = []
    graph_dir = paths.graph_dir() / graph_name
    digest = hashlib.sha256(
        b"".join((graph_dir / f).read_bytes() for f in ["nodes.csv", "edges.csv"])
    ).hexdigest()
    audit = []
    for rid in expected:
        log = load_run(directory / rid)
        meta = log.meta
        if meta["run_id"] != rid or meta["initial_resources"] != meta["final_resources"]:
            raise ValueError(f"Resource or identity check failed for {rid}")
        if meta["graph_sha256"] != digest or meta["config"]["graph"] != graph_name:
            raise ValueError(f"Different graph in {rid}")
        seed = meta["seed"]
        s = meta["resolved_agents"]
        network, share = s["ownership"], s["risk_limit_share"]
        audit.append(
            {
                "run_id": rid,
                "seed": seed,
                "network": network,
                "share": share,
                "shock": s["company_shock"]["change"],
                "graph_sha256": digest,
            }
        )
        key = seed, network, share
        pop = meta["population"]
        follows = pop["followed_assets"]
        owners = {i for i, ids in enumerate(follows) if names.index("NVDA") in ids}
        counts = np.bincount(np.asarray(follows).ravel(), minlength=50)
        signature = owners, counts.tolist(), pop["fund_ids"], pop["risk_limited"]
        if invariant.setdefault((seed, share), signature) != signature:
            raise ValueError("Mismatched owners or eligibility")
        p, _ = daily(log)
        if list(p.columns) != names or not np.isfinite(p).all().all() or (p <= 0).any().any():
            raise ValueError("Invalid daily prices")
        events = log["events"]
        events = events[(events.kind == "risk_limit") & (events.t >= 10)]
        secondary = [
            len({json.loads(v)["agent"] for v in events.loc[events.t < 10 + k, "payload"]} - owners)
            for k in range(1, 11)
        ]
        if s["company_shock"]["change"] == 0:
            controls[key] = p, secondary, follows
            continue
        base, baseline, original = controls.pop(key)
        if original != follows or not p.iloc[:10].equals(base.iloc[:10]):
            raise ValueError("Different initial portfolios or pre-shock paths")
        overlap = common_owners(follows, names)
        if seed == 8101 and share == 0:
            overlap.to_csv(out / f"owners_{network}.csv")
        gap = (100 * (p - base) / base.iloc[9]).iloc[10:]
        for day, (_, g) in enumerate(gap.iterrows(), 1):
            t = day + 9
            tag = {"seed": seed, "network": network, "share": share, "day": day}
            stocks = g[other].to_numpy()
            portfolios = weights @ stocks
            if not np.isclose(portfolios.mean(), stocks.mean()):
                raise ValueError("Inconsistent equal-weight portfolio returns")
            exposure = overlap.loc["NVDA", other].to_numpy()
            rows.append(
                dict(
                    **tag,
                    tail1=np.quantile(stocks, 0.05),
                    tail4=np.quantile(portfolios, 0.05),
                    exposed=int((exposure > 0).sum()),
                    loss10=100 * np.mean(portfolios <= -10),
                    spill=g[other].mean(),
                    near=g[nodes == 1].mean(),
                    abs_near=g[nodes == 1].abs().mean(),
                    abs_far=g[nodes >= 2].abs().mean(),
                    abs_spill=g[other].abs().mean(),
                    far=g[nodes >= 2].mean(),
                    origin=g.NVDA,
                    portfolio=g.mean(),
                    floor=int((p.loc[t, other] <= 0.01 * p.loc[9, other]).sum()),
                    breadth=int((g[other] <= -10).sum()),
                    secondary=secondary[day - 1] - baseline[day - 1],
                )
            )
            assets.extend(
                dict(**tag, asset=c, distance=dist[c], common=overlap.loc["NVDA", c], gap=g[c]) for c in names
            )
    if controls or len(rows) != 720:
        raise ValueError("Incomplete pairs")
    pd.DataFrame(audit).to_csv(out / "runs.csv", index=False)
    frame = pd.DataFrame(rows)
    frame.to_csv(out / "pairs.csv", index=False)
    pd.DataFrame(assets).to_csv(out / "assets.csv", index=False)
    summarize(frame, out)


if __name__ == "__main__":
    analyze()
