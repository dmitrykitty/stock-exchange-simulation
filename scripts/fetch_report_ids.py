"""SEC accession numbers of the annual reports behind the graph: ``python scripts/fetch_report_ids.py``.

Writes ``data/mapping/supply50_reports.csv``: for every supplier the last 10-K filed before the cutoff, the same rule as
in ``marketsim.graph.report50``. Run it from the repository root.
"""

import json
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from marketsim.graph.report50 import CUTOFF, _get

COLUMNS = ("form", "filingDate", "reportDate", "accessionNumber", "primaryDocument")


def annual_report(ticker: str, cik: int) -> dict:
    base = "https://data.sec.gov/submissions/"
    top = json.loads(_get(f"{base}CIK{cik:010d}.json"))["filings"]
    tables = [top["recent"], *(json.loads(_get(base + f["name"])) for f in top["files"] if f["filingTo"] >= "2021" and f["filingFrom"] < CUTOFF)]
    rows = [dict(zip(COLUMNS, row)) for t in tables for row in zip(*(t[c] for c in COLUMNS))]
    last = max((r for r in rows if r["form"] == "10-K" and r["filingDate"] < CUTOFF), key=lambda r: r["filingDate"])
    return {"supplier": ticker, "cik": cik, "accession_number": last["accessionNumber"], "filed": last["filingDate"],
            "fiscal_year_ended": last["reportDate"], "document": last["primaryDocument"]}


def main() -> None:
    suppliers = sorted(set(pd.read_csv("data/mapping/supply50_links.csv").supplier))
    table = json.loads(_get("https://www.sec.gov/files/company_tickers.json"))
    cik = {row["ticker"]: row["cik_str"] for row in table.values()}
    print("not listed by the SEC any more:", [t for t in suppliers if t not in cik])
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda t: annual_report(t, cik[t]), [t for t in suppliers if t in cik]))
    pd.DataFrame(rows).to_csv("data/mapping/supply50_reports.csv", index=False)
    print(len(rows), "reports")


if __name__ == "__main__":
    main()
