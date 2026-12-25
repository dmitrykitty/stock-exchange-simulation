"""Build two separate K2 graphs: an offline industry pilot and a stock-only universe."""

from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from marketsim import paths
from marketsim.data import api, schemas
from marketsim.graph.api import DependencyGraph, Edge, Node, load_graph, save_graph
from marketsim.graph.weights import estimate_weights

# Candidate ticker, main BEA industry hypothesis, distinct FF49 proxy for offline trials.
# These coarse classifications do not assert a specific supplier contract.
EXPANSION = (
    ("DOW", "325", "Chems"),
    ("GT", "326", "Rubbr"),
    ("SNA", "332", "FabPr"),
    ("CAT", "333", "Mach"),
    ("EMR", "335", "ElcEq"),
    ("F", "3361MV", "Autos"),
    ("BA", "3364OT", "Aero"),
    ("DHI", "23", "Cnstr"),
    ("VMC", "327", "BldMt"),
    ("IP", "322", "Paper"),
    ("PKG", "322", "Boxes"),
    ("ADM", "311FT", "Food"),
    ("CALM", "111CA", "Agric"),
    ("KO", "311FT", "Soda"),
    ("TAP", "311FT", "Beer"),
    ("MCD", "722", "Meals"),
    ("MSFT", "511", "Softw"),
    ("VZ", "513", "Telcm"),
    ("ACN", "5415", "BusSv"),
    ("PGR", "524", "Insur"),
    ("GS", "523", "Fin"),
    ("SYK", "339", "MedEq"),
    ("HCA", "622", "Hlth"),
    ("LLY", "325", "Drugs"),
    ("NKE", "315AL", "Clths"),
    ("WMT", "452", "Rtail"),
    ("DIS", "512", "Fun"),
    ("MHK", "313TT", "Txtls"),
    ("DELL", "334", "Hardw"),
    ("MU", "334", "Chips"),
    ("UNP", "482", "Trans"),
    ("PG", "325", "Hshld"),
)
START = "2024-01-02"


def _quotes(download: bool) -> tuple[pd.DataFrame, pd.Series]:
    """Keep the original 18-stock price files intact."""
    names = [name for name, _, _ in EXPANSION]
    directory = paths.processed_dir() / "universe50"
    specs = [schemas.STOCKS_CLOSE_ADJ, schemas.STOCKS_CLOSE_RAW]
    dates = api.load_calendar().index
    frames = []
    if download:
        import yfinance as yf

        quotes = yf.download(
            names, start="2021-01-01", end="2026-01-01", auto_adjust=False, progress=False, threads=False
        )
    for spec, field in zip(specs, ["Adj Close", "Close"], strict=True):
        if download:
            frame = quotes[field].reindex(index=dates, columns=names).astype(float)
        else:
            frame = api.read_table(spec, path=directory / spec.file).loc[dates, names]
        bad = frame.columns[(~np.isfinite(frame) | (frame <= 0)).any()]
        if len(bad):
            raise ValueError(f"Incomplete {field} series: {list(bad)}")
        frames.append(frame)
    if download:
        for spec, frame in zip(specs, frames, strict=True):
            api.write_table(frame, spec, path=directory / spec.file)
    return np.log(frames[0]).diff(), frames[1].loc[START]


def transmission(graph: DependencyGraph) -> dict[str, dict[str, float | int]]:
    """Shortest company paths and absolute equilibrium log response per unit log shock."""
    names, weights = graph.company_weight_matrix()
    distance = np.where(weights != 0, 1, len(names))
    np.fill_diagonal(distance, 0)
    for k in range(len(names)):
        distance = np.minimum(distance, distance[:, [k]] + distance[[k], :])
    response = np.abs(np.linalg.inv(np.eye(len(names)) - weights))
    result = {}
    for hops in range(1, len(names)):
        values = response[distance == hops]
        if values.size:
            result[str(hops)] = {
                "pairs": int(values.size),
                "median_abs_response": float(np.median(values)),
                "max_abs_response": float(values.max()),
            }
    return result


