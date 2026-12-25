"""Question P5 of the shock-propagation study: python -m marketsim.analysis.stress.

A run of a stress scenario (``marketsim.experiments.step_scenarios.build_stress``: 12 temporary WTI shocks in the
first half of 2024) pairs with the run of the same config and seed on the unchanged 2024 data. After the last shock
both runs see the same inputs again, so the question is whether the prices come back:

- level difference ``d = 100 (ln P_stress - ln P_control)`` per company and session; its mean over seeds shows a
  lasting shift, its mean modulus also the divergence of the two paths;
- tracking gap ``100 |ln(P / R)|`` of each run: how far prices stay from their own reference;
- collapse: some price ends a session after warm-up more than a factor of 2 away from its reference.

Benchmark of the modulus: two control runs of different seeds, ``100 |ln P_a - ln P_b|`` (independent paths with the
same inputs). Intervals: percentile bootstrap over seeds (``marketsim.analysis.propagation.boot``).
"""

from __future__ import annotations

import argparse
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim.analysis.propagation import boot
from marketsim.analysis.runs import COLLAPSE_GAP, daily
from marketsim.analysis.stats import wilson
from marketsim.experiments.step_scenarios import STRESS_LENGTH, STRESS_STARTS, stress_signs
from marketsim.sim.log_schema import load_run

CONTROL = "real_2024_2025"
GROUPS = {"wydobywcy": ["COP", "EOG"], "rafinerie": ["VLO", "MPC"], "linie lotnicze i ODFL": ["DAL", "UAL", "ODFL"]}
OTHERS = "pozostałe 11 spółek"
LAST_SHOCK_END = STRESS_STARTS[-1] + STRESS_LENGTH  # first session without a shock after the series
WINDOWS = {
    "w trakcie szoków": (STRESS_STARTS[0], LAST_SHOCK_END - 1),
    "1. miesiąc po": (LAST_SHOCK_END, LAST_SHOCK_END + 20),
    "2.-3. miesiąc po": (LAST_SHOCK_END + 21, LAST_SHOCK_END + 62),
    "4.-6. miesiąc po": (LAST_SHOCK_END + 63, 251),
}
BOOT_SEED = 2029


