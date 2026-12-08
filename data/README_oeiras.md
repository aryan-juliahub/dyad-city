# Oeiras data (`data/oeiras.json`)

Per-parish inputs for the municipality of Oeiras (INE code 1110), in the schema of
[`data/lisbon.json`](lisbon.json), for the regional model Lisbon + Sintra + Cascais + Oeiras + Amadora.
Every value is labelled **OFFICIAL** (a published figure used as is), **ESTIMATED** (derived or
assumed, with the method stated) or **derived** (computed from open geodata).

## Parishes

Oeiras has had five freguesias since the 2013 reform (Lei 11-A/2013). Oeiras did not take part in
the 2025 de-aggregation (Lei 25-A/2025): its two unions were still single bodies in 2025, and OSM
(December 2026) still maps five. The Censos 2021 geocodes are the INE DICOFRE codes below.

| id | INE | Population 2021 | Households 2021 | Area km² | z mean m | Jobs (est.) | E MWh/yr (est.) | Q m³/day (est.) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `alges_linda_a_velha_e_cruz_quebrada_dafundo` | 111012 | 47,936 | 21,100 | 7.18 | 49.4 | 14,913 | 136,949 | 8,786 |
| `barcarena` | 111002 | 14,451 | 5,792 | 9.02 | 109.2 | 9,461 | 65,759 | 2,649 |
| `carnaxide_e_queijas` | 111013 | 36,079 | 14,573 | 8.80 | 98.6 | 18,958 | 137,913 | 6,613 |
| `oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias` | 111014 | 58,094 | 25,746 | 13.52 | 43.4 | 21,939 | 186,700 | 10,648 |
| `porto_salvo` | 111009 | 15,098 | 5,815 | 7.33 | 101.3 | 18,443 | 109,185 | 2,767 |
| **Oeiras** | 1110 | **171,658** | **73,026** | 45.85 | | **83,714** | 636,506 | 31,463 |

The populations sum to the final INE Censos 2021 total for Oeiras (171,658). The 171,802 often
quoted is the provisional July 2021 figure. The households also sum to the INE municipal total.

## Sources and method

