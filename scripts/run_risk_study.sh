#!/usr/bin/env bash
# Resume complete K3 logs, then rebuild all summaries and figures for the risk chapters.
set -euo pipefail
cd "$(dirname "$0")/.."
export OPENBLAS_NUM_THREADS=1
root="${MARKETSIM_RUNS:-runs}/risk"
for study in stability ownership sensitivity robustness confirmation; do
    python -m marketsim.experiments.run "configs/risk/$study.yaml" --out "$root/$study" --workers "${WORKERS:-6}"
done
for analysis in risk confirmation portfolio_selection edge_check risk_figures; do
    python -m "marketsim.analysis.$analysis"
done
