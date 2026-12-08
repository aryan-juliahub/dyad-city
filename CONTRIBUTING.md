# Contributing to DyadCity

## Compile and test

Run these from the repo root (`dyad-city/`). Both have been run on this
repo and pass.

You need Julia 1.13 (via [juliaup](https://github.com/JuliaLang/juliaup))
and the Dyad compiler, which comes with
[Dyad Studio](https://help.juliahub.com/dyad/stable/). Installing Dyad
Studio also adds the Dyad package registry that `DyadInterface` and the
standard libraries are installed from. `dyad` below is the Dyad CLI; from
a source checkout of the compiler, run
`node <dyad-lang>/apps/cli/dist/scripts/entry.js` instead.

```sh
# 1. Point the compiler at Julia 1.13.2. The CLI otherwise asks juliaup for a
#    `dyad-3.5.0` channel, which may not be installed.
export JULIA_EXECUTABLE="$(julia +1.13.2 -e 'print(joinpath(Sys.BINDIR, "julia"))')"

# 2. Compile dyad/*.dyad into generated/
dyad compile .

# 3. Test (instantiate is a no-op once Manifest.toml exists)
julia +1.13.2 --project=. -e 'using Pkg; Pkg.instantiate(); Pkg.test()'
```

What you should see:

- **Compile:** prints nothing on success and exits with 0. On failure it
  prints lines like
  `Compilation error:  dyad/bad.dyad:5:9 - unknown-element: Unable to find field nope in instance of connector WaterPort`
  and exits with 1. So check `$?`, or chain the commands with `&&`.
- **Test:** ends with `Test Summary: | Pass Total` and `DyadCity tests passed`
  (291 tests). The first `Pkg.test()` on a fresh machine precompiles about
  300 packages, which takes around 4 minutes. After that a run takes about
  5 min, most of it the city and region analyses.
- To run an analysis by hand:
  `julia +1.13.2 --project=. -e 'using DyadCity, DyadInterface; r = SmokeWaterTransient(); m = symbolic_container(r); println(r.sol[m.tank1.level][end])'`

Always recompile before testing. The tests run whatever is in `generated/`,
so a stale `generated/` will test old models. Commit `generated/` along with
the `.dyad` change that produced it.

## Regenerating the Lisbon model

`dyad/lisbon.dyad` is generated; never edit it by hand. After changing
`data/lisbon.json` (or the generator):

```sh
julia +1.13.2 --project=. scripts/generate_lisbon.jl   # writes dyad/lisbon.dyad
dyad compile .
```

The generator prints a water pre-solve (minimum pressure head at mean and
peak demand, reservoir outflows) and the component counts. It fails if
a reservoir would be a net sink at its initial level.

`dyad/lisbon_coupled.dyad` (`LisbonCoupled`, the city driven by an
agent-based simulation, see [docs/coupling.md](docs/coupling.md)) is
generated too. Regenerate it with the same data whenever you regenerate
`dyad/lisbon.dyad`:

```sh
julia +1.13.2 --project=. scripts/generate_lisbon.jl --coupled   # writes dyad/lisbon_coupled.dyad
dyad compile .
```

Without `--coupled` the generator does not touch
`dyad/lisbon_coupled.dyad`, and with it, it does not touch
`dyad/lisbon.dyad`.

To rebuild `data/lisbon.json` from the raw data files (for example when a
new elevation or jobs file arrives), run the `assemble` mode; values for
files you leave out are kept from the existing `data/lisbon.json`:

```sh
julia +1.13.2 --project=. scripts/generate_lisbon.jl assemble \
  --data lisbon-data.json --adjacency parish_adjacency.json \
  --centroids parish_centroids.json \
  --elevation parish_elevation.json --jobs lisbon-jobs.json
```

`generate_lisbon.jl` is a thin wrapper: the generator itself lives in
`scripts/generate_region.jl` and writes a byte-identical `dyad/lisbon.dyad`.

## Regenerating the region

`LisbonRegion` (`dyad/lisbon_region.dyad`) wires Lisbon, Sintra, Cascais,
Oeiras and Amadora together. Each municipality is its own generated
component (`dyad/<municipality>.dyad`), generated from its
`data/<municipality>.json`. The four non-Lisbon files differ slightly in
schema; `normalise!` in the generator maps them to one form.

```sh
julia +1.13.2 --project=. scripts/generate_region.jl data/lisbon.json \
  data/sintra.json data/cascais.json data/oeiras.json data/amadora.json
dyad compile .
```

When a data file changes, update the expected values in
`dyad/region_analyses.dyad` from the sums the generator prints
(`region expectations`, `net_commuters_into_*`).

The extra keys a municipality file may carry are listed at the top of
`scripts/generate_region.jl`. How the region is put together:

- **Commuters.** Every file follows Lisbon's convention: daytime targets add
  up to residents plus gross in-commuters, and residents who work in another
  municipality stay home. The commuter matrix between the five comes from
  each file's census block (`employed_in_by_origin`, `commuting_od`, ...).
  The destination's own figure wins, so each standalone file stays balanced.
  In the region, a destination stops receiving those commuters through
  gateways. Lisbon's are reduced along `replaces_gateway` or
  `DEFAULT_REPLACES`, and the other files' synthetic `gwx_<origin>`
  gateways are set to zero. The origin's parishes send its commuters out
  instead, through the `out_modelled` parameter, which is added to each
  parish's `f_out` by that parish's share of the out-commuters. They travel
  on one `MobilityCommuterFlow` per origin-destination pair (`od_<origin>_to_<destination>`),
  which carries exactly the census figure. It takes people from every origin
  parish and delivers them to every destination parish (`od_flows` in the
  generator):
  - Origin parish i sends `F(o, d) x s(i, d) / sum_i s(i, d)`, where `s` is
    the parish's own census count of residents working in `d`
    (`commuting.by_municipality` in Oeiras, `commuting_2021.to_municipality`
    in Amadora). Where no such count exists, `s` is the same for every
    destination: `employed_out_of_municipality` in Cascais, else
    `resident_employed` (Sintra, Lisbon).
  - Destination parish j receives in proportion to its `jobs`.

  Together these make a doubly constrained parish-to-parish matrix, `T(i, j)
  = X(i, d) x jobs(j) / sum(jobs)`. Every flow shares one time profile, so a
  parish only sees the sums of its row and column, and those are what the
  flow's `w_a` and `w_b` hold. Each origin parish's target drops by exactly
  what it sends, so inter-municipal commuters don't cross their home
  municipality's roads.
  Gateways from unmodelled municipalities stay. The generator checks each
  file's `sum(jobs - f_out x residents)` against its gateway inflow. If they
  differ by more than 0.1 %, it rescales `f_out` and prints a warning (no
  file needs it now).
- **Power.** Substations are `PowerHVSubstation`s hanging off one REN grid
  supply point per municipality (`gsp`, a `PowerSubstation` at 60 kV with
  Thevenin resistance `R_gsp`). Standalone, `R_gsp = 0` and the model behaves
  exactly like the old fixed-voltage substations. In the region,
  `R_gsp` gives a 2 % sag at each municipality's estimated peak, and
  `PowerTransmissionLine` interties join neighbouring supply points.
- **Waste.** A municipality whose plant is `shared` exposes a `waste_plant`
  port. The region connects it to the municipality that owns the plant
  (Amadora to Lisbon's Valorsul) or to a region-level plant (Tratolixo).
  Each plant's `intake_t_per_year` minus the modelled municipalities'
  generation arrives as `m_ext`, waste from municipalities outside the model.
  A waste pre-solve starts bins and bunkers on their daily orbit.
- **Water** stays per municipality. The water pre-solve sizes aqueducts for
  the mean demand at each reservoir's mean level and starts every reservoir
  and parish node on its daily orbit, so levels are weekly periodic. **Climate**: one `LisbonClimate` per
  municipality, shifted by the file's `climate` offsets.

## Results and figures

```sh
julia +1.13.2 --project=. scripts/run_lisbon.jl          # Lisbon analyses -> results/*.csv (about 1 min)
julia +1.13.2 --project=. scripts/run_region.jl          # region analyses -> results/region_*.csv
julia +1.13.2 --project=scripts -e 'using Pkg; Pkg.instantiate()'
julia +1.13.2 --project=scripts scripts/make_figures.jl  # -> assets/results/*.png
python3 -I scripts/maps/map_results.py                   # -> choropleths + GIF
```

To check the co-simulation interface, run the smoke test. It drives
`LisbonCoupled` every 300 s for a day and compares it with
`LisbonWinterWeek` (about 100 s, ends with `cosim smoke: PASS`):

```sh
julia +1.13.2 --project=. scripts/cosim_smoke.jl
```

`scripts/` has its own environment (CairoMakie, CSV, DataFrames) so the
library's `Project.toml` stays free of plotting packages. The Python map
pipeline is described in [scripts/maps/README.md](scripts/maps/README.md).

## Files

One subsystem per file in `dyad/`:

| File | Contents |
|---|---|
| `dyad/connectors.dyad` | Shared connectors and unit types (`WaterPort`, `MobilityPort`, `CongestionIndex`, `PeopleFlowRate`) |
| `dyad/smoke.dyad` | Smoke tests: one tiny system per connector |
| `dyad/power.dyad` | Power grid |
| `dyad/water.dyad` | Water network |
| `dyad/buildings.dyad` | Buildings (thermal) |
| `dyad/solar.dyad` | Solar generation |
| `dyad/mobility.dyad` | Mobility / transport |
| `dyad/waste.dyad` | Waste |
| `dyad/parish.dyad` | Parish-level assembly |
| `dyad/lisbon.dyad` | City-level assembly, **generated** by `scripts/generate_lisbon.jl` from `data/lisbon.json` |
| `dyad/lisbon_analyses.dyad` | Hand-written city tests, scenario components and analyses (`LisbonWinterWeek`, `LisbonSummerDay`, `LisbonHeatwaveWeek`, `LisbonColdSnapWeek`, `LisbonSubstationOutageWeek`) |
| `dyad/city_analysis.dyad` | Declarations of the custom analyses `CityAnalysis` and `FocusedTransient`; their Julia side is `src/city_analysis.jl` |
| `dyad/coupling.dyad` | Input-driven components for co-simulation (`CoupledDistrict`, `CoupledWasteInflow`, `CoupledEVLoad`, `CoupledParish`) |
| `dyad/lisbon_coupled.dyad` | `LisbonCoupled`, **generated** by `scripts/generate_lisbon.jl --coupled` |
| `dyad/lisbon_coupled_analyses.dyad` | Hand-written test and analysis of the coupled city (`LisbonCoupledDay`) |
| `scripts/cosim_smoke.jl` | Co-simulation driver loop; checks `LisbonCoupled` against `LisbonWinterWeek` |
| `data/lisbon.json` | Per-parish parameters and network topology, with provenance |
| `dyad/region.dyad` | Region-level components: `PowerHVSubstation`, `PowerTransmissionLine`, `MobilityCommuterFlow` |
| `dyad/sintra.dyad`, `cascais.dyad`, `oeiras.dyad`, `amadora.dyad` | Municipality components, **generated** by `scripts/generate_region.jl` |
| `data/sintra.json`, `cascais.json`, `oeiras.json`, `amadora.json` | Per-parish data for the other four municipalities, Lisbon's schema plus `boundary_links` and gateways |
| `dyad/lisbon_region.dyad` | `LisbonRegion`, **generated** by `scripts/generate_region.jl` |
| `dyad/region_analyses.dyad` | Hand-written region tests and analyses (`RegionWinterWeek`, `RegionSummerDay`, `RegionHeatwaveWeek`, `RegionColdSnapWeek`) |

Every definition shares one namespace, whichever file it's in. You refer
to your own library's definitions by bare name (`WaterPort()`, not
`DyadCity.WaterPort()`), and two files can't define the same name.
Prefix helper components with your subsystem's name if they might clash
(for example `WaterPipe`, not `Pipe`).

Keep files flat in `dyad/` with no subfolders. According to the docs, a
subfolder becomes a Julia submodule, which changes how its names are
referenced. This hasn't been tried in this repo.

## Connectors

| Domain | Connector | Potential | Flow (positive = into the component) |
|---|---|---|---|
| Water | `WaterPort` (ours) | `h::Length`, hydraulic head (m) | `q::VolumeFlowRate` (m³/s) |
| Mobility | `MobilityPort` (ours) | `rho::CongestionIndex` (dimensionless) | `n::PeopleFlowRate` (people/s) |
| Waste | `WastePort` (ours, in `waste.dyad`) | `fill`, store fill fraction (1) | `m::MassFlowRate` (kg/s) |
| Electrical | `Pin` (built in) | `v::Voltage` | `i::Current` |
| Thermal | `HeatPort` (built in) | `T::Temperature` | `Q_flow::HeatFlowRate` |
| Signals | `RealInput` / `RealOutput` (built in) | — | — |

Built-in connectors need no import. Standard-library components are
referenced by their full name, for example
`ElectricalComponents.Analog.Basic.Ground()`,
`ThermalComponents.Sources.FixedTemperature(T = 300.0)` or
`BlockComponents.Sources.Constant(k = 1.0)`. The library's dependencies are
BlockComponents 5.1, ElectricalComponents 3.0.1 and ThermalComponents 3.0.0.
To look up a component's parameter and port names, read the Dyad source under
`~/.julia/packages/<Lib>/*/dyad/`.

## Naming and style

- Components, connectors and analyses use PascalCase (`SolarPanel`,
  `WaterPort`, `SolarPanelTransient`). Parameters and variables use short
  physics names (`A`, `h0`, `T`, `level`).
- Every component, connector, parameter and variable gets a doc string.
  Give the units in the doc string even when the type already carries them:
  `"Tank cross-sectional area (m^2)"`.
- Use a unit type when one exists (`Length`, `Area`, `Power`, `Temperature`,
  `VolumeFlowRate`, ...). Otherwise write `Real(units = "...")` inline, or add
  a named `type` to `connectors.dyad` if more than one subsystem will use it.
- Each subsystem needs at least one `test component` with `tests` metadata.
  Its `expect.final` values should come from physics you can work out by
  hand, such as a steady state or conservation. Also add an `analysis`
  named `<Model>Transient`.

## Gotchas found while setting this up

These are where the real setup differed from the cheatsheet or the template:

1. **`dyad create` and `dyad compile` fail out of the box.** The CLI runs
   `julia +dyad-<kernel>` (here `dyad-3.5.0`, taken from `[dyad] kernel` in
   `Project.toml` and from `.vscode/settings.json`). That juliaup channel
   isn't installed, so you get `Invalid Juliaup channel`. The fix is to
   set `JULIA_EXECUTABLE` to the full path of a real `julia` binary, as in
   step 1 above. It has to be a path, not `julia +1.13.2`.
2. **The CLI is version 3.5.0, but some project templates say
   `kernel = "3.6.0-rc1"`.** This library was created with the CLI, so
   its `Project.toml` says `kernel = "3.5.0"`. Leave it that way.
3. **`generated/` goes at the repo root, not `src/generated/`.**
   `src/DyadCity.jl` includes `../generated/module.jl`.
4. **There's no `Dimensionless` unit type.** The built-in types use
   `Real(units = "1")` for dimensionless quantities, so `connectors.dyad`
   defines `type CongestionIndex = Real(units = "1")` and
   `type PeopleFlowRate = Real(units = "1/s")`. Units are not checked or
   converted. Only a test will catch a units mistake.
5. **`#` comments are meant as temporary notes.** The formatter moves them
   onto the next declaration, and a `#` comment after the last definition
   in a file is dropped. Use `"..."` / `"""..."""` doc strings for anything
   that should stay.
6. **Every flow needs an equation in your component**, for example
   `a.q + b.q = 0` for a two-port pipe. If one is missing, the component
   still works on its own, because an unconnected flow defaults to zero.
   But it fails with `ExtraVariablesSystemException` once the port is
   connected.
7. **Test tolerance.** Values without an `atol`/`rtol` entry are checked
   to about 1e-5 (10× the solver tolerance). Pick a `stop` time long
   enough for the system to reach the steady state you expect, or add
   `"atol": {"x": ...}`.
8. **The compiler writes a `<Name>_test.jl` for every component**, even
   ones with no `tests` metadata. Those files are empty, so only test
   components add to the pass count.
9. **The same name defined in two files** gives `repeated-definition: The
   name X is associated with multiple definitions in this module`, along
   with a JS stack trace. Ignore the stack trace and read the
   `Compilation error:` lines.
10. **Big meshed networks fail to initialize (`InitialFailure`).** With
    algebraic node potentials, MTK tears the 24-bus power mesh and the
    water mesh into nonlinear systems with residuals scaled up to about
    1e13. The solver stops at `MaxIters` even from good guesses. Fix:
    give every network node a little storage so its potential is a state
    (`Parish.bus` capacitor, `Parish.storage` water tank). That removes
    every algebraic loop, and `Lisbon` compiles in about 40 s instead of
    about 230 s. To see what the initializer is solving, look at
    `r.sol.prob.f.initialization_data.initializeprob.probs` (one
    subproblem per strongly connected component) and their `u0`.
11. **Unguessed algebraic unknowns start near 0 to 1**, which sits on
    the flat part of the water pressure taper. `guess` relations work
    through ports and accept expressions: `guess p.v = 10e3`,
    `guess port.h = z + h_min + 20`.
12. **An equation can drive a subcomponent's `RealInput`** directly
    (`battery.P_surplus = P_pv - P_prosumer`). No `connect` or
    BlockComponents arithmetic is needed.
13. **Run an analysis twice when timing it.** The first call in a
    process builds the model, runs `mtkcompile` and generates code (about
    40 s for `LisbonWinterWeek`). Later calls in the same process take a
    few seconds.
14. **Dyad Studio's Run Analysis could not find any analysis.** The 3.5.1
    compiler names a spec `<Name>__Spec`, but the DyadOrchestrator 0.11.1
    that Studio pins looks up `<Name>Spec`, so every run failed with
    `UnknownAnalysisError`. `src/studio_compat.jl` aliases each spec under
    the second name.
15. **A plain `TransientAnalysis` plots every unknown.** There is no Dyad
    metadata that picks the variables of its `SimulationSolutionPlot`, so
    the analyses here extend one of the two analyses implemented in
    `src/city_analysis.jl` instead:
    - `CityAnalysis` finds the parishes, substations, reservoirs, gateways
      and waste plant in the model by component type, and reports a city
      overview plot, KPI, municipality and parish tables and focused plots.
      It works on any model built from `Parish` components, including a
      region made of several municipalities.
    - `FocusedTransient(plot_vars = "Title: a.x, b.y; Other: c.z")` plots
      only the named variables, one panel per `;`-separated group.
16. **Nested modifications are not allowed on an analysis's `model =`
    line** (`Nested modification of city on analysis subcomponent model is
    not supported in the spec`). Put them in a component instead, as
    `LisbonHeatwave` does with `Lisbon(climate(T_mean = 298.61))`.

17. **Studio's first Run Analysis can die with `Unknown package:
    Kaleido_jll`.** Studio adds `PlotlyBase` and `PlotlyKaleido` to the
    shared `@dyad-orchestrator-support` environment. That environment is
    not per Julia version, so its manifest may have been written by
    another Julia (here 1.13.0). Resolving it under a newer Julia (1.13.2)
    upgrades the bundled stdlib JLLs (`LibCURL_jll`, `p7zip_jll`, ...).
    Julia 1.13's `Pkg.add` then precompiles every package that depends on
    them *by name*, and `Kaleido_jll`, which depends on `Pkg`, is only an
    indirect dependency, so the name lookup fails. The packages are
    already installed by then, so a rerun works. To avoid it, run this
    once, with the same Julia that Studio uses, before the first run:

    ```sh
    julia -e 'using Pkg; Pkg.activate("dyad-orchestrator-support"; shared = true);
              Pkg.resolve(); Pkg.add(["PlotlyBase", "PlotlyKaleido"])'
    ```

    `Pkg.resolve()` moves the stdlib entries to this Julia first, so the
    `add` changes nothing else. It installs only what Studio would.
    Run it again after switching Julia versions.

18. **Co-simulation inputs must be unbound parameters.** A parameter
    whose value is an expression of other parameters (a binding) can't be
    changed with `setp` at run time. A literal passed through a nested
    modification stays settable:
    `ajuda = CoupledParish(district(N_ext = 14306.0))`. Passing an outer
    parameter instead (`district = CoupledDistrict(N_ext = N_ext)`)
    makes it a binding.

To run an analysis the way Studio does, load the package through
DyadOrchestrator and produce its artifacts:

```julia
using DyadOrchestrator   # from the @dyad-orchestrator-support environment
DyadOrchestrator.prepare_environment(pwd())
m = DyadOrchestrator.load_package(pwd(); strategy = :include)
using Plots; plotly()
sol = DyadOrchestrator.run_analysis(string(nameof(m)), "LisbonWinterWeek")
DyadOrchestrator.list_predefined_artifacts(sol)
DyadOrchestrator.produce_artifact(sol, "KPITable")
```

Studio shows the plots with Plots' `plotly()` backend, so check figures
there, not only under GR. `Plots.savefig(p, "x.png")` exports through
PlotlyKaleido at a fixed 700 x 500 px, which squeezes the panels. The PNGs
in `results/studio/` are exported at the figure's own size instead:

```julia
import PlotlyKaleido; PlotlyKaleido.start()
p = DyadOrchestrator.produce_artifact(sol, "SimulationSolutionPlot")
Plots.prepare_output(p)  # lays out the panels, as display would
w, h = p[:size]
PlotlyKaleido.savefig(Plots.plotlybase_syncplot(p), "overview.png"; width = w, height = h)
```
