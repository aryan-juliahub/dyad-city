# Waste

Municipal solid waste from street bins to waste-to-energy. Source file:
`dyad/waste.dyad`.

## What's modelled

| Component | Ports | Role |
|---|---|---|
| `WastePort` | potential `fill` (1), flow `m` (kg/s) | Connector: how full the store behind the port is, and the waste mass flow into it |
| `WasteGeneration` | `port` | A parish's residents filling street bins |
| `WasteCollectionRoute` | `a` (bins), `b` (plant) | Overnight truck collection |
| `WasteTreatmentPlant` | `port`, `P_elec` (W) | Bunker, furnace and electricity (Valorsul style) |

## Equations

Generation, with a diurnal peak at `t_peak` (20:00 by default):

```math
\dot m_{gen} = \frac{N\,g}{86400}\left(1 + a\cos\frac{2\pi(t - t_{peak})}{86400}\right),\qquad
\dot M = \dot m_{gen} + m_{port},\qquad fill = \frac{M}{M_{cap}}
```

The cosine averages to zero over a day, so each whole day produces exactly
$N g$ kg.

Collection runs only inside a smooth, periodic night-shift window centred on
$t_{mid}$ (01:00) with length $D$ (8 h, so 21:00 to 05:00):

```math
w(t) = \tfrac12\left(1 + \tanh\frac{\cos\frac{2\pi(t - t_{mid})}{86400} - \cos\frac{\pi D}{86400}}{\varepsilon}\right),\qquad
m_a = k\,w\,(fill_a - fill_b),\qquad m_a + m_b = 0
```

The plant burns waste at a rate that saturates smoothly at its capacity:

```math
\dot m_{proc} = C\frac{S}{S + S_{1/2}},\qquad \dot S = m_{port} + m_{ext} - \dot m_{proc},\qquad
P_{elec} = e\,\dot m_{proc},\qquad fill = S/S_{cap}
```

`m_ext` is the waste the plant receives from municipalities outside the
model. While mean arrivals stay below $C$ the bunker empties every afternoon
to $S_{1/2}\,m_{ext}/(C - m_{ext})$, so its stock is daily periodic.
`overflow` integrates any stock above `S_cap` and stays 0 when it never spills.

## Parameters and Lisbon sources

| Parameter | Default | Source |
|---|---|---|
| `kg_per_capita_day` $g$ | 1.4277 kg | 284,412 t collected in 2021 (CML Higiene Urbana) / 545,796 residents (INE Censos 2021) / 365 |
| `population` $N$ | 22,700 | Mid-size Lisbon parish |
| `amplitude` $a$, `t_peak` | 0.5, 20:00 | Assumed evening peak of household disposal |
| `M_cap` | 2 days of generation | Assumed bin capacity |
| `t_shift_mid`, `shift_duration` | 01:00, 8 h | Lisbon collects mostly overnight, about 21:00 to 05:00 |
| `k` | 10 kg/s | Gives a bin-drain time constant $M_{cap}/k$ of about 2 h |
| `capacity` $C$ | 23.33 kg/s | Valorsul São João da Talha: 3 lines × 28 t/h = 2,016 t/day nominal |
| `S_half` $S_{1/2}$ | 20 t | Assumed; the furnace runs at capacity until the bunker is nearly empty |
| `m_ext` | 0 | Set by the generator: annual intake minus modelled generation |
| `e_spec` $e$ | 1.98 MJ/kg | 0.55 MWh of electricity per tonne burned |
| `S_cap` | 6,048 t | Assumed bunker size, 3 days at capacity; keeps plant `fill` near 0.1 |

The city and region models set each plant from its data file:

| Plant | Capacity | Annual intake | External share | Source |
|---|---|---|---|---|
| Valorsul, São João da Talha | 84 t/h (23.33 kg/s) | 662,000 t (design: 84 t/h at 90 % availability) | 9.745 kg/s in the region (Loures, Odivelas, Vila Franca de Xira), 11.973 kg/s for Lisbon alone | EGF technical visit 2020 (28 t/h per line); Valorsul fact sheet 2016 (2,016 t/day nominal) |
| Tratolixo, Trajouce | 17.08 kg/s (peak annual intake 484,690 t in 2008 at 90 % availability) | 469,898 t (INE 2021, Cascais + Oeiras + Sintra + Mafra) | 1.911 kg/s (Mafra) | PAPERSU 2020 Tratolixo |

The generator's waste pre-solve integrates bins, routes and bunker for 20
days and starts every bin and bunker at its 00:00 stock on the daily orbit,
so a week-long run is periodic from the first day.

## Test: `WasteDemoNight`

Santa Maria Maior (10,051), Benfica (35,362) and Marvila (35,479) feed one
plant through three routes, from midnight for two days. Route `k` scales with
population so every bin drains in about 1.8 h.

| Case | Stop | Check | Hand estimate |
|---|---|---|---|
| `evening` | 21:00, day 1 | Benfica `fill` = 0.35 ± 0.02 | 0.047 left at 05:00 + 15.1 h of weighted generation / 48 h ≈ 0.36 |
| `morning` | 06:00, day 2 | Benfica `fill` = 0.05 ± 0.02 | Bins tracking a 1.8 h drain overnight, plus 1 h of generation |
| `two_days` | 48 h | `generated` = 230,979 kg | 80,892 people × 1.4277 kg × 2 days |
| all | | `balance` = 0 ± 1 kg | Generated = in bins + in bunker + burned |

The fill bands don't overlap, so the bins are always emptier at 06:00 than at
21:00. Dropping Benfica's route `k` from 15.6 to 3.0 fails both fill checks.

## Limitations

- The flow follows the fill difference, so a fuller plant than bins would push
  waste back. A large `S_cap` keeps plant `fill` near 0, so it doesn't happen
  at the defaults.
- There's one waste stream. Selective streams (paper, glass, packaging,
  organics, about 25 % of the total) and the organics digester aren't split
  out.
- There are no truck fleets, routes or weekday/weekend schedules. Collection
  is one window at the same time every day.
- Bins never overflow: `fill` can go above 1.
