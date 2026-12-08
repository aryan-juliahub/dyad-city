# Mobility

`dyad/mobility.dyad`, built on `MobilityPort` (potential `rho`, flow `n` in people/s).

## What's modelled

A macroscopic, conserved stock of people. Each parish holds `N` people
present. People move only along links, so the city total changes only
by what the commuter corridors bring in and take back out. The commute
works by changing where people want to be: in working hours a parish's
target occupancy moves from its residents towards its jobs, and links
carry people from parishes above their target to parishes below it.

| Component | Ports | Role |
|---|---|---|
| `MobilityDistrict` | `port` | Stock `N`, target `N_target(t)`, crowding `N/capacity` |
| `MobilityRoad` | `a`, `b` | Flow proportional to the potential difference |
| `MobilityMetroLink` | `a`, `b`, `ridership` | Same law, plus ridership and cumulative `boardings` |
| `MobilityGateway` | `port` | Bridge or motorway: `inflow_daily` people in each morning, out each evening |

## Equations

Working-hours profile: smooth, periodic, 0 at night and 1 at mid-day.
It is 0.5 at `t_start` (08:00) and `t_end` (18:00). Times are taken on
the week clock $t + t_{week}$, so `t_week` gives the time since Monday
00:00 at $t = 0$:

```math
w(t) = \tfrac12\Big[1 + \tanh\Big(\beta\big(\cos\tfrac{2\pi(t - t_m)}{T} - \cos\tfrac{\pi(t_e - t_s)}{T}\big)\Big)\Big],
\quad t_m = \tfrac{t_s + t_e}{2}
```

Commuting activity: $w$ scaled down at weekends with the smooth weekend
indicator of `PowerDemandProfile` (1 on Saturday and Sunday),

```math
a(t) = \big(1 - (1 - f_{we})\,\mathrm{weekend}(t)\big)\,w(t)
```

District:

```math
\dot N = n, \qquad N^\ast(t) = R\,(1 - f_{out}\,a) + J\,a, \qquad \rho = N / N^\ast, \qquad \text{crowding} = N / \text{capacity}
```

Road and metro: $n_a = k(\rho_a - \rho_b)$, $n_a + n_b = 0$. Metro
ridership is $\sqrt{n_a^2 + \varepsilon^2} - \varepsilon$.

Gateway: the people it holds in the city follow $I\,a(t)$, so it injects
the exact derivative $n_{in} = I\,\dot a(t)$ and $\dot C = n_{in}$, so
$C = I\,(a(t) - a(0))$: within a few people of zero every night, weekend
or not.

Conservation: $\sum_i N_i - \sum_g C_g$ is constant.

With fast links every parish settles at the same $\rho$, so
$N_i = N_i^\ast \cdot \sum N / \sum N^\ast$.

## Parameters and Lisbon sources

| Parameter | Default | Source |
|---|---|---|
| `residents` | 22,700 | INE Censos 2021 (mid-size parish; demo uses real parish values) |
| `jobs` | 15,000 | Assumed. No per-parish employment data in the dataset |
| `f_out` | 0.5 | Assumed share of residents away in working hours |
| `capacity` | 60,000 | Assumed, used only for `crowding` |
| `k` (road, metro) | 150 people/s | Tuned so the metro carries about half of the trips. The demo's Amarela link then carries 108.7k/day, against an estimated 112k/day for the line |
| `inflow_daily` | 100,000 | CML corridor counts, in vehicles/day: A1 101k, bridges 104k, A5 80k, A8 67k, IC19 67k. Taken as about 1 person per vehicle |
| `t_start`, `t_end`, `beta` | 08:00, 18:00, 4 | The ramps are about 2 h wide |
| `f_weekend` | 0.36 | INE IMob 2017, Lisbon metropolitan area: work trips per resident on non-working days over working days = (70.9 % mobile × 15.6 % work trips) / (85.1 % × 36.1 %), at equal trips per mobile person |
| `t_week` | 0 s | Week clock, shared with `PowerDemandProfile`; `Parish` passes its own |

## Demo (`MobilityDemoCommute`)

The demo has three parishes: Lumiar (46,334 residents, 15k jobs),
Avenidas Novas (23,261 residents, 110k jobs) and Arroios (33,302
residents, 30k jobs). It has two roads, the Amarela metro link from
Lumiar to Avenidas Novas, and the A1 gateway at Lumiar, and it runs for
one day. Tests:

- The total stays at 102,897 to within 1e-3 at the start, at 13:00 and
  at 24:00.
- At 13:00 Avenidas Novas holds 119,868 people, about 5 times its
  residents. This matches the formula for equal `rho` above, with
  $\rho = 0.9876$.
- By midnight every parish is back at its residents, and the gateway has
  taken its commuters back out, to within 1.8 people: the run starts on
  the Monday 00:00 midpoint of the weekend ramp, where the commuting
  activity is $0.68\,w(0)$.

## Limitations

- Weekends scale the weekday commute by `f_weekend`; there are no
  separate leisure or tourist trips and no holidays. One commute shape is
  shared by every component.
- `Lisbon` (generated) creates its gateways without `t_week`, so they keep
  the default Monday start; that matches every scenario here, which start
  on Monday or Tuesday and run on weekdays when they start on Tuesday.
- Links follow a linear "conductance" law. There is no capacity
  saturation or congestion feedback on speed, and `crowding` does not
  feed back into the flows.
- Ridership counts net flow along the link. Two-way flows that cancel at
  the same time are not counted.
- A gateway imposes a flow only. It must be connected to a district,
  which sets the potential.
