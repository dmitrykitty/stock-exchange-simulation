"""Directed common-ownership exposures and seed-level permutation diagnostics."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


def common_owners(follows: list[list[int]], tickers: list[str]) -> pd.DataFrame:
    """Row i, column j = fraction of initial followers of j who also follow i."""
    membership = np.zeros((len(follows), len(tickers)), dtype=np.int64)
    for i, assets in enumerate(follows):
        membership[i, assets] = 1
    counts = membership.sum(axis=0)
    if not counts.all():
        raise ValueError("An asset has no followers")
    return pd.DataFrame((membership.T @ membership) / counts, index=tickers, columns=tickers)


def association(frame: pd.DataFrame, out: Path) -> None:
    """Compare same-shock spillover with and without limits for each ticker, ignoring unreachable controls' order."""
    keys = ["topology", "seed", "asset"]
    wide = frame.pivot(index=keys, columns="policy", values="gap")
    wide["overlap"] = frame[frame.policy == "off"].set_index(keys).overlap
    if wide.isna().any().any():
        raise ValueError("Incomplete ownership comparison")
    wide.to_csv(out / "common_owners.csv")
    rng = np.random.default_rng(7201)
    rows = []
    for topology, group in wide.groupby(level="topology"):
        for policy in ["common", "spread"]:
            observed, null = [], []
            for _, sample in group.groupby(level="seed"):
                x = sample.overlap.to_numpy()
                y = (sample.off - sample[policy]).to_numpy()
                x = x - x.mean()
                y = y - y.mean()
                denom = np.linalg.norm(x) * np.linalg.norm(y)
                if denom == 0:
                    continue
                observed.append((x @ y) / denom)
                shuffled = rng.permuted(np.broadcast_to(y, (5000, len(y))), axis=1)
                null.append((shuffled @ x) / denom)
            if not observed:
                raise ValueError("No variation in co-ownership or outcome")
            lo, hi = np.quantile(np.mean(null, axis=0), [0.025, 0.975])
            rows.append(
                {
                    "topology": topology,
                    "policy": policy,
                    "seeds": len(observed),
                    "mean_corr": np.mean(observed),
                    "null_lo": lo,
                    "null_hi": hi,
                }
            )
    pd.DataFrame(rows).to_csv(out / "ownership_association.csv", index=False)
