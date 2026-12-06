#!/usr/bin/env sh
# Rebuild every map and diagram in assets/ from assets/raw/ (Overpass JSON + Inter font).
# map_results also needs results/parish_summary.csv and results/monday_hourly.csv,
# which scripts/make_figures.jl writes. Run from anywhere.
set -e
cd "$(dirname "$0")"
for s in build_data map_parishes map_metro map_graph hero architecture map_results; do
  python3 -I "$s.py"
done
