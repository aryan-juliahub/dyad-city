# Sintra data (`data/sintra.json`)

Sintra's 11 freguesias (2013 reform), in the same schema as `data/lisbon.json`, plus
the extra blocks described under "Schema additions". Built by `scripts/assemble_sintra.py`
from the geodata made by `scripts/maps/build_sintra_data.py`, `sintra_elevation.py` and
`sintra_workplaces.py`. Raw downloads go in `assets/raw/sintra/`, which is not committed.

Sanity checks enforced by the script: the parish populations sum to INE's municipal 385,606,
households to 153,222 and employed residents to 177,102. Parish areas sum to 319.22 km².
The water pre-solve (same equations as `generate_lisbon.jl`) gives a minimum pressure head
of 45 m at mean demand and 41 m at ×1.65 peak.

## Sources

| Field | Status | Source / method |
|---|---|---|
| Parish list, population, households, employed residents | ✔️ official | INE Censos 2021, API indicators 0011609, 0012457, 0011640 |
| Boundaries, centroids, area, adjacency | ✔️ derived | OSM admin_level 8 (Overpass, 2026-12-08). OSM still maps Queluz/Belas, São João das Lampas/Terrugem and Almargem/Pêro Pinheiro/Montelavar separately, so they are dissolved into the 2013 unions. Adjacency means a shared border over 25 m |
| Elevation `z` | ✔️ derived | Copernicus GLO-90 via the Open-Meteo elevation API, mean over a 300 m grid (24–927 points per parish) |
| Electricity `E_annual_MWh` | ✔️ official per parish | E-REDES open data `3-consumos-faturados-por-municipio-ultimos-10-anos`, billed kWh per parish in 2023 (low voltage plus MV/HV), scaled ×1.0378 to the DGEG 2023 (provisional) municipal total of 1,025.4 GWh, with traction (0.12 GWh) left out. Lisbon's parish values were estimates, so this is better than Lisbon |
| Rooftop PV `P_peak_Wp` | ✔️ official | E-REDES `8-total-upac-mensal`, self-consumption units cumulative to Dec 2023: 24.73 MW in 3,832 units. Oct 2026: 55.63 MW. Includes medium-voltage UPAC, which are not all on roofs |
| Water `Q_daily_m3` | ⚠️ estimated split | SMAS Sintra Relatório e Contas 2024: 22.30 Mm³ billed (158 L per inhabitant per day, all uses), split by population. 27.15 Mm³ bought from EPAL, 18 % non-revenue water |
| Reservoirs | ⚠️ estimated | SMAS runs 51 reservoirs holding 145,370 m³ in total. They are aggregated into 4 zones with capacity split by demand. Floor levels are the zone's DEM elevation plus 40–60 m. No per-reservoir data was found |
| Water source | ⚠️ estimated head | EPAL (Castelo do Bode) delivery at Alto de Carenque. Head 340 m and location are assumptions |
| Jobs | ⚠️ estimated ±30 % | Total 106,261 = INE polarisation index 0.60 (0011668) × 177,102 employed residents. A secondary source quoting INE gives 105,485. Split per parish as 0.5 × OSM workplace index (POIs + industrial/commercial hectares) + 0.5 × share of resident employed |
| Commuting | ⚠️ official totals, estimated direction | INE 0011675 gives two-way "interactions" (workers + students) per municipality pair, e.g. Sintra–Lisboa 60,207. Direction comes from a gravity split using the official exit (28.38 %) and entry (8.26 %) rates (0011655/0011654). Workers are taken as 90 % of in-commuters (assumed); the out-commuter worker share (0.909) follows from that. `f_out` is scaled ×1.0095 after assembly so that jobs − Σ f_out × residents equals the 27,922 worker in-commuters in `commuting_od` (the per-pair roundings summed 738 short of 0.9 × all in-commuters) |
| Rail (`metro_lines`) | ✔️ derived | CP Linha de Sintra stations from OSM route relations, each assigned to a parish by polygon. Ridership not found (`null`) |
| Substations | ✔️ official | 11 E-REDES 60/10 kV substations, with code, installed MVA and 2025 winter load, from `capacidade-rececao-rnd` and `carga-na-subestacao`. Coordinates from OSM `ref` tags. No REN substation lies inside Sintra; 60 kV comes from Alto Mira (Amadora) and Trajouce (Cascais) |
| Waste | ✔️ official rate | INE 0012765: 491 kg per inhabitant in 2021 (1.345 kg/day). Plant: Tratolixo Trajouce MBT, 300 kt/yr mechanical line (2024), shared with Cascais, Oeiras and Mafra |
| Climate | ✔️ normals | IPMA 1981–2010. Cabo da Roca: 15.6 °C annual, 18.5 °C in July, 538 mm. Lisboa Geofísico: 17.4 °C, 23.1 °C, 766 mm. PVGIS 5.3 (SARAH3) yields: Cacém 1,591, Sintra 1,613, Lisboa 1,576 kWh/kWp |

