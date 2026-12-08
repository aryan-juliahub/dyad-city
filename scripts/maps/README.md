# Map and diagram pipeline

Python scripts that draw the maps and diagrams in `assets/`. They are
optional tooling: the Julia library does not depend on them, and the
built images are committed.

| Script | Writes |
|---|---|
| `build_data.py` | `assets/lisbon_parishes.geojson`, `assets/parish_adjacency.json`, `assets/parish_centroids.json`, `assets/data/*.geojson` from the raw Overpass responses |
| `build_cascais.py` | `assets/cascais_parishes.geojson`, `assets/cascais_parish_{adjacency,centroids,elevation}.json`, `assets/cascais_boundary_adjacency.json`, `assets/cascais_rail_stations.json` from `assets/raw/cascais/` (see `data/README_cascais.md`) |
| `map_parishes.py` | `assets/lisbon_parishes.{png,svg}` |
| `map_metro.py` | `assets/lisbon_metro.{png,svg}` |
| `map_graph.py` | `assets/lisbon_parish_graph.{png,svg}` |
| `hero.py` | `assets/lisbon_hero.{png,svg}`, `assets/lisbon_hero@2x.png` |
| `architecture.py` | `assets/architecture.{png,svg}` |
| `map_results.py` | `assets/results/lisbon_choropleths.png`, `assets/results/lisbon_day.gif` (needs `results/parish_summary.csv` and `results/monday_hourly.csv` from `scripts/make_figures.jl`) |

## Setup

Python 3.10 or newer with:

```sh
python3 -m pip install --user geopandas shapely pyproj matplotlib pillow numpy
```

The scripts run under `python3 -I` (isolated mode) and add the user
site-packages directory themselves (`_env.py`).

## Inputs

- **Derived data** (committed): `assets/lisbon_parishes.geojson` and
  `assets/data/*.geojson`. Every script except `build_data.py` reads only
  these, so you can redraw the maps without the raw files.
- **Raw data** (not committed, `assets/raw/`, about 6 MB):
  - `assets/raw/osm/*.json`: run the `q_*.overpassql` queries against the
    Overpass API (https://overpass-api.de/api/interpreter) and save the
    responses as `parishes_overpass.json`, `metro_overpass.json`,
    `metro_stops_overpass.json` and `context_municipalities_overpass.json`.
  - `assets/raw/fonts/inter/`: the Inter font release
    (https://rsms.me/inter/), unzipped so that `extras/ttf/Inter-Regular.ttf`
    exists. Without it the figures fall back to DejaVu Sans.

## Rebuild

```sh
sh scripts/maps/build_all.sh          # everything
python3 -I scripts/maps/architecture.py   # one figure
```
