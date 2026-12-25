#!/usr/bin/env bash
# Run from the repository with the project environment active.
set -euo pipefail
cd "$(dirname "$0")/.."
export OPENBLAS_NUM_THREADS=1
python -m marketsim.experiments.run configs/firm50/cascade50.yaml \
  --out "${MARKETSIM_RUNS:-runs}/firm50/cascade50" --workers "${WORKERS:-6}"
python -m marketsim.analysis.firm50
python -m marketsim.analysis.firm_figures
cp docs/report/firm50_tables.zip docs/report/result_tables.zip
docs/report/build.sh
cp docs/report/interim_report.pdf docs/report/firm50.pdf
(cd docs && python - <<'PY'
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

with ZipFile("report/firm50_latex.zip", "w", ZIP_DEFLATED) as z:
    for pattern in ("report/interim_report.tex", "report/firm_*.tex", "report/references.bib",
                    "report/build.sh", "report/README.md", "figures/firm_*.pdf"):
        for path in sorted(Path(".").glob(pattern)):
            z.write(path)
PY
)
