# Attribution and licences for dyad-city assets

## Data

| Asset | Source | Licence / required credit |
|---|---|---|
| Parish (freguesia) boundaries: `lisbon_parishes.geojson`, `data/lisbon_parishes_full.geojson`, `data/lisbon_municipality.geojson` | OpenStreetMap, `boundary=administrative` relations: `admin_level=8` (the 24 freguesias, relations 6384111–6427498) and `admin_level=7` (Lisboa, relation 5400890). Fetched via the Overpass API on 2026-12-06 (OSM base timestamp 2026-12-06T00:01Z). Raw response (not committed): `assets/raw/osm/parishes_overpass.json` | © OpenStreetMap contributors, **ODbL 1.0** (https://www.openstreetmap.org/copyright). Derived databases must stay under ODbL. Images need the credit "© OpenStreetMap contributors". |
| Metro lines and stations: `data/lisbon_metro_lines.geojson`, `data/lisbon_metro_stations.geojson` | OpenStreetMap `route=subway` relations 370761 (Amarela), 371021 (Azul), 371080 (Verde), 371084 (Vermelha), plus their stop nodes. Overpass, 2026-12-06. Raw (not committed): `assets/raw/osm/metro_overpass.json`, `metro_stops_overpass.json` | © OpenStreetMap contributors, ODbL 1.0 |
| Neighbouring municipalities (map background): `data/context_municipalities.geojson` | OpenStreetMap `admin_level=7` relations around Lisbon. Raw (not committed): `assets/raw/osm/context_municipalities_overpass.json` | © OpenStreetMap contributors, ODbL 1.0 |
| `parish_adjacency.json`, `parish_centroids.json` | Computed by `scripts/maps/build_data.py` from the OSM boundaries above. Areas are planar, in ETRS89 / PT-TM06 (EPSG:3763). Two parishes are adjacent when they share more than 25 m of border | Derived from OSM: ODbL 1.0 |
| Sintra: `sintra_parishes.geojson`, `data/sintra_municipality.geojson`, `sintra_parish_adjacency.json`, `sintra_parish_centroids.json`, `sintra_boundary_adjacency.json`, `sintra_workplace_index.json`, `sintra_rail_stations.json` | OpenStreetMap admin_level 7/8 relations for Sintra and its neighbours, workplace POIs and landuse, CP Linha de Sintra route relations 1903811 / 8163120. Overpass, 2026-12-08. Built by `scripts/maps/build_sintra_data.py` and `sintra_workplaces.py`. Raw (not committed): `assets/raw/sintra/` | © OpenStreetMap contributors, ODbL 1.0 |
| `sintra_parish_elevation.json` | Copernicus GLO-90 DEM via the Open-Meteo elevation API (`scripts/maps/sintra_elevation.py`) | © DLR/ESA Copernicus DEM; Open-Meteo CC BY 4.0 |
| Cascais, Oeiras, Amadora: `<municipality>_parishes.geojson`, `_parish_adjacency.json`, `_parish_centroids.json`, `cascais_boundary_adjacency.json`, `cascais_rail_stations.json` | OpenStreetMap admin_level 7/8 relations, CP Linha de Cascais and Linha de Sintra geometry, E-REDES substation nodes (operator tags). Overpass, 2026-12-08. Built by `scripts/assemble_cascais.py`, `data/oeiras_tools/` and `data/amadora_tools/`. Raw (not committed): `assets/raw/` | © OpenStreetMap contributors, ODbL 1.0 |
| `cascais_parish_elevation.json`, `oeiras_parish_elevation.json` (and Amadora's `z` values) | Copernicus GLO-90 DEM via the Open-Meteo elevation API | © DLR/ESA Copernicus DEM; Open-Meteo CC BY 4.0 |

## Model parameters (`data/*.json`)

The per-parish numbers in `data/lisbon.json`, `sintra.json`, `cascais.json`, `oeiras.json` and
`amadora.json` come from these publishers. Each file's `meta` block and its
`data/README_<municipality>.md` give the table, year and method for every field.

| Publisher | What it gives the model | Credit |
|---|---|---|
| INE, Censos 2021 | Population, households, employed residents per parish; municipal waste per inhabitant; commuter matrix between municipalities (tables 0011675, 0011702-0011704); polarisation index | © INE, credit required |
| INE / DGEG / ADENE, ICESD 2020 (Inquérito ao Consumo de Energia no Setor Doméstico) | Housing-stock equipment shares, heater and heat-pump counts and ratings, space-heating fuel split used by `BuildingStock` | © INE / DGEG, credit required |
| INE, IMob 2017 (Inquérito à Mobilidade nas Áreas Metropolitanas) | Weekend-to-weekday ratio of work trips (0.36) | © INE, credit required |
| DGEG | Electricity by municipality and sector (2023), self-consumption (UPAC) totals | credit required |
| E-REDES open data | Billed electricity per parish (2023), self-consumption units per parish, primary-substation codes, capacities and loads | E-REDES open data terms, credit required |
| SMAS de Sintra | Billed water volume (2024) and reservoir counts | credit required |
| SIMAS Oeiras e Amadora | Water operator facts for Oeiras and Amadora | credit required |
| Águas de Cascais | Per-parish water use (*Matriz da Água de Cascais* 2019) | credit required |
| EPAL, ERSAR | Bulk supply, Lisbon per-capita water use and network facts | credit required |
| Tratolixo | The Trajouce plant and its mechanical line capacity (300 kt/yr, 2024) shared by Sintra, Cascais, Oeiras and Mafra | credit required |
| Valorsul | The São João da Talha plant that serves Lisbon and Amadora | credit required |
| Câmara Municipal de Lisboa | Lisbon waste tonnage (Higiene Urbana 2021), commuter corridor counts | credit required |
| IPMA / Instituto Geofísico; PVGIS (European Commission JRC) | Temperature normals; irradiance and PV yield | credit required; PVGIS © European Union |
| OpenStreetMap | Boundaries, adjacency, rail and Metro lines, stations, workplaces, substation sites | © OpenStreetMap contributors, ODbL 1.0 |

No Câmara Municipal de Lisboa (Lisboa Aberta) or DGT CAOP data was used. If you later swap in
the official CAOP boundaries, credit "© Direção-Geral do Território (CAOP)" under its licence.

Zone grouping: parishes are coloured by Lisbon's five Unidades de Intervenção Territorial
(UIT). That assignment was typed into `scripts/maps/build_data.py` and checked against nothing,
so verify it against CML documents before relying on it. It also differs from the zone
grouping in `data/lisbon.json` (used by the model and the result figures) for two parishes:
the maps put Santo António in Centro Histórico and Penha de França in Centro, `data/lisbon.json`
does the reverse.

## Figures

All maps and diagrams (`lisbon_parishes.*`, `lisbon_metro.*`, `lisbon_parish_graph.*`,
`lisbon_hero*`, `architecture.*`) were generated by the scripts in `scripts/maps/` for this project. The result figures in
`assets/results/` are drawn by `scripts/make_figures.jl` and `scripts/maps/map_results.py` from
the simulation output in `results/`.
The maps contain OSM-derived geometry, so they carry the OSM credit line.
The Metro line colours follow the operator's line identities (Metropolitano de Lisboa).
They are used only as colours. No logos are reproduced.

## Font

Text in every figure is set in **Inter** by Rasmus Andersson (https://rsms.me/inter/),
SIL Open Font License 1.1. The SVGs store the text as outlines and the PNGs are raster, so no
font file ships with the repository.

## Third-party images

See `docs_images/SOURCES.md`. These are JuliaHub Dyad documentation images, not openly licensed.

## Rebuilding

See `scripts/maps/README.md`.
