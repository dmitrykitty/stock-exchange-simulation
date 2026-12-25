"""F13-F16. Use entire runs as statistical units, retaining unstable paths."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim import paths
from marketsim.analysis.common_owners import association, common_owners
from marketsim.analysis.portfolio_selection import baskets, drawdowns
from marketsim.analysis.runs import daily
from marketsim.analysis.stats import paired, wilson
from marketsim.experiments.config import expand, load_config
from marketsim.graph.api import load_graph
from marketsim.sim.api import run_id
from marketsim.sim.log_schema import RunLog, load_run


def checked_runs(directory: Path) -> Iterator[RunLog]:
    """Reject partial, mixed or stale batches before comparing cells."""
    config = load_config(paths.PROJECT_ROOT / "configs" / "risk" / f"{directory.name}.yaml")
    expected = [run_id(s.config, s.seed) for s in expand(config)]
    manifest = json.loads((directory / "experiment.json").read_text())
    if manifest["runs"] != expected or len(set(expected)) != len(expected):
        raise ValueError(f"Experiment configuration mismatch: {directory}")
    for name in expected:
        log = load_run(directory / name)
        if log.meta["run_id"] != name or log.meta["initial_resources"] != log.meta["final_resources"]:
            raise ValueError(f"Invalid log: {name}")
        yield log


def trading_gain(log: RunLog, mark: np.ndarray) -> dict[str, float]:
    """USD per participant vs keeping initial holdings, marked at final midpoint or last trade."""
    trades = log["trades"]
    kinds = np.array(log.meta["population"]["kinds"])
    gain = np.zeros(len(kinds))
    value = (
        (mark[trades.asset] - trades.price.to_numpy()) * trades.qty.to_numpy() * trades.taker_side.to_numpy()
    )
    np.add.at(gain, trades.taker_owner, value)
    np.add.at(gain, trades.maker_owner, -value)
    if not np.isclose(gain.sum(), 0):
        raise ValueError("Trading gains must balance across counterparties")
    return {f"gain_{k}": gain[kinds == k].mean() / 100 for k in np.unique(kinds)}


def stability(root: Path, out: Path) -> None:
    portfolios = {k: baskets(18, k) for k in [1, 4, 18]}
    rows, gains = [], []
    for log in checked_runs(root / "stability"):
        s = log.meta["resolved_agents"]
        key = {
            "seed": log.meta["seed"],
            "trend": s["trend"] / 500,
            "h": s["herding"]["h"],
            "capital": s["concentration"],
        }
        p, r = daily(log)
        ratio = (p / r).iloc[10:].to_numpy()
        if not np.isfinite(ratio).all() or ratio.min() <= 0:
            raise ValueError("Invalid close")
        upper, lower = ratio > 2, ratio < 0.5
        hit = (upper | lower).any(axis=0)
        row = dict(**key, unstable=hit.any(), above=upper.any(), below=lower.any(), affected=hit.sum())
        growth = (p.iloc[10:] / p.iloc[10]).to_numpy()
        for k, w in portfolios.items():
            dd = drawdowns(growth @ w.T)
            row[f"mdd{k}"] = dd.mean()
            row[f"loss20_{k}"] = (dd >= 20).mean()
        rows.append(row)
        gains.append(key | trading_gain(log, p.iloc[-1].to_numpy()))
    df = pd.DataFrame(rows)
    df.to_csv(out / "stability_seeds.csv", index=False)
    pd.DataFrame(gains).to_csv(out / "trading_gain.csv", index=False)
    keys = ["trend", "h", "capital"]
    summary = df.groupby(keys).mean().drop(columns="seed")
    bounds = [wilson(int(group.unstable.sum()), len(group)) for _, group in df.groupby(keys)]
    summary["lo"], summary["hi"] = zip(*bounds)
    summary.to_csv(out / "stability.csv")
    rng = np.random.default_rng(7101)
    contrasts = []
    for (h, capital), frame in df.groupby(["h", "capital"]):
        for metric in ["mdd1", "mdd4", "mdd18", "affected"]:
            result = paired(frame[frame.trend == 0.4], frame[frame.trend == 0.2], metric, rng, family=16)
            contrasts.append(dict(h=h, capital=capital, metric=metric, **result))
    pd.DataFrame(contrasts).to_csv(out / "trend_contrasts.csv", index=False)


def ownership(root: Path, out: Path, sensitivity: bool = False) -> None:
    graph = load_graph("real_v1")
    reachable = {"NVDA"}
    for _ in graph.companies():
        reachable.update(e.child for e in graph.edges if e.parent in reachable)
    other = [c for c in graph.companies() if c not in reachable]
    nvda = graph.companies().index("NVDA")
    data = {}
    edges = []
    series = []
    for log in checked_runs(root / ("sensitivity" if sensitivity else "ownership")):
        s = log.meta["resolved_agents"]
        policy = "off" if not s["risk_limit"] else "spread" if s["risk_limit_span"] else "common"
        if sensitivity:
            policy = f"{s['risk_limit_share']:.2f}_{s['inventory_skew_ticks']:.1f}"
        key = (log.meta["seed"], s["ownership"], policy, s["company_shock"]["change"])
        p, _ = daily(log)
        events = log["events"]
        events = events[(events.kind == "risk_limit") & (events.t >= 10) & (events.t < 15)]
        ids = {json.loads(payload)["agent"] for payload in events.payload}
        follows = log.meta["population"]["followed_assets"]
        owners = {i for i, assets in enumerate(follows) if nvda in assets}
        book = log["book"]
        book = book[(book.t >= 10) & (book.t < 15) & book.asset.isin([p.columns.get_loc(c) for c in other])]
        valid = book[(book.best_ask > 0) & (book.best_bid > 0)]
        stats = {
            "triggers": len(events),
            "secondary": len(ids - owners),
            "spread_bps": (
                20000 * (valid.best_ask - valid.best_bid) / (valid.best_ask + valid.best_bid)
            ).mean(),
            "empty_pct": 100 * (1 - len(valid) / len(book)),
            "depth": book.depth5_bid.mean(),
        }
        stats["near_floor"] = int((p.iloc[14][other] <= p.iloc[9][other] * 0.01).sum())
        network = common_owners(follows, list(p.columns))
        if not sensitivity and key[0] == 7201 and policy == "off" and not key[-1]:
            network.to_csv(out / f"network_{s['ownership']}.csv")
        data[key] = p, owners, stats, network.loc["NVDA", other]
    rows = []
    for (seed, topology, policy, change), (p, holders, metrics, overlap) in data.items():
        if not change:
            continue
        control, base_holders, base, expected_overlap = data[seed, topology, policy, 0]
        if not overlap.equals(expected_overlap) or holders != base_holders:
            raise ValueError("Ownership changed within pair")
        if not sensitivity and holders != data[seed, "clustered", "off", 0][1]:
            raise ValueError("NVDA holders changed")
        if not p.iloc[:10].equals(control.iloc[:10]):
            raise ValueError("Pre-shock daily prices differ")
        gap = 100 * (p.iloc[14] - control.iloc[14]) / control.iloc[9]
        for name in other:
            edges.append(
                {
                    "seed": seed,
                    "topology": topology,
                    "policy": policy,
                    "asset": name,
                    "overlap": overlap[name],
                    "gap": gap[name],
                }
            )
        for day in range(9, 20):
            returns = 100 * (p.iloc[day] - control.iloc[day]) / control.iloc[9]
            series.append(
                {
                    "seed": seed,
                    "topology": topology,
                    "policy": policy,
                    "day": day,
                    "spill": returns[other].mean(),
                    "nvda": returns["NVDA"],
                }
            )
        row = {
            "seed": seed,
            "topology": topology,
            "policy": policy,
            "spill": gap[other].mean(),
            "worst": gap[other].min(),
            "nvda": gap["NVDA"],
            "owners": len(holders),
        }
        for name, value in metrics.items():
            row[name] = value - base[name]
            row[name + "_shock"] = value
        rows.append(row)
    df = pd.DataFrame(rows)
    if sensitivity:
        main = pd.read_csv(out / "ownership_seeds.csv")
        main = main[
            (main.topology == "clustered") & main.seed.isin(df.seed) & (main.policy != "spread")
        ].copy()
        main.policy = main.policy.map({"off": "0.00_0.3", "common": "1.00_0.3"})
        combined = pd.concat([df, main], ignore_index=True)
        combined.to_csv(out / "sensitivity_seeds.csv", index=False)
        combined.groupby("policy").mean(numeric_only=True).to_csv(out / "sensitivity.csv")
        return
    pd.DataFrame(series).to_csv(out / "paths.csv", index=False)
    association(pd.DataFrame(edges), out)
    df.to_csv(out / "ownership_seeds.csv", index=False)
    df.groupby(["topology", "policy"]).mean().drop(columns="seed").to_csv(out / "ownership.csv")
    rng = np.random.default_rng(7201)
    contrasts = []
    for topology, group in df.groupby("topology"):
        for metric in ["spill", "worst", "triggers", "secondary", "spread_bps", "depth"]:
            for policy, baseline in [("common", "off"), ("spread", "off"), ("spread", "common")]:
                result = paired(
                    group[group.policy == policy], group[group.policy == baseline], metric, rng, family=36
                )
                contrasts.append(
                    dict(topology=topology, metric=metric, comparison=f"{policy}-{baseline}", **result)
                )
    for policy, group in df.groupby("policy"):
        for metric in ["spill", "worst", "secondary"]:
            result = paired(
                group[group.topology == "clustered"],
                group[group.topology == "shuffled"],
                metric,
                rng,
                family=9,
            )
            contrasts.append(dict(topology="clustered-shuffled", metric=metric, comparison=policy, **result))
    pd.DataFrame(contrasts).to_csv(out / "ownership_contrasts.csv", index=False)


def robustness(root: Path, out: Path) -> None:
    """Combine the extra shock arms with their exact unchanged baseline configurations."""
    records = []
    controls = {}
    graph = load_graph("real_v1")
    source = graph.companies().index("NVDA")
    other = [c for c in graph.companies() if c != "NVDA" and "NVDA" not in graph.parents(c)]
    for log in checked_runs(root / "robustness"):
        s = log.meta["resolved_agents"]
        seed = log.meta["seed"]
        topology = s["ownership"]
        share = s["risk_limit_share"] if s["risk_limit"] else 0
        change = s["company_shock"]["change"]
        key = seed, topology, share
        if not change:
            controls[key] = log.path
            continue
        if change == -0.25:
            # Only the name and shock size differ from the F15 controls.
            from marketsim.experiments.config import RunConfig

            config = RunConfig(**log.meta["config"])
            agents = {
                **config.agents,
                "risk_limit_span": 0.0,
                "company_shock": {**config.agents["company_shock"], "change": 0.0},
            }
            base = replace(config, name="ownership", agents=agents)
            controls[key] = root / "ownership" / run_id(base, seed)
        baseline = load_run(controls[key])
        p, _ = daily(log)
        q, _ = daily(baseline)
        if not p.iloc[:10].equals(q.iloc[:10]):
            raise ValueError("Robustness control mismatch")

        def triggered(run: RunLog) -> int:
            follows = run.meta["population"]["followed_assets"]
            events = run["events"]
            window = events[(events.kind == "risk_limit") & (events.t >= 10) & (events.t < 15)]
            return sum(source not in follows[i] for i in {json.loads(v)["agent"] for v in window.payload})

        records.append(
            {
                "seed": seed,
                "topology": topology,
                "share": share,
                "shock": change,
                "spill": 100 * ((p.iloc[14] - q.iloc[14]) / q.iloc[9])[other].mean(),
                "secondary": triggered(log) - triggered(baseline),
                "near_floor_shock": int((p.iloc[14][other] <= p.iloc[9][other] * 0.01).sum()),
            }
        )
    new = pd.DataFrame(records)
    main = pd.read_csv(out / "ownership_seeds.csv")
    main = main[main.seed.isin(new.seed) & (main.topology == "shuffled") & (main.policy != "spread")].copy()
    main["share"] = (main.policy == "common").astype(float)
    clustered = pd.read_csv(out / "sensitivity_seeds.csv")
    clustered = clustered[clustered.policy.str.endswith("_0.3")].copy()
    clustered["share"] = clustered.policy.str.split("_").str[0].astype(float)
    old = pd.concat([main, clustered]).assign(shock=-0.5)
    frame = pd.concat([new, old[new.columns]], ignore_index=True)
    by = ["shock", "topology", "share"]
    if frame.duplicated([*by, "seed"]).any() or not (frame.groupby(by).size() == 8).all():
        raise ValueError("Unbalanced sensitivity comparison")
    frame.to_csv(out / "robustness_seeds.csv", index=False)
    frame.groupby(by).mean().drop(columns="seed").to_csv(out / "robustness.csv")


if __name__ == "__main__":
    root = paths.runs_dir() / "risk"
    out = root / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    stability(root, out)
    ownership(root, out)
    ownership(root, out, sensitivity=True)
    robustness(root, out)
