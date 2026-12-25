"""Shock-propagation study (docs/plans/shock_study_protocol.md): python -m marketsim.analysis.propagation.

Three quantities, all in log points (100 x a difference of natural logarithms):

- graph reaction (``reference``): how far the valuation of every company would move if the full graph weights were
  applied at once to the shock, from the reference path R (``marketsim.graph.reference``) for an external signal and
  from the same linear system with the shock put into the company's node for news about a company;
- trading reaction (``trading``): ``100 (ln P_shock - ln P_control)`` of the same stock at the end of a session, in
  two runs with the same config and seed that differ only by the shock (paired runs);
- deviation (``deviation``): trading reaction less graph reaction.

A second benchmark, ``valuers``, applies to every valuer the weights it uses (myopic valuers the direct-exposure
weights, network valuers the full graph) and averages them over the valuers of the market: the part of a deviation
that only says which links the agents see. The rest is what trading adds.

The unit of uncertainty is a seed: bootstrap draws resample seeds and keep the 18 companies of a seed together.
Scenarios without runs are listed in ``status.csv``; their rows are absent, never zero.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from functools import cache, lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim.analysis.runs import COLLAPSE_GAP, daily
from marketsim.analysis.stats import wilson
from marketsim.data.api import load_external
from marketsim.graph.api import DependencyGraph, load_graph
from marketsim.graph.reference import reference_path
from marketsim.sim.log_schema import load_run

HORIZONS = (0, 1, 2, 3, 5, 10, 20)
MAIN_HORIZONS = (0, 1, 5)
SEEDS = tuple(range(5001, 5031))
DRAWS = 5000
BOOT_SEED = 2028
CONTROL_EXTERNAL = "frozen_2024"
NO_PATH = "brak ścieżki"
# Investor counts myopic / network valuers / trend / noise of the mixed market (questions P1-P3).
BASE = "150/150/100/100"
# Market variants of question P4, one factor at a time around (BASE, h = 0): (composition, h) -> Polish label.
P4_CELLS = {
    (BASE, 0.0): "mieszany, h = 0", ("200/200/0/100", 0.0): "bez trendowych", ("100/100/200/100", 0.0):
    "40% trendowych", ("300/0/100/100", 0.0): "bez sieciowych", ("75/225/100/100", 0.0): "45% sieciowych",
    (BASE, 0.3): "h = 0,3", (BASE, 0.6): "h = 0,6",
}
# Network-valuer axis of P4 also gets NVDA news (-25%): only network valuers see the price of NVDA.
P4_NEWS = {"300/0/100/100": "bez sieciowych", BASE: "mieszany (30% sieciowych)", "75/225/100/100": "45% sieciowych"}
# Scenarios of the protocol: (source, change, herding h, composition) -> questions that use it.
EXPECTED = {
    ("wti", 0.05, 0.0, BASE): "P1 P2 P4", ("henry_hub", 0.05, 0.0, BASE): "P1", ("copper", 0.05, 0.0, BASE): "P1",
    ("gold", 0.05, 0.0, BASE): "P1", ("sp500", 0.05, 0.0, BASE): "P1", ("wti", 0.15, 0.0, BASE): "P2",
    ("NVDA", -0.25, 0.0, BASE): "P2", ("NVDA", -0.5, 0.0, BASE): "P2 P3", ("NVDA", -0.5, 0.6, BASE): "P3",
    ("NVDA", -0.01, 0.0, BASE): "P3 (placebo)", ("NVDA", -0.01, 0.6, BASE): "P3 (placebo)",
    **{("wti", 0.05, h, c): "P4" for (c, h) in P4_CELLS if (c, h) != (BASE, 0.0)},
    **{("NVDA", -0.25, 0.0, c): "P4" for c in P4_NEWS if c != BASE},
}
# Config keys that may differ between a shocked run and its control.
_FREE = ("name", "external", "agents.company_shock.change")


# ----- graph -----------------------------------------------------------------------------------------------------
@lru_cache(maxsize=4)
def _graph(name: str) -> DependencyGraph:
    return load_graph(name)


def children(graph: DependencyGraph) -> dict[str, list[str]]:
    """Node -> the companies that have it as a parent in the full graph."""
    out: dict[str, list[str]] = {}
    for company in graph.companies():
        for parent in graph.parents(company, "full"):
            out.setdefault(parent, []).append(company)
    return out


def path_lengths(graph: DependencyGraph, source: str) -> dict[str, int | None]:
    """Company -> number of edges of the LONGEST directed path from ``source`` (0 for the source itself, None when
    no path). A company reached through a chain of companies waits for the whole chain, so the longest path is its
    distance from the shock; the graph is acyclic (``DependencyGraph.validate``)."""
    kids = children(graph)
    longest: dict[str, int] = {source: 0}
    order = [source]
    # Relax edges in BFS order until nothing changes: at most as many passes as nodes (acyclic graph).
    for _ in range(len(graph.nodes)):
        changed = False
        for node in list(order):
            for child in kids.get(node, []):
                if longest.get(child, -1) < longest[node] + 1:
                    longest[child] = longest[node] + 1
                    if child not in order:
                        order.append(child)
                    changed = True
        if not changed:
            break
    return {c: longest.get(c) for c in graph.companies()}


def group_of(length: int | None) -> str:
    if length is None:
        return NO_PATH
    return "źródło" if length == 0 else f"{length} kraw."


def _valuer_shares(meta: dict) -> tuple[float, float]:
    kinds = meta["population"]["kinds"]
    myopic, network = kinds.count("valuer_myopic"), kinds.count("valuer_network")
    total = myopic + network
    return (myopic / total, network / total) if total else (math.nan, math.nan)


def external_reaction(graph: DependencyGraph, base: pd.Series, signal: str, change: float,
                      mode: str = "full") -> pd.Series:
    """Graph reaction (log points) of every company to ``signal`` moving by ``change``, from the reference path."""
    levels = pd.DataFrame([base, base], index=pd.Index([0, 1], name="session"))
    levels.loc[1, signal] *= 1 + change
    path = reference_path(graph, levels[graph.externals()], mode=mode)
    return 100 * (np.log(path.iloc[1]) - np.log(path.iloc[0]))


def company_reaction(graph: DependencyGraph, company: str, change: float, mode: str = "full") -> pd.Series:
    """Graph reaction (log points) to news that moves the valuation of ``company`` by ``change``: the shock enters
    the company's node and spreads over the company-to-company weights, ``(I - W)^-1 e_company ln(1 + change)``.
    With ``mode="direct"`` (valuers that see only external parents) only the company itself moves."""
    names, w = graph.company_weight_matrix("full")
    shock = np.zeros(len(names))
    shock[names.index(company)] = 100 * math.log1p(change)
    if mode == "direct":
        return pd.Series(shock, index=names)
    return pd.Series(np.linalg.solve(np.eye(len(names)) - w, shock), index=names)


# ----- runs and pairs ---------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class RunInfo:
    path: Path
    seed: int
    config: dict
    key: str          # config without the free keys: equal for a shocked run and its control
    source: str | None
    change: float
    h: float
    shock_session: int | None
    composition: str = BASE  # investor counts myopic / network valuers / trend / noise


def _flat(d: dict, prefix: str = "") -> dict:
    out = {}
    for k, v in d.items():
        if isinstance(v, dict):
            out |= _flat(v, f"{prefix}{k}.")
        else:
            out[f"{prefix}{k}"] = v
    return out


def _external_step(name: str) -> tuple[str, float, int] | None:
    """Signal, change and session of the single step of a ``step_*`` scenario (``marketsim.experiments.
    step_scenarios``) against the frozen base; None for any other scenario, which is a control's input."""
    if not name.startswith("step_"):
        return None
    levels = load_external(name).drop(columns="date", errors="ignore").sort_index()
    base = load_external(CONTROL_EXTERNAL).drop(columns="date", errors="ignore").iloc[0]
    moved = [(int(s), c) for s, row in levels.iterrows() for c in levels.columns
             if not math.isclose(row[c], base[c], rel_tol=1e-12)]
    if not moved or len({c for _, c in moved}) != 1:
        raise ValueError(f"scenario {name!r} is not a single step of one signal from {CONTROL_EXTERNAL!r}")
    session, signal = min(moved)
    change = float(levels[signal].iloc[-1] / base[signal] - 1)
    return signal, round(change, 6), session


