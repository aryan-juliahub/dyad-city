# Power

Aggregate distribution model of Lisbon's 10 kV network, in `dyad/power.dyad`.
Dyad's standard library has no AC power-system components, so the grid is a
DC-equivalent network on the built-in `Pin`: voltages and currents stand for
the real-power part of the flow.

## Components

| Component | Ports | Key parameters |
|---|---|---|
| `PowerSubstation` | `p`, `n` (`Pin`) | `V_nom` = 10 kV, `R_int` = 0.02 Ω |
| `PowerFeeder` | `p`, `n` (`Pin`) | `length` = 3000 m, `r_per_length` = 1.25e-4 Ω/m, `n_parallel` = 6, `R` = r·length/n |
| `PowerParishLoad` | `p`, `n` (`Pin`), `P` (`RealInput`, W) | `V_min` = 7 kV, `V_eps` = 10 V |
| `PowerDemandProfile` | `P` (`RealOutput`, W) | `E_annual` = 120 GWh/yr, `peak_ratio` = 1.6, `d_weekend` = 0.1, `t_start` = 0 s |

Each two-pin component also integrates its energy (`E` or `E_loss`, J), so a
multi-day run reports delivered energy and losses directly.

## Equations

Substation, with current $i$ leaving through `p`:

```math
v = V_\mathrm{nom} - R_\mathrm{int}\, i, \qquad P = v\,i
```

Feeder: $v_\mathrm{drop} = R\,i$, $P_\mathrm{loss} = R\,i^2$, with
$R = r\,\ell / n_\mathrm{parallel}$.

Parish load. Constant power above $V_\mathrm{min}$, constant impedance below
it, joined by a smooth maximum so the current stays finite as $v \to 0$:

```math
v_\mathrm{lim} = \tfrac12\left(v + V_\mathrm{min} + \sqrt{(v - V_\mathrm{min})^2 + V_\varepsilon^2}\right), \qquad i = \frac{P\,v}{v_\mathrm{lim}^2}
```

Demand profile, with $\theta = 2\pi (t + t_\mathrm{start}) / 86400$ and $t = 0$ at Monday 00:00:

```math
P = \bar P\,\bigl(1 + k\,g(\theta)\bigr)\,\frac{1 - d\,w(t)}{1 - d\,\bar w}, \qquad \bar P = \frac{E_\mathrm{annual}}{8760\ \mathrm{h}}
```

```math
g(\theta) = \sum_{n=1}^{4} a_n \cos n\theta + b_n \sin n\theta, \qquad k = \mathrm{peak{\_}ratio}\,(1 - d\,\bar w) - 1
```

$g$ has zero mean and a maximum of 1 at 20:05. It was fitted to an hourly
Portuguese urban weekday shape: a trough near 04:20, a morning shoulder from
10 to 12 h, a mid-afternoon dip and the evening peak. $w$ is a smooth
weekend indicator,
$w = \tfrac12\bigl(1 + \tanh((\cos(2\pi(t - 6\,\mathrm{d})/7\,\mathrm{d}) - \cos(2\pi/7))/0.05)\bigr)$,
whose weekly mean is $\bar w = 0.285277$. With the defaults:

- the weekday evening peak is $1.600\,\bar P$
- the weekday night trough is $0.55\,\bar P$
- the weekend trough is $0.50\,\bar P$
- the weekly mean is $1.0000\,\bar P$, so a year integrates to $E_\mathrm{annual}$

## Lisbon sources

| Quantity | Value | Source |
|---|---|---|
| City electricity | 3,059 GWh/yr | DGEG 2023 (provisional) |
| Parish electricity | `electricity_MWh_per_year` (for example Arroios 174,281 MWh) | DGEG total split by households and population (estimated) |
| Peak ratio | 1.6 ≈ 560 MW / 349 MW mean | estimated peak, load factor 0.62 |
| Default `E_annual` | 120 GWh/yr | typical mid-size parish |
| Feeder cable | 240 mm² Al XLPE, 0.125 Ω/km, ~400 A per circuit | typical 10 kV urban cable |

## Test

`PowerDemoThreeParishes` connects one substation to Arroios and Avenidas Novas
over a 3 km feeder with 14 circuits, and to Belém over a 6 km feeder with 5
circuits. Expected values come from an independent Newton solve of the same
network.

- **One week:** each parish draws $E_\mathrm{annual} \cdot 7/365$. The end-of-week bus voltages match.
- **Tuesday evening peak:** each load equals $1.6\,\bar P$. The lowest bus is 9.60 kV (−4 %), inside ±10 %.
- **Both cases:** `P_balance` = substation power − loads − line losses = 0.

Line losses are about 1.2 % of the energy delivered.

## Limitations

- There is no reactive power, phase angle or frequency. Voltage drops are resistive only and understate real AC drops.
- One aggregate load per parish. There is no low-voltage network and there are no secondary substations.
- The profile has no seasonal swing and no holidays. `peak_ratio` scales the whole daily shape, so the trough moves with it.
- Rail and metro traction (184 GWh/yr) is not part of the parish loads.
