#!/usr/bin/env bash
# Use the versioned K2 graph for simulation, historical diagnostics and plotting.
set -euo pipefail
cd "$(dirname "$0")/.."
export OPENBLAS_NUM_THREADS=1
python -m marketsim.experiments.run configs/market50/cascade50.yaml \
  --out "${MARKETSIM_RUNS:-runs}/market50/cascade50" --workers "${WORKERS:-6}"
python -m marketsim.analysis.market50
python -c 'from marketsim.analysis.edge_check import compare; from marketsim.analysis.market50 import OUT; compare(OUT, variants=("pilot50_matched",))'
python -m marketsim.analysis.market50_figures
docs/report/build.sh
