"""Pack the results and the sources of the strategy paper: ``python scripts/pack_strategy_study.py``.

Writes ``docs/report/strategy_tables.zip`` (every table, checksums of code, configs and raw inputs, versions of the
packages) and ``docs/report/strategy_latex.zip`` (the paper with its figures). Run it from the repository root after
``scripts/run_strategy_study.sh`` and the figures.
"""

import hashlib
import importlib.metadata
import json
import platform
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim.analysis.strategies import market, report
from marketsim.graph.report50 import HALF, _correlation, history, raw_dir
from marketsim.graph.supply50 import MIN_REPORTS, available

RUNS, REPORT = Path("runs/strategies"), Path("docs/report")
STUDY = 1792  # runs of the study plan; the series added after the review are counted apart
TABLES = ("knowledge", "links", "stability", "rich_makers", "replication", "young", "commission")
ADDED = ("information", "response_information", "tempo", "response_tempo", "placebo", "response_placebo", "fees", "response_fees", "capital", "horizons", "long", "composition", "gaps_composition", "horizon", "opening")
CODE = ("src/marketsim/**/*.py", "cpp/**/*.[ch]pp", "cpp/CMakeLists.txt", "cpp/pyproject.toml", "configs/strategies/*.yaml",
        "data/graph/supply50/*", "data/graph/supply50b/*", "data/mapping/*", "docs/plans/strategies_protocol.md",
        "scripts/run_strategy_study.sh", "scripts/pack_strategy_study.py", "pyproject.toml")
PACKAGES = ("numpy", "pandas", "matplotlib", "pyyaml", "lob_core")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest() -> str:
    """One line per file, readable by ``sha256sum --check``."""
    files = {p for pattern in CODE for p in Path().glob(pattern) if p.is_file() and "build" not in p.parts}
    return "".join(f"{digest(p)}  {p}\n" for p in sorted(files))


def raw_inputs() -> pd.DataFrame:
    """Downloaded series behind both graphs: prices (Yahoo Finance) and dates of results (SEC EDGAR)."""
    rows = []
    for ticker in sorted({*market("supply50")[1].names, *market("supply50b")[1].names, "SPY"}):
        price, filed = (raw_dir() / kind / f"{ticker}.json" for kind in ("prices", "filings"))
        days = pd.to_datetime(json.loads(price.read_text())["chart"]["result"][0]["timestamp"], unit="s").strftime("%Y-%m-%d")
        rows.append({"ticker": ticker, "first_day": days[0], "last_day": days[-1], "days": len(days), "prices_sha256": digest(price),
                     "filings_sha256": digest(filed) if filed.exists() else ""})
    return pd.DataFrame(rows)


def candidates() -> pd.DataFrame:
    """What happened to every disclosed link when the two graphs were chosen. The annual report (10-K) is given by its SEC
    accession number (``scripts/fetch_report_ids.py``) and the checksum of the downloaded text."""
    links = pd.read_csv("data/mapping/supply50_links.csv")
    names = sorted({*links.customer, *links.supplier})
    listed = available(names)
    h = history(listed)
    dated = {t for t, n in zip(h.names, h.report[h.build].sum(axis=0)) if n >= MIN_REPORTS}
    at = {t: i for i, t in enumerate(h.names)}
    strength = np.minimum(_correlation(h, h.days < HALF), _correlation(h, h.build & (h.days >= HALF)))
    chosen = {n: {(r["customer"], r["supplier"]) for r in market(n)[0].meta["links"]} for n in ("supply50", "supply50b")}
    first = set(market("supply50")[1].names)
    rows = []
    for r in links.itertuples():
        pair, usable = (r.customer, r.supplier), {r.customer, r.supplier} <= dated
        status = ("graph of 50" if pair in chosen["supply50"] else "graph of 47" if pair in chosen["supply50b"]
                  else "no prices for the whole period" if not set(pair) <= set(listed)
                  else f"fewer than {MIN_REPORTS} dated results before 2023" if not usable
                  else "too weak for the first graph, shares a company with it" if set(pair) & first else "too weak")
        report = raw_dir() / "reports" / f"{r.supplier}.txt"
        rows.append({"customer": r.customer, "supplier": r.supplier, "share_pct": r.share_pct, "status": status,
                     "strength": round(float(strength[at[r.supplier], at[r.customer]]), 4) if set(pair) <= set(listed) else None,
                     "note": r.note, "report_sha256": digest(report)})
    passages = pd.read_csv("data/mapping/supply50_passages.csv")  # scripts/locate_links.py
    return (pd.DataFrame(rows).merge(pd.read_csv("data/mapping/supply50_reports.csv"), on="supplier", validate="many_to_one")
            .merge(passages, on=["customer", "supplier"], validate="one_to_one"))


