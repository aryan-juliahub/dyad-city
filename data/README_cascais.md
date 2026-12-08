# Cascais data (`data/cascais.json`)

Per-parish inputs for the municipality of Cascais, in the schema of
[`lisbon.json`](lisbon.json), for the Lisbon + Sintra + Cascais (+ Oeiras, Amadora)
model. Cascais has had four freguesias since the 2013 reform. The 2025 law that
restored merged parishes (Lei 25-A/2025) did not split any of them. The unions of
Carcavelos e Parede and Cascais e Estoril were still operating in 2026.

| id | Parish | Population 2021 | Households 2021 | Area km² | z mean m |
|---|---|---:|---:|---:|---:|
| `alcabideche` | Alcabideche | 44,165 | 16,615 | 39.77 | 132.0 |
| `carcavelos_e_parede` | Carcavelos e Parede | 46,529 | 19,976 | 8.10 | 38.5 |
| `cascais_e_estoril` | Cascais e Estoril | 64,192 | 27,127 | 29.18 | 49.9 |
| `sao_domingos_de_rana` | São Domingos de Rana | 59,238 | 22,766 | 20.36 | 95.4 |
| **Cascais** | | **214,124** | **86,484** | **97.41** | |

The populations and households sum exactly to INE's municipal totals.

## Rebuild

```sh
python3 -I scripts/maps/build_cascais.py --elevation   # geodata + elevation -> assets/cascais_*.json
python3 -I scripts/assemble_cascais.py                 # -> data/cascais.json
```