| Input | Status | Source / method |
|---|---|---|
| Population | OFFICIAL | INE Censos 2021, indicator [0011609](https://www.ine.pt/xurl/indx/0011609), per parish |
| Households | OFFICIAL | INE Censos 2021, private households, indicator [0012457](https://www.ine.pt/xurl/indx/0012457) |
| Boundaries, centroids, areas, adjacency | derived | OSM `admin_level=8` relations 6523766/7, 6523779/80/81 (Overpass, 2026-12-08). Areas on an equal-area (sinusoidal) projection; they agree with CAOP to about 0.5 %. Adjacency means more than 25 m of shared border, as for Lisbon |
| Elevation | derived | Copernicus GLO-90 DEM via the Open-Meteo elevation API, mean of 182–338 samples per parish on a ~200 m grid |
| Municipal electricity | OFFICIAL | [DGEG](https://www.dgeg.gov.pt/en/statistics/energy-statistics/electricity/consumption-by-municipality-and-activity-sector/) consumption by municipality and CAE, **2023 provisional** (the base year used for Lisbon): 650.4 GWh. 2025 provisional is 694.7 GWh |
| Electricity per parish | ESTIMATED | Rail traction (CAE 49, 13.9 GWh) stays at city level, as for Lisbon. Domestic (215.2 GWh) is split by households, public lighting (12.8 GWh) by area, and the other 408.5 GWh of non-domestic use by estimated jobs. This is a deliberate change from Lisbon's households/population/area split, which understates business districts. Each parish's `E_source` also gives the value Lisbon's method would give, for example Porto Salvo 57,917 MWh by Lisbon's method against 109,185 MWh here |
| Jobs, municipal | OFFICIAL | INE Censos 2021 indicator [0011703](https://www.ine.pt/xurl/indx/0011703): 32,129 residents work in Oeiras and 51,585 employed people come in from other municipalities, so 83,714 jobs by place of work. Out-commuters: 38,424. Oeiras is a net job importer (+13,161) |
| Jobs per parish | ESTIMATED ±30 % | Local workers per parish (at home or in their own parish, 18,506 in total) are OFFICIAL. The remaining 65,208 are split by 0.6 × an expert prior + 0.4 × an OSM workplace index, the same blend as Lisbon. The prior shares are Porto Salvo 0.32 (Taguspark, Lagoas Park), Oeiras/Paço de Arcos 0.24 (Quinta da Fonte, Oeiras Parque), Carnaxide 0.20, Algés 0.16 (Arquiparque/Miraflores) and Barcarena 0.08. The OSM index averages the shares of commercial, industrial and retail landuse area, non-residential building footprint and `office=*` features. The parks were placed in their parishes by OSM point-in-polygon. Taguspark reports between 8,000 and 19,000 workers, depending on the source and year |
| Commuting by parish | OFFICIAL | 0011703 by parish of residence: employed at home, in the same parish, in another Oeiras parish and in another municipality, plus destination municipalities (`parishes[].commuting`) |
| Water | ESTIMATED from OFFICIAL | INE/ERSAR water distributed per inhabitant, Oeiras 2023: 66.9 m³/yr (183.3 L/day; 59.5 m³ in 2022), × 2021 population. Lisbon used ERSAR 2016 per-capita use (281 L/day) |
| Reservoirs | mixed | `res_alto_santa_catarina`: the 7,500 m³ capacity is OFFICIAL (SIMAS, Linda-a-Velha, replaced a 3,500 m³ tank in 2023). Its site is an ESTIMATE: an OSM water tower on the Linda-a-Velha high ground. `res_paco_de_arcos` and `res_taguspark` are OSM covered reservoirs or tanks with no operator, `z_base` from the DEM. `res_alto_carnaxide` is a placeholder at 160 m. Total storage is 1 day of mean demand (the Decreto Regulamentar 23/95 sizing rule), less Santa Catarina's 7,500 m³, split by zone demand. All four have positive pressure in the generator's pre-solve: 35–64 m at mean demand, 34–64 m at 1.65× |
| Bulk source | ESTIMATED | EPAL supplies SIMAS Oeiras e Amadora in bulk (EPAL supply area, DL 190/81; the "CREL" water main was finished in 2001). The entry point is placed at four OSM covered reservoirs on the A9/CREL corridor in Barcarena (operator not verified). Head 200 m, as for Lisbon |
| Substations | OFFICIAL sites | E-REDES 60/10 kV substations from OSM, with E-REDES refs: Miraflores 1110S5270000 (Algés), Figueirinha 1110S5117100 (Oeiras), Barcarena 1110S5900200 and Leião 1110S5810700 (both in Barcarena by geometry). `se_carnaxide` is an unnamed OSM `power=substation` with no voltage tag, kept as ESTIMATED. Transmission comes from REN Trajouce 220/60 kV in Cascais (not modelled) |
| Rooftop PV | ESTIMATED | DGEG 2023 self-consumption in Oeiras was 12.06 GWh (2.85 GWh of it domestic), converted at Lisbon's ratio of 17 MWp per 16.9 GWh: 12.1 MWp in all (range 8–18). The domestic part is split by households and the rest by jobs. No municipal UPAC capacity is published |
| Waste | OFFICIAL rate | INE urban waste collected per inhabitant, Oeiras 2021: 454 kg/yr (1.244 kg/day; 459 in 2025). The plant is Tratolixo (Trajouce, Cascais). `capacity_kg_s` is ESTIMATED as Oeiras's share only (2.55 × mean generation, Lisbon's Valorsul ratio). Use one shared plant in the regional model |
| Rail | OFFICIAL / ESTIMATED | Linha de Cascais stations by parish (OSM): Oeiras, Santo Amaro, Paço de Arcos and Caxias in the Oeiras union; Cruz Quebrada and Algés in the Algés union. Ridership is the whole line: 37.59 M passengers in 2024 (CP, via RTP), about 103,000 a day. There is no metro in Oeiras |
| Climate | normals | PVGIS 5.3 at 38.71 N, −9.27 E: monthly horizontal irradiation and temperature (2010–2020) and an optimal-tilt yield of 1,626 kWh/kWp |

## Schema additions (on top of `data/lisbon.json`)

- `city`: `name`, `ine_code`, `area_km2`, `pv_range_Wp`, `E_total_MWh`, `E_traction_MWh`,
  `E_parishes_MWh`, `E_by_sector_MWh`, `water_L_per_capita_day`, `jobs_total`, `resident_employed`.
- `parishes[]`: `municipality`, `ine_code`, `population_source`, `E_source`, `Q_source`,
  `pv_source`, `z_min`, `z_max`, `f_out_regional`, `commuting`, `rail_stations`.
  - `f_out` follows Lisbon's convention for a standalone Oeiras: sum(`f_out` × residents) =
    jobs − in-commuters.
  - `f_out_regional` is the employed residents with a known workplace divided by the population,
    unscaled. Use it when the region is wired together.
- `power`: `substations[].lat/lon/provenance`, `transmission_supply`.
- `water`: `operator`.
- `mobility`: `out_commuters_other_municipalities`, `in_commuters_by_municipality`, `roads_note`,
  `metro_lines[].mode/stations/source` (the Linha de Cascais is listed as a `rail` line), and
  `gateways[].outflow_daily`.
- `waste.plant.provenance`, and a top-level `climate` block.
- `boundary_links[]`: `{from, to, to_name, to_municipality, kind, shared_border_m,
  infrastructure, commuters_out_daily, commuters_in_daily, geometry_source, flow_source}`.
  `commuters_out_daily` runs Oeiras → neighbour and `commuters_in_daily` runs neighbour → Oeiras.
  Persons are employed commuters, one way per day.

## Boundary links

Adjacency comes from the geometry: shared borders between the OSM polygons of Oeiras and of the
Lisbon (24), Amadora (6), Sintra and Cascais parishes.

| From | To | Municipality | Shared border m |
|---|---|---|---:|
| Algés… | `belem` | Lisboa | 3,052 |
| Carnaxide e Queijas | `benfica` | Lisboa | 1,005 |
| Carnaxide e Queijas | `alfragide`, `venteira` | Amadora | 1,792 / 4,934 |
| Barcarena | `venteira` | Amadora | 431 |
| Barcarena | `queluz_e_belas`, `massama_e_monte_abraao`, `cacem_e_sao_marcos` | Sintra | 2,101 / 2,348 / 2,090 |
| Porto Salvo | `rio_de_mouro` | Sintra | 1,017 |
| Porto Salvo | `sao_domingos_de_rana` | Cascais | 5,760 |
| Oeiras… | `carcavelos_e_parede`, `sao_domingos_de_rana` | Cascais | 4,424 / 698 |

Oeiras does not border Ajuda in OSM. The A5 is added as a `corridor` link from Algés… to
`campolide` (Lisbon): it crosses Monsanto and ends where Lisbon's `gw_a5_cascais` arrives.

How the flows are built:

- The parish → municipality flows and the municipal totals are OFFICIAL (INE 2021).
- Inflows are split across Oeiras destination parishes by their estimated share of non-local jobs.
- Flows to and from Lisbon are assigned to the three Lisbon links by an ESTIMATED split for each
  parish, because no INE table gives flows by mode and corridor. The split covers rail/Marginal
  via Belém, the A5 and the CRIL via Benfica.
- Other municipalities' flows go onto that parish's own links by border length. A parish with no
  border to the municipality uses all of the municipality's links.
- Per municipality, the flows sum to the INE figures.

| Municipality | Oeiras → | → Oeiras |
|---|---:|---:|
| Lisboa | 24,569 | 10,475 |
| Sintra | 3,170 | 12,059 |
| Cascais | 3,840 | 8,583 |
| Amadora | 2,580 | 4,610 |

**Sintra ids.** Census data exist only for the 2013 units, so links use those (`queluz_e_belas`).
OSM already maps the 2025 split (Queluz, Belas), so the link carries `to_osm_2025: "queluz"`. Agree
on one convention with the Sintra dataset.

**Gateways (unmodelled municipalities).**

| Gateway | Host | In | Out | Covers |
|---|---|---:|---:|---|
| `gw_a9_crel_norte` | Barcarena | 9,660 | 2,742 | Odivelas, Loures, Vila Franca de Xira, Mafra and the rest of the country |
| `gw_south_bank` | Algés… | 6,198 | 1,523 | The Setúbal peninsula. In the regional model these trips cross Lisbon |

## Caveats

- Electricity by parish depends directly on the jobs estimate. Porto Salvo carries a large
  non-domestic load per resident by design.
- Water per capita for Oeiras and Amadora was identical in 2022 (59.5 m³). SIMAS may report the
  joint system split by population, so the per-parish figures are approximate.
- Reservoir sites other than Santa Catarina's capacity, the bulk entry point, the source head and
  the Carnaxide substation are estimates, as stated in each `provenance`.
- The Lisbon corridor split and the gateway host parishes are judgement calls.
- Base years are mixed: Censos 2021 for population, jobs, commuting and waste, DGEG 2023 for
  electricity, INE/ERSAR 2023 for water.

## Reproducing

Raw downloads (gitignored) are in `assets/raw/oeiras/`. They comprise the INE JSON API responses,
the DGEG `dgeg-eca-2023/2024/2025.xlsx` workbooks, the Overpass dumps (parishes of the five
municipalities, workplaces, infrastructure, named places), the Open-Meteo samples and the PVGIS
responses. The scripts in `data/oeiras_tools/` turn them into the outputs below. Run them from the
repo root, in order:

```sh
python3 data/oeiras_tools/pivot.py assets/raw/oeiras/dgeg-eca-2023.xlsx assets/raw/oeiras/dgeg_eca_2023_oeiras.json Oeiras
python3 data/oeiras_tools/geo.py assets/raw/oeiras assets          # geojson, centroids, adjacency, boundary links
python3 data/oeiras_tools/elev.py assets/oeiras_parishes.geojson assets/raw/oeiras/elevation_samples_openmeteo.json assets/oeiras_parish_elevation.json
python3 data/oeiras_tools/workidx.py assets/raw/oeiras/workplaces_overpass.json assets/oeiras_parishes.geojson assets/raw/oeiras/osm_workplace_index.json
python3 data/oeiras_tools/locate.py assets/raw/oeiras/infra_overpass.json assets/oeiras_parishes.geojson assets/raw/oeiras/infra_located.json
python3 data/oeiras_tools/build_oeiras.py                          # writes data/oeiras.json
python3 data/oeiras_tools/presolve_check.py data/oeiras.json       # water pre-solve, same equations as generate_lisbon.jl
```

`shapely` and `numpy` are needed.

## Attribution

The boundaries and infrastructure locations are © OpenStreetMap contributors, ODbL 1.0, so
`assets/oeiras_parishes.geojson`, `oeiras_parish_centroids.json` and `oeiras_parish_adjacency.json`
are ODbL. The statistics come from INE, DGEG and ERSAR. Elevation is Copernicus GLO-90 via
Open-Meteo, and the climate data are PVGIS © European Union.