## Schema additions

Everything `generate_lisbon.jl` reads is present under the same key names. The extra keys are:

- **Per parish:** `ine_dicofre`, `E_source`, `E_low_voltage_share`, `Q_source`, `P_peak_source`.
- **`meta.provenance`:** each field labelled official, derived or estimated.
- **`city`:** `jobs_total`, `employed_residents`, the DGEG totals and `electricity_by_sector_kWh_dgeg_2023`.
- **`power`:** each substation also carries `lat`, `lon`, `eredes_code`, `installed_MVA`, `winter_load_MVA_2025`, `fed_from_60kV` and `provenance`; there is also an `upstream_60kV_supply_points` list.
- **`mobility.gateways[]`:** `outflow_daily` (Sintra to the municipality) alongside `inflow_daily`. `vehicles_per_day` is `null` because no corridor counts were found. The gateways are Mafra, Loures, Odivelas and one aggregate for all other municipalities.
- **`mobility`:** `commuting_od` (per municipality: `out_employed`, `in_employed`, `out_all`, `in_all`, `interactions_official`), `out_commuters_external` and `commuting_rates_2021`.
- **`mobility.metro_lines[]`:** the CP Linha de Sintra (main line and Meleças branch), with `stations` and `operator`.
- **`boundary_links[]`** (top level): links to parishes in the modelled neighbours Amadora, Oeiras, Cascais and Lisboa, with the fields:
  - `from` (Sintra parish id), `to` (the other municipality's parish id), `to_municipality`
  - `kind`: `adjacent` (shared border, with `shared_border_m`) or `corridor`
  - `mode`, `out_daily` and `in_daily` (workers per day), and `flow_source`
  - For an adjacent municipality, its worker flow is spread across its border links in proportion to resident employed on the Sintra side.
  - Sintra–Lisboa (52,244 out, 2,476 in) sits on one corridor link, `queluz_e_belas` → Lisbon's `benfica`, with `via` listing the Amadora parishes it crosses. A rail link from `queluz_e_belas` to `mina_de_agua` stands for the Linha de Sintra path and carries no flow of its own.
- **`water`:** `operator`, the billed and system-input volumes, and `non_revenue_water_2024`.
- **`waste`:** `tonnes_2021_est`, plus a `provenance` entry on the plant.
- **`climate`** (top-level block).

## Caveats

- `zone` is a descriptive grouping (Linha de Sintra nascente/centro, Serra e Vila, Rural
  norte), not an official CMS unit.
- `pressure_zone` names the four aggregated SMAS zones. They do not follow EPAL's
  baixa/média/alta/superior bands, which `generate_lisbon.jl assemble` would apply to Lisbon only.
- The Rio de Mouro, Sintra and São João das Lampas e Terrugem electricity figures include large
  medium-voltage industrial loads (Abrunheira, Mem Martins, Pêro Pinheiro and Terrugem industrial
  areas), so their per-capita values are high. That is real, not an error.
- The years are mixed: Censos 2021, electricity 2023, UPAC Dec 2023, water 2024, waste 2021.
- The commuting direction split and the 90 % worker share are model estimates. INE publishes
  only two-way totals through its API.
- `hvac_share`, battery sizing, feeder and pipe resistances, and `road_k`/`metro_k` reuse the
  Lisbon assumptions.
