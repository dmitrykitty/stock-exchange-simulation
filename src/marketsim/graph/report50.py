"""Fifty companies in ten groups and a dependency graph confirmed by two independent sources.

The graph uses only information available before ``CUTOFF``; everything later is kept for testing.

1. Prices: the correlation of two companies' own daily moves (market part removed) is above ``MIN_CORR`` in both
   halves of the estimation period.
2. Text: one company is among the ``TEXT_RANK`` most similar to the other by the business description of its last
   annual report (cosine of the vocabulary, after Hoberg and Phillips 2016).

An edge needs both. The graph is then tested on something neither source contains: what a silent company did on the
day its partner published quarterly results (``report_day_test``).

Run ``python -m marketsim.graph.report50 fetch`` once, then ``python -m marketsim.graph.report50 build``.
"""

from __future__ import annotations

import argparse
import collections
import csv
import html
import json
import re
import subprocess
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np
import pandas as pd

from marketsim import paths
from marketsim.graph.api import DependencyGraph, Edge, Node, save_graph

CUTOFF = "2023-01-01"
HALF = "2020-07-01"
MIN_CORR = 0.3
TEXT_RANK = 10
PER_GROUP = 5
CANDIDATES = {
    "oil": "COP EOG OXY DVN FANG APA", "refining": "VLO MPC PSX DINO PBF DK",
    "airlines": "DAL UAL AAL LUV ALK JBLU", "trucking": "ODFL SAIA XPO JBHT KNX WERN",
    "homebuilders": "DHI LEN PHM KBH NVR TOL", "steel": "NUE STLD CLF CMC RS",
    "chips": "NVDA AMD AVGO QCOM MU TXN INTC", "chip tools": "AMAT LRCX KLAC TER ENTG",
    "banks": "JPM BAC C WFC GS MS", "utilities": "DUK NEE SO AEP D XEL",
}
GROUP = {ticker: group for group, tickers in CANDIDATES.items() for ticker in tickers.split()}
AGENT = "marketsim-research-client/0.1"  # generic on purpose: no personal contact data in requests


def raw_dir():
    return paths.raw_dir() / "report50"


# ----- download ----------------------------------------------------------------------------------------------
def _get(url: str, agent: str = AGENT) -> str:
    time.sleep(0.5)
    done = subprocess.run(["curl", "-sSL", "--fail", "--compressed", "--max-time", "60", "-A", agent, url],
                          capture_output=True, check=True)
    return done.stdout.decode("utf8", "ignore")


def _plain(page: str) -> str:
    page = re.sub(r"(?is)<(script|style|ix:header).*?</\1>", " ", page)
    page = re.sub(r"(?i)</?(p|div|tr|br|h\d|li)[^>]*>", "\n", page)
    return re.sub(r"[ \t]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)).replace("\xa0", " "))


def _fetch_company(ticker: str, cik: int | None) -> str:
    raw = raw_dir()
    prices = raw / "prices" / f"{ticker}.json"
    if not prices.exists():
        prices.write_text(_get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?period1=1514764800"
                               "&period2=1797811200&interval=1d&events=div,splits", "Mozilla/5.0"))
    if cik is None or (raw / "filings" / f"{ticker}.json").exists() and (raw / "reports" / f"{ticker}.txt").exists():
        return ticker
    base = "https://data.sec.gov/submissions/"
    top = json.loads(_get(f"{base}CIK{cik:010d}.json"))["filings"]
    tables = [top["recent"], *(json.loads(_get(base + f["name"])) for f in top["files"] if f["filingTo"] >= "2018")]
    rows = [row for t in tables for row in zip(t["form"], t["filingDate"], t["acceptanceDateTime"], t["items"],
                                               t["accessionNumber"], t["primaryDocument"])]
    results = sorted({(when, items if form == "8-K" else form) for form, _, when, items, _, _ in rows
                      if (form == "8-K" and "2.02" in items or form in ("10-Q", "10-K")) and when >= "2018"})
    (raw / "filings" / f"{ticker}.json").write_text(json.dumps(results))
    annual = max((r for r in rows if r[0] == "10-K" and r[1] < CUTOFF), key=lambda r: r[1], default=None)
    if annual:
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{annual[4].replace('-', '')}/{annual[5]}"
        (raw / "reports" / f"{ticker}.txt").write_text(_plain(_get(url)))
    return ticker


def fetch(tickers: Iterable[str] = GROUP) -> None:
    """Prices (Yahoo), dates of quarterly results (8-K item 2.02) and the last 10-K before the cutoff (SEC EDGAR)."""
    for name in ("prices", "filings", "reports"):
        (raw_dir() / name).mkdir(parents=True, exist_ok=True)
    table = json.loads(_get("https://www.sec.gov/files/company_tickers.json"))
    cik = {row["ticker"]: row["cik_str"] for row in table.values()}
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda t: _fetch_company(t, cik.get(t)), [*tickers, "SPY"]))