Both scripts read raw downloads from `assets/raw/cascais/`, which is not committed
(see [Raw downloads](#raw-downloads)). `assemble_cascais.py` also runs Lisbon's
water pre-solve on the result. At mean demand the lowest pressure head is
34.2 m (São Domingos de Rana), and at 1.65 × demand it is 32.6 m. Both are above
`h_min` = 20 m.

## Fields and provenance

Every parish carries a `provenance` map (field → `official` / `derived` /
`estimated`, plus its source), next to Lisbon's `z_source` and `jobs_source`.

| Input | Status | Source / method |
|---|---|---|
| Population, households | ✔️ official | INE Censos 2021, indicators 0011609 and 0011766 (2013 parishes) |
| Boundaries, area, centroids, adjacency | ✔️ derived | OSM admin_level 8 relations (DGT CAOP 2022 import). Area in EPSG:3763. Adjacency means a shared border longer than 25 m, as for Lisbon |
| Elevation `z` | ✔️ derived | Copernicus GLO-90 via the Open-Meteo elevation API, unweighted mean over a 400 m grid (603 points) |
| Municipal electricity | ✔️ official | DGEG consumption by municipality and CAE, **2025 (provisional)**: 743,538 MWh. The 2023 figure is 694,232 MWh and 2024 is 703,021 MWh. The script read Lisbon's 2023 total from the same files and got exactly 3,059 GWh |
| Electricity per parish | ⚠️ estimated | Lisbon's method. CAE 98 (domestic, 362.7 GWh) is split by households and every other sector by population. CAE 49 land transport (13.1 GWh, includes rail traction) stays at municipal level as `city.E_traction_MWh` |
| Water per parish | ⚠️ estimated | 2017 consumption per resident by parish (Águas de Cascais billed volumes / INE population, *Matriz da Água de Cascais* 2019, Quadro 10): Alcabideche 68, Cascais e Estoril 115, São Domingos de Rana 57, Carcavelos e Parede 71 m³/(hab·yr). Multiplied by 2021 population. Includes non-domestic use. Total 46,755 m³/day |
| Jobs per parish | ⚠️ estimated ±25 % | Total 73,390 = 51,703 residents working in Cascais (official) + 21,686 employed in-commuters. Per parish: residents who work in their own parish, at home or with no fixed place (official), plus inter-parish flows and in-commuters spread by an OSM workplace index |
| `resident_employed`, `employed_out_of_municipality` | ✔️ official | INE Censos 2021, 0011702 |
| Commuter flows by destination | ✔️ official (outbound) / ⚠️ estimated (routing, inbound split) | 0011702 gives employed residents by destination municipality and parish of residence. 0011704 gives the main mode by destination |
| Linha de Cascais | ✔️ derived | OSM railway geometry and stations: 5 stations in Cascais e Estoril, 2 in Carcavelos e Parede. The line runs through Oeiras e S. Julião da Barra… and Algés… into Belém, Alcântara, Estrela and Misericórdia (Cais do Sodré) |
| Rail ridership | ⚠️ partial | 20,682 trips/day = 2 × Cascais residents whose main commuting mode is train. Excludes visitors and inbound and non-commute trips, so it is not comparable with Lisbon's Metro ridership |
| Substations | ✔️ official sites | 6 E-REDES 60/10 kV substations from OSM operator tags: Estoril, Birre, Cascais, Alcoitão, Abóboda, Parede. REN Trajouce 220/60 kV is in `power.transmission`. MV is 10 kV, as in Lisbon |
| Rooftop PV | ⚠️ estimated | 22.2 MWp. DGEG 2025 self-consumption is 34.1 GWh. The 11.9 GWh in CAE 37 (wastewater, likely biogas at the ETAR da Guia) is removed, and the rest is converted at Lisbon's ratio of about 1 MWp per GWh/yr. Split by households. No municipal UPAC capacity series was found |
| Reservoirs | ⚠️ estimated | Two sites from OSM. Alcoitão (covered reservoirs, ground 150 m) serves Alcabideche and Cascais e Estoril. Its `z_base` of 165 m adds 15 m to stand in for Águas de Cascais's 24 pumping stations. Cardosas (water works, ground 128 m) serves São Domingos de Rana and Carcavelos e Parede. Capacity is served demand × 2.83 days (Lisbon's storage ratio). Águas de Cascais runs 21 reservoirs but does not publish their volumes |
| Water source | ⚠️ estimated | EPAL bulk supply from Vila Fria (Porto Salvo), entering at Bairro da Mina (São Domingos de Rana), with an estimated 200 m head. EPAL supplied 82–91 % of system input in 2013–2017. Own sources are listed in `water.local_sources` but not modelled |
| Waste | ✔️ official | INE 0012769: 142,355 t collected in 2021 → 1.821 kg/capita/day (2024: 146,676 t) |
| Waste plant | ⚠️ estimated capacity | Tratolixo Ecoparque de Trajouce (São Domingos de Rana, OSM site). Capacity 14.9 kg/s = 2021 collected tonnage of Cascais + Oeiras + Sintra + Mafra. No nameplate figure is published |
| Climate | ✔️ derived | PVGIS 5.3 at 38.715 N, 9.40 W. MRcalc 2010–2020 gives monthly T2m and irradiation (GHI 1,814 kWh/m²·yr). PVcalc gives an optimal-tilt yield of 1,664 kWh/kWp. `T_mean`, `T_amp` and `day_T_peak` come from an annual sinusoid fit |
| `hvac_share`, battery sizing, feeder and road/metro constants | model parameters | Copied from Lisbon |

## Schema additions (relative to `lisbon.json`)

- **parishes[]**: `municipality`, `ine_code`, `employed_out_of_municipality`,
  `employed_abroad`, `provenance` (object).
- **city**: `E_traction_MWh`.
- **power**: `substations[].lat/lon/osm`, `transmission` (list), `provenance`.
- **water**: `operator`, `local_sources`, `system_facts`.
- **mobility**: `metro_lines[].kind` and `ridership_source`; `gateways[]` gain
  `outflow_daily` and `municipalities` and drop `vehicles_per_day` (no counts
  found); `census_2021` (summary object).
- **waste.plant**: `host`, `lat`, `lon`, `osm`, `provenance`.
- **boundary_links** (new, top level): a list of
  `{from, to, to_municipality, kind: "adjacent"|"corridor", ...}`.
  - `adjacent`: links found from geometry, with `shared_border_m`.
  - `corridor`: also has `mode`, `name`, `via` (parish ids along the route) and
    `terminus`.
  - Either kind may carry `commuters_daily: {outbound: {municipality: n},
    inbound: {...}, basis}` (employed persons per working day, one way) and a
    `flow_source`.
- **climate** (new, top level): see above.

## Boundary links and commuting

Cascais borders Sintra and Oeiras only. The links below come from geometry.
Cascais does **not** border Algueirão-Mem Martins or São João das Lampas e
Terrugem.

| From | To | Municipality | Shared border |
|---|---|---|---:|
| alcabideche | sintra | Sintra | 10.6 km |
| alcabideche | colares | Sintra | 5.0 km |
| sao_domingos_de_rana | rio_de_mouro | Sintra | 5.9 km |
| sao_domingos_de_rana | sintra | Sintra | 0.7 km |
| sao_domingos_de_rana | porto_salvo | Oeiras | 5.7 km |
| sao_domingos_de_rana | oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias | Oeiras | 0.7 km |
| carcavelos_e_parede | oeiras_e_sao_juliao_da_barra_paco_de_arcos_e_caxias | Oeiras | 4.4 km |

Sintra ids use the 2013 parishes, which are the ones Censos 2021 reports.
`sintra` stands for the União de Sintra (Santa Maria e São Miguel, São Martinho e
São Pedro de Penaferrim). OSM already shows the 2025 split of São João das Lampas
and Terrugem; this data merges the two back into `sao_joao_das_lampas_e_terrugem`.

Employed Cascais residents by workplace (Censos 2021): 90,065 in total.

- **Working in Cascais (51,703):** 20,297 in their own parish, 18,232 in another
  Cascais parish, 8,319 at home and 4,855 with no fixed place.
- **Working elsewhere:** 36,745 in another municipality and 1,617 abroad.

Of those working in another municipality, 18,589 work in Lisboa, 8,583 in Oeiras,
4,622 in Sintra and 1,382 in Amadora.

Employed in-commuters: 2,689 from Lisboa, 3,840 from Oeiras, 8,673 from Sintra and
1,133 from Amadora. The remaining AML municipalities send 4,129 more.

Routing onto the links:

- **Rail (official):** commuters whose main mode is train go on the Linha de
  Cascais corridor (carcavelos_e_parede → Oeiras → Lisboa/Misericórdia). That is
  5,028 to Lisboa and 430 to Oeiras.
- **Road (assignment estimated):** all other modes are assigned to roads.
  - A5 corridor (sao_domingos_de_rana → porto_salvo → … → campolide): Lisboa,
    Amadora, and Oeiras trips from Alcabideche, Cascais e Estoril and São Domingos
    de Rana.
  - Adjacent Carcavelos e Parede–Oeiras link: Oeiras trips from Carcavelos e
    Parede.
  - Alcabideche–Sintra link: Sintra trips from Alcabideche and Cascais e Estoril.
  - São Domingos de Rana–Rio de Mouro link: Sintra trips from São Domingos de
    Rana and Carcavelos e Parede.

  The EN6 Marginal's share of Lisbon trips is not separated from the A5.
- **Inbound (estimated):** INE publishes no mode or route for in-commuters, so
  they are split in the same proportions as the outbound flows to their
  municipality.

The flows on the links add up to the official totals in both directions.

`gateways` keep only the unmodelled municipalities: the Setúbal peninsula,
northern AML and the rest of Portugal.

**Double counting with Lisbon.** Lisbon's `gw_a5_cascais` (61,557 persons/day)
and its other gateways already contain Cascais residents. When the models are
merged, subtract the Cascais → Lisboa link flows from Lisbon's gateways.

## Caveats and gaps

- **Mixed years.** The data mixes years: census 2021, electricity 2025, water
  per-capita 2017 and waste 2021. Lisbon uses DGEG 2023, so for a same-year merge
  use Cascais 2023 (694,232 MWh, recorded in `meta`).
- **Electricity split.** Splitting by population and households flattens real
  differences. Cascais e Estoril (hotels, the casino, retail) is probably
  understated, and the residential parishes overstated.
- **Alcabideche elevation.** The mean of 132 m includes uninhabited Serra de
  Sintra slopes, up to 397 m. Most residents live at about 100–130 m. The
  reservoir `z_base` was set with that in mind.
- **Reservoirs.** The real network has 21 reservoirs and 58 metering zones. Two
  reservoirs is a strong aggregation, and their volumes are not published.
- **Jobs.** The OSM workplace index counts features, not employees. Jobs carry
  ±25 % uncertainty, as Lisbon's do.
- **PV.** The 22 MWp estimate has the same uncertainty as Lisbon's: about −30 %
  to +50 %. Detached houses in Cascais probably carry more PV per household than
  a split by households gives.
- **Climate.** PVGIS T2m is reanalysis (ERA5), while Lisbon's temperatures are
  station normals (IGP 1981–2010). The fitted `T_mean` of 16.4 °C is about 1 K
  below Lisbon's and partly reflects that difference in method.
- **Waste plant capacity.** The capacity is the system's annual intake, not a
  published nameplate figure.
- **Rail ridership.** Full Linha de Cascais ridership (CP) was not found in a
  citable form.

## Raw downloads

These files live in `assets/raw/cascais/` and are not committed.

| File | URL |
|---|---|
| `parishes_overpass.json`, `pois_overpass.json`, `roads_overpass.json`, `corridors_overpass.json`, `substations_overpass.json`, `water_waste_overpass.json` | Overpass API (overpass-api.de / maps.mail.ru mirror) |
| `ine_*.json`, `inflow/*.json`, `waste/ine_*.json` | `https://www.ine.pt/ine/json_indicador/pindica.jsp?op=2&varcd=<code>&Dim1=S7A2021&...` (codes as in the file names) |
| `dgeg/dgeg-eca-{2023,2024,2025}.xlsx` | https://www.dgeg.gov.pt/en/statistics/energy-statistics/electricity/consumption-by-municipality-and-activity-sector/. `cascais_*.json` and `lisboa_*.json` are rows pulled from each file's pivot cache |
| `water/matriz_da_agua_2019.pdf` | https://www.cascais.pt/sites/default/files/anexos/gerais/new/2019_ambiente_matriz_da_agua_relatorio.pdf |
| `climate/pvgis_*.json` | https://re.jrc.ec.europa.eu/api/v5_3/ (PVcalc, MRcalc) |
| `elevation_samples.json`, `osm_workplace_index.json` | written by `build_cascais.py` |