def read_run(path: Path) -> RunInfo:
    meta = json.loads((path / "meta.json").read_text(encoding="utf-8"))
    config = meta["config"]
    flat = _flat(config)
    key = json.dumps({k: v for k, v in flat.items() if k not in _FREE}, sort_keys=True)
    cs = meta["resolved_agents"]["company_shock"]
    step = _external_step(config["external"])
    if step is not None and cs["change"] != 0:
        raise ValueError(f"{path}: an external step and company news in one run")
    if step is not None:
        source, change, session = step
    elif cs["change"] != 0:
        source, change, session = cs["asset"], float(cs["change"]), math.floor(cs["time"])
    else:
        source, change, session = None, 0.0, None
    kinds = meta["population"]["kinds"]
    composition = "/".join(str(kinds.count(k)) for k in ("valuer_myopic", "valuer_network", "trend", "noise"))
    return RunInfo(path, int(meta["seed"]), meta, key, source, change, float(flat["agents.herding.h"]), session,
                   composition)


def scan(roots: list[Path]) -> list[RunInfo]:
    """Every finished run (a directory with meta.json) under the experiment directories ``roots``."""
    out = []
    for root in roots:
        if not root.exists():
            continue
        for meta in sorted(root.glob("*/meta.json")):
            out.append(read_run(meta.parent))
    return out