def _relations(base: DependencyGraph, codes: dict[str, str]) -> dict[tuple[str, str], tuple[str, str]]:
    io = api.load_io_matrix(2023)
    reasons = {(e.parent, e.child): (e.source, e.justification.split(" [weak weight")[0]) for e in base.edges}
    for child in codes:
        if child in base.nodes:
            continue
        reasons["sp500", child] = ("index", "Market exposure estimated on 2021-2023 returns")
    # Keep JPM as a market-only control. Cap new predictors to limit collinearity.
    companies = [name for name in codes if name != "JPM"]
    for child in companies:
        candidates = []
        for parent in companies:
            if codes[parent] == codes[child]:
                continue
            if parent in base.nodes and child in base.nodes:
                continue
            share = float(io.loc[codes[parent], codes[child]])
            if share >= 0.02:
                candidates.append((share, parent))
        # One representative per input industry, using fixed universe order to break ties.
        seen = set()
        for share, parent in sorted(candidates, key=lambda pair: -pair[0]):
            if codes[parent] in seen:
                continue
            seen.add(codes[parent])
            reasons[parent, child] = (
                "bea",
                (
                    f"BEA 2023 industry input {codes[parent]} -> {codes[child]}, "
                    f"share {share:.4f}. Sector proxy, not a verified company contract."
                ),
            )
            if len(seen) == 3:
                break
    return reasons


def stock_topology() -> dict:
    """Export industry-based hypotheses separately from calibrated simulation graphs."""
    base = load_graph("real_v1")
    codes = {name: base.nodes[name].bea_code for name in base.companies()}
    codes.update({name: code for name, code, _ in EXPANSION})
    links = _relations(base, codes)
    return {
        "status": "Unweighted candidate network. Industry links are not verified company contracts.",
        "industries": codes,
        "external": base.externals(),
        "edges": [
            {"parent": p, "child": c, "source": source, "reason": reason}
            for (p, c), (source, reason) in links.items()
        ],
    }


def build_graph(*, stocks: bool = False, download: bool = False) -> DependencyGraph:
    """Preserve the original subgraph structure and add BEA industry links across its boundary."""
    if download and not stocks:
        raise ValueError("Use --stocks with --download")
    base = load_graph("real_v1")
    nodes = base.nodes.copy()
    if stocks:
        extra, prices = _quotes(download)
    else:
        sectors = [sector for _, _, sector in EXPANSION]
        extra = np.log1p(api.load_ff49()[sectors]).add_prefix("FF_")
        prices = pd.Series(100.0, index=extra.columns)
    for ticker, code, sector in EXPANSION:
        name = ticker if stocks else f"FF_{sector}"
        nodes[name] = Node(name, "company", name, code, round(float(prices[name]), 4))
    returns = api.load_returns_daily().join(extra)
    codes = {name: n.bea_code for name, n in nodes.items() if n.kind == "company"}
    reasons = _relations(base, codes)
    structure = pd.DataFrame(
        [(p, c, s) for (p, c), (s, _) in reasons.items()], columns=["parent", "child", "source"]
    )
    weights = estimate_weights(returns, structure)
    edges = []
    for row in weights.itertuples(index=False):
        values = [None if pd.isna(x) else float(x) for x in row[2:6]]
        if not np.isfinite([row.w_full, row.t_stat_full]).all():
            raise ValueError(f"Invalid estimate for {row.parent} -> {row.child}")
        edges.append(Edge(row.parent, row.child, *values, row.source, reasons[row.parent, row.child][1]))
    graph = DependencyGraph(
        nodes,
        edges,
        {
            "universe": "50 stocks" if stocks else "18 stocks and 32 FF49 industry proxies at USD 100",
            "estimation": "2021-2023 daily log returns",
            "stock_start_date": START,
            "new_links": "BEA 2023, >=2%, top three distinct input industries, first representative",
        },
    ).validate()
    graph.meta["company_transmission"] = transmission(graph)
    return graph


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stocks", action="store_true", help="Use 32 additional stocks instead of FF49")
    parser.add_argument("--download", action="store_true", help="Fetch and cache extra Yahoo closes")
    parser.add_argument("--topology", action="store_true", help="Export stock hypotheses without quotes")
    args = parser.parse_args()
    if args.topology:
        if args.download or args.stocks:
            parser.error("--topology is a standalone export")
        target = paths.graph_dir() / "stocks50_candidates.json"
        target.write_text(json.dumps(stock_topology(), indent=2) + "\n", encoding="utf-8")
        print(target)
        return
    graph = build_graph(stocks=args.stocks, download=args.download)
    target = paths.graph_dir() / ("stocks50" if args.stocks else "pilot50")
    save_graph(graph, target)
    print(target, graph.meta)


if __name__ == "__main__":
    main()
