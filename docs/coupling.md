# Coupling: driving Lisbon from an agent-based simulation

`LisbonCoupled` (`dyad/lisbon_coupled.dyad`) is the Lisbon model with
its people, vehicle charging and waste deliveries turned into inputs, so
that an external agent-based simulator (for example DyadAgents.jl) can
drive it while it runs. The Dyad side is in `dyad/coupling.dyad`; the
test is in `dyad/lisbon_coupled_analyses.dyad`; `scripts/cosim_smoke.jl`
is a working driver loop.

## Interface

**Inputs (agents to Dyad).** Each is a plain parameter with no binding,
so a driver can change it between integration steps with `setp`. The
defaults are the values `LisbonCoupled` is generated with.

| Parameter | Unit | Meaning | Default |
|---|---|---|---|
| `<parish>.district.N_ext` (x 24) | people | People present in the parish, as counted by the agents | residents (545,796 city-wide) |
| `<parish>.ev.P_ext` (x 24) | W | Extra demand on the parish 10 kV bus from charging agent vans and taxis | 10 W per resident (5.46 MW city-wide), a placeholder |
| `trucks.m_ext` | kg/s | Waste the agent trucks unload at the Valorsul plant | 9.018645, the city's mean generation |

**Readbacks (Dyad to agents).** States or observed variables, read with
`getu`.

| Variable | Unit | Meaning | What the agents do with it |
|---|---|---|---|
| `<parish>.v_bus` (x 24) | V | Parish 10 kV bus voltage (9.68-9.90 kV over a winter day) | Below a threshold: outage, Metro segments stop, traffic lights fail |
| `<parish>.P_net` (x 24) | W | Parish net load on the grid, charging included | Reporting, charging control |
| `climate.T_amb` | K | Outdoor air temperature | Walk and cycle utility penalty in heat |
| `valorsul.S` | kg | Waste in the plant bunker (fill = S / 6.048e6 kg); it also receives 11.97 kg/s from municipalities outside the model | Trucks are refused when the bunker is full |

`<parish>` is the parish id from `data/lisbon.json`, for example
`ajuda`, `santa_maria_maior`. Other useful variables: `P_substations`,
`P_ev`, `people_present`, `<parish>.crowding`, `waste_delivered`.

## What changes relative to `Lisbon`

| Subsystem | `Lisbon` | `LisbonCoupled` |
|---|---|---|
| Power, water, buildings, services, solar, battery | `Parish` | `CoupledParish`, identical equations |
| Services occupancy | people present over `MobilityDistrict`'s `N_target` | people present over `N_expected`, the same profile computed in the parish |
| Parish net load | base + HVAC - PV + battery | the same, plus `ev.P_ext` |
| People | `MobilityDistrict` stocks moved by 54 roads, 20 metro links, 6 gateways | `CoupledDistrict` stocks that follow `N_ext`; no roads, metro or gateways |
| Waste | `WasteGeneration` bins, 24 night routes to Valorsul; bunker starts on its daily orbit | `CoupledWasteInflow` (`trucks`) delivers `m_ext` to Valorsul; no bins, no routes; bunker starts at the steady stock for the default deliveries, 179,559.1 kg |

## `CoupledDistrict`: why a stock that follows `N_ext`

The agents own the people: they decide who is where. Dyad still keeps
`N` as a stock that changes only through flows:

```math
\frac{dN}{dt} = n_{port} + n_{ext},\qquad
n_{ext} = \frac{N_{ext} - N}{\tau},\qquad
\frac{dC_{ext}}{dt} = n_{ext},\qquad
\rho = \frac{N}{N_{ext}}
```

- `n_ext` is the hand-over from the agent simulation, and `C_ext` counts
  it. So `N - C_ext` changes only through the port, and conservation
  stays exact inside Dyad (`people_total = people_present -
  people_exchanged` is constant).
- With the port unconnected, as in `LisbonCoupled`, `N` follows `N_ext`
  with time constant `tau` = 30 s. A step in `N_ext` is 99.995 % through
  after one 300 s exchange.
- The port keeps valid potential/flow semantics. `rho` is the occupancy
  relative to what the agents report, so a `MobilityRoad` connected to a
  `CoupledDistrict` moves people the same way it does between
  `MobilityDistrict`s, and the hand-over refills the district.
  `CoupledDistrictRoadTest` checks this next to a `MobilityDistrict`.

The simpler alternative, `N = N_ext` with no port flow, was rejected:
a district that sets `rho` but ignores the flow would create or destroy
people as soon as anything is connected to it.

In `LisbonCoupled`, people present feed the crowding index and the
occupancy of the services stock: `services.presence = N / N_expected`,
as in `Parish`. More people than usual means more internal gains in the
offices, so less heating and more cooling.

## Driver pattern

From `scripts/cosim_smoke.jl`. Build once, create the accessors once,
then exchange every `DT`:

