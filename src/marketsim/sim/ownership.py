"""Controlled investor-asset networks and heterogeneous drawdown limits."""

from __future__ import annotations

import numpy as np

from marketsim.experiments.config import ConfigError


def assign_holdings(
    follows: np.ndarray,
    kinds: list[str],
    funds: np.ndarray,
    width: int,
    topology: str,
    rng: np.random.Generator,
    fixed_asset: int | None = None,
) -> None:
    """Assign clustered portfolios, optionally switching edges within strategy and fund strata."""
    count, assets = follows.shape
    blocks_count = 5 if assets == 50 else 3
    if assets % blocks_count or not 0 < width < assets // blocks_count:
        raise ConfigError(
            f"Expected {blocks_count} equal groups and positive attention smaller than one group"
        )
    blocks = rng.permutation(assets).reshape(blocks_count, -1)
    groups: dict[tuple[str, bool], list[int]] = {}
    for i in range(count):
        groups.setdefault((kinds[i], bool(funds[i])), []).append(i)
    for indices in groups.values():
        shift = int(rng.integers(assets))
        for j, agent in enumerate(rng.permutation(indices), start=shift):
            block = blocks[j % blocks_count]
            follows[agent, block[(j // blocks_count + np.arange(width)) % len(block)]] = True
    if topology == "shuffled":
        for indices in groups.values():
            # A double-edge switch preserves each row and column sum within this stratum.
            ids = np.asarray(indices)
            rows, cols = np.nonzero(follows[ids])
            for i, j in rng.integers(len(rows), size=(10 * len(rows), 2)):
                a, b = ids[rows[i]], ids[rows[j]]
                x, y = cols[i], cols[j]
                if fixed_asset in (x, y):
                    continue
                if not follows[a, y] and not follows[b, x]:
                    follows[a, x] = follows[b, y] = False
                    follows[a, y] = follows[b, x] = True
                    cols[i], cols[j] = y, x


def thresholds(limited: np.ndarray, limit: float, span: float, rng: np.random.Generator) -> np.ndarray:
    """Equally spaced thresholds around the same mean, randomly assigned among eligible investors."""
    values = np.full(len(limited), limit, dtype=float)
    n = int(limited.sum())
    if span and n > 1:
        values[limited] += rng.permutation(np.linspace(-span, span, n))
    return values
