"""Shock explorer: two experiments of the shock-propagation study side by side, as one HTML page.

Each half of the page shows one experiment (docs/plans/shock_study_protocol.md): the dependency graph with every
company coloured by its mean trading reaction (inside) and its graph reaction (ring), the two values per company,
and the share of the graph reaction reached over time. One time control drives both halves, on common scales.

It reads only the reaction table of ``marketsim.analysis.propagation`` and the graph (contract K2).

    python -m marketsim.viz.shock_explorer -o docs/viz/shock_explorer.html
"""

from __future__ import annotations

import argparse
import json
import math
import re
from importlib import resources
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim.analysis.propagation import BASE, P4_CELLS, P4_NEWS, STRONG
from marketsim.graph.api import load_graph

SIGNAL_LABELS = {"wti": "Ropa WTI", "henry_hub": "Gaz Henry Hub", "copper": "Miedź", "gold": "Złoto",
                 "sp500": "S&P 500"}


def _percent(change: float) -> str:
    sign = "+" if change > 0 else "−"
    return f"{sign}{abs(change) * 100:g}%".replace(".", ",")


def scenario_label(source: str, change: float, h: float, composition: str) -> tuple[str, str]:
    """(question, Polish label) of one scenario."""
    if (composition, h) != (BASE, 0.0) and source == "wti":
        return "P4", f"Ropa WTI +5%: {P4_CELLS[(composition, h)]}"
    if composition != BASE and source == "NVDA":
        return "P4", f"Wiadomość NVDA −25%: {P4_NEWS[composition]}"
    hs = f"h = {h:g}".replace(".", ",")
    if source in SIGNAL_LABELS:
        question = "P2" if math.isclose(change, 0.15) else "P1"
        return question, f"{SIGNAL_LABELS[source]} {_percent(change)}"
    if math.isclose(change, -0.01):
        return "P3", f"Placebo NVDA −1% ({hs})"
    if math.isclose(change, -0.25):
        return "P2", f"Wiadomość NVDA −25% ({hs})"
    return "P3" if h > 0 else "P2 · P3", f"Wiadomość NVDA −50% ({hs})"


def graph_payload(name: str = "real_v1") -> dict:
    graph = load_graph(name)
    nodes = [{"id": n, "kind": "signal", "label": SIGNAL_LABELS.get(n, n)} for n in graph.externals()]
    nodes += [{"id": c, "kind": "company", "label": c} for c in graph.companies()]
    edges = [{"from": p, "to": c, "w": round(float(w), 3)}
             for c in graph.companies() for p, w in graph.parents(c, "full").items()]
    return {"nodes": nodes, "edges": edges}


