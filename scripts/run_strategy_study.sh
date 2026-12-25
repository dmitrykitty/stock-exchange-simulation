#!/usr/bin/env bash
# All simulations of the strategy study after the calibration (docs/plans/strategies_protocol.md). Finished tables are skipped.
set -euo pipefail
cd "$(dirname "$0")/.."
out=${OUT:-runs/strategies} workers=${WORKERS:-10}
study() { # cells file, seeds, first seed, output
  if [ -e "$out/$4.done" ]; then return; fi
  python -m marketsim.analysis.strategies "configs/strategies/$1.yaml" "$out/$4.csv" --seeds "$2" --first-seed "$3" --workers "$workers" > "$out/$4.log"
  touch "$out/$4.done"
}
for seed in 101 102 103; do study main 1 "$seed" "main_$seed"; done
study knowledge 3 101 knowledge
study links 3 101 links
study stability 3 101 stability
study replication 3 101 replication
study commission 3 101 commission
study young 3 101 young
study rich_makers 3 101 rich_makers
if [ ! -e "$out/details.done" ]; then
  cat configs/strategies/{main,knowledge,links,replication,young}.yaml > "$out/known_cells.yaml"
  python -m marketsim.analysis.strategy_details "$out/known_cells.yaml" "$out/details" --knowledge --workers "$workers"
  python -m marketsim.analysis.strategy_details configs/strategies/details.yaml "$out/details" --workers "$workers" > "$out/details.log"
  python -m marketsim.analysis.strategy_details configs/strategies/holders.yaml "$out/details" --holders --workers "$workers"
  touch "$out/details.done"
fi
# Added after the review: name of the part, name of its table
check() {
  if [ -e "$out/$2.done" ]; then return; fi
  python -m marketsim.analysis.strategy_checks "$1" "$out/$2.csv" --workers "$workers" > "$out/$2.log"
  touch "$out/$2.done"
}
check opening opening
check information information
check tempo tempo
check placebo placebo
check fees fees
check capital capital
check transfer details_transfer
check horizons horizons
check long long
check wealth details_wealth
# Added on 2026-12-25
study composition 3 101 composition
check horizon horizon
