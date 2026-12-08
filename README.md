<p align="center">
  <img src="assets/lisbon_hero@2x.png" alt="DyadCity: Lisbon's 24 parishes, Metro lines and parish graph" width="100%">
</p>

# DyadCity

**One acausal model of a whole city.** DyadCity is a [Dyad](https://help.juliahub.com/dyad/stable/)
component library that models Lisbon's power, water, buildings, rooftop solar,
commuting and waste. Every one of the 24 freguesias (parishes) is a `Parish` component with five
network ports. Feeders, water mains, roads, Metro links and collection routes join
them into one city model, `Lisbon`. Its parameters come from census, energy and
utility data. The model compiles to a single system of equations, simulates a
January week in about 25 s, and checks itself with 122 tests on conservation
laws and hand-derived values.

<p align="center">
  <img src="assets/results/lisbon_day.gif" alt="A Monday in Lisbon: people present per resident and net electrical load per km², hour by hour" width="90%">
</p>

## What's modelled

| Subsystem | Components | Connector | Key Lisbon data |
|---|---|---|---|
| ⚡ **Power** | `PowerSubstation`, `PowerFeeder`, `PowerParishLoad`, `PowerDemandProfile` | `Pin` (stdlib) | 2,875 GWh/yr across the 24 parishes (DGEG 2023, split by parish); 6 primary substations; 60 feeders at 10 kV |
| 💧 **Water** | `WaterSource`, `WaterReservoir`, `WaterMain`, `WaterParishDemand` | `WaterPort` (ours) | 153,367 m³/day (ERSAR per-capita figure × INE population); 2 EPAL sources feeding 5 zone reservoirs; 83 mains |
| 🏠 **Buildings** | `LisbonClimate`, `BuildingStock` | `RealInput`, `HeatPort` (stdlib) | 242,143 households (INE Censos 2021); IPMA temperature normals; PVGIS irradiance |
| ☀️ **Solar** | `RooftopPV`, `SolarBattery` | `RealInput` / `RealOutput` (stdlib) | 17 MWp of rooftop PV (inferred from DGEG self-consumption data); 34 MWh of community batteries |
| 🚇 **Mobility** | `MobilityDistrict`, `MobilityRoad`, `MobilityMetroLink`, `MobilityGateway` | `MobilityPort` (ours) | 545,796 residents, 560,000 jobs; 4 Metro lines; 6 commuter gateways bringing in 322,000 people a day |
| 🗑️ **Waste** | `WasteGeneration`, `WasteCollectionRoute`, `WasteTreatmentPlant` | `WastePort` (ours) | 284,412 t/yr (CML Higiene Urbana 2021); overnight routes to Valorsul |
| 🏙️ **City** | `Parish` ×24, `Lisbon` | all of the above | generated from [`data/lisbon.json`](data/lisbon.json) by [`scripts/generate_lisbon.jl`](scripts/generate_lisbon.jl) |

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
  district = MobilityDistrict(residents = residents, jobs = jobs, f_out = f_out, capacity = capacity)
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

Two analyses run the full city: `LisbonWinterWeek` covers 7 days in mid-January, from Monday
00:00, and `LisbonSummerDay` covers a Tuesday and Wednesday in mid-July.
[`scripts/run_lisbon.jl`](scripts/run_lisbon.jl) writes their time series to [`results/`](results/)
every 15 minutes. Every number below comes from those CSVs.

| | Headline | Value |
|---|---|---|
| ⚡ | Peak substation load, January (Monday 20:15) | **493 MW** |
| ⚡ | Peak substation load, July (Tuesday 20:00, evening cooling) | **503 MW** |
| 🚇 | People in Avenidas Novas at 13:00 (23,261 residents) | **81,963** (3.5×) |
| 🚇 | People in the city at 13:00 (545,796 residents) | **867,328** |
| ☀️ | Rooftop PV share of demand on the July Tuesday (12.3 MW peak) | **1.5 %** |
| 💧 | Lowest pressure head over the week (Benfica; minimum is 20 m) | **30.0 m** |

For scale, the source data estimates Lisbon's real peak demand at 500–650 MW. No published
municipal figure exists.

### Analyses in Dyad Studio

Every city analysis extends `CityAnalysis` ([`dyad/city_analysis.dyad`](dyad/city_analysis.dyad),
implemented in [`src/city_analysis.jl`](src/city_analysis.jl)). It finds the parishes,
substations, reservoirs, gateways and waste plant in the model by component type, so it
works on any model built from `Parish` components, including a region of several
municipalities. **Run Analysis** shows a four-panel city overview, and the other artifacts
are:

| Artifact | What it holds |
|---|---|
| `KPITable` | Peaks with their time and place, energy totals, PV share, comfort degree-hours and indoor extremes, lowest voltage and pressure head, crowding, weekday and weekend people at 13:00, waste, and the people, water, waste and energy conservation residuals |
| `MunicipalitySummary`, `ParishSummary` | One row per municipality (plus a total for a region) and per parish |
| `CityTimeseries` | City totals every 15 minutes |
| `PowerPlot`, `MobilityPlot`, `WaterPlot`, `WastePlot` | Demand stack and substation loads; crowding heatmap and commuters; reservoirs and the lowest-pressure parishes; waste held and processed |

| Analysis | Scenario | Peak substation load | Other result |
|---|---|---|---|
| `LisbonWinterWeek` | Mid-January week | 555 MW, Thu 20:15 | Heating peaks at 132 MW; 867,326 people at 13:00 on weekdays, 661,524 at weekends |
| `LisbonSummerDay` | Mid-July Tuesday and Wednesday | 498 MW, Tue 20:00 | Cooling peaks at 15 MW (17 % of homes have air conditioning) |
| `LisbonHeatwaveWeek` | July week, 8 K above normal | 519 MW, Thu 20:00 | Cooling peaks at 47 MW; homes without air conditioning reach 34 °C, 826 degree-hours outside 18–26 °C per household |
| `LisbonColdSnapWeek` | January week, 6 K below normal | 657 MW, Thu 20:15 | Heating peaks at 203 MW, homes held near 18 °C (10 degree-hours per household) |
| `LisbonSubstationOutageWeek` | January week, Alto São João substation out (N-1) | 557 MW, Thu 20:15 | Avenida carries 128 MW; losses rise from 0.50 % to 0.83 %; lowest bus 9.52 kV (Beato) |

The subsystem demos (`SmokeWaterTransient`, `PowerDemoThreeParishesTransient`, ...)
extend `FocusedTransient`, whose solution plot shows only the variables named in its
`plot_vars` parameter.

**Electricity, January week.** Base load and heating stack up to an evening peak every weekday.
Heating adds up to 99 MW. Rooftop PV is a sliver below zero.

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

**Waste.** Bins fill through the day, peak at about 37 % of capacity, and are emptied by the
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

# Run the 122 tests (about 4 min the first time, then about 1 min 45 s)
julia +1.13.2 --project=. -e 'using Pkg; Pkg.instantiate(); Pkg.test()'
```

Run an analysis by hand:

```julia
using DyadCity, DyadInterface
r = LisbonWinterWeek()                   # about 40 s the first time, then a few seconds
m = symbolic_container(r)
r.sol[m.city.avenidas_novas.district.N]  # people in Avenidas Novas, over time
```

**Regenerate `dyad/lisbon.dyad`** after editing `data/lisbon.json`:

```sh
julia +1.13.2 --project=. scripts/generate_lisbon.jl
dyad compile .
```

**Rebuild the results and figures:**

```sh
julia +1.13.2 --project=. scripts/run_lisbon.jl                      # results/*.csv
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
and they are labelled as such in [`data/lisbon.json`](data/lisbon.json):

| Input | Status | Source / method |
|---|---|---|
| Population, households per parish | ✔️ official | INE Censos 2021 (sums match the municipal totals) |
| City electricity | ✔️ official | DGEG 2023 (provisional), 3,059 GWh, with 184 GWh of traction kept at city level |
| Electricity **per parish** | ⚠️ estimated | City sectors split by households, population and area. This understates the business districts |
| Water **per parish** | ⚠️ estimated | ERSAR 2016 per-capita use × population (billed volume, about a quarter below network input) |
| Jobs per parish | ⚠️ estimated ±25 % | Expert prior blended with an OSM workplace index, city total 560,000 |
| Reservoir sizes and heights | ⚠️ estimated | EPAL pressure bands and the 1998 total storage, split by zone demand. No per-reservoir volumes found |
| Substation sites | ⚠️ estimated | 6 primary substations placed in plausible zones. Not E-REDES data |
| Rooftop PV | ⚠️ estimated | About 17 MWp (range 12–25), inferred from DGEG self-consumption |
| Commuter inflow | ⚠️ dated | CML corridor counts, c. 2016–2019 |
| Zone grouping | ⚠️ unverified | The five zones were not checked against CML documents. The maps and `data/lisbon.json` disagree on Santo António and Penha de França |
| Climate | ✔️ normals | Instituto Geofísico 1981–2010 temperatures, PVGIS 2010–2020 irradiance |
| Elevation | ✔️ derived | Copernicus GLO-90 DEM via Open-Meteo, mean per parish |

**Model simplifications.**

- The grid is DC-equivalent on the stdlib `Pin`: no reactive power, phase angles,
  transformers or protection.
- Water mains are linear (head loss ∝ flow). There are no pumps or valves, and the network is
  aggregated to one node per parish.
- Each parish's housing stock is two lumped RC thermal models, homes with and without air
  conditioning, with equipment shares and capacities from the ICESD 2020 household energy
  survey and a heat-pump COP that follows the outdoor temperature. Offices and other
  non-domestic buildings, including their heating and cooling, are in the base load profile.
- Weekend commuting is 36 % of a weekday's (INE IMob 2017); there are no holidays.
- People move between parishes through a congestion potential. There are no individual
  trips, modes or timetables.
- Every network node carries a small capacitor (power) or tank (water). They exist for
  numerical stability: they make every node potential a state and remove the algebraic loops
  of the meshed networks. Their time constants are seconds to minutes.
- Demand profiles are smooth, periodic and deterministic. There is no weather variability,
  holidays or events.
- The headline table and figures above come from `scripts/run_lisbon.jl` and predate the
  ICESD-based housing stock and weekend commuting; the analysis table is current.

These are aggregate scenarios for exploring how the subsystems interact. They are not
validated forecasts of Lisbon's networks.

## Attribution and licence

**Code** (Dyad sources, generated Julia, scripts) is under the [MIT licence](LICENSE).

**Data and assets** keep their own terms:

| Material | Source | Terms |
|---|---|---|
| Parish boundaries, Metro geometry, map backgrounds, adjacency (`assets/*.geojson`, `assets/data/`, maps) | © OpenStreetMap contributors | [ODbL 1.0](https://www.openstreetmap.org/copyright) |
| Population, households | INE, Censos 2021 | INE terms of use, credit required |
| Electricity by sector | DGEG | credit required |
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
