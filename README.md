<p align="center">
  <img src="assets/lisbon_hero@2x.png" alt="DyadCity: Lisbon's 24 parishes, Metro lines and parish graph" width="100%">
</p>

# DyadCity

**One acausal model of a city region.** DyadCity is a [Dyad](https://help.juliahub.com/dyad/stable/)
component library that models the power, water, buildings, rooftop solar, commuting and
waste of Lisbon and its four western neighbours: Sintra, Cascais, Oeiras and Amadora.
Every one of the region's 50 freguesias (parishes) is a `Parish` component with five network
ports, home to 1,488,638 residents in all (INE Censos 2021). Feeders, water mains, roads, rail and
Metro links and collection routes join them into one component per municipality (`Lisbon`,
`Sintra`, `Cascais`, `Oeiras`, `Amadora`). `LisbonRegion` then joins those with 60 kV interties,
the census commuter matrix and shared waste plants. Parameters come from census, energy and
utility data. The region compiles to a single system of equations and simulates a January
week in under two minutes. 291 tests check conservation laws and hand-derived values.

<p align="center">
  <img src="assets/results/lisbon_day.gif" alt="A Monday in Lisbon: people present per resident and net electrical load per km², hour by hour" width="90%">
</p>

## What's modelled

| Subsystem | Components | Connector | Key data (Lisbon / whole region) |
|---|---|---|---|
| ⚡ **Power** | `PowerSubstation`, `PowerHVSubstation`, `PowerFeeder`, `PowerParishLoad`, `PowerDemandProfile`, `PowerTransmissionLine` | `Pin` (stdlib) | 2,875 / 5,731 GWh/yr (DGEG 2023, E-REDES per parish outside Lisbon); 6 / 32 primary substations; one REN supply point per municipality, 7 interties |
| 💧 **Water** | `WaterSource`, `WaterReservoir`, `WaterMain`, `WaterParishDemand` | `WaterPort` (ours) | 153,367 / 321,058 m³/day (ERSAR, SMAS Sintra, Águas de Cascais, SIMAS); 5 / 17 zone reservoirs |
| 🏠 **Buildings** | `LisbonClimate`, `BuildingStock`, `ServicesStock` | `RealInput` (stdlib) | 242,143 / 628,414 households; 17.2 % with heat-pump air conditioning, electric heaters elsewhere (ICESD 2020); 874,205 jobs in air-conditioned offices and shops (20 m² per job); IPMA normals, PVGIS irradiance |
| ☀️ **Solar** | `RooftopPV`, `SolarBattery` | `RealInput` / `RealOutput` (stdlib) | 17 / 84 MWp of rooftop PV (DGEG, E-REDES self-consumption units); community batteries 2 Wh per Wp |
| 🚇 **Mobility** | `MobilityDistrict`, `MobilityRoad`, `MobilityMetroLink`, `MobilityGateway`, `MobilityCommuterFlow` | `MobilityPort` (ours) | 874,000 jobs in the region; Metro and CP lines; 20 census origin-destination pairs between the five (INE Censos 2021); weekend commuting 36 % of weekdays (IMob 2017) |
| 🗑️ **Waste** | `WasteGeneration`, `WasteCollectionRoute`, `WasteTreatmentPlant` | `WastePort` (ours) | 2,094 t/day; Lisbon and Amadora to Valorsul (84 t/h, 662 kt/yr), Sintra, Cascais and Oeiras to Tratolixo (Trajouce, 470 kt/yr), plus the plants' other municipalities as external inflow |
| 🏙️ **City and region** | `Parish` ×50, `Lisbon`, `Sintra`, `Cascais`, `Oeiras`, `Amadora`, `LisbonRegion` | all of the above | generated from [`data/*.json`](data/) by [`scripts/generate_region.jl`](scripts/generate_region.jl) |

Each subsystem has its own page with equations and tests: [docs/](docs/README.md).

## The city as a graph

| Parishes | Metro | Parish graph |
|:---:|:---:|:---:|
| <img src="assets/lisbon_parishes.png" alt="Lisbon's 24 parishes, coloured by zone"> | <img src="assets/lisbon_metro.png" alt="The four Lisbon Metro lines over the parishes"> | <img src="assets/lisbon_parish_graph.png" alt="Parish adjacency graph"> |
| 24 freguesias, 2012 boundaries | 4 lines → 20 `MobilityMetroLink`s | 54 adjacency edges |

Each node is a `Parish` component. Each edge is a 10 kV feeder, a water main and a
road. The Metro adds links along its four lines, and commuters enter at six gateway parishes.

## Architecture

<p align="center">
  <img src="assets/architecture.png" alt="DyadCity architecture: city, parishes, subsystems, connectors, libraries" width="100%">
</p>

`Parish` in Dyad. Here are its ports and a few of its subcomponents and relations, taken from
[`dyad/parish.dyad`](dyad/parish.dyad) (lines left out are marked `...`):

```dyad
component Parish
  "10 kV bus terminal"
  p = Pin()
  "Return terminal (common ground)"
  n = Pin()
  "Water network node of the parish"
  water = WaterPort()
  "Mobility network node of the parish"
  people = MobilityPort()
  "Waste collection point of the parish"
  waste = WastePort()
  "Outdoor air temperature (K)"
  T_amb = RealInput()
  "Global horizontal irradiance (W/m^2)"
  G = RealInput()
  ...
  stock = BuildingStock(households = households, T_in0 = T_in0)
  pv = RooftopPV(P_peak = P_peak)
  battery = SolarBattery(E_max = E_batt, P_charge_max = P_batt, P_discharge_max = P_batt)
  load = PowerParishLoad()
  ...
  district = MobilityDistrict(residents = residents, jobs = jobs, f_out = f_out, capacity = capacity, t_week = t_week)
  bins = WasteGeneration(population = population, kg_per_capita_day = kg_per_capita_day)
relations
  ...
  connect(water, tap.port, storage.port)
  connect(people, district.port)
  connect(waste, bins.port)
  connect(T_amb, stock.T_amb, pv.T_amb)
  connect(G, stock.G, pv.G)
  ...
  battery.P_surplus = P_pv - P_prosumer
  P_net = P_base + P_hvac - P_prosumer - battery.P_grid
  load.P = P_net
end
```

## Results

Every number below comes from a run made exactly as Dyad Studio's **Run Analysis** makes it
(artifacts in [`results/studio/`](results/studio/)), or from
[`scripts/run_lisbon.jl`](scripts/run_lisbon.jl) and [`scripts/run_region.jl`](scripts/run_region.jl),
which write [`results/`](results/).

| | Headline | Value |
|---|---|---|
| ⚡ | Region peak net demand: January week / July days / heatwave / cold snap | **1,072 / 937 / 1,089 / 1,333 MW** |
| ⚡ | Lisbon peak substation load, January (Thursday 20:15) / July (Tuesday 19:30) / heatwave (Friday 12:00) | **528 / 487 / 604 MW** |
| 🚇 | Commuters from the other four municipalities in Lisbon at weekday 13:00 | **123,981** (census 124,316 a day) |
| 🚇 | People present in the region at weekday 13:00 (1,488,638 residents) | **1,727,895** |
| ☀️ | Rooftop PV share of demand, region, July Tuesday and Wednesday (61 MW peak) | **3.4 %** |
| 💧 | Lowest pressure head over the week (Benfica; minimum is 20 m) | **29.9 m** |

Peaks are read every 15 minutes, as the `KPITable` artifact reads them. The solution between samples
agrees to within 1 MW: the Lisbon heatwave peak reaches 605 MW at Friday 11:57.

For scale, the source data put Lisbon's real peak at 500–650 MW. No published municipal figure exists.
E-REDES 2025 substation loads put Lisbon's summer peak at 1.03 × its winter peak and the other four at
0.66–0.82 ×. The model's air-conditioned offices and shops make Lisbon peak at midday in a heatwave
(1.14 × January) while the other four stay winter-peaking ([buildings.md](docs/subsystems/buildings.md)).

<img src="assets/results/region.png" alt="Peak net demand per municipality in four scenarios, and commuters in Lisbon at weekday 13:00 against the census">

**Per municipality** (peak net parish demand, MW, from `results/region_*_municipalities.csv`):

| Municipality | Parishes | Residents | January week | July days | Heatwave | Cold snap | Commuters in Lisbon at 13:00 (census) |
|---|---|---|---|---|---|---|---|
| Lisbon | 24 | 545,796 | 525 | 484 | 599 | 625 | |
| Sintra | 11 | 385,606 | 199 | 162 | 182 | 263 | 52,103 (52,244) |
| Cascais | 4 | 214,124 | 138 | 114 | 124 | 174 | 18,539 (18,589) |
| Oeiras | 5 | 171,658 | 120 | 104 | 116 | 151 | 24,504 (24,570) |
| Amadora | 6 | 171,454 | 91 | 74 | 84 | 121 | 28,835 (28,913) |
| **Region** | **50** | **1,488,638** | **1,072** | **937** | **1,089** | **1,333** | **123,981 (124,316)** |

The model holds 99.73 % of a day's commuters at 13:00, because the working-hours profile is
smooth. Every origin-destination pair, including the 16 not shown, is in
[`results/region_commuters_13h.csv`](results/region_commuters_13h.csv).

### Analyses in Dyad Studio

Open the repo folder in VS Code with Dyad Studio, run **Dyad: Compile**, then pick any
analysis in the Dyad tree and choose **Run Analysis**. The first run in a session takes 35–110 s
while Julia compiles; a re-run takes seconds. Every city analysis extends `CityAnalysis`
([`dyad/city_analysis.dyad`](dyad/city_analysis.dyad), implemented in
[`src/city_analysis.jl`](src/city_analysis.jl)). It finds the parishes, substations, reservoirs,
gateways, commuter flows and waste plants in the model by component type, so it works on any
model built from `Parish` components, a region included. Run Analysis shows a four-panel
overview. The other artifacts are:

| Artifact | What it holds |
|---|---|
| `KPITable` | Peaks with their time and place, energy totals, PV share, comfort degree-hours, lowest voltage and pressure head, crowding, commuters per origin and destination, waste, and the people, water, waste and energy conservation residuals |
| `MunicipalitySummary`, `ParishSummary` | One row per municipality (plus a total for a region) and per parish |
| `CityTimeseries` | City totals every 15 minutes |
| `PowerPlot`, `MobilityPlot`, `WaterPlot`, `WastePlot` | Demand stack, substation load (per municipality in a region, else the largest seven plus the rest) and indoor temperatures; crowding heatmap and commuters; reservoirs and the lowest-pressure parishes; waste held and processed |

| Analysis | Scenario | Peak load | Other result |
|---|---|---|---|
| `LisbonWinterWeek` | Mid-January week | 528 MW substations, Thu 20:15 | 867,333 people at 13:00; home heating peaks at 132 MW, services at 41 MW (Monday warm-up); lowest head 29.9 m (Benfica) |
| `LisbonSummerDay` | Mid-July Tuesday and Wednesday | 487 MW, Tue 19:30 | Rooftop PV peaks at 12.3 MW, 1.3 % of demand; cooling 151 MW in services, 15 MW in homes |
| `LisbonHeatwaveWeek` | July week, 8 K above normal | 604 MW, Fri 12:00 | Services cooling peaks at 249 MW, homes at 47 MW. Only 17 % of homes can cool: 826 degree-hours above 26 °C per household, homes without AC reach 34.2 °C |
| `LisbonColdSnapWeek` | January week, 6 K below normal | 630 MW, Thu 20:15 | Home heating peaks at 236 MW with no unmet heat; homes hold 18.0 °C; services warm-up 108 MW on Monday morning |
| `LisbonSubstationOutageWeek` | January week, Alto São João out (N-1) | 531 MW, Thu 20:15 | Avenida carries 120 MW; losses rise from 0.48 % to 0.79 %; lowest bus 9.55 kV (Beato) |
| `RegionWinterWeek` | Five municipalities, mid-January week | 1,077 MW substations, Thu 20:30 | 1.73 M people present at 13:00 (847,000 in Lisbon); home heating 340 MW; PV 1.0 % |
| `RegionSummerDay` | Five municipalities, mid-July Tuesday and Wednesday | 941 MW, Tue 19:45 | Rooftop PV peaks at 61 MW, 3.4 % of demand (Cascais 7.6 %); services cooling 232 MW |
| `RegionHeatwaveWeek` | Five municipalities, July week, 8 K above normal | 1,095 MW, Thu 11:45 | Services cooling peaks at 384 MW, homes at 118 MW; 788 degree-hours above 26 °C per household |
| `RegionColdSnapWeek` | Five municipalities, January week, 6 K below normal | 1,340 MW, Thu 20:30 | Home heating peaks at 610 MW with no unmet heat; lowest bus 9.34 kV (Parque das Nações) |
| `ParishPairTransient` | Arroios and Santa Maria Maior, one January Tuesday | | The smallest `CityAnalysis`, used by the tests |

The subsystem demos (`SmokeWaterTransient`, `PowerDemoThreeParishesTransient`,
`MobilityDemoCommuteTransient`, `BuildingsDemoJanuary`, ...) extend `FocusedTransient`, whose
solution plot shows only the variables named in its `plot_vars` parameter.

**Electricity, January week (Lisbon).** Base load and heating stack up to an evening peak of
about 528 MW every weekday. Home heating adds up to 132 MW, most of it at night, from the electric
heaters in the 83 % of homes without a heat pump; offices and shops only heat on Monday morning. Rooftop PV is a sliver below zero.

<img src="assets/results/winter_power.png" alt="City electricity demand over a January week: base, HVAC, PV and substation total">

**Solar, July.** 17 MWp of rooftop PV barely dents a 500 MW city: the duck curve is shallow.
The community batteries are full by noon, hold through the afternoon and discharge
into the evening peak.

<img src="assets/results/summer_solar.png" alt="Summer days: gross demand, net load, rooftop PV and battery state of charge">

**Commuting.** From 08:00 to 18:00 the business districts fill up: Santo António and Santa
Maria Maior hold almost 5× their residents, Avenidas Novas and Misericórdia 3–3.5×, and
Parque das Nações 2.3×. Residential Santa Clara and Penha de França drop to 84–90 %.

<img src="assets/results/commuting.png" alt="Heatmap of people present per resident by parish and hour, with the Avenidas Novas daily curve">

**Water.** Five zone reservoirs rise and fall by about 0.2 m a day. Benfica, the highest
parish (127 m mean elevation), has the lowest pressure head, and every parish stays above
the 20 m service minimum.

<img src="assets/results/water.png" alt="Reservoir levels over the January week and lowest pressure head per parish">

**Waste.** Bins fill through the day, peak at about 42 % of capacity, and are emptied by the
21:00–05:00 collection routes.

<img src="assets/results/waste.png" alt="Waste in street bins for four parishes over two days">

**Parish by parish.** All four maps are drawn from [`results/parish_summary.csv`](results/parish_summary.csv):

<img src="assets/results/lisbon_choropleths.png" alt="Four choropleth maps of Lisbon: midday crowding, peak demand density, PV share and lowest water pressure head">

## Quickstart

You need Julia 1.13 and the Dyad compiler, which comes with
[Dyad Studio](https://help.juliahub.com/dyad/stable/). Installing Dyad Studio also adds the
Dyad package registry that `DyadInterface` and the standard libraries come from. Run these
from the repo root:

```sh
# Point the compiler at a real Julia binary. It has to be a path, not `julia +1.13.2`,
# otherwise the CLI asks juliaup for a `dyad-3.5.0` channel.
export JULIA_EXECUTABLE="$(julia +1.13.2 -e 'print(joinpath(Sys.BINDIR, "julia"))')"

# Compile dyad/*.dyad into generated/
dyad compile .

# Run the 291 tests (about 5 min)
julia +1.13.2 --project=. -e 'using Pkg; Pkg.instantiate(); Pkg.test()'
```

Run an analysis by hand:

```julia
using DyadCity, DyadInterface
r = LisbonWinterWeek()                   # about 40 s the first time, then a few seconds
m = symbolic_container(r)
r.sol[m.city.avenidas_novas.district.N]  # people in Avenidas Novas, over time
```

**Regenerate the city and region components** after editing `data/*.json`:

```sh
julia +1.13.2 --project=. scripts/generate_region.jl data/lisbon.json data/sintra.json \
    data/cascais.json data/oeiras.json data/amadora.json   # dyad/<municipality>.dyad, dyad/lisbon_region.dyad
dyad compile .
```

`scripts/generate_lisbon.jl` regenerates `dyad/lisbon.dyad` alone (same output).
With `--coupled` it writes `dyad/lisbon_coupled.dyad` instead, the city an
agent-based simulation can drive (see [docs/coupling.md](docs/coupling.md)).

**Rebuild the results and figures:**

```sh
julia +1.13.2 --project=. scripts/run_lisbon.jl                      # results/*.csv (Lisbon)
julia +1.13.2 --project=. scripts/run_region.jl                      # results/region_*.csv
julia +1.13.2 --project=scripts -e 'using Pkg; Pkg.instantiate()'    # plotting environment
julia +1.13.2 --project=scripts scripts/make_figures.jl              # assets/results/*.png
python3 -I scripts/maps/map_results.py                               # choropleths and GIF
```

The maps and diagrams come from an optional Python pipeline (geopandas, matplotlib). See
[scripts/maps/README.md](scripts/maps/README.md). [CONTRIBUTING.md](CONTRIBUTING.md) has
the file layout, naming rules and the setup problems you are likely to hit.

There is no CI. The tests need the Dyad package registry, which a plain GitHub runner
doesn't have, so they run locally with the `Pkg.test()` command above.

## Built with Dyad

<table><tr>
<td width="30%" align="center"><a href="https://help.juliahub.com/dyad/stable/"><img src="assets/docs_images/dyad_logo_light.svg" alt="Dyad" width="200"></a></td>
<td><img src="assets/docs_images/dyad_studio_vscode_ui.png" alt="Dyad Studio in VS Code"></td>
</tr></table>

[Dyad](https://help.juliahub.com/dyad/stable/) is JuliaHub's language for acausal,
component-based modelling. You declare components with ports and equations, and the
compiler writes ModelingToolkit code that simulates them. DyadCity uses Dyad's
standard-library `ElectricalComponents`, `ThermalComponents` and `BlockComponents`, and
defines three connectors of its own: `WaterPort`, `MobilityPort` and `WastePort`.
The screenshot shows Dyad Studio, the VS Code extension. Dyad is free for educational and
personal use; commercial use needs a licence from JuliaHub.

## Data and limitations

**Inputs.** Official figures are used where they exist. Elsewhere the values are estimates,
and they are labelled as such in each data file, with a per-municipality write-up in
[`data/README_sintra.md`](data/README_sintra.md), [`README_cascais.md`](data/README_cascais.md),
[`README_oeiras.md`](data/README_oeiras.md) and [`README_amadora.md`](data/README_amadora.md):

| Input | Status | Source / method |
|---|---|---|
| Population, households per parish | ✔️ official | INE Censos 2021 (sums match the municipal totals) |
| Electricity per municipality | ✔️ official | DGEG 2023; Lisbon 3,059 GWh with 184 GWh of traction kept at city level |
| Electricity **per parish** | ✔️ official outside Lisbon, ⚠️ estimated in Lisbon | E-REDES billed consumption per parish 2023 (Sintra, Cascais, Oeiras, Amadora), scaled to DGEG. Lisbon: city sectors split by households, population and area, which understates the business districts |
| Housing stock: AC share, heaters, heat-pump ratings | ✔️ survey, national | INE/DGEG ICESD 2020. 17.2 % of homes have heat-pump AC; the rest heat with portable heaters (2.04 kW electric per home), 40.5 % of that heat electric. National, not Lisbon-specific |
| Services buildings: air-conditioned floor per job | ⚠️ estimated | 20 m² per job: ELPRE 2021 non-residential stock (234 M m²) per services job, 30 % air-conditioned. Annual HVAC is 6–9 % of DGEG 2023 non-domestic + state electricity per municipality. Checked against E-REDES 2025 summer/winter substation peaks ([buildings.md](docs/subsystems/buildings.md)) |
| Water **per parish** | ⚠️ estimated | Lisbon: ERSAR per-capita use × population. Sintra: SMAS billed 2024 × population share. Cascais: Águas de Cascais *Matriz da Água* per-parish rates. Oeiras, Amadora: SIMAS facts and INE per-capita use |
| Reservoir sizes and heights | ⚠️ estimated | Pressure bands and published storage totals split by zone demand. No per-reservoir volumes found |
| Substations | ✔️ sites outside Lisbon, ⚠️ estimated in Lisbon | E-REDES 60/10 kV substations from OSM operator tags and E-REDES open data (Sintra, Cascais, Oeiras, Amadora); 6 plausibly placed in Lisbon |
| Rooftop PV | ⚠️ estimated | E-REDES self-consumption units per parish outside Lisbon; about 17 MWp in Lisbon, inferred from DGEG |
| Jobs per parish | ⚠️ estimated ±25–30 % | INE polarisation index or census employment totals, split with an OSM workplace index |
| Commuters between the five | ✔️ official totals, ⚠️ estimated parish split | INE Censos 2021 origin-destination matrix (employed, one way). Origin parishes: per-parish census destinations in Oeiras and Amadora, out-commuters (Cascais) or employed residents (Sintra, Lisbon) elsewhere; destination parishes by jobs. Sintra's direction split is a gravity estimate from two-way interactions |
| Commuters from elsewhere | ⚠️ dated / estimated | Lisbon: CML corridor counts, c. 2016–2019. Others: INE in-commuter totals |
| Weekend commuting | ✔️ survey | INE IMob 2017: weekend work trips are 36 % of a weekday's |
| Waste | ✔️ official rates | CML Higiene Urbana 2021 (Lisbon), INE municipal waste per inhabitant (others); Valorsul capacity 3 × 28 t/h and 662 kt/yr design (EGF, Valorsul); Tratolixo intake INE 2021, capacity from its 2008 peak intake (PAPERSU 2020); bunker sizes estimated |
| Zone grouping | ⚠️ unverified | Lisbon's five zones were not checked against CML documents. The maps and `data/lisbon.json` disagree on Santo António and Penha de França |
| Climate | ✔️ normals | Instituto Geofísico 1981–2010 temperatures (Cascais offset from IPMA), PVGIS 2010–2020 irradiance |
| Elevation | ✔️ derived | Copernicus GLO-90 DEM via Open-Meteo, mean per parish |

**Model simplifications.**

- The grid is DC-equivalent on the stdlib `Pin`: no reactive power, phase angles,
  transformers or protection.
- Water mains are linear (head loss ∝ flow). There are no pumps or valves, and the network is
  aggregated to one node per parish.
- Each parish's housing stock is one lumped RC thermal model with proportional heating and
  cooling. Its services buildings are a second one, with `jobs` × 20 m² of air-conditioned
  floor, the working-day occupancy and central chillers and heat pumps.
- Inside a municipality, people move between parishes through a congestion potential.
  Between municipalities they follow the census matrix on fixed `MobilityCommuterFlow`s,
  one per pair. Each leaves from every origin parish, weighted by its out-commuters,
  and arrives at every destination parish, weighted by its jobs, with no travel time.
  There are no individual trips, modes or timetables.
- The housing stock uses national ICESD shares in every parish. Its annual HVAC energy per
  household (666.5 kWh), and the services stock's 12.64 kWh per air-conditioned m², are taken
  off every parish's metered electricity, so annual totals stay DGEG's.
- Every network node carries a small capacitor (power) or tank (water). They exist for
  numerical stability: they make every node potential a state and remove the algebraic loops
  of the meshed networks. Their time constants are seconds to minutes.
- Demand profiles are smooth, periodic and deterministic. There is no weather variability,
  holidays or events.

These are aggregate scenarios for exploring how the subsystems interact. They are not
validated forecasts of Lisbon's networks.

## Attribution and licence

**Code** (Dyad sources, generated Julia, scripts) is under the [MIT licence](LICENSE).

**Data and assets** keep their own terms:

| Material | Source | Terms |
|---|---|---|
| Parish boundaries, Metro geometry, map backgrounds, adjacency (`assets/*.geojson`, `assets/data/`, maps) | © OpenStreetMap contributors | [ODbL 1.0](https://www.openstreetmap.org/copyright) |
| Population, households, commuter matrix, waste per inhabitant | INE, Censos 2021 and indicators | INE terms of use, credit required |
| Housing-stock equipment (ICESD 2020), weekend commuting (IMob 2017) | INE / DGEG / ADENE; INE | credit required |
| Electricity by sector | DGEG | credit required |
| Electricity per parish, self-consumption units, substations | E-REDES open data | credit required |
| Water use and network facts outside Lisbon | SMAS de Sintra, SIMAS Oeiras e Amadora, Águas de Cascais | credit required |
| Waste plants | Valorsul, Tratolixo | credit required |
| Temperature normals | IPMA / Instituto Geofísico | credit required |
| Solar irradiance | PVGIS, European Commission JRC | credit required |
| Water per capita, network facts | ERSAR, EPAL | credit required |
| Waste tonnage, commuter corridors | Câmara Municipal de Lisboa | credit required |
| Metro lines and stations | Metropolitano de Lisboa (via OSM); line colours used as colours only | no logos reproduced |
| Elevation | Copernicus GLO-90 DEM via Open-Meteo | Copernicus licence, credit required |
| Inter font (in figures) | Rasmus Andersson | SIL OFL 1.1 |
| Dyad logo and Dyad Studio screenshot (`assets/docs_images/`) | JuliaHub | JuliaHub material, not covered by the MIT licence |

Full details: [assets/ATTRIBUTION.md](assets/ATTRIBUTION.md) and
[assets/docs_images/SOURCES.md](assets/docs_images/SOURCES.md).
