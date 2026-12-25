"""Graph ``supply50``: who sells to whom, as the suppliers themselves disclose it.

US companies must disclose a customer that brings 10% or more of their sales, and many of them name it. Cohen and Frazzini (2008) build their graph of
economic links from these disclosures; so do we. ``data/mapping/supply50_links.csv`` lists the links read in annual
reports filed in 2022 (SEC EDGAR full-text search, checked by hand). A link is kept if the companies' own moves also
correlate in both halves of 2018-2022; links are taken from the strongest down until they cover 50 companies.

Two suppliers of one customer depend on each other although neither report says so, and so do two customers of one
supplier. These hidden pairs form the second layer of the graph.

``supply50b`` is built the same way from the links that share no company with ``supply50``: an independent replication.

    python -m marketsim.graph.supply50      # downloads prices and filing dates if they are missing
"""

from __future__ import annotations

import csv

import numpy as np

from marketsim import paths
from marketsim.graph.api import DependencyGraph, Edge, Node, save_graph
from marketsim.graph.report50 import (
    CUTOFF,
    HALF,
    History,
    _correlation,
    fetch,
    history,
    report_day_test,
    summary,
)

SIZE = 50
MIN_REPORTS = 12  # quarterly results with a known date before the cutoff (foreign issuers file no 8-K)
FIRST_DAY = "2018-01-05"
LINKS = paths.mapping_dir() / "supply50_links.csv"


def disclosed_links() -> list[dict]:
    with LINKS.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def choose_links(h: History, links: list[dict]) -> list[dict]:
    at = {t: i for i, t in enumerate(h.names)}
    corr = np.minimum(_correlation(h, h.days < HALF), _correlation(h, h.build & (h.days >= HALF)))
    dated = h.report[h.build].sum(axis=0) >= MIN_REPORTS
    usable = [(corr[at[r["supplier"]], at[r["customer"]]], r) for r in links
              if all(r[k] in at and dated[at[r[k]]] for k in ("customer", "supplier"))]
    chosen, names = [], set()
    for _, row in sorted(usable, key=lambda x: -x[0]):
        both = {row["customer"], row["supplier"]}
        if len(names | both) > SIZE:
            break
        chosen.append(row)
        names |= both
    return chosen


def layers(names: list[str], links: list[dict]) -> dict[str, np.ndarray]:
    """Boolean matrices [supplier, customer] and, symmetric, of pairs with a common customer or a common supplier."""
    at = {t: i for i, t in enumerate(names)}
    sells = np.zeros((len(names), len(names)), dtype=bool)
    for r in links:
        sells[at[r["supplier"]], at[r["customer"]]] = True
    free = ~sells & ~sells.T & ~np.eye(len(names), dtype=bool)
    customer = (sells.astype(int) @ sells.T.astype(int) > 0) & free
    supplier = (sells.T.astype(int) @ sells.astype(int) > 0) & free & ~customer
    return {"sells": sells, "customer": customer, "supplier": supplier, "hidden": customer | supplier}


def available(names: list[str]) -> list[str]:
    """Companies listed during the whole period."""
    from marketsim.graph.report50 import _series
    return [t for t in names if (s := _series(t)["adjusted"].dropna()).index[0] < FIRST_DAY and s.index[-1] >= "2026-12"]


def same_industry(names: list[str]) -> np.ndarray:
    """Pairs with the same two-digit SIC code (SEC EDGAR), the plain alternative to the graph."""
    with (paths.mapping_dir() / "supply50_sic.csv").open(encoding="utf-8") as f:
        code = {r["ticker"]: r["sic"][:2] for r in csv.DictReader(f)}
    major = np.array([code[t] for t in names])
    return (major[:, None] == major) & ~np.eye(len(names), dtype=bool)


def build(name: str = "supply50", without: frozenset[str] = frozenset()) -> DependencyGraph:
    links = [r for r in disclosed_links() if not {r["customer"], r["supplier"]} & without]
    links = choose_links(history(available(sorted({r[k] for r in links for k in ("customer", "supplier")}))), links)
    names = sorted({r[k] for r in links for k in ("customer", "supplier")})
    h = history(names)
    layer = layers(names, links)
    linked = layer["sells"] | layer["sells"].T | layer["hidden"]
    transfer = summary(report_day_test(h, linked, h.build))["slope"]
    c, corr = np.cov(h.own[h.build].T), _correlation(h, h.build)
    start = int(np.flatnonzero(~h.build)[0])
    nodes = {"sp500": Node("sp500", "external")}
    nodes |= {t: Node(t, "company", t, None, round(float(h.price[start, i]), 2)) for i, t in enumerate(names)}
    edges = []
    for i, t in enumerate(names):
        b = float(h.beta[i])
        edges.append(Edge("sp500", t, b, b, None, None, "index", "Market beta of daily returns, 2018-2022"))
        parents = np.flatnonzero(linked[i])
        joint = transfer * np.linalg.solve(c[np.ix_(parents, parents)], c[i, parents])
        for j, w in zip(parents, joint):
            why = ("customer" if layer["sells"][i, j] else "supplier" if layer["sells"][j, i]
                   else "shares a customer" if layer["customer"][i, j] else "shares a supplier")
            edges.append(Edge(names[j], t, None, float(w), None, None, "manual",
                              f"{names[j]}: {why}; own moves correlate {corr[i, j]:.2f} (2018-2022)"))
    meta = {"universe": f"{len(names)} US companies: suppliers and their disclosed main customers", "cutoff": CUTOFF,
            "transfer": transfer, "links": links,
            "sources": "SEC EDGAR 10-K filed in 2022 (major customers) and 8-K item 2.02; Yahoo adjusted closes"}
    graph = DependencyGraph(nodes, edges, meta)
    save_graph(graph, paths.graph_dir() / name)
    return graph


if __name__ == "__main__":
    fetch({r[k] for r in disclosed_links() for k in ("customer", "supplier")})  # downloads only what is missing
    first = build()
    for g in (first, build("supply50b", frozenset(first.companies()))):
        print(len(g.companies()), "companies,", len(g.meta["links"]), "disclosed links, transfer",
              round(g.meta["transfer"], 3), "spectral radius", round(g.spectral_radius(), 3))
