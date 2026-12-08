# Buildings and climate

File: `dyad/buildings.dyad`. Public components: `LisbonClimate`,
`BuildingStock`, `ServicesStock`. Analyses: `BuildingsDemoJanuary`, `BuildingsDemoJuly`
(Campo de Ourique, 10,370 households, two days each).

## What is modelled

**`LisbonClimate`** gives outdoor air temperature `T_amb` (K) and global
horizontal irradiance `G` (W/m²). `time = 0` is local solar midnight of
`day_of_year`; the day advances continuously, $d = d_0 + t/86400$.

```math
T_{amb} = \bar T + A_T\cos\tfrac{2\pi(d-d_T)}{365}
 + \big(a_0 + a_1\cos\tfrac{2\pi(d-d_a)}{365}\big)\cos 2\pi\big(\tfrac{t}{86400}-\tfrac{15}{24}\big)
```

```math
\delta = 23.45^\circ \sin\tfrac{2\pi(284+d)}{365},\quad
\cos\theta_z = \sin\varphi\sin\delta + \cos\varphi\cos\delta\cos\omega,\quad
\omega = 2\pi\big(\tfrac{t}{86400}-\tfrac12\big)
```

```math
G = G_{sc}\,K_t(d)\,\tfrac12\Big(\cos\theta_z + \sqrt{\cos^2\theta_z + \varepsilon^2}\Big),\quad
K_t = k_0 + k_1\cos\tfrac{2\pi(d-d_K)}{365}
```

Day length follows from $\delta$ and $\varphi = 38.72^\circ$; the smooth
clamp keeps $G \ge 0$ (about 0.02–0.05 W/m² at night) without events.