@lru_cache(maxsize=256)
def _series(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """100 ln P and 100 ln R at the end of every session (sessions x tickers)."""
    p, r = daily(load_run(path))
    return 100 * np.log(p), 100 * np.log(r)


def _key(meta: dict) -> str:
    config = {k: v for k, v in meta["config"].items() if k not in ("name", "external")}
    return json.dumps(config, sort_keys=True)


def scan(root: Path) -> pd.DataFrame:
    rows = []
    for meta_path in sorted(Path(root).glob("*/meta.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        rows.append({"path": meta_path.parent, "seed": int(meta["seed"]), "external": meta["config"]["external"],
                     "key": _key(meta)})
    return pd.DataFrame(rows)


def groups(tickers: list[str]) -> dict[str, list[str]]:
    listed = {t for members in GROUPS.values() for t in members}
    return {**GROUPS, OTHERS: [t for t in tickers if t not in listed]}


def size_of(external: str) -> float:
    return int(external.rsplit("_", 1)[1]) / 100


def worst_gap(path: Path, warmup: int = 10) -> float:
    lp, lr = _series(path)
    return float((lp - lr).iloc[warmup:].abs().to_numpy().max()) / 100


def tables(root: Path) -> dict[str, pd.DataFrame]:
    runs = scan(root)
    if runs.empty:
        return {}
    rng = np.random.default_rng(BOOT_SEED)
    controls = runs.loc[runs.external == CONTROL].set_index(["key", "seed"])
    shocked = runs.loc[runs.external != CONTROL]
    level, tracking = {}, {}
    for _, run in shocked.iterrows():
        if (run.key, run.seed) not in controls.index:
            continue
        control = controls.loc[(run.key, run.seed), "path"]
        lp, lr = _series(run.path)
        cp, _ = _series(control)
        before = float((lp - cp).iloc[:STRESS_STARTS[0]].abs().to_numpy().max())
        if before != 0.0:
            raise ValueError(f"{run.path.name} and {control.name} differ before the first shock")
        size = size_of(run.external)
        level[(size, run.seed)] = lp - cp
        tracking[(size, run.seed)] = (lp - lr).abs()
    control_paths = controls.reset_index().drop_duplicates("seed").set_index("seed")["path"]
    for seed, path in control_paths.items():
        lp, lr = _series(path)
        tracking[(0.0, seed)] = (lp - lr).abs()
    named = groups(list(next(iter(tracking.values())).columns))

    def by_group(frames: dict, absolute: bool) -> pd.DataFrame:
        """Rows (size, seed), columns (group, session): mean over the group's companies."""
        out = {}
        for key, f in frames.items():
            f = f.abs() if absolute else f
            out[key] = pd.concat({g: f[m].mean(axis=1) for g, m in named.items()} | {"wszystkie": f.mean(axis=1)})
        return pd.DataFrame(out).T

    signed, modulus, gap = by_group(level, False), by_group(level, True), by_group(tracking, False)
    paths, windows = [], []
    for size in sorted({k[0] for k in level}):
        for name, frame in (("różnica poziomu", signed), ("moduł różnicy", modulus)):
            m = frame.loc[size]
            b = boot(m, rng, draws=2000)
            b.index = pd.MultiIndex.from_tuples(b.index, names=["group", "session"])
            paths.append(b.reset_index().assign(size=size, measure=name))
            for window, (a, z) in WINDOWS.items():
                cols = [c for c in m.columns if a <= c[1] <= z]
                w = pd.DataFrame({g: m[[c for c in cols if c[0] == g]].mean(axis=1)
                                  for g in dict.fromkeys(c[0] for c in cols)})
                for g, r in boot(w, rng).iterrows():
                    windows.append({"size": size, "measure": name, "window": window, "group": g, **r.to_dict()})
        diff = gap.loc[size] - gap.loc[0.0].loc[gap.loc[size].index]
        for window, (a, z) in WINDOWS.items():
            cols = [c for c in diff.columns if c[0] == "wszystkie" and a <= c[1] <= z]
            w = pd.DataFrame({"wszystkie": diff[cols].mean(axis=1)})
            for g, r in boot(w, rng).iterrows():
                windows.append({"size": size, "measure": "odchylenie od R: różnica", "window": window, "group": g,
                                **r.to_dict()})
    for size in sorted({k[0] for k in tracking}):
        m = gap.loc[size][[c for c in gap.columns if c[0] == "wszystkie"]]
        b = boot(m, rng, draws=2000)
        b.index = pd.MultiIndex.from_tuples(b.index, names=["group", "session"])
        paths.append(b.reset_index().assign(size=size, measure="odchylenie od R"))
    # Independent paths: controls of consecutive seeds.
    seeds = sorted(control_paths.index)
    ind = {}
    for a, b_ in zip(seeds[0::2], seeds[1::2]):
        pa, _ = _series(control_paths[a])
        pb, _ = _series(control_paths[b_])
        ind[f"{a}-{b_}"] = (pa - pb).abs().mean(axis=1)
    ind = pd.DataFrame(ind).T
    for window, (a, z) in WINDOWS.items():
        w = pd.DataFrame({"wszystkie": ind[[c for c in ind.columns if a <= c <= z]].mean(axis=1)})
        for g, r in boot(w, rng).iterrows():
            windows.append({"size": math.nan, "measure": "moduł: przebiegi niezależne", "window": window, "group": g,
                            **r.to_dict()})
    collapse = []
    for size, cell in [(0.0, controls.reset_index())] + [(size_of(e), c) for e, c in shocked.groupby("external")]:
        gaps = [worst_gap(p) for p in cell.path]
        k = sum(g > COLLAPSE_GAP for g in gaps)
        lo, hi = wilson(k, len(gaps))
        collapse.append({"size": size, "runs": len(gaps), "collapsed": k, "wilson_low": lo, "wilson_high": hi,
                         "worst_gap_median": float(np.median(gaps)), "worst_gap_max": float(np.max(gaps))})
    schedule = pd.DataFrame({"start": STRESS_STARTS, "end": [s + STRESS_LENGTH - 1 for s in STRESS_STARTS],
                             "sign": stress_signs(len(STRESS_STARTS))})
    return {"stress_paths": pd.concat(paths, ignore_index=True), "stress_windows": pd.DataFrame(windows),
            "stress_collapse": pd.DataFrame(collapse), "stress_schedule": schedule}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=Path("runs/shock/stress"))
    parser.add_argument("--out", type=Path, default=Path("runs/shock/analysis"))
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    results = tables(args.root)
    if not results:
        print(f"no runs under {args.root}")
        return 1
    for name, frame in results.items():
        frame.to_csv(args.out / f"{name}.csv", index=False)
    print(results["stress_collapse"].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
