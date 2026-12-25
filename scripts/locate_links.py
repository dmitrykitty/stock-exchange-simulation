"""Where every annual report names the customer: ``python scripts/locate_links.py``.

Writes ``data/mapping/supply50_passages.csv``: for each of the 140 links the last item heading of the 10-K before the passage
(financial statements printed at the end come under 15 or 16) and a short passage from the customer's name to the share. ``found`` says whether the share of sales stands next to the name (``share``) or only the word "customer"
(``name``: the share was computed from amounts, comes from a table without the name, or is not given). Run it from the repository root.
"""

import re

import pandas as pd

from marketsim.graph.report50 import raw_dir

NAMES = {
    "WMT": r"Wal\W{0,3}[Mm]art|WALMART", "HD": "Home Depot", "F": r"Ford\b", "AMZN": "Amazon", "AAPL": "Apple", "STLA": "Stellantis|FCA|Chrysler",
    "GM": r"General Motors|GM\b", "VZ": "Verizon", "TGT": "Target", "T": "AT&T", "LOW": r"Lowe\W?s", "BA": "Boeing", "RTX": "Raytheon|RTX|Pratt",
    "AMAT": "Applied Materials", "TSM": "TSMC|Taiwan Semiconductor", "TMUS": "T.Mobile", "LRCX": r"Lam\b", "TM": "Toyota", "THO": "Thor|THOR",
    "PCAR": "PACCAR|Paccar", "MU": "Micron", "LMT": "Lockheed", "INTC": r"Intel\b", "GE": r"General Electric|GE\b", "DE": "Deere", "CVS": "CVS",
    "CMCSA": "Comcast", "UAL": "United Airlines", "PEP": "Pepsi", "MSFT": "Microsoft", "META": r"Meta\b|Facebook", "MCD": "McDonald",
    "DAL": "Delta", "CSCO": "Cisco", "CMI": "Cummins",
}
NEAR = 600  # characters between the name and the share


def locate(text: str, customer: str, share: float) -> dict:
    names = [m.start() for m in re.finditer(NAMES[customer], text)]
    shares = [m.start() for m in re.finditer(r"(?<![\d.,$])\d{1,2}(?:\.\d+)?(?=\s*(?:%|percent))", text)
              if abs(float(re.match(r"[\d.]+", text[m.start():])[0]) - share) <= 0.5]
    pairs = [(abs(s - n), n) for s in shares for n in names if abs(s - n) < NEAR]
    about = [n for n in names if "customer" in text[max(0, n - 200):n + 200].lower()]
    limit = [n for n in about if re.search(r"less than 10\s*%", text[max(0, n - 200):n + 200])]
    at = min(pairs)[1] if pairs else (limit or about or names)[0]
    end = max([at] + [s for s in shares if pairs and abs(s - at) == min(pairs)[0]])
    start = min([at] + [s for s in shares if pairs and abs(s - at) == min(pairs)[0]])
    items = re.findall(r"\n\s*(?i:item)\s*(\d+[ABC]?)\b", text[:at])
    words = " ".join(text[max(0, start - 60):end + 110].split()).split(" ")[1:-1]
    return {"item": items[-1] if items else "", "found": "share" if pairs else "name", "passage": " ".join(words)}


def main() -> None:
    links = pd.read_csv("data/mapping/supply50_links.csv")
    texts = {s: (raw_dir() / "reports" / f"{s}.txt").read_text(encoding="utf-8") for s in set(links.supplier)}
    rows = [{"customer": r.customer, "supplier": r.supplier, **locate(texts[r.supplier], r.customer, r.share_pct)} for r in links.itertuples()]
    out = pd.DataFrame(rows)
    out.to_csv("data/mapping/supply50_passages.csv", index=False)
    print(out.found.value_counts().to_dict(), out["item"].value_counts().to_dict())


if __name__ == "__main__":
    main()