**`BuildingStock`** splits the households of a parish by the equipment
they own, using the INE/DGEG/ADENE household energy survey
[ICESD 2020](https://www.ine.pt/xurl/pub/48433981):

- a share $f_{ac}$ = 17.2 % owns reversible split air conditioners (heat
  pumps) that heat and cool. 32.7 % of dwellings used cooling equipment,
  of which 45.4 % used reversible units and 7.3 % cooling-only units;
- the other 82.8 % cannot cool and heat with portable heaters. 81.6 % of
  dwellings heat and 64.8 % of those use electric heaters, 1.6 per home;
  at 2 kW per heater that is $Q_{h,max}$ = 2.04 kW of electric heaters per
  home without a heat pump. A share $f_{el}$ = 40.5 % of the heat these
  homes use is electric: electricity's share of non-biomass space-heating
  energy (50,560 of 124,729 toe, ICESD Fig. 25), since Lisbon flats burn
  little wood. The other heaters (gas, other fuels) are assumed to have
  capacity in the same proportion as the heat they deliver, so all heaters
  together deliver at most $Q_{h,max}/f_{el}$ = 5.04 kW. The electric draw
  of these homes then saturates at exactly the 2.04 kW of electric heaters
  that ICESD counts. An earlier version capped all-fuel heat at 2.04 kW,
  which applied the 40.5 % twice: the electric draw stopped at 0.83 kW per
  home and region-wide heating flat-topped near 525 MW in the cold snap.

Each group $g$ is one lumped zone per household:

```math
C\,\dot T_g = \big(UA + UA_{vent}\,s(T_g - T_{amb})\,s(T_g - T_{vent})\big)(T_{amb}-T_g) + Q_{int} + A_{sol}G + q_g
```

with $s(x) = \tfrac12(1+\tanh x)$: windows open when the home is warmer
than both 24 °C and outdoors. Heating and cooling are proportional
controllers with smooth saturation at the installed capacity,

```math
q = Q_{max}\,\mathrm{sat}\!\big(K(T_{set}-T_g)/Q_{max}\big),\quad
\mathrm{sat}(u) = \mathrm{pos}(u) - \mathrm{pos}(u-1),\quad
\mathrm{pos}(x) = \tfrac12\big(x + \sqrt{x^2+\varepsilon^2}\big)
```

heat pumps at $Q_{c,max}$ = 7 kW (2.0 units per home × 3.5 kW, ICESD
Fig. 37) in both modes, portable heaters at $Q_{h,max}/f_{el}$ (all fuels).
The saturation is smooth ($\varepsilon$ = 1 % of capacity), so the solver
sees no corner when the heaters reach full output. Heat-pump COP is a fixed fraction of the Carnot COP
across the lift between indoor and outdoor air plus $\Delta T_{hx}$ = 10 K
per heat exchanger (the lift is floored smoothly at 15 K),

```math
\mathrm{COP}_h = \eta_h\frac{T_{h,set}+\Delta T_{hx}}{T_{h,set}-T_{amb}+2\Delta T_{hx}},\qquad
\mathrm{COP}_c = \eta_c\frac{T_{c,set}-\Delta T_{hx}}{T_{amb}-T_{c,set}+2\Delta T_{hx}}
```

with $\eta$ set so the COP equals `COP` = 3.0 at the EN 14511 rating points
(7 °C outdoor / 20 °C indoor heating, 35 °C / 27 °C cooling). That gives
2.7 at 3 °C, 3.6 at 12 °C, 3.7 at 28 °C and 2.6 at 38 °C. Electricity is

```math
P_{elec} = \frac{Q_{hp}}{\mathrm{COP}_h} + \frac{Q_c}{\mathrm{COP}_c} + f_{el}\,Q_{h,noac}
```

Heat the equipment cannot deliver shows as indoor temperature drift. `DH`
integrates the household-mean distance outside the 18–26 °C comfort band
(K·h). `Q_unmet` (W) is the steady heat each group would need to hold
$T_{h,set}$, $UA(T_{h,set}-T_{amb}) - Q_{int} - A_{sol}G$, beyond its
installed capacity, summed over the stock; `CityAnalysis` reports its peak
and energy as the unmet-heating KPI. It stays at zero in the January cold
snap: at 3 °C a home needs about 2.4 kW of heat, under the 5.04 kW of
heaters. Homes start at `T_in0`, moved to where their controller already
covers the load when `T_in0` is inside the band the equipment holds.

Over a typical year one household uses 666.5 kWh of HVAC electricity
(`BuildingsYearTest`). `Parish` removes `households` × 666.5 kWh from
`E_annual` before shaping the base demand, so the parish's annual energy
is still `E_annual`. ICESD's national average is 212 kWh per dwelling
(heating 138, cooling 74); Lisbon's is higher here because flats heat with
electricity rather than wood.

## Services buildings: `ServicesStock`

Offices, shops, schools, hotels and public services of a parish, as one
lumped zone per m² of air-conditioned floor area $A$:

```math
c\,\dot T = \big(ua_{env} + on\,(ua_{fresh} + ua_{econ}\,s(T-T_{amb})\,s(T-T_{econ}))\big)(T_{amb}-T)
 + q_{base} + q_{occ}\,occ + a_{sol}G + (Q_h - Q_c)/A
```

- **Floor area.** `Parish` gives the stock $A$ = `jobs` × `a_job_ac` =
  20 m² of air-conditioned floor per job. ELPRE 2021 (RCM 8-A/2021, Table 13)
  plans the renovation of 233.7 M m², the whole non-residential (commerce and
  services) stock. Over about 3.4 M services jobs that is about 67 m² per job,
  and we take 30 % of it as served by central air conditioning. Large
  buildings, nearly all air-conditioned, hold most of that area. ESTIMATED:
  no Portuguese m²-per-job statistic was found. The value is checked against
  the E-REDES summer and winter substation peaks below.
- **Occupancy** is the `MobilityDistrict` working day (08:00–18:00 ramps,
  weekends at 36 %, same `t_week` clock) times `presence` = people present /
  people expected (`district.N / district.N_target`).
- **Plant** runs 07:00–19:00 on the same weekly clock. Its ramps are wider
  (`beta_on` = 1.5) because start times differ between buildings.
  Reversible chillers and heat pumps hold 20 °C / 25 °C (the RECS reference
  conditions) with a proportional controller (100 W/(m²K)) and smooth
  saturation at 40 W/m² heating and 100 W/m² cooling. COP and EER follow
  the outdoor temperature as for the homes, 3.0 at the EN 14511 points.
- **Losses and gains.** Envelope 0.8 W/(m²K); fresh air 0.6 W/(m²K) while
  the plant runs (0.8 l/s per m², 40 % heat recovery); an economiser adds up
  to 3 W/(m²K) when the building is above 23 °C and warmer than outdoors.
  Heat capacity 165 kJ/(m²K) (ISO 13790 medium). Gains: standby 3 W/m²,
  occupants, lights and equipment 20 W/m² at full occupancy, solar aperture
  0.03 m² per m² of floor.

`ServicesYearTest` integrates 1 m² through a typical year: 52.4 kWh/m² of
cooling, almost no heating, and **12.64 kWh/m² of electricity**
(`Parish.e_hvac_services`). The heating is near zero because the gains
cover the losses whenever the plant runs. Fans and pumps are not included
and stay in the base profile.

**Annual energy is carved out of the non-domestic part.** `Parish` takes
`E_hvac_services` = `jobs` × 20 m² × 12.64 kWh off the base demand, next to
the housing stock's `households` × 666.5 kWh. Each parish's annual total
therefore stays `E_annual` in a typical year. Per municipality, the
services HVAC is a small share of DGEG 2023 "Não doméstico" + "Edifícios do
Estado" electricity (dgeg-ect-2023.xlsx). The generator prints this check:

| Municipality | Jobs | Services HVAC (MWh/yr) | DGEG non-domestic + state (MWh) | Share | Largest share of a parish's base |
|---|---|---|---|---|---|
| Lisbon | 559,800 | 141,517 | 1,903,370 | 7.4 % | 21.7 % (Santo António) |
| Sintra | 106,261 | 26,863 | 306,777 | 8.8 % | 4.4 % |
| Cascais | 73,390 | 18,553 | 283,243 | 6.6 % | 3.2 % |
| Oeiras | 83,714 | 21,163 | 356,790 | 5.9 % | 4.4 % |
| Amadora | 51,040 | 12,903 | 176,970 | 7.3 % | 3.5 % |

Lisbon's per-parish `E_annual` splits the non-domestic sectors by
population, which understates the business districts. That is why Santo
António's services HVAC is a fifth of its base. Every base demand stays
positive.

**Check against measured peaks.** E-REDES open data "Cargas nas
Subestações" (2025) gives each HV/MV substation's natural load in winter
and in summer. Summed over each municipality's substations:

| | Lisbon | Oeiras | Amadora | Sintra | Cascais |
|---|---|---|---|---|---|
| E-REDES summer / winter peak, 2025 | 1.03 (13 of 23 substations peak in summer) | 0.82 | 0.73 | 0.71 | 0.66 |
| Model, normal July / January | 0.92 | 0.86 | 0.82 | 0.82 | 0.83 |
| Model, heatwave (+8 K) / January | 1.14 | 0.97 | 0.92 | 0.91 | 0.90 |

Nationally REN's annual peak is always a winter evening (9,739 MW on
8 Jan 2024; 9,395 MW on 3 Dec 2025). The summer record is 8,493 MW
(2 Jul 2026), about 83 % of winter. Lisbon is the exception: its business
districts make it summer-peaking at midday, and the model reproduces that.
Outside Lisbon the model's summer peaks are 5–15 points higher than
E-REDES. Those municipalities have proportionally fewer air-conditioned
jobs than the uniform 20 m² per job assumes.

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
| `T_heat_set`, `T_cool_set` | 18.5 °C, 25.5 °C | Heated homes kept just inside the 18 °C comfort edge; typical cooling set point |
| `COP` | 3 | Stock-average split unit at the EN 14511 rating points |
| `f_ac` | 0.172 | ICESD 2020: 32.7 % of dwellings cool × (45.4 % + 7.3 %) with air conditioning |
| `Q_cool_max` | 7 kW | ICESD 2020: 2.0 reversible units per equipped home × 3.5 kW |
| `Q_heat_max` | 2.04 kW | Electric heaters. ICESD 2020: 81.6 % × 64.8 % of dwellings use 1.6 electric heaters, × 2 kW, over the 82.8 % without a heat pump. All fuels: `Q_heat_max / f_heat_elec` |
| `f_heat_elec` | 0.405 | ICESD 2020: electricity / non-biomass space-heating energy |
| `K_per_household` | 5000 W/K | Keeps the controller offset under 0.5 K at full load |
| `UA_vent`, `T_vent` | 170 W/K, 24 °C | About 2 air changes per hour with windows open |
| `Q_int`, `A_sol` | 300 W, 1.5 m² | Occupants + appliances; window area × SHGC × shading |
| `T_comfort_min`, `T_comfort_max` | 18 °C, 26 °C | Comfort band for `DH` |

