# Run the two Lisbon analyses and write their time series to results/.
#
# Usage, from the repo root (library environment, no extra packages):
#
#   julia +1.13.2 --project=. scripts/run_lisbon.jl
#
# Writes, for each scenario `winter` (LisbonWinterWeek, 7 days from Monday
# 00:00, day 15) and `summer` (LisbonSummerDay, Tuesday and Wednesday, day
# 200), sampled every 15 minutes:
#
#   results/<scenario>_city.csv            city totals, climate, reservoirs
#   results/<scenario>_parish_<var>.csv    one column per parish
#
# and results/parishes.csv with the static per-parish data used by the
# figures. Time is in hours since the start of the run.

using DyadCity, DyadInterface, JSON
using Printf

const ROOT = normpath(joinpath(@__DIR__, ".."))
const OUT = joinpath(ROOT, "results")
const DT = 900.0

data = JSON.parsefile(joinpath(ROOT, "data", "lisbon.json"))
parishes = data["parishes"]
ids = [String(p["id"]) for p in parishes]
reservoirs = [String(r["id"]) for r in data["water"]["reservoirs"]]

# Per-parish series: column name => accessor on the parish subsystem and a
# scale factor to the unit in the column name.
const PARISH_VARS = [
    ("P_net_MW", p -> p.P_net, 1e-6),
    ("P_base_MW", p -> p.P_base, 1e-6),
    ("P_hvac_MW", p -> p.P_hvac, 1e-6),
    ("P_pv_MW", p -> p.P_pv, 1e-6),
    ("battery_SoC", p -> p.battery.SoC, 1.0),
    ("T_in_C", p -> p.T_in, 1.0),
    ("people_N", p -> p.district.N, 1.0),
    ("crowding", p -> p.crowding, 1.0),
    ("water_q_m3h", p -> p.tap.q, 3600.0),
    ("water_head_m", p -> p.p_water, 1.0),
    ("waste_fill", p -> p.fill, 1.0),
]

function write_csv(path, header, cols)
    open(path, "w") do io
        println(io, join(header, ","))
        for i in eachindex(cols[1])
            println(io, join((@sprintf("%.6g", c[i]) for c in cols), ","))
        end
    end
end

function export_run(tag, r)
    m = symbolic_container(r)
    sol = r.sol
    c = m.city
    ts = collect(0.0:DT:sol.t[end])
    th = ts ./ 3600
    series(sym, k = 1.0) = k .* collect(sol(ts; idxs = sym).u)

    for (name, f, k) in PARISH_VARS
        cols = [series(f(getproperty(c, Symbol(id))), k) for id in ids]
        name == "T_in_C" && (cols = [x .- 273.15 for x in cols])
        write_csv(joinpath(OUT, "$(tag)_parish_$(name).csv"), ["t_h"; ids], [[th]; cols])
    end

    sum_over(f) = sum(series(f(getproperty(c, Symbol(id))), 1e-6) for id in ids)
    header = ["t_h", "P_base_MW", "P_hvac_MW", "P_pv_MW", "P_net_MW",
        "P_substations_MW", "P_loss_MW", "E_batt_MWh", "people_present",
        "T_amb_C", "G_Wm2"]
    cols = [th,
        sum_over(p -> p.P_base), sum_over(p -> p.P_hvac), sum_over(p -> p.P_pv),
        series(c.P_net, 1e-6), series(c.P_substations, 1e-6), series(c.P_loss, 1e-6),
        series(c.E_batt, 1e-6), series(c.people_present),
        series(c.climate.T_amb) .- 273.15, series(c.climate.G)]
    for res in reservoirs
        push!(header, "level_$(res)_m")
        push!(cols, series(getproperty(c, Symbol(res)).level))
    end
    write_csv(joinpath(OUT, "$(tag)_city.csv"), header, cols)
    println("  wrote $(tag)_*.csv ($(length(ts)) samples)")
end

mkpath(OUT)

open(joinpath(OUT, "parishes.csv"), "w") do io
    println(io, "id,name,zone,area_km2,population,jobs,z_m,P_peak_Wp,E_annual_MWh,Q_daily_m3,reservoir,kg_per_capita_day")
    for p in parishes
        println(io, join([p["id"], "\"$(p["name"])\"", "\"$(p["zone"])\"", p["area_km2"],
            p["population"], p["jobs"], p["z"], p["P_peak_Wp"], p["E_annual_MWh"],
            p["Q_daily_m3"], p["reservoir"], data["city"]["kg_per_capita_day"]], ","))
    end
end

for (tag, analysis) in (("winter", LisbonWinterWeek), ("summer", LisbonSummerDay))
    println("Running $(nameof(analysis)) ...")
    t0 = time()
    r = analysis()
    @printf("  solved in %.1f s, retcode %s\n", time() - t0, r.sol.retcode)
    export_run(tag, r)
end
