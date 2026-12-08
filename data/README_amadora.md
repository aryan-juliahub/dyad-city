# Amadora data (`data/amadora.json`)

Amadora is one of five municipalities in the regional model (Lisbon, Sintra, Cascais, Oeiras,
Amadora). This file covers its 6 freguesias, the parishes created by the 2013 reform and still
in place in CAOP 2022 and OSM:

| id | Freguesia | INE code | Population 2021 | Households 2021 | Area km² | Mean z (m) |
|---|---|---|---:|---:|---:|---:|
| `aguas_livres` | Águas Livres | 111513 | 37,607 | 16,689 | 2.211 | 132.1 |
| `alfragide` | Alfragide | 111512 | 16,837 | 6,639 | 2.510 | 123.6 |
| `encosta_do_sol` | Encosta do Sol | 111514 | 27,093 | 11,247 | 2.799 | 98.4 |
| `falagueira_venda_nova` | Falagueira-Venda Nova | 111515 | 20,788 | 9,377 | 2.856 | 107.0 |
| `mina_de_agua` | Mina de Água | 111516 | 42,961 | 17,429 | 8.092 | 194.5 |
| `venteira` | Venteira | 111517 | 26,168 | 12,158 | 5.305 | 151.1 |
| **Amadora** | | 1115 | **171,454** | **73,539** | **23.77** | |

Population and households add up exactly to the INE municipal totals.

## Schema

The schema is the one used in `data/lisbon.json`: `meta`, `city`, `parishes`, `edges`, `power`,
`water`, `mobility` and `waste`. Every field that `scripts/generate_lisbon.jl` reads is present.
The additions are listed below. The generator does not read any of them.

- `parishes[]`: `municipality`, `ine_code`, `E_source`, `Q_source`, `pv_source`,
  `f_out_external` (official share of residents who work in another municipality), and
  `commuting_2021` (INE place-of-work breakdown, including `to_municipality`).
- `city`: `name`, `ine_code`, `area_km2`, `E_traction_MWh`, `jobs_total`.
- `boundary_links[]`: links to parishes in other modelled municipalities.
  `{from, to, to_municipality, kind: "adjacent" | "metro", shared_border_m, osm_parishes,
  corridors, persons_out_daily, persons_in_daily, flow_source, geometry_source}`.
  `persons_out_daily` counts Amadora residents leaving through the link to work.
  `persons_in_daily` counts workers coming in through it.
- `power.substations[]`: `lat`, `lon`, `osm`, `provenance`.
- `water.reservoirs[]`: `provenance`. `water.sources[]` has one EPAL bulk entry.
- `mobility`: `out_of_municipality_commuters`, `in_commuters_by_municipality`, `rail_lines`
  (Linha de Sintra), `remote_flows` (Cascais), `gateways[].outflow_daily`, and
  `metro_lines[].stations` and `continues_to`.
- `climate`: PVGIS monthly irradiance and temperature at the Amadora centroid.
- `meta.official_vs_estimated` is not a separate block. Each value carries its own
  `*_source` or `provenance` string, starting with OFFICIAL or ESTIMATED. `meta.alternatives`
  lists the other years that are available.

## Official vs estimated