# ----- market data -------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class History:
    days: np.ndarray      # trading days, YYYY-MM-DD
    names: list[str]
    market: np.ndarray    # log return of SPY
    own: np.ndarray       # (days, companies): log return minus beta times the market
    beta: np.ndarray
    report: np.ndarray    # (days, companies): first trading day that could react to the company's quarterly results
    price: np.ndarray     # (days, companies): unadjusted closing price, used only for start prices

    @property
    def build(self) -> np.ndarray:
        return self.days < CUTOFF


def _series(ticker: str) -> pd.DataFrame:
    data = json.loads((raw_dir() / "prices" / f"{ticker}.json").read_text())["chart"]["result"][0]
    index = pd.to_datetime(data["timestamp"], unit="s", utc=True).tz_convert("America/New_York").strftime("%Y-%m-%d")
    frame = pd.DataFrame({"adjusted": data["indicators"]["adjclose"][0]["adjclose"],
                          "close": data["indicators"]["quote"][0]["close"]}, index=index)
    return frame[~frame.index.duplicated()]


def _report_days(ticker: str, days: np.ndarray) -> np.ndarray:
    """Reaction days; results published after 16:00 New York time move the price on the next trading day.

    The first document of a quarter counts: a press release (8-K item 2.02, or one filed under another item, listed in
    ``data/mapping/results_filed_elsewhere.csv`` after reading it) or, if there is none, the 10-Q or 10-K itself.
    """
    out, last = np.zeros(len(days), dtype=bool), -99
    with (paths.mapping_dir() / "results_filed_elsewhere.csv").open(encoding="utf-8") as f:
        elsewhere = [r["accepted"] for r in csv.DictReader(f) if r["ticker"] == ticker]
    filed = [stamp for stamp, _ in json.loads((raw_dir() / "filings" / f"{ticker}.json").read_text())]
    for stamp in sorted(filed + elsewhere):
        when = pd.Timestamp(stamp).tz_convert("America/New_York")
        k = int(np.searchsorted(days, when.strftime("%Y-%m-%d")))
        if k < len(days) and days[k] == when.strftime("%Y-%m-%d") and when.hour >= 16:
            k += 1
        if k < len(days) and k - last > 40:  # further documents in the same quarter are pre-announcements or updates
            out[k], last = True, k
    return out


def history(names: list[str]) -> History:
    frames = {t: _series(t) for t in [*names, "SPY"]}
    adjusted = pd.DataFrame({t: f["adjusted"] for t, f in frames.items()}).dropna()
    returns = np.log(adjusted).diff().iloc[1:]
    days, market = returns.index.to_numpy(dtype=str), returns["SPY"].to_numpy()
    values, build = returns[names].to_numpy(), days < CUTOFF
    beta = np.array([np.polyfit(market[build], values[build, i], 1)[0] for i in range(len(names))])
    report = np.column_stack([_report_days(t, days) for t in names])
    price = pd.DataFrame({t: frames[t]["close"] for t in names}).loc[days].to_numpy()
    return History(days, names, market, values - np.outer(market, beta), beta, report, price)


# ----- text --------------------------------------------------------------------------------------------------
def business(text: str) -> str:
    """Longest span between an "Item 1 Business" heading and the next "Item 1A/1B/2/3" heading (not the contents)."""
    starts = [m.start() for m in re.finditer(r"(?i)items?\s*1\s*(\.|:|-|–|—|and|&)?[^a-z]{0,6}(and\s*2)?[^a-z]{0,6}"
                                             r"(our\s+)?business", text)]
    ends = [m.start() for m in re.finditer(r"(?i)item\s*(1a|1b|3)\s*[\.:\-–—]?\s*(risk|unresolved|legal)", text)]
    spans = [(min((e for e in ends if e > s), default=s) - s, s) for s in starts]
    length, start = max(spans, default=(0, 0))
    return text[start:start + length] if length > 8000 else text[8000:120000]


