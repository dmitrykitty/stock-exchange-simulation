"""Fresh-seed replication of the two pre-specified ownership comparisons."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim import paths
from marketsim.analysis.risk import checked_runs
from marketsim.analysis.runs import daily
from marketsim.graph.api import load_graph


def sign_tail(matches: int, n: int) -> float:
    """One-sided binomial tail under equally likely signs, excluding zero differences."""
    return sum(math.comb(n, k) for k in range(matches, n + 1)) / 2**n


def confirmation(root: Path, out: Path) -> None:
    g = load_graph("real_v1")
    names = g.companies()
    reach = {"NVDA"}
    for _ in names:
        reach.update(e.child for e in g.edges if e.parent in reach)
    other = [c for c in names if c not in reach]
    if len(other) != 15:
        raise ValueError("Unexpected spillover universe")
    controls = {}
    groups = {}
    rows = []
    for log in checked_runs(root / "confirmation"):
        seed = log.meta["seed"]
        agents = log.meta["resolved_agents"]
        topology = agents["ownership"]
        share = agents["risk_limit_share"]
        shock = agents["company_shock"]["change"]
        key = seed, topology, share
        pop = log.meta["population"]
        holders = [i for i, ids in enumerate(pop["followed_assets"]) if names.index("NVDA") in ids]
        invariant = holders, pop["risk_limited"], pop["fund_ids"]
        if groups.setdefault((seed, share), invariant) != invariant:
            raise ValueError("Shock holders or limit assignment changed across networks")
        p, _ = daily(log)
        if shock == 0:
            controls[key] = p
            continue
        base = controls[key]
        if not p.iloc[:10].equals(base.iloc[:10]):
            raise ValueError("Confirmation paths differ before news")
        gap = 100 * (p[other] - base[other]) / base.iloc[9][other]
        rows.append(
            {
                "seed": seed,
                "topology": topology,
                "share": share,
                "spill": gap.iloc[14].mean(),
                "early": gap.iloc[12].mean(),
                "late": gap.iloc[19].mean(),
                "near_floor": int((p.iloc[14][other] <= 0.01 * p.iloc[9][other]).sum()),
            }
        )
    frame = pd.DataFrame(rows)
    wide = frame.pivot(index="seed", columns=["topology", "share"], values="spill")
    diff = wide["clustered"] - wide["shuffled"]
    if diff.shape != (16, 2) or not np.isfinite(diff.to_numpy()).all():
        raise ValueError("Incomplete replication")
    rng = np.random.default_rng(7501)
    results = []
    for label, values, direction in [
        ("half", diff[0.5], -1),
        ("all", diff[1.0], 1),
        ("interaction", diff[1.0] - diff[0.5], 0),
    ]:
        lo, hi = np.quantile(rng.choice(values.to_numpy(), (10000, len(values))).mean(axis=1), [0.025, 0.975])
        row = {"comparison": label, "mean": values.mean(), "lo": lo, "hi": hi}
        if direction:
            matches = int((values * direction > 0).sum())
            n = int((values != 0).sum())
            row.update(matches=matches, nonzero=n, adjusted_p=min(1.0, 2 * sign_tail(matches, n)))
        results.append(row)
    out.mkdir(exist_ok=True, parents=True)
    frame.to_csv(out / "confirmation_seeds.csv", index=False)
    pd.DataFrame(results).to_csv(out / "confirmation.csv", index=False)


if __name__ == "__main__":
    root = paths.runs_dir() / "risk"
    confirmation(root, root / "analysis")
