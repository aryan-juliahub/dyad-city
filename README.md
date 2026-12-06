# DyadCity

A Dyad component library for modelling a city: power, water, buildings,
solar, mobility, waste, and how they combine at the parish and city
(Lisbon) level.

Dyad sources live in `dyad/`. The compiler writes Julia code to
`generated/`. Don't edit or rename that folder: the compiler deletes
anything in it that it didn't write.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the compile and test commands,
file layout, and naming rules.

## Try it

```julia
using DyadCity, DyadInterface
r = SmokeWaterTransient()               # two tanks joined by a pipe
m = symbolic_container(r)
r.sol[m.tank1.level][end]               # ≈ 1.0
```
