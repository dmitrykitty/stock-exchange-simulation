"""Rebuild the company-only study graph from a pinned price snapshot and the project data."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from urllib.request import urlopen

import numpy as np
import pandas as pd

from marketsim import paths
from marketsim.data import api, schemas
from marketsim.graph.api import DependencyGraph, Edge, Node, load_graph, save_graph
from marketsim.graph.universe50 import transmission
from marketsim.graph.weights import estimate_weights

# Industry codes are used only for the sector-matched control.
EXTRA = {
    "DOW": "325",
    "CE": "325",
    "IR": "333",
    "XYL": "333",
    "GNRC": "335",
    "HUBB": "335",
    "GM": "3361MV",
    "TSLA": "3361MV",
    "TDG": "3364OT",
    "NVR": "23",
    "KBH": "23",
    "MLM": "327",
    "PKG": "322",
    "CALM": "111CA",
    "CMG": "722",
    "SBUX": "722",
    "MSFT": "511",
    "EPAM": "5415",
    "MET": "524",
    "GS": "523",
    "ALGN": "339",
    "HCA": "622",
    "ABBV": "325",
    "ZTS": "325",
    "RL": "315AL",
    "DG": "452",
    "AMZN": "4A0",
    "NFLX": "512",
    "DELL": "334",
    "QCOM": "334",
    "UPS": "487OS",
    "ORLY": "441",
}
OVERLAP = ["AA", "NVDA", "META", "ODFL", "GOOGL"]


def download() -> None:
    _download_panel(
        "firm50",
        json.loads((paths.mapping_dir() / "firm50_sources.json").read_text()),
        "2021-01-01",
        "2025-12-31",
    )
    sources = json.loads((paths.mapping_dir() / "firm50_holdout.json").read_text())
    for folder, source in sources.items():
        _download_panel(folder, source, "2025-12-31", "2026-11-30")


def _download_panel(folder: str, manifest: dict, first: str, last: str) -> None:
    output = paths.raw_dir() / folder
    output.mkdir(exist_ok=True, parents=True)
    for symbol, (path, sha) in manifest["files"].items():
        url = f"https://raw.githubusercontent.com/{manifest['repository']}/{manifest['ref']}/{path}"
        with urlopen(url, timeout=60) as response:
            payload = response.read()
        if hashlib.sha1(f"blob {len(payload)}\0".encode() + payload).hexdigest() != sha:
            raise ValueError(f"Unexpected blob for {symbol}")
        rows = csv.DictReader(io.StringIO(payload.decode("utf-8-sig")))
        with (output / f"{symbol}.csv").open("w", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(["date", symbol])
            writer.writerows((r["Date"], r["Close"]) for r in rows if first <= r["Date"] <= last)


def returns() -> pd.DataFrame:
    base = api.load_returns_daily()
    extra = {}
    for symbol in [*EXTRA, *OVERLAP]:
        price = api.read_table(schemas.STOCKS_CLOSE_ADJ, path=paths.raw_dir() / "firm50" / f"{symbol}.csv")[
            symbol
        ]
        if not price.index.equals(base.index) or not np.isfinite(price).all() or (price <= 0).any():
            raise ValueError(f"Incomplete price history for {symbol}")
        r = np.log(price).diff()
        if symbol in OVERLAP:
            if not r.corr(base[symbol]) > 0.99999:
                raise ValueError(f"Failed return cross-check for {symbol}")
        else:
            extra[symbol] = r
    return base.join(pd.DataFrame(extra))


def select_peers(
    sample: pd.DataFrame, names: list[str], factors: list[str], count: int = 3
) -> dict[tuple[str, str], tuple[str, str]]:
    """Rank peers by their weakest annual partial correlation, using training years only."""
    data = sample.loc["2021":"2023", names + factors].dropna()
    annual = []
    for year in range(2021, 2024):
        part = data[data.index.year == year]
        if len(part) < 200:
            raise ValueError(f"Insufficient training dates for {year}")
        x = np.column_stack([np.ones(len(part)), part[factors]])
        y = part[names].to_numpy()
        residuals = y - x @ np.linalg.lstsq(x, y, rcond=None)[0]
        annual.append(np.corrcoef(residuals.T))
    score = np.min(annual, axis=0)
    links = {}
    for j, child in enumerate(names):
        for factor in factors:
            kind = "index" if factor == "sp500" else "commodity"
            links[factor, child] = kind, "Common factor in peer selection and both regressions"
        candidates = [i for i in range(len(names)) if i != j and score[i, j] > 0]
        for i in sorted(candidates, key=lambda i: (-score[i, j], names[i]))[:count]:
            # K2 has no statistical enum. Store the model rule and its score explicitly.
            links[names[i], child] = (
                "manual",
                f"Statistical peer, minimum annual residual correlation 2021-2023: {score[i, j]:.6f}",
            )
    return links


def build() -> DependencyGraph:
    base = load_graph("real_v1")
    nodes = base.nodes.copy()
    # Use a fixed denomination for new assets: adjusted vendor prices are not trade levels.
    for name, code in EXTRA.items():
        nodes[name] = Node(name, "company", name, code, 100.0)
    sample = returns()
    names = [name for name, node in nodes.items() if node.kind == "company"]
    links = select_peers(sample, names, base.externals())
    structure = pd.DataFrame(
        [(a, b, k) for (a, b), (k, _) in links.items()], columns=["parent", "child", "source"]
    )
    weights = estimate_weights(sample, structure)
    edges = []
    for row in weights.itertuples(index=False):
        vals = [None if pd.isna(x) else float(x) for x in row[2:6]]
        if not np.isfinite([row.w_full, row.t_stat_full]).all():
            raise ValueError(f"Invalid coefficient for {row.child}")
        edges.append(Edge(row.parent, row.child, *vals, row.source, links[row.parent, row.child][1]))
    graph = DependencyGraph(
        nodes,
        edges,
        {
            "universe": "50 individual company stocks",
            "estimation": "2021-2023 daily log returns, top three peers by minimum annual residual correlation",
            "denomination": "Original 18 start prices, additional 32 normalized to USD 100",
            "sources": "data/mapping/firm50_sources.json",
        },
    ).validate()
    graph.meta["company_transmission"] = transmission(graph)
    return graph


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    if parser.parse_args().download:
        download()
    graph = build()
    save_graph(graph, paths.graph_dir() / "firm50")
    print(graph.meta)