def scenario_payload(table: pd.DataFrame) -> list[dict]:
    if "composition" not in table:
        table = table.assign(composition=BASE)
    out = []
    order = {"P1": 0, "P2": 1, "P2 · P3": 2, "P3": 3, "P4": 4}
    for (source, change, h, composition), part in table.groupby(["source", "change", "h", "composition"]):
        question, label = scenario_label(source, change, h, composition)
        excluded = 0
        if "collapse" in part:  # pairs with a collapsed run are left out, as in the analysis of P4
            excluded = int(part.loc[part.collapse.astype(bool)].seed.nunique())
            part = part.loc[~part.collapse.astype(bool)]
        if part.empty:
            continue
        horizons = sorted(int(x) for x in part.horizon.unique())
        first = part.drop_duplicates("company").set_index("company")
        stats = part.groupby(["company", "horizon"]).trading.agg(["mean", "std", "count"])
        half = 1.96 * stats["std"] / np.sqrt(stats["count"])
        market = {c: [round(float(stats.loc[(c, k), "mean"]), 4) for k in horizons] for c in first.index}
        ci = {c: [round(float(half.loc[(c, k)]), 4) for k in horizons] for c in first.index}
        strong = first.index[first.reference.abs() >= STRONG * abs(first.log_shock.iloc[0])].tolist()
        sums = part.loc[part.company.isin(strong)].groupby(["seed", "horizon"])[["trading", "reference"]].sum()
        ratio = (sums.trading / sums.reference).groupby("horizon").agg(["mean", "std", "count"]) if strong else None
        out.append({
            "id": f"{source}_{change:g}_{h:g}_{composition}".replace("/", "-"),
            "question": question, "label": label, "source": source, "change": change, "h": h,
            "composition": composition, "pairs": int(part.seed.nunique()), "excluded": excluded,
            "horizons": horizons,
            "reference": {c: round(float(first.at[c, "reference"]), 4) for c in first.index},
            "valuers": {c: round(float(first.at[c, "valuers"]), 4) for c in first.index},
            "path": {c: (None if pd.isna(first.at[c, "path_length"]) else int(first.at[c, "path_length"]))
                     for c in first.index},
            "market": market, "ci": ci, "strong": strong,
            "ratio": None if ratio is None else [
                [round(float(ratio.loc[k, "mean"]), 4),
                 round(float(1.96 * ratio.loc[k, "std"] / math.sqrt(ratio.loc[k, "count"])), 4)] for k in horizons],
        })
    # P4 in the order of its axes: trend followers, network valuers (with the news), herding.
    p4 = ["bez trendowych", "40% trendowych", "bez sieciowych", "45% sieciowych", "h = 0,3", "h = 0,6"]
    rank = {name: i for i, name in enumerate(p4)}

    def key(s: dict) -> tuple:
        tail = s["label"].rsplit(": ", 1)[-1]
        return order[s["question"]], s["source"] != "wti", rank.get(tail, -1), s["label"]

    return sorted(out, key=key)


def stress_payload(tables: Path) -> dict | None:
    """Question P5: per shock size the mean level difference against the year without shocks for the producers,
    the refiners and the companies outside the oil chain, and the mean distance of prices from R (also without
    shocks), per session, with the shock schedule."""
    paths, schedule = tables / "stress_paths.csv", tables / "stress_schedule.csv"
    if not paths.exists() or not schedule.exists():
        return None
    t = pd.read_csv(paths)
    out = {"schedule": pd.read_csv(schedule).to_dict("records"), "level": {}, "gap": {}}
    for (measure, group, size), part in t.groupby(["measure", "group", "size"]):
        part = part.sort_values("session")
        series = [[round(float(v), 4) for v in part[c]] for c in ("mean", "ci_low", "ci_high")]
        key = f"{size:g}"
        if measure == "różnica poziomu" and group in ("wydobywcy", "rafinerie", "pozostałe 11 spółek"):
            out["level"].setdefault(key, {})[group] = series
        elif measure == "odchylenie od R":
            out["gap"][key] = series
    return out


def render(payload: dict, standalone: bool = True) -> str:
    template = resources.files("marketsim.viz").joinpath("shock_explorer_template.html").read_text(encoding="utf-8")
    data = json.dumps(payload, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    page = re.sub(re.escape("/*PAYLOAD*/null"), lambda _m: data, template)
    return ("<!doctype html>\n<meta charset=\"utf-8\">\n" + page) if standalone else page


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Shock explorer: graph reaction against market reaction.")
    parser.add_argument("--table", type=Path, default=Path("runs/shock/analysis/reactions.csv"))
    parser.add_argument("-o", "--out", type=Path, default=Path("docs/viz/shock_explorer.html"))
    parser.add_argument("--fragment", action="store_true", help="write the page without doctype (for hosting)")
    args = parser.parse_args(argv)
    payload = {"graph": graph_payload(), "scenarios": scenario_payload(pd.read_csv(args.table)),
               "stress": stress_payload(args.table.parent)}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(payload, standalone=not args.fragment), encoding="utf-8")
    print(f"{args.out}: {len(payload['scenarios'])} scenarios")


if __name__ == "__main__":
    main()
