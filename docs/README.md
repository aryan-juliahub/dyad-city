# DyadCity documentation

One page per subsystem: what is modelled, the equations, the parameters
and where their values come from, and the tests that check them.

| Page | Dyad source | Components |
|---|---|---|
| [Power](subsystems/power.md) | `dyad/power.dyad` | `PowerSubstation`, `PowerFeeder`, `PowerParishLoad`, `PowerDemandProfile` |
| [Water](subsystems/water.md) | `dyad/water.dyad` | `WaterSource`, `WaterReservoir`, `WaterMain`, `WaterParishDemand` |
| [Buildings and climate](subsystems/buildings.md) | `dyad/buildings.dyad` | `LisbonClimate`, `BuildingStock`, `ServicesStock` |
| [Solar](subsystems/solar.md) | `dyad/solar.dyad` | `RooftopPV`, `SolarBattery` |
| [Mobility](subsystems/mobility.md) | `dyad/mobility.dyad` | `MobilityDistrict`, `MobilityRoad`, `MobilityMetroLink`, `MobilityGateway` |
| [Waste](subsystems/waste.md) | `dyad/waste.dyad` | `WasteGeneration`, `WasteCollectionRoute`, `WasteTreatmentPlant` |
| [City: `Parish` and `Lisbon`](subsystems/city.md) | `dyad/parish.dyad`, `dyad/lisbon.dyad`, `dyad/lisbon_analyses.dyad` | `Parish`, `Lisbon`, `LisbonWinterWeek`, `LisbonSummerDay` |
| [Coupling with an agent-based simulation](coupling.md) | `dyad/coupling.dyad`, `dyad/lisbon_coupled.dyad`, `dyad/lisbon_coupled_analyses.dyad` | `CoupledDistrict`, `CoupledWasteInflow`, `CoupledEVLoad`, `CoupledParish`, `LisbonCoupled`, `LisbonCoupledDay` |

See also:

- [README](../README.md): overview, results and quickstart.
- [CONTRIBUTING](../CONTRIBUTING.md): compile and test commands, file
  layout, naming rules and the setup gotchas.
- [`data/lisbon.json`](../data/lisbon.json): every per-parish parameter,
  with its source in `meta.sources`.
