# Water

Bulk supply from EPAL's aqueducts into city service reservoirs, then
through distribution mains to each parish. Defined in `dyad/water.dyad`,
built on `WaterPort` (head $h$ in m, flow $q$ in m³/s, positive into the
component).

## Components

| Component | Ports | What it does |
|---|---|---|
| `WaterSource` | `port` | Fixed head $h = h_{source}$; tracks delivered volume `V_supplied` |
| `WaterReservoir` | `port` | Open tank, $h = z_{base} + \ell$, $A\,\dot\ell = q$ |
| `WaterMain` | `a`, `b` | Linear main, $h_a - h_b = R\,q$ |
| `WaterParishDemand` | `port` | Diurnal, pressure-dependent draw; tracks `V_served` |

## Equations

Diurnal factor (unit daily mean, so a day draws exactly `Q_daily`):

```math
f(t) = 1 + a_1\cos\frac{2\pi(t-t_1)}{86400} + a_2\cos\frac{4\pi(t-t_2)}{86400}
```

Defaults $a_1 = 0.15$, $t_1 = 12$ h, $a_2 = 0.49$, $t_2 = 9$ h give a
night minimum of 0.40 near 03:00, a morning peak of 1.60 near 09:00 and
an evening shoulder of about 1.4.

Pressure-dependent delivery, with pressure head $p = h - z$:

```math
s = \tfrac12\left(1 + \tanh\left(\frac{p - h_{min}}{w} + 2\right)\right),
\qquad q = \frac{Q_{daily}}{86400}\, f(t)\, s
```

$s = 0.98$ at $h_{min}$, $0.5$ at $h_{min} - 2w$, and about $0$ at
$h_{min} - 4w$. It is smooth everywhere, so there are no events.

## Parameters and sources

| Parameter | Default | Source |
|---|---|---|
| `Q_daily` | 6,400 m³/day | ERSAR 2016, 281 L/inhab/day × parish population (INE 2021); city sum 153k m³/day billed, EPAL network input ~200k |
| `h_source` | 150 m | Assumed head of the EPAL aqueduct at the city reservoirs; Lisbon ground runs 0–~200 m |
| `z_base` | 115 m | Assumed, typical of the high reservoirs (Alto da Serafina, Monsanto) |
| `area` | 20,000 m² | Assumed; reservoir volumes are not published |
| `R` | 20 s/m² | Linearised loss of a few km of DN600 main at nominal flow |
| `h_min`, `w` | 20 m, 2 m | Assumed service-pressure threshold (~2 bar) |

## Generated networks

`scripts/generate_region.jl` sizes each aqueduct main so its inflow at the
reservoir's mean level (`h0` in the data) equals the mean demand of the zone.
It then solves the linear network for the two demand harmonics as phasors
and starts every reservoir and parish node at its 00:00 value on that daily
orbit, so each level is back at its start after whole days (the week-long
city and region tests check this to 2 mm). Starting at the mean level
instead leaves a transient with a time constant of area × aqueduct R
(two to three weeks), which shows up as a slow drift over a week.

## Tests

- `WaterDemoNetwork`: source → aqueduct → reservoir → Lumiar (13,020),
  Olivais (9,042) and Santa Maria Maior (2,824 m³/day) over two days. The
  reservoir starts at the level where aqueduct inflow equals the mean
  demand, $\ell_0 = h_{source} - z_{base} - R\,\bar Q$. Checks: mass
  balance $V_{supplied} - V_{served} - A(\ell - \ell_0) = 0$, two days of
  delivery equal $2 \times 24{,}886$ m³, and the level returns to
  $\ell_0$ (it ranges 6.19–6.32 m).
- `WaterDemoLowPressure`: a parish at the half-delivery head receives
  exactly half its daily volume.

## Limitations

- Mains are linear, not Darcy–Weisbach; fit $R$ at the expected flow.
- No pumps, valves or leakage (non-revenue water is 8.5%; scale
  `Q_daily` by 1/0.915 to get network input).
- The reservoir level is not clamped at zero or at overflow.
- Parish elevations are single representative values; they are not in
  the dataset.