def filing_times() -> pd.DataFrame:
    """Quarterly results since 2023: how many reached EDGAR before the opening, during trading and after the close."""
    elsewhere = pd.read_csv("data/mapping/results_filed_elsewhere.csv")
    rows = []
    for name in ("supply50", "supply50b"):
        h = market(name)[1]
        close = pd.to_datetime(h.days).tz_localize("America/New_York") + pd.Timedelta(hours=16)
        for j, ticker in enumerate(h.names):
            filed = [stamp for stamp, _ in json.loads((raw_dir() / "filings" / f"{ticker}.json").read_text())]
            filed += elsewhere.accepted[elsewhere.ticker == ticker].tolist()
            times = pd.DatetimeIndex(sorted(pd.Timestamp(s).tz_convert("America/New_York") for s in filed))
            row = {"graph": name, "ticker": ticker, "before_opening": 0, "during_trading": 0, "after_close": 0}
            for t in np.flatnonzero(h.report[:, j] & ~h.build):
                first = times[(times >= close[t - 1]) & (times < close[t])][0]  # the document that sets this reaction day
                minute = first.hour * 60 + first.minute
                row["after_close" if first.date() < close[t].date() else "before_opening" if minute < 570 else "during_trading"] += 1
            rows.append(row)
    return pd.DataFrame(rows)


def version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "not installed"


def tables() -> None:
    main = pd.concat([pd.read_csv(RUNS / f"main_{s}.csv") for s in (101, 102, 103)], ignore_index=True)
    gaps = pd.concat([pd.read_csv(RUNS / f"gaps_main_{s}.csv") for s in (101, 102, 103)], ignore_index=True)
    frames = {"main": main, **{n: pd.read_csv(RUNS / f"{n}.csv") for n in TABLES}}
    one = pd.read_csv(RUNS / "details_runs.csv")
    frames["details_runs"] = one[~one.cell.isin({c for f in frames.values() for c in f.cell})]
    if (runs := sum(map(len, frames.values()))) != STUDY:
        raise SystemExit(f"{runs} runs instead of {STUDY}")
    added = {n: pd.read_csv(RUNS / f"{n}.csv") for n in ("information", "tempo", "placebo", "fees", "capital", "horizons", "long", "composition")}
    summary = pd.concat([report(f).assign(table=n) for n, f in {**frames, **added}.items()], ignore_index=True)
    versions = "\n".join([f"python {platform.python_version()}", *(f"{n} {version(n)}" for n in PACKAGES)]) + "\n"
    sums = manifest()
    (RUNS / "inputs_final.sha256").write_text(sums, encoding="utf-8")
    with zipfile.ZipFile(REPORT / "strategy_tables.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write("data/mapping/supply50_links.csv", "graph_links.csv")
        z.write("data/mapping/supply50_sic.csv", "sic.csv")
        z.writestr("inputs.sha256", sums)
        z.writestr("raw_inputs.csv", raw_inputs().to_csv(index=False))
        z.writestr("graph_candidates.csv", candidates().to_csv(index=False))
        z.writestr("filing_times.csv", filing_times().to_csv(index=False))
        z.writestr("versions.txt", versions)
        z.writestr("main.csv", main.to_csv(index=False))
        z.writestr("gaps_main.csv", gaps.to_csv(index=False))
        z.writestr("summary.csv", summary[["table", "cell", "quantity", "mean", "low", "high", "positive", "windows"]].to_csv(index=False))
        for n in ("calibration", "report_day_test", "report_day_industry", *TABLES, *(f"gaps_{n}" for n in TABLES), *ADDED):
            z.write(RUNS / f"{n}.csv", f"{n}.csv")
        for f in sorted(RUNS.glob("details_*.csv")):
            z.write(f, f.name)
    more = len(pd.read_csv(RUNS / "details_transfer.csv")) + len(pd.read_csv(RUNS / "horizon.csv", usecols=["cell", "seed"]).drop_duplicates())
    print(f"{runs} runs of the study, {sum(map(len, added.values())) + more} added after the review")


def paper() -> None:
    figures = sorted(set(re.findall(r"\{(strategy_[a-z_]+\.pdf)\}", (REPORT / "interim_report.tex").read_text(encoding="utf-8"))))
    with zipfile.ZipFile(REPORT / "strategy_latex.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in ("interim_report.tex", "references.bib", "build.sh"):
            z.write(REPORT / f, f"report/{f}")
        for f in figures:
            z.write(Path("docs/figures") / f, f"figures/{f}")
    print(len(figures), "figures")


if __name__ == "__main__":
    tables()
    paper()
    for name in ("strategy_tables", "strategy_latex"):
        with zipfile.ZipFile(REPORT / f"{name}.zip") as z:
            print(name, len(z.namelist()), "files", "damaged" if z.testzip() else "ok")
