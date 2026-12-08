# Run the region analyses and write their summaries to results/.
#
# Usage, from the repo root (library environment, no extra packages):
#
#   julia +1.13.2 --project=. scripts/run_region.jl
#
# For each scenario (winter = RegionWinterWeek, summer = RegionSummerDay,
# heatwave = RegionHeatwaveWeek, coldsnap = RegionColdSnapWeek) writes
#
#   results/region_<scenario>_municipalities.csv   CityAnalysis MunicipalitySummary
#   results/region_<scenario>_kpis.csv             CityAnalysis KPITable
#   results/region_<scenario>_hourly.csv           net demand (MW) and people
#                                                  present per municipality, hourly
#
# and results/region_commuters_13h.csv: commuters between the five
# municipalities present at Monday 13:00 in the winter week, against the
# census matrix the generator reads.

using DyadCity, DataFrames, JSON
using DyadCity.CityAnalyses: kpis, municipality_summary, muni_sum, municipalities, od_commuters
using Printf

const ROOT = normpath(joinpath(@__DIR__, ".."))
const OUT = joinpath(ROOT, "results")

function write_df(path, df)
    open(path, "w") do io
        println(io, join(names(df), ","))
        for r in eachrow(df)
            println(io, join([v isa AbstractString ? "\"$(v)\"" : v isa Real ? @sprintf("%.6g", v) : string(v)
                              for v in r], ","))
        end
    end
end

function hourly(d)
    k = findall(t -> abs(mod(t, 3600)) < 1, d.t)
    df = DataFrame("t_h" => d.t[k] ./ 3600)
    for m in municipalities(d)
        df[!, "P_net_MW_$(m)"] = muni_sum(d, "P_net", m)[k] ./ 1e6
    end
    for m in municipalities(d)
        df[!, "people_$(m)"] = round.(muni_sum(d, "N", m)[k])
    end
    df
end

mkpath(OUT)
winter = nothing
for (tag, analysis) in (("winter", RegionWinterWeek), ("summer", RegionSummerDay),
                        ("heatwave", RegionHeatwaveWeek), ("coldsnap", RegionColdSnapWeek))
    println("Running $(nameof(analysis)) ...")
    t0 = time()
    sol = analysis()
    @printf("  solved in %.1f s, retcode %s\n", time() - t0, sol.sol.retcode)
    d = sol.data
    write_df(joinpath(OUT, "region_$(tag)_municipalities.csv"), municipality_summary(d))
    write_df(joinpath(OUT, "region_$(tag)_kpis.csv"), kpis(d))
    write_df(joinpath(OUT, "region_$(tag)_hourly.csv"), hourly(d))
    tag == "winter" && (global winter = d)
end

# Census matrix, as the generator reads it: destination's figure first.
include(joinpath(@__DIR__, "generate_region.jl"))
files = joinpath.(ROOT, "data", ["lisbon.json", "sintra.json", "cascais.json", "oeiras.json", "amadora.json"])
munis = redirect_stdout(devnull) do
    [load_muni(f) for f in files]
end
F = commuter_matrix(munis, Set(m.key for m in munis))
comp = Dict(m.key => m.comp for m in munis)
od = od_commuters(winter)
rows = [(origin = comp[o], destination = comp[dk], census_daily = v,
         model_weekday_13h = round(get(od, (comp[o], comp[dk]), NaN); digits = 1))
        for ((o, dk), v) in sort(collect(F); by = x -> (x[1][2], -x[2]))]
write_df(joinpath(OUT, "region_commuters_13h.csv"), DataFrame(rows))
println("  wrote results/region_*.csv")