```julia
using DyadCity, DyadInterface, ModelingToolkit
using ModelingToolkit: setp, getu, SciMLBase
using OrdinaryDiffEqDefault: DefaultODEAlgorithm

@named city = DyadCity.LisbonCoupled()     # day 15, Monday 00:00
sys = DyadInterface.simplify_model(city)
prob = ODEProblem(sys, [], (0.0, 86400.0))
integ = SciMLBase.init(prob, DefaultODEAlgorithm(); abstol = 1e-6, reltol = 1e-6,
    save_everystep = false)

parish(id) = getproperty(sys, Symbol(id))
set_N = setp(integ, [parish(id).district.N_ext for id in ids])   # 24 inputs
set_P = setp(integ, [parish(id).ev.P_ext for id in ids])         # 24 inputs
set_m = setp(integ, sys.trucks.m_ext)
get_v = getu(integ, [parish(id).v_bus for id in ids])            # 24 readbacks
get_Pn = getu(integ, [parish(id).P_net for id in ids])
get_T = getu(integ, sys.climate.T_amb)
get_S = getu(integ, sys.valorsul.S)

DT = 300.0
while integ.t < 86400.0
    v, T, S = get_v(integ), get_T(integ), get_S(integ)   # 1. read physics
    # 2. step the agents over DT with v, T, S
    set_N(integ, N_from_agents)                          # 3. write inputs
    set_P(integ, P_from_agents)
    set_m(integ, m_from_agents)
    SciMLBase.u_modified!(integ, true)
    SciMLBase.step!(integ, DT, true)                     # 4. advance physics
end
```

`ids` is the parish id list from `data/lisbon.json`. `ODEProblem` needs
no input values: every input has a default. Call `u_modified!` after
writing inputs, so the solver does not reuse derivative information from
before the change. `step!(integ, DT, true)` stops exactly at the next
exchange time.

## Smoke test results

`julia +1.13.2 --project=. scripts/cosim_smoke.jl` runs the loop for a
day with DT = 300 s. The inputs come from `LisbonWinterWeek` itself:
`N_ext` is each parish's people present at the middle of the interval,
`m_ext` is the city's `WasteGeneration` rate averaged over each interval,
and `P_ext` is 0. Power in `LisbonCoupled` is the same model as in
`Lisbon`, so it must reproduce `LisbonWinterWeek`'s first day. Measured on
this machine:

| Check, at each of the 288 exchange times | Max error | Tolerance |
|---|---|---|
| Substation power, relative | 1.6e-4 | 5e-4 |
| Parish `P_net`, relative, worst parish | 1.6e-3 | 3e-3 |
| Bus voltage, worst parish | 51 mV | 0.1 V |
| Waste delivered vs `LisbonWinterWeek` waste generated, relative | 1.6e-8 | 1e-6 |
| +1 MW of `P_ext` in Ajuda: rise in its `P_net` | 999,993 W | 1 MW +- 100 W |

The services stock's HVAC depends on the people present, and in the
coupled city they arrive held over each interval and through the
hand-over's 30 s lag. During the morning commute that leaves a parish a
few hundred people behind the reference, so its offices run slightly
warmer or cooler: the worst `P_net` error is in Santo António around
08:00. With `tau` = 1 s and DT = 60 s it drops to 2.4e-4. Timings:

| Stage | Time |
|---|---|
| Setup, cold: build, `simplify_model`, `ODEProblem`, `init` | 40 s |
| Building the accessors | 0.4 s |
| One exchange's accessor calls (4 reads, 2 writes) | 0.53 ms |
| One exchange step (300 s of city time), mean over the day | 27 ms |
| A whole day (288 exchanges) | 8 s |

## Tests

| Test component | What it checks |
|---|---|
| `CoupledDistrictRoadTest` | People are conserved exactly, with the hand-over counted, when a road joins a `CoupledDistrict` to a `MobilityDistrict`; the `MobilityDistrict` reaches its 13:00 target |
| `CoupledParishEVTest` | Two identical parishes, one with 50 MW of `P_ext`: the energy drawn at its bus is higher by exactly 50 MW x 1 day. Fails if `P_ext` does not reach `P_net` |
| `CoupledWasteTest` | Mass delivered = 9 kg/s x 2 days; the bunker settles at `m_ext S_half / (capacity - m_ext)`; mass balance |
| `LisbonCoupledDayTest` | A Tuesday with every input at its default: base, charging and net energy, water served, people, waste delivered, the bunker level, the water, waste and energy balances, and the voltage and pressure bands |

The expected values are derived by hand in each test's doc string. The
smoke test above is a script, not part of `Pkg.test()`: it runs the
week-long reference and takes about 100 s.

## Regenerating

```sh
julia +1.13.2 --project=. scripts/generate_lisbon.jl --coupled   # writes dyad/lisbon_coupled.dyad
dyad compile .
```

Without `--coupled` the generator writes `dyad/lisbon.dyad` exactly as
before. The coupled branch lives in `generate_muni` in
`scripts/generate_region.jl`, next to the one that writes `Lisbon`, so
both use the same networks, water pre-solve and plant data.