| Input | Status | Source / method |
|---|---|---|
| Population, households | ✔️ official | INE Censos 2021, indicators 0011609 and 0011538 (INE JSON API) |
| Boundaries, area, centroids, adjacency | ✔️ derived | OSM `admin_level=8` relations 6519341–6519346 (CAOP 2022 import), Overpass 2026-12-08. Geodesic areas. A link is drawn wherever the boundaries share a line |
| Elevation | ✔️ derived | Copernicus GLO-90 via the Open-Meteo elevation API, 55–205 points per parish on a ~200 m grid |
| Municipal electricity | ✔️ official | DGEG, consumption by consumer type 2023 (provisional): 500.47 GWh, of which 36.89 GWh is traction and stays at municipal level. 2023 is the year `data/lisbon.json` uses. 2024 (503.6 GWh) and 2025 provisional (527.3 GWh) are in `meta.alternatives` |
| Electricity **per parish** | ⚠️ estimated | Lisbon's method, which reproduces `data/lisbon.json` to within 0.2 GWh per parish. Domestic is split by households. Non-domestic, state buildings and industry are split by population. Agriculture and public lighting are split by area. Amadora's 105 GWh of industry (Alfragide, Venda Nova) is spread by population, so the split is rougher than Lisbon's |
| Rooftop PV | ✔️ official total, ⚠️ split | DGEG installed capacity by municipality: decentralised solar PV in Amadora was 7.589 MW in 2023 (9.875 MW in 2024, 11.27 MW in 2025). Split by households |
| Water | ⚠️ estimated | INE/ERSAR indicator 0009600, water distributed per inhabitant, Amadora 2021: 60.4 m³/yr (165.5 L/day), multiplied by population. The value is identical for Oeiras in 2021 and 2022, so it is a combined SIMAS figure. It counts water *distributed*, while `data/lisbon.json` uses *billed* water (ERSAR 2016, 281 L/day). Total 28,371 m³/day |
| Reservoirs, EPAL entry point | ⚠️ estimated | No SIMAS reservoir data was found. There are two zone reservoirs. The high one (Serra da Mira, z_base 225 m) serves Mina de Água and Venteira. The low one (z_base 165 m) serves the other four. Storage uses Lisbon's 2.83 days of demand. The EPAL source head is set to 260 m. Lisbon's pre-solve, repeated on this file, gives mean-demand heads of 34–73 m (h_min is 20 m) and positive outflow from both reservoirs |
| Waste | ✔️ official | INE indicator 0009612, municipal waste collected in Amadora in 2021: 70,269 t, which is **1.123 kg/person/day**. Amadora is a Valorsul municipality, the same plant as Lisbon. 2022–2024 values are in `meta.alternatives` |
| Commuting totals | ✔️ official | INE Censos 2021, indicator 0011702 (employed residents by place of work), by parish of residence and municipality of work. 74,320 employed residents: 4,205 work at home, 8,275 in their own parish, 12,447 in another Amadora parish and 43,921 in another municipality (28,913 of them in Lisbon). 5,472 have no place of work classified. 26,119 workers come in from other municipalities: 8,062 from Sintra, 4,754 from Lisbon, 2,580 from Oeiras, 2,182 from Odivelas, 1,462 from Loures and 1,382 from Cascais |
| Jobs per parish | ⚠️ estimated ±35 % | The municipal total is 51,046 (24,927 residents working in Amadora plus 26,119 in-commuters). It is split by the residents who work at home or in their own parish. No OSM workplace index was built because Overpass was overloaded. This understates business parks, Alfragide especially |
| Boundary-link flows | ⚠️ estimated split of official totals | Each parish's INE flow to Lisbon, Sintra or Oeiras goes over its own links to that municipality, split by shared border. Parishes without such a border use the main corridor: Linha de Sintra/IC19 for Sintra, IC16 to Carnaxide for Oeiras, and half Linha de Sintra, half Metro Azul for Lisbon. Parishes on Metro Azul send half of their Lisbon flow by Metro. Inflows are assigned to destination parishes by jobs share |
| Substations | ⚠️ sites from OSM | Four substations mapped in OSM (`power.substations[].osm`). Their voltage and rating are unknown, and they were not checked against E-REDES or REN. The CP traction substation is left out |
| Climate | ✔️ model data | PVGIS 5.3, 2010–2020. The model still uses the single `LisbonClimate` |

## Boundary links (geometry)

All of these come from shared OSM boundaries. Lengths are in metres.

