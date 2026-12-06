# Buildings and climate

File: `dyad/buildings.dyad`. Public components: `LisbonClimate`,
`BuildingStock`. Analyses: `BuildingsDemoJanuary`, `BuildingsDemoJuly`
(Campo de Ourique, 10,370 households, two days each).

## What is modelled

**`LisbonClimate`** gives outdoor air temperature `T_amb` (K) and global
horizontal irradiance `G` (W/m²). `time = 0` is local solar midnight of
`day_of_year`; the day advances continuously, $d = d_0 + t/86400$.

$$
T_{amb} = \bar T + A_T\cos\tfrac{2\pi(d-d_T)}{365}
 + \big(a_0 + a_1\cos\tfrac{2\pi(d-d_a)}{365}\big)\cos 2\pi\big(\tfrac{t}{86400}-\tfrac{15}{24}\big)
$$

$$
\delta = 23.45^\circ \sin\tfrac{2\pi(284+d)}{365},\quad
\cos\theta_z = \sin\varphi\sin\delta + \cos\varphi\cos\delta\cos\omega,\quad
\omega = 2\pi\big(\tfrac{t}{86400}-\tfrac12\big)
$$

$$
G = G_{sc}\,K_t(d)\,\tfrac12\Big(\cos\theta_z + \sqrt{\cos^2\theta_z + \varepsilon^2}\Big),\quad
K_t = k_0 + k_1\cos\tfrac{2\pi(d-d_K)}{365}
$$

Day length follows from $\delta$ and $\varphi = 38.72^\circ$; the smooth
clamp keeps $G \ge 0$ (about 0.02–0.05 W/m² at night) without events.

**`BuildingStock`** lumps all households of a parish into one heat
capacity $NC$ with conductance $N\,UA$ to `T_amb`, gains from occupants and
sun, and proportional heating/cooling with smooth saturation:

$$
NC\,\dot T_{in} = N\,UA\,(T_{amb}-T_{in}) + N(Q_{int} + A_{sol}G) + Q_h - Q_c
$$

$$
u_h = \tfrac{K(T_{h,set}-T_{in})}{Q_{h,max}},\quad
Q_h = N Q_{h,max}\,\mathrm{sat}(u_h),\quad
\mathrm{sat}(u) = \mathrm{pos}(u) - \mathrm{pos}(u-1),\quad
\mathrm{pos}(x) = \tfrac12\big(x + \sqrt{x^2+\varepsilon^2}\big)
$$

(cooling symmetric with $u_c = K(T_{in}-T_{c,set})/Q_{c,max}$), and
$P_{elec} = (Q_h + Q_c)/\mathrm{COP}$. Built from ThermalComponents
`HeatCapacitor`, `ThermalConductor`, `PrescribedTemperature`,
`PrescribedHeatFlow`.

## Parameters and sources

| Parameter | Default | Source / reasoning |
|---|---|---|
| `T_mean`, `T_amp`, `day_T_peak` | 290.61 K, 5.739 K, 209.4 | Least-squares annual sinusoid through the 12 IPMA 1981–2010 monthly means (Lisboa Geofísico); max monthly error 1.4 K (Apr/Oct) |
| `dT_day_mean`, `dT_day_amp`, `day_dT_peak` | 3.944 K, 0.817 K, 188.2 | Same fit to half of (mean max − mean min): 3.2 K in January, 4.8 K in July |
| `hour_T_peak` | 15 h | Typical afternoon maximum |
| `Kt_mean`, `Kt_amp`, `day_Kt_peak` | 0.5863, 0.065, 199.6 | Monthly clearness index = PVGIS v5.2 SARAH horizontal kWh/m²/day ÷ modelled extraterrestrial daily total; sinusoid fit. Monthly daily totals reproduced within −5.7 % … +7.5 % |
| `households` | 10,100 | Mid-size parish; demos use INE Censos 2021 for Campo de Ourique (10,370) |
| `UA_per_household` | 180 W/K | Old, poorly insulated masonry flats (single glazing, leaky windows) |
| `C_per_household` | 2.4e7 J/K | Gives $C/UA \approx 1.5$ days |
| `T_heat_set`, `T_cool_set` | 19.5 °C, 25.5 °C | Typical Portuguese set points |
| `COP` | 3 | Air-to-air heat pump / split AC |
| `K_per_household`, `Q_heat_max`, `Q_cool_max` | 1000 W/K, 1.5 kW, 1.5 kW | One small split unit per household |
| `Q_int`, `A_sol` | 300 W, 1.5 m² | Occupants + appliances; window area × SHGC × shading |

## Demo results (two-day means, Campo de Ourique)

| | January (day 15) | July (day 196) |
|---|---|---|
| Outdoor mean | 11.82 °C (IPMA 11.6) | 23.07 °C (IPMA 23.1) |
| Daily irradiation | 2.23 kWh/m² (PVGIS 2.24) | 7.62 kWh/m² (PVGIS 7.63) |
| Indoor mean | 18.68 °C | 25.68 °C |
| HVAC power per household | 274 W (heating) | 108 W (cooling) |
| Parish HVAC energy | ≈ 68 MWh/day | ≈ 27 MWh/day |

The parish uses about 321 MWh/day of electricity on average, so heating
is about a fifth of it in January.

## Limitations

- One lumped zone for the whole parish: no spread in building age,
  orientation or occupancy, and every household is assumed equipped with
  HVAC (no unheated homes, which overstates heating in energy-poor
  households).
- `BuildingStock` computes its solar gains from an internal
  `LisbonClimate`; set its `day_of_year` to match the climate block that
  drives `T_amb`.
- Temperature is a single annual harmonic (spring is ~1.4 K too cold and
  autumn too warm); irradiance is a deterministic mean-cloudiness day, so
  peaks are lower and nights cleaner than on real clear days.
- Constant internal gains and COP; no humidity, latent load or hot water.
- Solar time, no daylight saving.
