"""External step scenarios of the shock-propagation study: python -m marketsim.experiments.step_scenarios.

Every scenario starts from the frozen 2 January 2024 levels (fixture ``frozen_2024``, the market of the NVDA news
runs) and moves one external signal to ``(1 + change)`` times its level at the open of session ``SHOCK_SESSION``;
the new level holds until the end of the run and every other signal stays frozen. A run of such a scenario pairs
with the run of ``frozen_2024`` that has the same config and seed: until the shock both see the same inputs.

Scenarios are written to data/processed through ``marketsim.data.api.write_table`` (they are derived tables, not
committed); the configs under configs/shock/ name them, so this module runs once before those experiments.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim.data import api
from marketsim.data import schemas as S

BASE_SCENARIO = "frozen_2024"
SHOCK_SESSION = 20
SIGNALS = ("wti", "henry_hub", "copper", "gold", "sp500")
# (signal, change): +5% of every signal (question P1) and the WTI stress size of question P2.
STEPS = tuple((signal, 0.05) for signal in SIGNALS) + (("wti", 0.15),)


def scenario_name(signal: str, change: float) -> str:
    """``step_wti_up05`` for +5% of WTI, ``step_wti_down25`` for -25%."""
    if signal not in SIGNALS:
        raise ValueError(f"signal must be one of {SIGNALS}, got {signal!r}")
    if not math.isfinite(change) or change == 0 or change <= -1:
        raise ValueError(f"change must be finite, non-zero and > -1, got {change!r}")
    percent = round(abs(change) * 100)
    if not math.isclose(percent, abs(change) * 100):
        raise ValueError(f"change must be a whole percent, got {change!r}")
    return f"step_{signal}_{'up' if change > 0 else 'down'}{percent:02d}"


def step_levels(base: pd.DataFrame, signal: str, change: float, session: int = SHOCK_SESSION) -> pd.DataFrame:
    """External table (contract K2) with sessions ``0..session``: the first row of ``base`` repeated, and
    ``signal`` multiplied by ``1 + change`` in the last row (the simulation keeps the last row afterwards)."""
    if signal not in base.columns:
        raise ValueError(f"base scenario has no signal {signal!r}")
    if type(session) is not int or session < 1:
        raise ValueError("the step must come at a session open after the first one")
    first = base.sort_index().iloc[[0]]
    out = pd.concat([first] * (session + 1), ignore_index=True)
    out.loc[session, signal] = float(out.loc[session, signal]) * (1 + change)
    out.index = pd.Index(np.arange(session + 1, dtype=np.int64), name="session")
    out["date"] = pd.NaT
    return out[["date"] + [c for c in base.columns if c != "date"]]


def build_steps(steps=STEPS, session: int = SHOCK_SESSION) -> list[Path]:
    """Write every step scenario of ``steps`` (pairs signal, change) and return the written paths."""
    base = api.load_external(BASE_SCENARIO)
    return [api.write_table(step_levels(base, signal, change, session), S.EXTERNAL,
                            scenario=scenario_name(signal, change)) for signal, change in steps]


# Question P5: a series of temporary oil shocks on the real signals of 2024 (sessions 0-251 of real_2024_2025).
REAL_SCENARIO = "real_2024_2025"
STRESS_SIGNAL = "wti"
STRESS_STARTS = tuple(range(10, 121, 10))   # 12 shocks in the first half-year, one every 10 sessions
STRESS_LENGTH = 5                           # sessions each shock lasts before the level returns to the data
STRESS_SIZES = (0.05, 0.15, 0.25)
STRESS_SIGN_SEED = 20240101


def stress_signs(n: int = len(STRESS_STARTS), seed: int = STRESS_SIGN_SEED) -> np.ndarray:
    """Signs of the shocks: half up, half down, in an order drawn once from ``seed`` (the same for every size)."""
    signs = np.array([1] * (n // 2) + [-1] * (n - n // 2))
    return np.random.default_rng(seed).permutation(signs)


def stress_levels(real: pd.DataFrame, size: float, signal: str = STRESS_SIGNAL, starts=STRESS_STARTS,
                  length: int = STRESS_LENGTH) -> pd.DataFrame:
    """``real`` with ``signal`` multiplied by ``1 + size`` (up) or divided by it (down, the same move in logs)
    during ``length`` sessions from every start; outside the windows the data are unchanged."""
    if not 0 < size < 1:
        raise ValueError("size must be in (0, 1)")
    out = real.copy()
    factor = np.ones(len(out))
    for start, sign in zip(starts, stress_signs(len(starts))):
        if start + length > len(out):
            raise ValueError(f"shock at session {start} does not fit into {len(out)} sessions")
        factor[start:start + length] = (1 + size) ** sign
    out[signal] = out[signal].to_numpy() * factor
    return out


def stress_name(size: float) -> str:
    return f"stress_{STRESS_SIGNAL}_{round(size * 100):02d}"


def build_stress(sizes=STRESS_SIZES) -> list[Path]:
    """Write the stress scenarios (the 2024-2025 data with the shocks of ``stress_levels``)."""
    real = api.load_external(REAL_SCENARIO)
    return [api.write_table(stress_levels(real, size), S.EXTERNAL, scenario=stress_name(size)) for size in sizes]


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    for path in build_steps() + build_stress():
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