def pair_runs(runs: list[RunInfo]) -> list[tuple[RunInfo, RunInfo]]:
    """(shocked, control) pairs: same seed and same config except the free keys; the control has no shock."""
    controls = {(r.key, r.seed): r for r in runs if r.source is None}
    pairs = []
    for run in runs:
        if run.source is None:
            continue
        control = controls.get((run.key, run.seed))
        if control is not None:
            pairs.append((run, control))
    return pairs


@cache
def _base_levels() -> pd.Series:
    return load_external(CONTROL_EXTERNAL).drop(columns="date", errors="ignore").iloc[0]


def graph_reactions(graph: DependencyGraph, source: str, change: float, shares: tuple[float, float]) -> pd.DataFrame:
    """Per company: graph reaction (full weights), direct-exposure reaction and the valuer-weighted benchmark."""
    if source in graph.externals():
        full = external_reaction(graph, _base_levels(), source, change, "full")
        direct = external_reaction(graph, _base_levels(), source, change, "direct")
    else:
        full = company_reaction(graph, source, change, "full")
        direct = company_reaction(graph, source, change, "direct")
    return pd.DataFrame({"reference": full, "direct": direct, "valuers": shares[0] * direct + shares[1] * full})


@lru_cache(maxsize=256)
def _logs(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    p, r = daily(load_run(path))
    return 100 * np.log(p), 100 * np.log(r)


def log_prices(path: Path) -> pd.DataFrame:
    """100 ln P at the end of every session (sessions x tickers); cached, a control serves many pairs."""
    return _logs(path)[0]


def collapsed(path: Path, warmup: int) -> bool:
    """The collapse rule of the main study: after warm-up some price ends a session more than a factor of 2 away
    from its reference R (marketsim.analysis.runs.COLLAPSE_GAP)."""
    lp, lr = _logs(path)
    return bool((lp - lr).iloc[warmup:].abs().to_numpy().max() / 100 > COLLAPSE_GAP)


def pair_rows(shocked: RunInfo, control: RunInfo, horizons=HORIZONS) -> pd.DataFrame:
    """Rows company x horizon of one pair; raises when the two runs differ before the shock."""
    graph = _graph(shocked.config["config"]["graph"])
    diff = log_prices(shocked.path) - log_prices(control.path)
    s = shocked.shock_session
    before = float(diff.iloc[:s].abs().to_numpy().max()) if s > 0 else 0.0
    if before != 0.0:
        raise ValueError(f"{shocked.path.name} and {control.path.name} differ before the shock ({before:.4f} lp)")
    lengths = path_lengths(graph, shocked.source)
    warmup = int(shocked.config["config"]["warmup_sessions"])
    # News about a company moves its price away from R on purpose, so only the control's collapse counts there.
    collapse = collapsed(control.path, warmup) or (shocked.source in graph.externals()
                                                   and collapsed(shocked.path, warmup))
    refs = graph_reactions(graph, shocked.source, shocked.change, _valuer_shares(shocked.config))
    rows = []
    for h in horizons:
        k = s + h
        if k >= len(diff):
            continue
        for company in diff.columns:
            ref = refs.loc[company]
            rows.append({
                "source": shocked.source, "change": shocked.change, "log_shock": 100 * math.log1p(shocked.change),
                "h": shocked.h, "composition": shocked.composition, "seed": shocked.seed, "collapse": collapse, "run_id": shocked.path.name,
                "control_run_id": control.path.name, "company": company, "path_length": lengths[company],
                "group": group_of(lengths[company]), "horizon": h, "trading": float(diff[company].iloc[k]),
                "reference": float(ref.reference), "direct": float(ref.direct), "valuers": float(ref.valuers),
            })
    out = pd.DataFrame(rows)
    out["deviation"] = out.trading - out.reference
    out["deviation_valuers"] = out.trading - out.valuers
    return out


def reaction_table(roots: list[Path]) -> pd.DataFrame:
    """The common table: one row per pair, company and horizon (see ``pair_rows``)."""
    frames = [pair_rows(s, c) for s, c in pair_runs(scan(roots))]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def status(table: pd.DataFrame, seeds=SEEDS) -> pd.DataFrame:
    """Expected scenarios of the protocol with the number of pairs found and the seeds still missing."""
    rows = []
    for (source, change, h, composition), questions in EXPECTED.items():
        found = set() if table.empty else set(_scenario(table, source, change, h, composition).seed.unique())
        missing = [s for s in seeds if s not in found]
        rows.append({"source": source, "change": change, "h": h, "composition": composition,
                     "questions": questions, "pairs": len(found),
                     "expected": len(seeds), "missing_seeds": " ".join(map(str, missing)),
                     "status": "complete" if not missing else ("missing" if not found else "partial")})
    return pd.DataFrame(rows)


# ----- statistics -------------------------------------------------------------------------------------------------
def boot(matrix: pd.DataFrame, rng: np.random.Generator, draws: int = DRAWS) -> pd.DataFrame:
    """Mean and 95% percentile interval of every column of ``matrix`` (rows = seeds), resampling whole seeds, so
    the columns of one seed (its companies, groups or horizons) stay together."""
    values = matrix.to_numpy(dtype=float)
    picks = rng.integers(0, len(values), (draws, len(values)))
    means = np.nanmean(values[picks], axis=1)
    lo, hi = np.nanquantile(means, [0.025, 0.975], axis=0)
    return pd.DataFrame({"mean": np.nanmean(values, axis=0), "ci_low": lo, "ci_high": hi,
                         "pairs": np.isfinite(values).sum(axis=0)}, index=matrix.columns)


def _scenario(table: pd.DataFrame, source: str, change: float, h: float, composition: str = BASE) -> pd.DataFrame:
    return table.loc[(table.source == source) & np.isclose(table.change, change) & np.isclose(table.h, h)
                     & (table.composition == composition)]


def classify(row: pd.Series, weak: float = 0.0) -> str:
    """Polish label of one company's mean trading reaction against its graph reaction (95% intervals of the
    trading reaction ``t_low..t_high`` and of the deviation ``d_low..d_high``)."""
    if row.path_length is None or (isinstance(row.path_length, float) and math.isnan(row.path_length)):
        return "reakcja bez ścieżki" if row.t_low > 0 or row.t_high < 0 else "brak reakcji (brak ścieżki)"
    ref = row.reference
    if abs(ref) <= weak:
        return "słaba ekspozycja"
    if (ref > 0 and row.t_high < 0) or (ref < 0 and row.t_low > 0):
        return "kierunek przeciwny"
    if row.d_low <= 0 <= row.d_high:
        return "zgodna z grafem"
    return "przestrzelenie" if abs(row["mean"]) > abs(ref) else "opóźnienie"


def p1_tables(table: pd.DataFrame, rng: np.random.Generator) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per signal, company and main horizon: graph reaction, valuer benchmark, mean trading reaction and deviation
    with intervals and a label; and per signal, group and horizon the same over the companies of the group."""
    rows, groups = [], []
    for (source, change, h, composition) in EXPECTED:
        if (not math.isclose(change, 0.05) or source not in ("wti", "henry_hub", "copper", "gold", "sp500")
                or composition != BASE or h != 0.0):
            continue
        part = _scenario(table, source, change, h)
        if part.empty:
            continue
        for horizon in MAIN_HORIZONS:
            at = part.loc[part.horizon == horizon]
            info = at.drop_duplicates("company").set_index("company")
            t = boot(at.pivot(index="seed", columns="company", values="trading"), rng)
            d = boot(at.pivot(index="seed", columns="company", values="deviation"), rng)
            for company in t.index:
                rows.append({"source": source, "horizon": horizon, "company": company,
                             "path_length": info.at[company, "path_length"], "group": info.at[company, "group"],
                             "reference": info.at[company, "reference"], "valuers": info.at[company, "valuers"],
                             "mean": t.at[company, "mean"], "t_low": t.at[company, "ci_low"],
                             "t_high": t.at[company, "ci_high"], "deviation": d.at[company, "mean"],
                             "d_low": d.at[company, "ci_low"], "d_high": d.at[company, "ci_high"],
                             "pairs": int(t.at[company, "pairs"])})
            by_group = at.groupby(["seed", "group"])[["trading", "reference"]].mean().unstack("group")
            g = boot(by_group["trading"], rng)
            for name in g.index:
                groups.append({"source": source, "horizon": horizon, "group": name,
                               "reference": float(by_group["reference"][name].mean()),
                               "trading": g.at[name, "mean"], "ci_low": g.at[name, "ci_low"],
                               "ci_high": g.at[name, "ci_high"], "pairs": int(g.at[name, "pairs"])})
    companies = pd.DataFrame(rows)
    if not companies.empty:
        companies["label"] = companies.apply(classify, axis=1)
    return companies, pd.DataFrame(groups)


STRONG = 0.1  # a company is strongly exposed when its graph reaction is at least this share of the shock


def p1_ratio(table: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Share of the graph reaction reached by prices, per signal, path length and horizon: per seed the sum of the
    trading reactions over the strongly exposed companies of a group (|graph reaction| >= STRONG x |log shock|)
    divided by the sum of their graph reactions. Defined after the maps were seen (descriptive summary)."""
    rows = []
    signals = ("wti", "henry_hub", "copper", "gold", "sp500")
    part = table.loc[table.source.isin(signals) & np.isclose(table.change, 0.05) & np.isclose(table.h, 0.0)
                     & (table.composition == BASE)]
    part = part.loc[part.reference.abs() >= STRONG * part.log_shock.abs()]
    if part.empty:
        return pd.DataFrame()
    part = part.assign(length=part.path_length.astype(int).clip(upper=2).map({1: "1", 2: "2+"}))
    for (source, length), g in part.groupby(["source", "length"]):
        sums = g.groupby(["seed", "horizon"])[["trading", "reference"]].sum()
        ratio = (sums.trading / sums.reference).unstack("horizon")
        for horizon, r in boot(ratio, rng).iterrows():
            rows.append({"source": source, "path_length": length, "horizon": horizon,
                         "companies": " ".join(sorted(g.company.unique())), **r.to_dict()})
    return pd.DataFrame(rows)


def p4_tables(table: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Question P4: share of the graph reaction reached after WTI +5% by the producers (COP, EOG; path length 1)
    and the refiners (VLO, MPC; length 2) in every market variant of ``P4_CELLS``, and its paired difference
    against the mixed market at h = 0 on common seeds (rows ``contrast`` = True)."""
    groups = {"wydobywcy (L = 1)": ["COP", "EOG"], "rafinerie (L = 2)": ["VLO", "MPC"]}
    ratios = {}
    for (composition, h), label in P4_CELLS.items():
        part = _scenario(table, "wti", 0.05, h, composition)
        if "collapse" in part:
            part = part.loc[~part.collapse.astype(bool)]  # a pair counts only when neither run collapsed
        if part.empty:
            continue
        columns = {}
        for name, members in groups.items():
            sums = part.loc[part.company.isin(members)].groupby(["seed", "horizon"])[["trading", "reference"]].sum()
            columns[name] = (sums.trading / sums.reference).unstack("horizon")
        ratios[label] = pd.concat(columns, axis=1)
    rows = []
    base = P4_CELLS[(BASE, 0.0)]
    for label, m in ratios.items():
        for (group, horizon), r in boot(m, rng).iterrows():
            rows.append({"cell": label, "group": group, "horizon": horizon, "contrast": False, **r.to_dict()})
        if label != base and base in ratios:
            seeds = m.index.intersection(ratios[base].index)
            for (group, horizon), r in boot(m.loc[seeds] - ratios[base].loc[seeds], rng).iterrows():
                rows.append({"cell": label, "group": group, "horizon": horizon, "contrast": True, **r.to_dict()})
    return pd.DataFrame(rows)


def p4_collapse(table: pd.DataFrame) -> pd.DataFrame:
    """Pairs of question P4 (WTI +5%) in which the shocked run or its control collapsed, per market variant."""
    rows = []
    for (composition, h), label in P4_CELLS.items():
        part = _scenario(table, "wti", 0.05, h, composition).drop_duplicates("seed")
        if part.empty or "collapse" not in part:
            continue
        k, n = int(part.collapse.astype(bool).sum()), len(part)
        lo, hi = wilson(k, n)
        rows.append({"cell": label, "pairs": n, "collapsed": k, "wilson_low": lo, "wilson_high": hi})
    return pd.DataFrame(rows)


def p4_news_tables(table: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Question P4, network-valuer axis: after NVDA news (-25%), share of the graph reaction reached by NVDA and by
    its recipients GOOGL and META at each share of network valuers, and the paired difference against the mixed
    market (rows ``contrast`` = True)."""
    groups = {"NVDA": ["NVDA"], "GOOGL i META": ["GOOGL", "META"]}
    ratios = {}
    for composition, label in P4_NEWS.items():
        part = _scenario(table, "NVDA", -0.25, 0.0, composition)
        if part.empty:
            continue
        columns = {}
        for name, members in groups.items():
            sums = part.loc[part.company.isin(members)].groupby(["seed", "horizon"])[["trading", "reference"]].sum()
            columns[name] = (sums.trading / sums.reference).unstack("horizon")
        ratios[label] = pd.concat(columns, axis=1)
    rows, base = [], P4_NEWS[BASE]
    for label, m in ratios.items():
        for (group, horizon), r in boot(m, rng).iterrows():
            rows.append({"cell": label, "group": group, "horizon": horizon, "contrast": False, **r.to_dict()})
        if label != base and base in ratios:
            seeds = m.index.intersection(ratios[base].index)
            for (group, horizon), r in boot(m.loc[seeds] - ratios[base].loc[seeds], rng).iterrows():
                rows.append({"cell": label, "group": group, "horizon": horizon, "contrast": True, **r.to_dict()})
    return pd.DataFrame(rows)


def normalized(table: pd.DataFrame) -> pd.DataFrame:
    out = table.copy()
    out["normalized"] = out.trading / out.log_shock.abs()
    return out


def p2_tables(table: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Normalized reaction (trading reaction / |log shock|, per 1 log point of shock) by group and horizon for the
    small and the large shock of each source, and their paired difference large - small on common seeds."""
    rows = []
    for source, small, large in (("wti", 0.05, 0.15), ("NVDA", -0.25, -0.5)):
        a, b = normalized(_scenario(table, source, small, 0.0)), normalized(_scenario(table, source, large, 0.0))
        for name, part in (("small", a), ("large", b)):
            if part.empty:
                continue
            m = part.groupby(["seed", "group", "horizon"]).normalized.mean().unstack(["group", "horizon"])
            graph = (part.reference / part.log_shock.abs()).groupby([part.group, part.horizon]).mean()
            valuers = (part.valuers / part.log_shock.abs()).groupby([part.group, part.horizon]).mean()
            for (group, horizon), r in boot(m, rng).iterrows():
                rows.append({"source": source, "size": name, "change": small if name == "small" else large,
                             "group": group, "horizon": horizon, **r.to_dict(),
                             "graph": float(graph.loc[(group, horizon)]),
                             "valuers": float(valuers.loc[(group, horizon)])})
        if a.empty or b.empty:
            continue
        ma = a.groupby(["seed", "group", "horizon"]).normalized.mean().unstack(["group", "horizon"])
        mb = b.groupby(["seed", "group", "horizon"]).normalized.mean().unstack(["group", "horizon"])
        seeds = ma.index.intersection(mb.index)
        for (group, horizon), r in boot(mb.loc[seeds] - ma.loc[seeds], rng).iterrows():
            rows.append({"source": source, "size": "large - small", "change": math.nan, "group": group,
                         "horizon": horizon, **r.to_dict()})
    return pd.DataFrame(rows)


def p3_tables(table: pd.DataFrame, rng: np.random.Generator) -> tuple[pd.DataFrame, pd.DataFrame]:
    """NVDA news at h = 0 and 0.6: per group (NVDA, its recipients, the other companies) the mean signed reaction
    and, for the other companies, the mean of absolute reactions of single stocks; their difference 0.6 - 0;
    the same for the -1% placebo. Second table: every company at the main horizon (5 sessions)."""
    rows, per_company = [], []
    for change in (-0.5, -0.01):
        cells = {h: _scenario(table, "NVDA", change, h) for h in (0.0, 0.6)}
        stats = {}
        for h, part in cells.items():
            if part.empty:
                continue
            part = part.assign(kind=np.where(part.group == "źródło", "NVDA",
                                             np.where(part.group == NO_PATH, "pozostałe", "odbiorcy")))
            signed = part.groupby(["seed", "kind", "horizon"]).trading.mean().unstack(["kind", "horizon"])
            absolute = (part.loc[part.kind == "pozostałe"].assign(a=lambda x: x.trading.abs())
                        .groupby(["seed", "horizon"]).a.mean())
            m = pd.concat([signed, pd.concat({("pozostałe |·|", hz): absolute.xs(hz, level="horizon")
                                              for hz in absolute.index.get_level_values("horizon").unique()},
                                             axis=1)], axis=1)
            stats[h] = m
            for (kind, horizon), r in boot(m, rng).iterrows():
                rows.append({"change": change, "h": h, "measure": kind, "horizon": horizon, **r.to_dict()})
            at = part.loc[part.horizon == 5]
            t = boot(at.pivot(index="seed", columns="company", values="trading"), rng)
            ab = boot(at.pivot(index="seed", columns="company", values="trading").abs(), rng)
            for company in t.index:
                per_company.append({"change": change, "h": h, "company": company,
                                    "group": at.loc[at.company == company, "group"].iloc[0],
                                    "mean": t.at[company, "mean"], "ci_low": t.at[company, "ci_low"],
                                    "ci_high": t.at[company, "ci_high"], "mean_abs": ab.at[company, "mean"],
                                    "abs_low": ab.at[company, "ci_low"], "abs_high": ab.at[company, "ci_high"]})
        if len(stats) == 2:
            seeds = stats[0.0].index.intersection(stats[0.6].index)
            for (kind, horizon), r in boot(stats[0.6].loc[seeds] - stats[0.0].loc[seeds], rng).iterrows():
                rows.append({"change": change, "h": "0.6 - 0", "measure": kind, "horizon": horizon, **r.to_dict()})
    return pd.DataFrame(rows), pd.DataFrame(per_company)


def independent_drift(roots: list[Path], h: float, session: int = 20, horizons=MAIN_HORIZONS,
                      unrelated: list[str] | None = None) -> pd.DataFrame:
    """Benchmark of trajectories that share nothing after ``session``: for controls of two different seeds, the
    mean over the given companies of ``|Δ_a - Δ_b|``, where ``Δ`` is a run's own log change from the end of session
    ``session - 1`` to the end of ``session + horizon``. Pairs consecutive seeds (5001-5002, 5003-5004, ...)."""
    controls: dict[int, RunInfo] = {}
    for r in sorted(scan(roots), key=lambda r: str(r.path)):
        if (r.source is None and math.isclose(r.h, h) and r.composition == BASE
                and r.config["config"]["external"] == CONTROL_EXTERNAL):
            controls.setdefault(r.seed, r)
    runs = [controls[seed] for seed in sorted(controls)]  # one control per seed, also when two series share it
    prices = {r.seed: log_prices(r.path) for r in runs}
    seeds = sorted(prices)
    rows = []
    for a, b in zip(seeds[0::2], seeds[1::2]):
        for horizon in horizons:
            k = session + horizon
            da = prices[a].iloc[k] - prices[a].iloc[session - 1]
            db = prices[b].iloc[k] - prices[b].iloc[session - 1]
            cols = unrelated or list(da.index)
            rows.append({"pair": f"{a}-{b}", "horizon": horizon, "mean_abs": float((da - db)[cols].abs().mean())})
    return pd.DataFrame(rows)


# ----- command line -----------------------------------------------------------------------------------------------
DEFAULT_ROOTS = [Path("runs/main/e6/shock"), Path("runs/shock/signals"), Path("runs/shock/nvda25"),
                 Path("runs/shock/placebo"), Path("runs/shock/composition_no_trend"),
                 Path("runs/shock/composition_trend"), Path("runs/shock/composition_network"),
                 Path("runs/shock/herding"), Path("runs/shock/herding_control"),
                 Path("runs/shock/composition_myopic"), Path("runs/shock/news_myopic"),
                 Path("runs/shock/news_network")]


def analyse(roots: list[Path], out: Path, reuse: bool = False) -> dict[str, pd.DataFrame]:
    """Every table of the study into ``out``; ``reuse`` reads the reaction table already in ``out`` instead of the
    run logs (the summaries are recomputed from it, with the same bootstrap draws)."""
    out.mkdir(parents=True, exist_ok=True)
    table = pd.read_csv(out / "reactions.csv") if reuse else reaction_table(roots)
    rng = np.random.default_rng(BOOT_SEED)
    results = {"reactions": table, "status": status(table)}
    if not table.empty:
        results["p1_companies"], results["p1_groups"] = p1_tables(table, rng)
        results["p1_ratio"] = p1_ratio(table, rng)
        results["p2"] = p2_tables(table, rng)
        results["p3"], results["p3_companies"] = p3_tables(table, rng)
        graph = _graph("real_v1")
        others = [c for c, n in path_lengths(graph, "NVDA").items() if n is None]
        drift = []
        for h in (0.0, 0.6):
            d = independent_drift(roots, h, unrelated=others)
            if not d.empty:
                b = boot(d.pivot(index="pair", columns="horizon", values="mean_abs"), rng)
                drift.append(b.reset_index(names="horizon").assign(h=h))
        if drift:
            results["p3_independent"] = pd.concat(drift, ignore_index=True)
        results["p4"] = p4_tables(table, rng)  # last, so the earlier tables keep their bootstrap draws
        results["p4_news"] = p4_news_tables(table, rng)
        results["p4_collapse"] = p4_collapse(table)
    for name, frame in results.items():
        frame.to_csv(out / f"{name}.csv", index=False)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--roots", type=Path, nargs="*", default=DEFAULT_ROOTS)
    parser.add_argument("--out", type=Path, default=Path("runs/shock/analysis"))
    parser.add_argument("--reuse", action="store_true", help="recompute the summaries from OUT/reactions.csv")
    args = parser.parse_args(argv)
    results = analyse(args.roots, args.out, args.reuse)
    print(results["status"].drop(columns="missing_seeds").to_string(index=False))
    print(f"tables: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