| Amadora | Neighbour | Municipality | Border |
|---|---|---|---:|
| aguas_livres | benfica | Lisboa | 1,263 |
| alfragide | benfica | Lisboa | 2,293 |
| encosta_do_sol | benfica | Lisboa | 870 |
| encosta_do_sol | carnide | Lisboa | 197 |
| falagueira_venda_nova | benfica | Lisboa | 906 |
| alfragide | carnaxide_e_queijas | Oeiras | 1,880 |
| venteira | carnaxide_e_queijas | Oeiras | 4,922 |
| venteira | barcarena | Oeiras | 435 |
| mina_de_agua | casal_de_cambra | Sintra | 2,127 |
| mina_de_agua | queluz_e_belas | Sintra | 4,720 (Belas 3,469 + Queluz 1,251) |
| venteira | queluz_e_belas | Sintra | 4,622 |
| encosta_do_sol | pontinha_e_famoes | Odivelas (gateway) | 3,853 |
| mina_de_agua | pontinha_e_famoes | Odivelas (gateway) | 1,422 |

Amadora has no border with São Domingos de Benfica or with Massamá e Monte Abraão.

**Queluz e Belas.** Since the 2025 restoration of freguesias, OSM maps Queluz (111133) and
Belas (111130) as separate parishes. The links use the 2013 union id `queluz_e_belas`, because
the Censos 2021 data is published for that union. `osm_parishes` records which present-day
parish each piece of border belongs to.

**Metro.** Metro Azul runs Reboleira → Amadora Este, both in `falagueira_venda_nova` by
point-in-polygon, then Alfornelos in `encosta_do_sol`, then Pontinha in Lisbon's `carnide`.
`data/lisbon.json` drops stations outside Lisbon and starts the Azul line at `carnide`. Amadora
adds `metro_lines[0].parish_sequence = [falagueira_venda_nova, encosta_do_sol]` and a `metro`
boundary link from encosta_do_sol to carnide.

**Linha de Sintra.** The line calls at Amadora (venteira), Reboleira (falagueira_venda_nova)
and Santa Cruz-Damaia (aguas_livres), then continues to Benfica in Lisbon and Queluz-Belas in
Sintra.

**Gateways.** `gw_odivelas` and `gw_loures` enter at encosta_do_sol. `gw_other_municipalities`
(5,697 in, 2,919 out) enters at falagueira_venda_nova. The entry parishes are estimated.
Cascais is modelled but does not border Amadora, so its flows (1,382 in, 1,133 out) are listed
under `mobility.remote_flows`.

## Overlap with `data/lisbon.json`

Lisbon's gateway `gw_ic19_sintra` (51,554 people/day into Benfica) already contains the
Amadora→Lisbon commuters. In the regional model, the Amadora→Lisbon flows in
`boundary_links` (28,913 in total) must be taken out of that gateway, or they are counted
twice.

## Rebuilding

The raw downloads are in `assets/raw/amadora/`, which is gitignored: INE JSON, DGEG xlsx files,
the OSM Overpass dump, Open-Meteo samples, PVGIS output and Nominatim results. The Python
helpers used to build this file are kept next to them in `assets/raw/amadora/_build/`:
`geo.py` and `adj.py` (geometry), `elev.py`, `ine.py`, `pivot.py` (decodes the DGEG pivot
cache), `assemble.py` and `presolve.py`. They are not committed, because `scripts/` was out of
scope for this change. Commands:

```sh
python3 assets/raw/amadora/_build/adj.py assets/raw/amadora/osm_polygons_derived.json assets
python3 assets/raw/amadora/_build/assemble.py .
python3 assets/raw/amadora/_build/presolve.py data/amadora.json
```

## Gaps

- No SIMAS data on reservoirs, delivery points or billed volume per municipality.
- No E-REDES substation ratings or service areas.
- Jobs per parish rest on a census proxy. An OSM workplace index (as used for Lisbon) is still
  to do.
- Commuter counts cover workers only. Students (also in INE 0011702) are left out. There are
  no traffic counts (`vehicles_per_day` is null).
- No Metro station ridership for the Amadora stations.

## Credits

INE (Censos 2021, environment statistics), DGEG, ERSAR/INE, © OpenStreetMap contributors
(ODbL 1.0; derived geodata stays under ODbL), Copernicus GLO-90 via Open-Meteo, PVGIS © European
Commission JRC.