## Demo results (two-day means, Campo de Ourique)

| | January (day 15) | July (day 196) |
|---|---|---|
| Outdoor mean | 11.82 °C (IPMA 11.6) | 23.07 °C (IPMA 23.1) |
| Daily irradiation | 2.23 kWh/m² (PVGIS 2.24) | 7.62 kWh/m² (PVGIS 7.63) |
| Indoor mean | 18.35 °C | 25.27 °C |
| HVAC power per household | 285 W (heating) | 10 W (cooling, 17 % of homes) |
| Parish HVAC energy | ≈ 71 MWh/day | ≈ 2.5 MWh/day |

The parish uses about 321 MWh/day of electricity on average, so heating
is about a fifth of it in January; cooling is under 1 % in July because
few homes can cool.

## Limitations

- Services buildings are one lumped zone per parish with national,
  uniform floor area per job; no fans, pumps, lifts or lighting response.
- Two lumped zones per parish (with and without air conditioning): no
  spread in building age, orientation or occupancy, and equipment shares
  are national ICESD 2020 figures, not Lisbon-specific ones.
- Heating runs whenever a home is below its set point; real Portuguese
  homes heat intermittently, so the evening heating peak is not resolved.
- Temperature is a single annual harmonic (spring is ~1.4 K too cold and
  autumn too warm); irradiance is a deterministic mean-cloudiness day, so
  peaks are lower and nights cleaner than on real clear days.
- Constant internal gains; no humidity, latent load or hot water.
- Solar time, no daylight saving.