def text_similarity(names: list[str]) -> np.ndarray:
    """Cosine similarity of vocabularies; words of a single company or of more than a quarter of them are dropped."""
    vocab = []
    for t in names:
        words = re.findall(r"[a-z]{4,}", business((raw_dir() / "reports" / f"{t}.txt").read_text()).lower())
        vocab.append({w[:-3] + "y" if w.endswith("ies") else w.rstrip("s") for w in words})
    counts = collections.Counter(w for v in vocab for w in v)
    kept = [w for w, c in sorted(counts.items()) if 2 <= c <= len(names) // 4]
    x = np.array([[w in v for w in kept] for v in vocab], dtype=float)
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    return x @ x.T


# ----- graph -------------------------------------------------------------------------------------------------
def _correlation(h: History, mask: np.ndarray) -> np.ndarray:
    c = np.corrcoef(h.own[mask].T)
    np.fill_diagonal(c, 0.0)
    return c


def choose_companies() -> list[str]:
    """In every group the ``PER_GROUP`` companies closest to the rest of their group before the cutoff."""
    names = [t for t in GROUP if (raw_dir() / "reports" / f"{t}.txt").exists()]
    h = history(names)
    c = _correlation(h, h.build)
    group = np.array([GROUP[t] for t in names])
    score = [c[i, group == group[i]].sum() / (np.sum(group == group[i]) - 1) for i in range(len(names))]
    chosen = []
    for g in CANDIDATES:
        members = sorted(np.flatnonzero(group == g), key=lambda i: -score[i])[:PER_GROUP]
        chosen += [names[i] for i in sorted(members)]
    return chosen


def candidate_edges(h: History) -> dict[str, np.ndarray]:
    """Boolean matrices [child, parent] of the price rule, the text rule and their intersection."""
    first, second = h.days < HALF, h.build & (h.days >= HALF)
    price = np.minimum(_correlation(h, first), _correlation(h, second)) > MIN_CORR
    similar = text_similarity(h.names)
    np.fill_diagonal(similar, -1.0)
    rank = (-similar).argsort(axis=1).argsort(axis=1)
    text = (rank < TEXT_RANK) | (rank.T < TEXT_RANK)
    np.fill_diagonal(text, False)
    return {"price": price, "text": text, "both": price & text}


def slopes(h: History) -> np.ndarray:
    """[i, j]: average own move of i per unit own move of j before the cutoff."""
    c = np.cov(h.own[h.build].T)
    return c / np.diag(c)[None, :]


def report_day_test(h: History, edges: np.ndarray, period: np.ndarray, min_move: float = 0.0) -> pd.DataFrame:
    """One row per silent company (child) on the report day of a partner (parent): predicted and actual move."""
    w, rows = slopes(h), []
    for t in np.flatnonzero(period):
        for j in np.flatnonzero(h.report[t]):
            if abs(h.own[t, j]) >= min_move:
                rows += [(t, i, j, w[i, j] * h.own[t, j], h.own[t, i])
                         for i in np.flatnonzero(edges[:, j] & ~h.report[t])]
    return pd.DataFrame(rows, columns=["day", "child", "parent", "predicted", "actual"])


def summary(test: pd.DataFrame) -> dict[str, float]:
    p, a = test.predicted.to_numpy(), test.actual.to_numpy()
    return {"cases": len(test), "direction_pct": 100 * float(np.mean(np.sign(p) == np.sign(a))),
            "slope": float(p @ a / (p @ p)), "move_bp": 1e4 * float(np.mean(np.sign(p) * a))}


def build() -> DependencyGraph:
    names = choose_companies()
    h = history(names)
    both = candidate_edges(h)["both"]
    transfer = summary(report_day_test(h, both, h.build))["slope"]
    c = np.cov(h.own[h.build].T)
    corr = _correlation(h, h.build)
    start = int(np.flatnonzero(~h.build)[0])
    nodes = {"sp500": Node("sp500", "external")}
    nodes |= {t: Node(t, "company", t, None, round(float(h.price[start, i]), 2)) for i, t in enumerate(names)}
    edges = []
    for i, t in enumerate(names):
        b = float(h.beta[i])
        edges.append(Edge("sp500", t, b, b, None, None, "index", "Market beta of daily returns, 2018-2022"))
        parents = np.flatnonzero(both[i])
        # Weights for all partners moving together (K2); one reporting partner is handled by the simulation.
        joint = transfer * np.linalg.solve(c[np.ix_(parents, parents)], c[i, parents]) if len(parents) else []
        edges += [Edge(names[j], t, None, float(w), None, None, "manual",
                       f"Own moves correlate {corr[i, j]:.2f} (2018-2022, both halves above {MIN_CORR}); "
                       f"similar business description in the last 10-K before {CUTOFF}")
                  for j, w in zip(parents, joint)]
    meta = {"universe": "50 US companies in ten groups of five", "cutoff": CUTOFF, "transfer": transfer,
            "rule": f"correlation of own moves > {MIN_CORR} in 2018-01..2020-06 and 2020-07..2022-12, and text rank "
                    f"<= {TEXT_RANK} in either direction",
            "sources": "Yahoo adjusted closes; SEC EDGAR 10-K and 8-K item 2.02",
            "groups": {t: GROUP[t] for t in names}}
    graph = DependencyGraph(nodes, edges, meta)
    save_graph(graph, paths.graph_dir() / "report50")
    return graph


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("fetch", "build"))
    if parser.parse_args().step == "fetch":
        fetch()
    else:
        g = build()
        print(len(g.companies()), "companies,", sum(e.parent != "sp500" for e in g.edges), "edges, transfer",
              round(g.meta["transfer"], 3), "spectral radius", round(g.spectral_radius(), 3))
