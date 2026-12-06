# Solar

Rooftop PV and a community battery for one parish (`dyad/solar.dyad`).

## What's modelled

| Component | Ports | Role |
|---|---|---|
| `RooftopPV` | `G`, `T_amb` in; `P` out | Lumped rooftop PV array with NOCT cell-temperature derating |
| `SolarBattery` | `P_surplus` in; `P_grid` out | Community battery: soft power limits, SoC taper, round-trip losses |
| `SolarClearSkyIrradiance` | `G` out | Test source: half-sine clear-sky day, 06:00 to 18:00 |
| `SolarDiurnalTemperature` | `T_amb` out | Test source: sinusoidal air temperature, peak at 15:00 |

Tests: `SolarDemoSunnyDay` (irradiance + temperature, PV, 150 kW base load,
battery; one day) and `SolarDemoBatteryCharge` (constant 100 kW surplus;
1 h and 3 days). Analyses: `SolarDemoSunnyDayTransient`,
`SolarDemoBatteryChargeTransient`.

## Equations

PV:

```math
T_\text{cell} = T_\text{amb} + \frac{\text{NOCT} - 20\,^\circ\text{C}}{800}\,G,\qquad
P = \eta_\text{inv}\,P_\text{peak}\,\frac{G}{1000}\,\bigl(1 + \gamma\,(T_\text{cell} - 298.15)\bigr),\qquad
\dot E = P/3600
```

Battery ($x$ = `P_surplus`, $w = \tfrac12(1 + \tanh(x/P_\varepsilon))$,
$\sigma(x, L) = x / (1 + (x/L)^4)^{1/4}$, $\delta$ = `SoC_width`):

```math
P_\text{ch} = w\,\sigma(x, P_\text{ch,max})\,\tfrac12\bigl(1 + \tanh\tfrac{\text{SoC}_\max - \text{SoC}}{\delta}\bigr),\qquad
P_\text{dis} = (1-w)\,\sigma(x, P_\text{dis,max})\,\tfrac12\bigl(1 + \tanh\tfrac{\text{SoC} - \text{SoC}_\min}{\delta}\bigr)
```

```math
3600\,\dot E = \sqrt{\eta_\text{rt}}\,P_\text{ch} + P_\text{dis}/\sqrt{\eta_\text{rt}},\qquad
\text{SoC} = E/E_\max,\qquad P_\text{grid} = x - P_\text{ch} - P_\text{dis}
```

No `ifelse`, no events: the tanh taper makes charging decay exponentially
past `SoC_max`, so SoC creeps up only logarithmically and stays below 1
(about 0.982 after 3 days of continuous surplus with the defaults).

## Parameters and sources

| Parameter | Default | Source |
|---|---|---|
| `P_peak` | 708 kWp | ~17 MWp rooftop PV city-wide (estimate from DGEG 2023 self-consumption, 16.9 GWh/yr) / 24 parishes |
| `eta_inv` | 0.96 | Typical string-inverter + BOS efficiency |
| `gamma` | -0.004 1/K | Typical crystalline-Si power coefficient |
| `NOCT` | 45 °C | Typical module datasheet |
| `E_max` | 2 MWh | Assumed parish community battery (~0.4 h of a summer PV day) |
| `P_charge_max`, `P_discharge_max` | 500 kW | Assumed (~0.25C) |
| `eta_rt` | 0.9 | Typical Li-ion round trip |
| `SoC_min`, `SoC_max`, `SoC_width` | 0.05, 0.95, 0.01 | Operating window |
| `G_peak` (test source) | 900 W/m² | Clear summer noon; PVGIS July GHI 7.63 kWh/m²/day vs 900·24/π = 6.9 |

## Verification

`SolarDemoSunnyDay`: daily PV energy against the analytic integral of the PV
law ($\int g\,dt = 86400/\pi$, $\int g^2 dt = 86400/4$,
$\int g\cos(\omega(t - t_\max))\,dt = 86400/4\cdot\cos(\pi/4)$) gives
4.3018 MWh; the model gives 4.3033 MWh (+0.035 %, from the night clamp
smoothing). Test tolerance ±5 %. SoC excursions outside [0, 1] are
integrated and must be 0; the run spans SoC 0.039 to 0.970.

## Limitations

- Irradiance is used as plane-of-array; no tilt, orientation or shading.
- One lumped array per parish; no clipping at inverter rating.
- Battery has no ageing, self-discharge or C-rate dependent efficiency.
- The synthetic sources are for tests; parish models should use
  `LisbonClimate` from `buildings.dyad`.
