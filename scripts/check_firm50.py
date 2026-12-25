"""Recompute the primary holdout result from the extracted study archive."""

import csv
import hashlib
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean


def check(root: Path) -> None:
    def rows(name: str) -> list[dict[str, str]]:
        with (root / name).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    digest = hashlib.sha256(
        b"".join((root / "graph" / f).read_bytes() for f in ["nodes.csv", "edges.csv"])
    ).hexdigest()
    if digest not in (root / "firm50_validation.md").read_text(encoding="utf-8"):
        raise ValueError("The graph differs from the frozen design")
    runs = rows("runs.csv")
    if (
        len(runs) != 144
        or len({r["run_id"] for r in runs}) != 144
        or {r["graph_sha256"] for r in runs} != {digest}
    ):
        raise ValueError("Inconsistent simulation audit")
    sectors = {r["node"]: r["bea_code"][:2] for r in rows("graph/nodes.csv") if r["kind"] == "company"}
    selected = {(r["parent"], r["child"]) for r in rows("graph/edges.csv") if r["parent"] in sectors}
    cov = {r["ticker"]: r for r in rows("holdout_covariance.csv")}
    graphs = defaultdict(list)
    for r in rows("risk_links.csv"):
        graphs[r["kind"], r["graph"]].append((r["source"], r["target"]))
    if set(graphs["peer", "0"]) != selected or len(selected) != 150:
        raise ValueError("Mismatched graph")
    reference = Counter((sectors[a], sectors[b]) for a, b in selected)
    counts = Counter(a for a, _ in selected)
    variance = defaultdict(list)
    for (kind, _), links in graphs.items():
        baskets = {a: [a] for a in sectors}
        if Counter(a for a, _ in links) != counts:
            raise ValueError("Changed source frequencies")
        if kind == "sector" and Counter((sectors[a], sectors[b]) for a, b in links) != reference:
            raise ValueError("Changed sector mixing")
        for a, b in links:
            baskets[b].append(a)
        for stocks in baskets.values():
            if len(stocks) != 4 or len(set(stocks)) != 4:
                raise ValueError("Invalid quartet")
            variance[kind].append(sum(float(cov[i][j]) for i in stocks for j in stocks) / 16)
    if {k: len(v) for k, v in variance.items()} != {"peer": 50, "sector": 10000, "degree": 10000}:
        raise ValueError("Incomplete controls")
    risk = {k: 100 * math.sqrt(252 * mean(v)) for k, v in variance.items()}
    for row in rows("holdout_quartet_bootstrap.csv"):
        if not math.isclose(risk["peer"] - risk[row["control"]], float(row["difference"]), abs_tol=1e-8):
            raise ValueError("Published difference disagrees with covariance calculation")
    print("Verified 144 runs and 401 graphs")
    print(f"January–November 2026: {risk['peer']:.4f}% vs {risk['sector']:.4f}%")
    print(f"Sector-matched difference: {risk['peer'] - risk['sector']:.4f} percentage points")


if __name__ == "__main__":
    check(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent)
