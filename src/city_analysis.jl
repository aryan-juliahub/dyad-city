"""
`CityAnalysis`: a transient run of a whole city, reported as city indicators.

The Dyad declaration is in `dyad/city_analysis.dyad`.
"""
module CityAnalyses

export AbstractCityAnalysisSpec, CityAnalysisSpec, CityAnalysisSolution, CityData,
    AbstractFocusedTransientSpec, FocusedTransientSpec, FocusedTransientSolution,
    find_components, kpis, parish_summary, municipality_summary, city_timeseries

using DyadInterface: DyadInterface, AbstractAnalysisSpec, AbstractAnalysisSolution,
    AnalysisSolutionMetadata, ArtifactMetadata, ArtifactType, TransientAnalysisSpec,
    TransientAnalysisSolution, PlotlyVisualizationSpec, ODEAlg, symbolic_container
using ModelingToolkit: ModelingToolkit, System, SymbolicT
using DataFrames: DataFrame
using RecipesBase: RecipesBase, @recipe, @series, plot
import JSON

abstract type AbstractCityAnalysisSpec <: AbstractAnalysisSpec end

@kwdef struct CityAnalysisSpec{M} <: AbstractCityAnalysisSpec
    name::Symbol = :CityAnalysis
    model::M
    overrides::Dict{SymbolicT, SymbolicT} = Dict{SymbolicT, SymbolicT}()
    __system::Union{Nothing, System} = nothing
    alg::ODEAlg.Type = ODEAlg.Auto()
    start::Float64 = 0.0
    stop::Float64
    abstol::Float64 = 1e-6
    reltol::Float64 = 1e-6
    dtmax::Float64 = 0.0
    sample_dt::Float64 = 900.0
    h_service::Float64 = 20.0
end

"""
Everything the city artifacts need, sampled on one time grid.

`city` holds city-wide series, `parish` holds one column per parish (rows are
times), `groups` holds one column per member of a component group (reservoirs,
substations, gateways). `muni` names the municipality of each parish: the type
of the component that holds it, so a region of several municipalities is broken
down per municipality.
"""
struct CityData
    name::Symbol
    t::Vector{Float64}
    t_week::Float64
    parishes::Vector{String}
    labels::Vector{String}
    muni::Vector{String}
    params::Dict{String, Vector{Float64}}
    city::Dict{String, Vector{Float64}}
    parish::Dict{String, Matrix{Float64}}
    groups::Dict{String, Tuple{Vector{String}, Matrix{Float64}}}
    h_service::Float64
end

struct CityAnalysisSolution <: AbstractAnalysisSolution
    spec::CityAnalysisSpec
    transient::TransientAnalysisSolution
    data::CityData
end

Base.nameof(sol::CityAnalysisSolution) = sol.spec.name

# Fields of the wrapped transient solution (`sol`, `prob`, ...) read through.
function Base.getproperty(s::CityAnalysisSolution, n::Symbol)
    n in fieldnames(CityAnalysisSolution) ? getfield(s, n) : getproperty(getfield(s, :transient), n)
end

function DyadInterface.run_analysis(spec::CityAnalysisSpec)
    tspec = TransientAnalysisSpec(; spec.name, spec.model, spec.overrides, spec.__system,
        spec.alg, spec.start, spec.stop, spec.abstol, spec.reltol, spec.dtmax)
    tr = DyadInterface.run_analysis(tspec)
    CityAnalysisSolution(spec, tr, city_data(spec, tr))
end

DyadInterface.symbolic_container(sol::CityAnalysisSolution) = symbolic_container(sol.transient)

# ---------------------------------------------------------------------------
# Discovering the city in the model

function component_type(s)
    md = ModelingToolkit.get_gui_metadata(s)
    (md === nothing || md.type === nothing) && return :none
    Symbol(last(split(string(md.type), '.')))
end

"""
Paths to every subcomponent grouped by component type (parishes are leaves), and
the type of the component at each path.
"""
function find_components(model)
    found = Dict{Symbol, Vector{Vector{Symbol}}}()
    types = Dict{Vector{Symbol}, Symbol}(Symbol[] => component_type(model))
    function walk(s, path)
        for c in ModelingToolkit.get_systems(s)
            p = [path; nameof(c)]
            ty = component_type(c)
            types[p] = ty
            push!(get!(found, ty, Vector{Symbol}[]), p)
            ty === :Parish || walk(c, p)
        end
    end
    walk(model, Symbol[])
    found, types
end

"""Municipality name for a component path: the type of its holder, or its name."""
function municipality(types, path, holders)
    parent = path[1:(end - 1)]
    ty = get(types, parent, :none)
    same = count(h -> get(types, h, :none) === ty, holders)
    if ty === :none || same > 1
        isempty(parent) ? "City" : pretty(string(last(parent)))
    else
        string(ty)
    end
end

symbol_at(sys, path) = foldl(getproperty, path; init = sys)

"""Display names for parish ids, from any `data/*.json` that lists parishes."""
function parish_names()
    names = Dict{String, String}()
    dir = normpath(joinpath(@__DIR__, "..", "data"))
    isdir(dir) || return names
    for f in readdir(dir; join = true)
        endswith(f, ".json") || continue
        d = try
            JSON.parsefile(f)
        catch
            continue
        end
        collect_names!(names, d)
    end
    names
end

function collect_names!(names, d)
    if d isa AbstractDict
        if haskey(d, "id") && haskey(d, "name") && haskey(d, "population")
            names[string(d["id"])] = string(d["name"])
        end
        foreach(v -> collect_names!(names, v), values(d))
    elseif d isa AbstractVector
        foreach(v -> collect_names!(names, v), d)
    end
    names
end

pretty(id) = join(uppercasefirst.(split(id, '_')), ' ')

"""Sample `syms` on `ts`; a symbol the solution cannot resolve gives a NaN column."""
function sample(sol, ts, syms)
    out = fill(NaN, length(ts), length(syms))
    isempty(syms) && return out
    try
        u = sol(ts; idxs = syms).u
        for (i, row) in enumerate(u)
            out[i, :] .= row
        end
    catch
        for (j, s) in enumerate(syms)
            try
                out[:, j] .= sol(ts; idxs = s).u
            catch
            end
        end
    end
    out
end

function param_value(sol, sym)
    try
        Float64(sol.ps[sym])
    catch
        NaN
    end
end

const PARISH_VARS = [
    "P_net" => (:P_net,), "P_base" => (:P_base,), "P_hvac" => (:P_hvac,),
    "P_pv" => (:P_pv,), "N" => (:district, :N), "head" => (:p_water,),
    "fill" => (:fill,), "T_in" => (:T_in,), "v" => (:load, :v),
    "q" => (:tap, :q), "V_served" => (:tap, :V_served),
    "M_bins" => (:bins, :M), "M_generated" => (:bins, :M_generated),
    "V_store" => (:storage, :V), "SoC" => (:battery, :SoC),
    "DH" => (:stock, :DH), "T_ac" => (:stock, :T_ac), "T_noac" => (:stock, :T_noac),
    "P_hvac_res" => (:P_hvac_res,), "P_hvac_svc" => (:P_hvac_svc,),
    "Q_unmet" => (:Q_heat_unmet,), "T_svc" => (:T_svc,),
]

const PARISH_PARAMS = ["population" => :population, "jobs" => :jobs, "z" => :z,
    "h_min" => :h_min, "t_week" => :t_week, "households" => :households]

"""Comfort band of the housing stock (K), as in `BuildingStock`."""
const COMFORT_BAND = (291.15, 299.15)

const GROUPS = [
    ("reservoir_level", :WaterReservoir, :level),
    ("reservoir_V", :WaterReservoir, :V),
    ("substation_P", :PowerSubstation, :P),
    ("feeder_loss", :PowerFeeder, :P_loss),
    ("gateway_C", :MobilityGateway, :C),
    ("source_V", :WaterSource, :V_supplied),
    ("plant_S", :WasteTreatmentPlant, :S),
    ("plant_processed", :WasteTreatmentPlant, :M_processed),
    ("plant_external", :WasteTreatmentPlant, :M_external),
    ("od_transferred", :MobilityCommuterFlow, :transferred),
]

"""
Paths of the components of type `ty`. Substations are the ones feeding the
distribution grid: an HV/MV substation counts, and the grid supply point
(a `PowerSubstation` holding HV/MV substations beside it) does not.
"""
function group_paths(comps, ty)
    paths = get(comps, ty, Vector{Symbol}[])
    ty === :PowerSubstation || return paths
    hv = get(comps, :PowerHVSubstation, Vector{Symbol}[])
    supply = Set(p[1:(end - 1)] for p in hv)
    [filter(p -> !(p[1:(end - 1)] in supply), paths); hv]
end

function city_data(spec::CityAnalysisSpec, tr)
    sol = DyadInterface.rebuild_sol(tr)
    sys = symbolic_container(tr)
    comps, types = find_components(spec.model)
    ppaths = get(comps, :Parish, Vector{Symbol}[])
    isempty(ppaths) && error("CityAnalysis found no `Parish` components in $(spec.name).")
    ids = [string(last(p)) for p in ppaths]
    allunique(ids) || (ids = [join(string.(p), '.') for p in ppaths])
    names = parish_names()
    holders = unique(p[1:(end - 1)] for p in ppaths)
    multi = length(holders) > 1
    muni = [municipality(types, p, holders) for p in ppaths]
    labels = map(enumerate(ppaths)) do (i, p)
        base = get(names, string(last(p)), pretty(string(last(p))))
        multi ? "$(base) ($(muni[i]))" : base
    end

    t0, t1 = sol.t[begin], sol.t[end]
    ts = collect(t0:(spec.sample_dt):t1)
    ts[end] < t1 && push!(ts, t1)

    psys = [symbol_at(sys, p) for p in ppaths]
    parish = Dict{String, Matrix{Float64}}()
    for (key, path) in PARISH_VARS
        syms = Any[]
        ok = true
        for ps in psys
            s = try
                symbol_at(ps, collect(path))
            catch
                ok = false
                break
            end
            push!(syms, s)
        end
        ok && (parish[key] = sample(sol, ts, syms))
    end
    params = Dict{String, Vector{Float64}}()
    for (key, name) in PARISH_PARAMS
        params[key] = [param_value(sol, getproperty(ps, name)) for ps in psys]
    end
    if haskey(parish, "N") && any(isnan, params["population"])
        params["population"] = parish["N"][1, :]
    end

    # Top-level groups only: a reservoir inside a parish is that parish's storage.
    groups = Dict{String, Tuple{Vector{String}, Matrix{Float64}}}()
    for (key, ty, var) in GROUPS
        paths = group_paths(comps, ty)
        isempty(paths) && continue
        syms = Any[]
        gnames = String[]
        for p in paths
            s = try
                getproperty(symbol_at(sys, p), var)
            catch
                continue
            end
            push!(syms, s)
            short = key == "od_transferred" ? string(last(p)) :
                    pretty(replace(string(last(p)), r"^(res|se|gw|src)_" => ""))
            holder = p[1:(end - 1)]
            push!(gnames, multi && holder in holders ? "$(municipality(types, p, holders)): $(short)" : short)
        end
        isempty(syms) || (groups[key] = (gnames, sample(sol, ts, syms)))
    end

    city = Dict{String, Vector{Float64}}()
    for (key, ty, var) in (("T_amb", :LisbonClimate, :T_amb), ("G", :LisbonClimate, :G))
        paths = get(comps, ty, Vector{Symbol}[])
        isempty(paths) && continue
        s = try
            getproperty(symbol_at(sys, first(paths)), var)
        catch
            continue
        end
        city[key] = vec(sample(sol, ts, [s]))
    end
    for (key, m) in parish
        key in ("head", "fill", "T_in", "v", "SoC", "DH", "T_ac", "T_noac", "T_svc") && continue
        city[key] = vec(sum(m; dims = 2))
    end
    for (key, (_, m)) in groups
        key == "reservoir_level" && continue
        city[key] = vec(sum(m; dims = 2))
    end

    tw = params["t_week"]
    t_week = isempty(tw) || isnan(tw[1]) ? 0.0 : tw[1]
    CityData(spec.name, ts, t_week, ids, labels, muni, params, city, parish, groups, spec.h_service)
end

# ---------------------------------------------------------------------------
# Indicators

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

function clock(d::CityData, t)
    tw = d.t_week + t
    day = mod(floor(Int, tw / 86400), 7)
    s = round(Int, mod(tw, 86400) / 60)
    string("day ", floor(Int, (t - d.t[1]) / 86400) + 1, " (", WEEKDAYS[day + 1], ") ",
        lpad(s ÷ 60, 2, '0'), ":", lpad(s % 60, 2, '0'))
end

trapz(t, y) = sum((t[i + 1] - t[i]) * (y[i + 1] + y[i]) / 2 for i in 1:(length(t) - 1))

has(d::CityData, k) = haskey(d.city, k) && !any(isnan, d.city[k])

function kpis(d::CityData)
    rows = NamedTuple{(:indicator, :value, :unit, :where_when), Tuple{String, Float64, String, String}}[]
    add(name, v, unit, w = "") = push!(rows, (indicator = name, value = round(v; sigdigits = 6), unit = unit, where_when = w))
    t = d.t
    if haskey(d.groups, "substation_P")
        P = d.city["substation_P"]
        i = argmax(P)
        add("Peak substation load", P[i] / 1e6, "MW", clock(d, t[i]))
        names, m = d.groups["substation_P"]
        j = argmax(vec(maximum(m; dims = 1)))
        add("Most loaded substation", maximum(m[:, j]) / 1e6, "MW", names[j])
        add("Energy from substations", trapz(t, P) / 3.6e12, "GWh")
    end
    if has(d, "P_net")
        P = d.city["P_net"]
        i, k = argmax(P), argmin(P)
        add("Peak net parish demand", P[i] / 1e6, "MW", clock(d, t[i]))
        add("Lowest net parish demand", P[k] / 1e6, "MW", clock(d, t[k]))
        E = trapz(t, P)
        add("Net electricity demand", E / 3.6e12, "GWh")
        if has(d, "P_hvac")
            add("Peak heating/cooling load", maximum(d.city["P_hvac"]) / 1e6, "MW",
                clock(d, t[argmax(d.city["P_hvac"])]))
            add("Heating/cooling energy", trapz(t, d.city["P_hvac"]) / 3.6e12, "GWh")
        end
        for (k, label) in (("P_hvac_res", "homes"), ("P_hvac_svc", "services"))
            has(d, k) || continue
            y = d.city[k]
            add("Peak heating/cooling load, $(label)", maximum(y) / 1e6, "MW", clock(d, t[argmax(y)]))
            add("Heating/cooling energy, $(label)", trapz(t, y) / 3.6e12, "GWh")
        end
        if has(d, "Q_unmet")
            y = d.city["Q_unmet"]
            add("Peak unmet home heating (heat beyond installed capacity)", maximum(y) / 1e6, "MW", clock(d, t[argmax(y)]))
            add("Unmet home heating", trapz(t, y) / 3.6e9, "MWh")
        end
        comfort_kpis!(add, d)
        if has(d, "P_pv")
            Epv = trapz(t, d.city["P_pv"])
            add("Peak rooftop PV", maximum(d.city["P_pv"]) / 1e6, "MW", clock(d, t[argmax(d.city["P_pv"])]))
            add("Rooftop PV energy", Epv / 3.6e9, "MWh")
            add("PV share of gross demand", 100 * Epv / (E + Epv), "%")
        end
        if haskey(d.groups, "substation_P")
            Es = trapz(t, d.city["substation_P"])
            add("Network losses (substation energy - parish demand)", 100 * (Es - E) / Es, "%")
            haskey(d.groups, "feeder_loss") &&
                add("Energy balance residual (supply - demand - feeder losses)",
                    100 * (Es - E - trapz(t, d.city["feeder_loss"])) / Es, "%")
        end
    end
    if haskey(d.parish, "v")
        v = d.parish["v"]
        k = argmin(v)
        add("Lowest bus voltage", v[k] / 1e3, "kV", "$(d.labels[k[2]]), $(clock(d, t[k[1]]))")
    end
    if haskey(d.parish, "N")
        N = d.city["N"]
        i = argmax(N)
        add("Peak people present", N[i], "people", clock(d, t[i]))
        add("Residents", sum(d.params["population"]), "people")
        ratio = d.parish["N"] ./ d.params["population"]'
        k = argmax(ratio)
        add("Most crowded parish (people present / residents)", ratio[k], "x",
            "$(d.labels[k[2]]), $(clock(d, t[k[1]]))")
        k = argmin(ratio)
        add("Emptiest parish (people present / residents)", ratio[k], "x",
            "$(d.labels[k[2]]), $(clock(d, t[k[1]]))")
        for (label, weekend) in (("weekdays", false), ("Saturday and Sunday", true))
            k = at_hour(d, 13, weekend)
            isempty(k) || add("People present at 13:00, $(label) (mean)", sum(N[k]) / length(k), "people",
                join(unique(day_name.(Ref(d), t[k])), ", "))
        end
        od_kpis!(add, d)
        if haskey(d.groups, "gateway_C")
            C = d.city["gateway_C"]
            add("Peak commuters in from outside", maximum(C), "people", clock(d, t[argmax(C)]))
            r = N .- C
            add("People conservation residual (max drift)", maximum(abs.(r .- r[1])), "people")
        end
    end
    if haskey(d.parish, "head")
        h = d.parish["head"]
        k = argmin(h)
        add("Lowest water pressure head", h[k], "m", "$(d.labels[k[2]]), $(clock(d, t[k[1]]))")
        below = count(vec(minimum(h; dims = 1)) .< d.h_service)
        add("Parishes below $(round(Int, d.h_service)) m service head", below, "parishes")
    end
    if haskey(d.groups, "reservoir_level")
        names, m = d.groups["reservoir_level"]
        k = argmin(m)
        add("Lowest reservoir level", m[k], "m", "$(names[k[2]]), $(clock(d, t[k[1]]))")
    end
    if has(d, "V_served")
        V = d.city["V_served"] .- d.city["V_served"][1]
        add("Water delivered", V[end], "m3")
        if has(d, "source_V") && has(d, "reservoir_V")
            stored = d.city["reservoir_V"] .- d.city["reservoir_V"][1]
            has(d, "V_store") && (stored .+= d.city["V_store"] .- d.city["V_store"][1])
            res = (d.city["source_V"][end] - d.city["source_V"][1]) - V[end] - stored[end]
            add("Water balance residual (supplied - delivered - stored)", res, "m3")
        end
    end
    if haskey(d.parish, "fill")
        f = d.parish["fill"]
        k = argmax(f)
        add("Fullest bins", 100 * f[k], "% of capacity", "$(d.labels[k[2]]), $(clock(d, t[k[1]]))")
    end
    if has(d, "M_generated")
        G = d.city["M_generated"] .- d.city["M_generated"][1]
        add("Waste generated", G[end] / 1e3, "t")
        if has(d, "plant_S")
            add("Peak waste stored at the plant", maximum(d.city["plant_S"]) / 1e3, "t",
                clock(d, t[argmax(d.city["plant_S"])]))
            if has(d, "M_bins") && has(d, "plant_processed")
                held = (d.city["M_bins"][end] - d.city["M_bins"][1]) +
                       (d.city["plant_S"][end] - d.city["plant_S"][1]) +
                       (d.city["plant_processed"][end] - d.city["plant_processed"][1])
                has(d, "plant_external") && (held -= d.city["plant_external"][end] - d.city["plant_external"][1])
                add("Waste balance residual (generated - held - processed)", G[end] - held, "kg")
            end
        end
    end
    if multi(d) && haskey(d.parish, "P_net")
        for m in municipalities(d)
            P = muni_sum(d, "P_net", m)
            add("Peak net demand: $(m)", maximum(P) / 1e6, "MW", clock(d, t[argmax(P)]))
            if haskey(d.parish, "N")
                N = muni_sum(d, "N", m)
                add("Peak people present: $(m)", maximum(N), "people", clock(d, t[argmax(N)]))
            end
        end
    end
    DataFrame(rows)
end

day_index(d::CityData, t) = mod(floor(Int, (d.t_week + t) / 86400), 7)
day_name(d::CityData, t) = WEEKDAYS[day_index(d, t) + 1]

"""Sample indices at `hour`:00 local time on weekdays, or on Saturday and Sunday."""
function at_hour(d::CityData, hour, weekend::Bool)
    filter(eachindex(d.t)) do i
        tw = d.t_week + d.t[i]
        abs(mod(tw, 86400) - 3600 * hour) < 1 && (day_index(d, d.t[i]) >= 5) == weekend
    end
end

"""
Inter-municipal commuters present at 13:00 on weekdays, per origin and
destination, from the `od_<origin>_to_<destination>` commuter flows.
"""
function od_commuters(d::CityData)
    out = Dict{Tuple{String, String}, Float64}()
    haskey(d.groups, "od_transferred") || return out
    k = at_hour(d, 13, false)
    isempty(k) && return out
    names, m = d.groups["od_transferred"]
    for (j, n) in enumerate(names)
        r = match(r"^od_(.+)_to_(.+?)(?:_\d+)?$", n)
        r === nothing && continue
        key = (pretty(r[1]), pretty(r[2]))
        out[key] = get(out, key, 0.0) + sum(m[k, j]) / length(k)
    end
    out
end

function od_kpis!(add, d::CityData)
    od = od_commuters(d)
    for ((o, dest), v) in sort(collect(od); by = x -> (x[1][2], -x[2]))
        add("Commuters from $(o) in $(dest), weekdays 13:00 (mean)", v, "people")
    end
end

"""Household-weighted comfort indicators of the housing stock."""
function comfort_kpis!(add, d::CityData)
    t = d.t
    hh = d.params["households"]
    lo, hi = COMFORT_BAND .- 273.15
    if haskey(d.parish, "DH") && !any(isnan, hh)
        dh = vec(d.parish["DH"][end, :] .- d.parish["DH"][1, :])
        add("Degree-hours outside $(round(Int, lo))-$(round(Int, hi)) C, household mean", sum(hh .* dh) / sum(hh), "K h")
    end
    if haskey(d.parish, "T_noac")
        T = d.parish["T_noac"]
        k = argmax(T)
        add("Warmest homes without air conditioning", T[k] - 273.15, "C", clock(d, t[k[1]]))
        k = argmin(T)
        add("Coldest homes without a heat pump", T[k] - 273.15, "C", clock(d, t[k[1]]))
    end
end

function parish_summary(d::CityData)
    t = d.t
    col(k, f) = haskey(d.parish, k) ? [f(d.parish[k][:, j]) for j in eachindex(d.parishes)] :
                fill(NaN, length(d.parishes))
    r3(x) = round.(x; sigdigits = 4)
    pop = d.params["population"]
    E_net = col("P_net", y -> trapz(t, y) / 3.6e9)
    E_pv = col("P_pv", y -> trapz(t, y) / 3.6e9)
    DataFrame(
        "parish" => d.labels,
        "id" => d.parishes,
        "municipality" => d.muni,
        "residents" => pop,
        "jobs" => d.params["jobs"],
        "peak_P_net_MW" => r3(col("P_net", y -> maximum(y) / 1e6)),
        "E_net_MWh" => r3(E_net),
        "E_hvac_MWh" => r3(col("P_hvac", y -> trapz(t, y) / 3.6e9)),
        "E_hvac_services_MWh" => r3(col("P_hvac_svc", y -> trapz(t, y) / 3.6e9)),
        "peak_hvac_services_MW" => r3(col("P_hvac_svc", y -> maximum(y) / 1e6)),
        "unmet_heating_MWh" => r3(col("Q_unmet", y -> trapz(t, y) / 3.6e9)),
        "comfort_degree_hours" => r3(col("DH", y -> y[end] - y[1])),
        "max_T_no_ac_C" => r3(col("T_noac", y -> maximum(y) - 273.15)),
        "min_T_no_ac_C" => r3(col("T_noac", y -> minimum(y) - 273.15)),
        "E_pv_MWh" => r3(E_pv),
        "pv_share_pct" => r3(100 .* E_pv ./ (E_net .+ E_pv)),
        "peak_people" => round.(col("N", maximum)),
        "max_people_per_resident" => r3(col("N", maximum) ./ pop),
        "min_people_per_resident" => r3(col("N", minimum) ./ pop),
        "min_head_m" => r3(col("head", minimum)),
        "mean_head_m" => r3(col("head", y -> sum(y) / length(y))),
        "min_voltage_kV" => r3(col("v", y -> minimum(y) / 1e3)),
        "peak_bin_fill_pct" => r3(col("fill", y -> 100 * maximum(y))),
    )
end

municipalities(d::CityData) = unique(d.muni)
multi(d::CityData) = length(municipalities(d)) > 1

"""Sum of a per-parish series over the parishes of municipality `m`."""
muni_sum(d::CityData, key, m) = vec(sum(d.parish[key][:, d.muni .== m]; dims = 2))

function municipality_summary(d::CityData)
    t = d.t
    groups = multi(d) ? [[(m, d.muni .== m) for m in municipalities(d)]; ("All", trues(length(d.muni)))] :
             [(first(d.muni), trues(length(d.muni)))]
    r4(x) = round(x; sigdigits = 4)
    rows = map(groups) do (m, sel)
        tot(key) = haskey(d.parish, key) ? vec(sum(d.parish[key][:, sel]; dims = 2)) : fill(NaN, length(t))
        P, N = tot("P_net"), tot("N")
        E, Epv = trapz(t, P), trapz(t, tot("P_pv"))
        pop = d.params["population"][sel]
        h = haskey(d.parish, "head") ? d.parish["head"][:, sel] : fill(NaN, length(t), 1)
        k = argmin(h)
        ratio = haskey(d.parish, "N") ? d.parish["N"][:, sel] ./ pop' : fill(NaN, length(t), 1)
        (municipality = m, parishes = count(sel), residents = sum(pop), jobs = sum(d.params["jobs"][sel]),
            peak_P_net_MW = r4(maximum(P) / 1e6), peak_P_net_when = clock(d, t[argmax(P)]),
            E_net_GWh = r4(E / 3.6e12), E_hvac_GWh = r4(trapz(t, tot("P_hvac")) / 3.6e12),
            E_hvac_services_GWh = r4(trapz(t, tot("P_hvac_svc")) / 3.6e12),
            peak_hvac_services_MW = r4(maximum(tot("P_hvac_svc")) / 1e6),
            pv_share_pct = r4(100 * Epv / (E + Epv)),
            peak_people = round(maximum(N)), peak_people_when = clock(d, t[argmax(N)]),
            max_people_per_resident = r4(maximum(ratio)),
            min_head_m = r4(h[k]), min_head_parish = d.labels[sel][k[2]])
    end
    DataFrame(rows)
end

function city_timeseries(d::CityData)
    df = DataFrame("t_h" => (d.t .- d.t[1]) ./ 3600)
    for (k, unit, scale, off) in (("P_base", "MW", 1e-6, 0.0), ("P_hvac", "MW", 1e-6, 0.0),
        ("P_hvac_res", "MW", 1e-6, 0.0), ("P_hvac_svc", "MW", 1e-6, 0.0), ("Q_unmet", "MW", 1e-6, 0.0),
        ("P_pv", "MW", 1e-6, 0.0), ("P_net", "MW", 1e-6, 0.0),
        ("substation_P", "MW", 1e-6, 0.0), ("feeder_loss", "MW", 1e-6, 0.0),
        ("N", "people", 1.0, 0.0), ("gateway_C", "people", 1.0, 0.0),
        ("T_amb", "C", 1.0, -273.15), ("G", "W_m2", 1.0, 0.0),
        ("plant_S", "t", 1e-3, 0.0))
        haskey(d.city, k) && (df[!, "$(k)_$(unit)"] = d.city[k] .* scale .+ off)
    end
    if haskey(d.groups, "reservoir_level")
        names, m = d.groups["reservoir_level"]
        for (j, n) in enumerate(names)
            df[!, "level_$(replace(lowercase(n), ' ' => '_'))_m"] = m[:, j]
        end
    end
    haskey(d.parish, "head") && (df[!, "min_head_m"] = vec(minimum(d.parish["head"]; dims = 2)))
    haskey(d.parish, "fill") && (df[!, "mean_bin_fill_pct"] = 100 .* vec(sum(d.parish["fill"]; dims = 2)) ./ length(d.parishes))
    df
end

# ---------------------------------------------------------------------------
# Figures

const INK = "#191919"
const NEUTRAL = "#666666"

"""One colour per municipality, used for it in every panel and artifact."""
const MUNI_COLORS = Dict("Lisbon" => "#257de0", "Sintra" => "#00b894", "Cascais" => "#e5579b",
    "Oeiras" => "#6a4ce2", "Amadora" => "#008a17")

"""One colour per quantity; none of them is a municipality colour."""
const ROLE = (hvac = "#f47230", svc = "#b03a00", pv = "#f2a600", base = "#9db4cf", outside = "#ec4647",
    between = "#8c564b", bins = "#0f9fb4", plant = "#a8326e", noac = "#a0522d", ac = "#1f3a93")

"""Colours for members of a group (reservoirs, substations, parishes) in a single city."""
const ENTITY = ["#257de0", "#00b894", "#e5579b", "#6a4ce2", "#008a17", "#8c564b", "#8f8f00", "#1f3a93"]
const SERIES = [ENTITY; ROLE.hvac; ROLE.outside; ROLE.pv; ROLE.bins]
const STYLES = [:solid, :dash, :dot, :dashdot]

struct Line
    label::String
    y::Vector{Float64}
    color::String
    style::Symbol
    fill_to::Union{Nothing, Vector{Float64}}
end
Line(label, y, color; dash = false, style = dash ? :dash : :solid, fill_to = nothing) =
    Line(label, y, color, style, fill_to)

struct Panel
    title::String
    lines::Vector{Line}
    heat::Union{Nothing, Tuple{Vector{String}, Matrix{Float64}, String}}
end
Panel(title, lines) = Panel(title, lines, nothing)

"""A set of panels over one time axis, drawn by the Plots recipe below."""
struct CityFigure
    title::String
    x::Vector{Float64}
    ticks::Union{Nothing, Tuple{Vector{Float64}, Vector{String}}}
    panels::Vector{Panel}
    xlabel::String
end
CityFigure(title, x, ticks, panels) = CityFigure(title, x, ticks, panels, "")

const PLOTS = Base.PkgId(Base.UUID("91a5bcdd-55d7-5caf-9e0b-520d859cae80"), "Plots")

"""Whether Plots is drawing with Plotly, as Dyad Studio does."""
function plotly_backend()
    m = get(Base.loaded_modules, PLOTS, nothing)
    m !== nothing && Base.invokelatest(m.backend_name) in (:plotly, :plotlyjs)
end

"""
Whether each line gets a legend entry: a line with the same label, colour and
style as one in an earlier panel is the same series, so it is listed once.
"""
function legend_listed(fig::CityFigure)
    seen = Set{Tuple{String, String, Symbol}}()
    map(fig.panels) do p
        map(p.lines) do l
            key = (l.label, l.color, l.style)
            !isempty(l.label) && !(key in seen) && (push!(seen, key); true)
        end
    end
end

@recipe function f(fig::CityFigure)
    n = length(fig.panels)
    plotly = plotly_backend()
    layout := n == 4 ? (2, 2) : (n, 1)
    size --> (1300, n == 4 ? 820 : 300 * n + 100)
    titles = n == 1 ? [isempty(fig.panels[1].title) ? fig.title : "$(fig.title): $(fig.panels[1].title)"] :
             [p.title for p in fig.panels]
    title := permutedims(titles)
    # Gaps between panels for the tick labels above a title and beside the next panel. Plotly
    # scales the figure to the pane, gaps included, so it gets wider ones.
    bottom_margin --> (plotly ? 14 : 6, :mm)
    n == 4 && (right_margin --> (plotly ? 14 : 4, :mm))
    if plotly
        # Plotly draws one legend for the figure, from the last subplot, which a
        # `plot_title` would be: so title and legend go straight into the layout.
        # Panel titles sit on their axes' top edge, so a resized pane cannot push them into the data.
        ax(k, l) = k == 1 ? "$l domain" : "$l$k domain"
        annotations = [Dict(:text => t, :xref => ax(k, "x"), :yref => ax(k, "y"), :x => 0.5, :y => 1.0,
                            :xanchor => "center", :yanchor => "bottom", :yshift => 4, :showarrow => false,
                            :font => Dict(:size => 13, :color => INK))
                       for (k, t) in enumerate(titles) if !isempty(t)]
        extra_kwargs := Dict(
            :plot => Dict(
                :title => Dict(:text => n == 1 ? "" : fig.title, :x => 0.5, :font => Dict(:size => 16, :color => INK)),
                :annotations => annotations,
                :margin => Dict(:t => n == 1 ? 30 : 70),
                :legend => Dict(:x => 1.01, :xanchor => "left", :y => 1.0, :yanchor => "top",
                    :borderwidth => 0, :font => Dict(:size => 11))),
            # Plots already lays heatmap z out for Plotly; PlotlyBase (PNG export) would transpose it again.
            :series => Dict(:transpose => false))
    else
        n == 1 || (plot_title --> fig.title)
        plot_titlefontsize --> 14
        legend --> :outertopright
        legendfontsize --> 8
    end
    fig.ticks === nothing || (xticks := fig.ticks)
    isempty(fig.xlabel) || (xguide := permutedims([k == n ? fig.xlabel : "" for k in 1:n]))
    gridalpha --> 0.25
    titlefontsize --> 11
    listed = legend_listed(fig)
    for (k, p) in enumerate(fig.panels)
        if p.heat !== nothing
            hl, z, cbar = p.heat
            @series begin
                subplot := k
                seriestype := :heatmap
                color := :blues
                colorbar_title := cbar
                label := ""
                fig.x, hl, z
            end
        end
        lims = flat_limits(p)
        for (l, show) in zip(p.lines, listed[k])
            @series begin
                subplot := k
                lims === nothing || (ylims := lims)
                label := l.label
                primary := show
                color := l.color
                linewidth := 2
                linestyle := l.style
                if l.fill_to !== nothing
                    fillrange := l.fill_to
                    fillalpha := 0.55
                    fillcolor := l.color
                    linewidth := 1
                end
                fig.x, l.y
            end
        end
    end
end

"""Y limits for a panel whose lines are all flat, so solver noise is not magnified."""
function flat_limits(p::Panel)
    isempty(p.lines) && return nothing
    lo = minimum(minimum(l.y) for l in p.lines)
    hi = maximum(maximum(l.y) for l in p.lines)
    scale = max(abs(lo), abs(hi))
    (hi - lo) > 1e-6 * scale && return nothing
    scale == 0 ? (-1.0, 1.0) : (min(0.0, 1.1 * lo), max(0.0, 1.1 * hi))
end

function day_ticks(d::CityData)
    span = (d.t[end] - d.t[1]) / 86400
    step = span <= 3 ? 0.25 : 1.0
    pos = collect(0:step:(ceil(span - 1e-9)))
    first_day = floor(Int, (d.t_week + d.t[1]) / 86400)
    lab = map(pos) do x
        h = round(Int, 24 * (x - floor(x)))
        h == 0 ? WEEKDAYS[mod(first_day + floor(Int, x), 7) + 1] : "$(h):00"
    end
    (pos, lab)
end

series(d, k, scale = 1.0) = has(d, k) ? d.city[k] .* scale : nothing
lines(ls...) = Line[l for l in ls if l !== nothing]
maybe(label, y, color; kw...) = y === nothing ? nothing : Line(label, y, color; kw...)

"""Label of the line that sums or spans every parish."""
whole(d) = multi(d) ? "Whole region" : "Whole city"

function muni_color(d, m)
    haskey(MUNI_COLORS, m) && return MUNI_COLORS[m]
    others = filter(x -> !haskey(MUNI_COLORS, x), municipalities(d))
    ENTITY[mod1(findfirst(==(m), others), length(ENTITY))]
end

function per_muni(d, key, scale)
    multi(d) && haskey(d.parish, key) || return Line[]
    [Line(m, muni_sum(d, key, m) .* scale, muni_color(d, m)) for m in municipalities(d)]
end

"""
Lines for members of a group, labelled `names`. In a region each member takes
its municipality's colour (`munis[j]`) and members of one municipality differ
by line style (`seen` counts the styles used, to share them across panels);
in a single city members take the group colours in turn.
"""
function member_lines(d, names, ys, munis; seen = Dict{String, Int}())
    map(enumerate(names)) do (n, name)
        if multi(d) && munis[n] !== nothing && munis[n] in municipalities(d)
            k = seen[munis[n]] = get(seen, munis[n], 0) + 1
            Line(name, ys[n], muni_color(d, munis[n]); style = STYLES[mod1(k, length(STYLES))])
        else
            k = seen[""] = get(seen, "", 0) + 1
            Line(name, ys[n], ENTITY[mod1(k, length(ENTITY))]; style = STYLES[mod1(cld(k, length(ENTITY)), length(STYLES))])
        end
    end
end

"""A parish label cut to `n` characters, keeping a trailing `(Municipality)`."""
function short_label(s, n = 32)
    length(s) <= n && return s
    m = match(r"^(.*?)( \([^()]+\))$", s)
    head, tail = m === nothing ? (s, "") : (m[1], m[2])
    string(first(head, max(8, n - length(tail) - 1)), "…", tail)
end

"""Municipality of a group member named `"Municipality: member"`, or nothing."""
member_muni(name) = occursin(": ", name) ? String(first(split(name, ": "))) : nothing

function power_panel(d)
    Panel("Net electricity demand (MW)", [lines(
        maybe(whole(d), series(d, "P_net", 1e-6), INK),
        maybe("Substation supply", multi(d) ? nothing : series(d, "substation_P", 1e-6), NEUTRAL; style = :dot),
        maybe("Heating/cooling", series(d, "P_hvac", 1e-6), ROLE.hvac),
        maybe("Heating/cooling, services", series(d, "P_hvac_svc", 1e-6), ROLE.svc),
        maybe("Rooftop PV", multi(d) ? nothing : series(d, "P_pv", 1e-6), ROLE.pv)); per_muni(d, "P_net", 1e-6)])
end

function people_panel(d)
    Panel("People present (thousands)", [lines(
        maybe(whole(d), series(d, "N", 1e-3), INK),
        maybe("Commuters from outside", series(d, "gateway_C", 1e-3), ROLE.outside),
        maybe("Commuters between municipalities", series(d, "od_transferred", 1e-3), ROLE.between)); per_muni(d, "N", 1e-3)])
end

"""
One line per group member. With more than `top` members, the `top - 1` with
the highest peak and one line summing the rest; with `lowest = true`, the
`top` with the lowest minimum and no sum (for levels, which do not add).
"""
function group_panel(d, key, title, scale = 1.0; top = length(ENTITY), lowest = false, seen = Dict{String, Int}())
    haskey(d.groups, key) || return Panel(title, Line[])
    names, m = d.groups[key]
    shown(js) = member_lines(d, names[js], [m[:, j] .* scale for j in js], member_muni.(names[js]); seen)
    length(names) <= top && return Panel(title, shown(collect(eachindex(names))))
    if lowest
        order = sortperm(vec(minimum(m; dims = 1)))[1:top]
        return Panel("$(title), $(top) lowest of $(length(names))", shown(order))
    end
    order = sortperm(vec(maximum(m; dims = 1)); rev = true)
    ls = shown(order[1:(top - 1)])
    rest = order[top:end]
    push!(ls, Line("Other $(length(rest)), summed", vec(sum(m[:, rest]; dims = 2)) .* scale, NEUTRAL; dash = true))
    Panel(title, ls)
end

"""Substation load summed per municipality, for a region."""
function substation_muni_panel(d, title, scale)
    names, m = d.groups["substation_P"]
    munis = unique(member_muni.(names))
    ls = map(munis) do mu
        sel = member_muni.(names) .== mu
        Line("$(mu) ($(count(sel)))", vec(sum(m[:, sel]; dims = 2)) .* scale, muni_color(d, mu))
    end
    Panel(title, ls)
end

function head_panel(d)
    h = d.parish["head"]
    ls = [Line(whole(d), vec(minimum(h; dims = 2)), INK)]
    if multi(d)
        for m in municipalities(d)
            push!(ls, Line(m, vec(minimum(h[:, d.muni .== m]; dims = 2)), muni_color(d, m)))
        end
    end
    push!(ls, Line("Service minimum", fill(d.h_service, size(h, 1)), INK; dash = true))
    Panel("Lowest pressure head (m)", ls)
end

function indoor_panel(d)
    hh = d.params["households"]
    w = any(isnan, hh) ? fill(1.0, length(hh)) : hh ./ sum(hh)
    lo, hi = COMFORT_BAND .- 273.15
    n = length(d.t)
    Panel("Indoor temperature (C), comfort band dashed", lines(
        maybe("Outdoor air", series(d, "T_amb", 1.0) === nothing ? nothing : d.city["T_amb"] .- 273.15, NEUTRAL),
        maybe("Homes with air conditioning, mean", haskey(d.parish, "T_ac") ? d.parish["T_ac"] * w .- 273.15 : nothing, ROLE.ac),
        Line("Homes without, mean", d.parish["T_noac"] * w .- 273.15, ROLE.noac),
        Line("Homes without, warmest parish", vec(maximum(d.parish["T_noac"]; dims = 2)) .- 273.15, ROLE.outside),
        Line("Comfort band", fill(lo, n), INK; dash = true),
        Line("Comfort band", fill(hi, n), INK; dash = true)))
end

function waste_panel(d)
    Panel("Waste held (t)", lines(
        maybe("In parish bins", series(d, "M_bins", 1e-3), ROLE.bins),
        maybe("At the treatment plant", series(d, "plant_S", 1e-3), ROLE.plant)))
end

function figure(d::CityData, kind::Symbol)
    x = (d.t .- d.t[1]) ./ 86400
    ticks = day_ticks(d)
    fig(title, panels...) = CityFigure("$(d.name): $(title)", x, ticks, collect(Panel, panels))
    if kind === :overview
        water = haskey(d.groups, "reservoir_level") ?
                group_panel(d, "reservoir_level", "Reservoir level (m)"; lowest = true) : head_panel(d)
        fig(multi(d) ? "region overview" : "city overview", power_panel(d), people_panel(d), water, waste_panel(d))
    elseif kind === :power
        z = zeros(length(x))
        base = something(series(d, "P_base", 1e-6), z)
        hvac = something(series(d, "P_hvac", 1e-6), z)
        svc = something(series(d, "P_hvac_svc", 1e-6), z)
        pv = something(series(d, "P_pv", 1e-6), z)
        stack = Panel("Demand stack (MW): base and heating/cooling above zero, rooftop PV below, net demand in black", lines(
            Line("Base load", base, ROLE.base; fill_to = z),
            Line("Heating/cooling, services", base .+ svc, ROLE.svc; fill_to = base),
            Line("Heating/cooling, homes", base .+ hvac, ROLE.hvac; fill_to = base .+ svc),
            Line("Rooftop PV", -pv, ROLE.pv; fill_to = z),
            maybe(whole(d), series(d, "P_net", 1e-6), INK)))
        subs = multi(d) && haskey(d.groups, "substation_P") ?
               substation_muni_panel(d, "Primary substation load per municipality (MW), substations in brackets", 1e-6) :
               group_panel(d, "substation_P", "Load per primary substation (MW)", 1e-6)
        panels = [stack, subs]
        haskey(d.parish, "T_noac") && push!(panels, indoor_panel(d))
        fig("electricity", panels...)
    elseif kind === :mobility
        ratio = d.parish["N"] ./ d.params["population"]'
        order = sortperm(vec(maximum(ratio; dims = 1)))
        heat = Panel("People present per resident, by parish", Line[],
            (short_label.(d.labels[order]), permutedims(ratio[:, order]), "present / residents"))
        fig("people", heat, people_panel(d))
    elseif kind === :water
        h = d.parish["head"]
        low = sortperm(vec(minimum(h; dims = 1)))[1:min(5, size(h, 2))]
        seen = Dict{String, Int}()
        levels = group_panel(d, "reservoir_level", "Zone reservoir level (m)"; lowest = true, seen)
        heads = Panel("Pressure head in the five lowest-pressure parishes (m)",
            [member_lines(d, short_label.(d.labels[low]), [h[:, j] for j in low], d.muni[low]; seen);
             Line("Service minimum", fill(d.h_service, length(x)), INK; dash = true)])
        haskey(d.groups, "reservoir_level") || return fig("water", heads)
        fig("water", levels, heads)
    elseif kind === :waste
        gen = series(d, "M_generated", 1e-3)
        proc = series(d, "plant_processed", 1e-3)
        ext = series(d, "plant_external", 1e-3)
        proc !== nothing && ext !== nothing && (proc = proc .- ext)
        cum = Panel("Cumulative waste since the start (t)", lines(
            maybe("Generated", gen === nothing ? nothing : gen .- gen[1], INK),
            maybe("Processed at the plant, less external deliveries", proc === nothing ? nothing : proc .- proc[1], ROLE.plant; dash = true)))
        fill_ = 100 .* d.parish["fill"]
        bins = Panel("Bin fill (% of capacity)", [
            Line("Fullest parish", vec(maximum(fill_; dims = 2)), ROLE.outside),
            Line("Emptiest parish", vec(minimum(fill_; dims = 2)), ROLE.bins; dash = true)])
        fig("waste", waste_panel(d), cum, bins)
    else
        error("unknown city figure $kind")
    end
end

# ---------------------------------------------------------------------------
# Artifacts

const CITY_ARTIFACTS = [
    ArtifactMetadata(:SimulationSolutionPlot, ArtifactType.PlotlyPlot, "City overview",
        "Electricity, people, reservoir levels and waste over the run."),
    ArtifactMetadata(:KPITable, ArtifactType.DataFrame, "City indicators",
        "Peaks with their time and place, energy totals, PV share, lowest pressure head and voltage, crowding, waste, and conservation residuals."),
    ArtifactMetadata(:MunicipalitySummary, ArtifactType.DataFrame, "Per-municipality summary",
        "One row per municipality (and a total row for a region): peak demand and people with their time, energy, PV share and lowest pressure head."),
    ArtifactMetadata(:ParishSummary, ArtifactType.DataFrame, "Per-parish summary",
        "One row per parish: peak and total electricity, PV share, crowding, pressure head, voltage and bin fill."),
    ArtifactMetadata(:CityTimeseries, ArtifactType.DataFrame, "City time series",
        "City totals sampled every sample_dt seconds."),
    ArtifactMetadata(:PowerPlot, ArtifactType.PlotlyPlot, "Electricity",
        "Demand stack (base, heating/cooling, rooftop PV), the load on each primary substation, and indoor temperatures against the comfort band."),
    ArtifactMetadata(:MobilityPlot, ArtifactType.PlotlyPlot, "People and commuting",
        "People present per resident in every parish, and the city total with incoming commuters."),
    ArtifactMetadata(:WaterPlot, ArtifactType.PlotlyPlot, "Water",
        "Zone reservoir levels and the pressure head in the lowest-pressure parishes."),
    ArtifactMetadata(:WastePlot, ArtifactType.PlotlyPlot, "Waste",
        "Bin fill by parish and the store at the treatment plant."),
    ArtifactMetadata(:RawSolution, ArtifactType.Native, "Raw ODE solution",
        "The underlying ODESolution of the transient run."),
    ArtifactMetadata(:SimplifiedSystem, ArtifactType.Native, "Simplified system",
        "The structurally simplified model used in the run."),
]

function DyadInterface.AnalysisSolutionMetadata(sol::CityAnalysisSolution)
    m = AnalysisSolutionMetadata(sol.transient)
    AnalysisSolutionMetadata(copy(CITY_ARTIFACTS), m.symbol_groups)
end

function DyadInterface.artifacts(sol::CityAnalysisSolution, name::Symbol)
    d = sol.data
    name === :SimulationSolutionPlot && return plot(figure(d, :overview))
    name === :KPITable && return kpis(d)
    name === :ParishSummary && return parish_summary(d)
    name === :MunicipalitySummary && return municipality_summary(d)
    name === :CityTimeseries && return city_timeseries(d)
    name === :PowerPlot && return plot(figure(d, :power))
    name === :MobilityPlot && return plot(figure(d, :mobility))
    name === :WaterPlot && return plot(figure(d, :water))
    name === :WastePlot && return plot(figure(d, :waste))
    name in (:RawSolution, :SimplifiedSystem) && return DyadInterface.artifacts(sol.transient, name)
    error("Artifact $name is not provided by CityAnalysis.")
end

function DyadInterface.customizable_visualization(sol::CityAnalysisSolution, viz::PlotlyVisualizationSpec)
    DyadInterface.customizable_visualization(sol.transient, viz)
end

DyadInterface.rebuild_sol(sol::CityAnalysisSolution) = DyadInterface.rebuild_sol(sol.transient)

# ---------------------------------------------------------------------------
# FocusedTransient: a transient run whose solution plot shows chosen variables

abstract type AbstractFocusedTransientSpec <: AbstractAnalysisSpec end

@kwdef struct FocusedTransientSpec{M} <: AbstractFocusedTransientSpec
    name::Symbol = :FocusedTransient
    model::M
    overrides::Dict{SymbolicT, SymbolicT} = Dict{SymbolicT, SymbolicT}()
    __system::Union{Nothing, System} = nothing
    alg::ODEAlg.Type = ODEAlg.Auto()
    start::Float64 = 0.0
    stop::Float64
    abstol::Float64 = 1e-6
    reltol::Float64 = 1e-6
    dtmax::Float64 = 0.0
    plot_vars::String = ""
end

struct FocusedTransientSolution <: AbstractAnalysisSolution
    spec::FocusedTransientSpec
    transient::TransientAnalysisSolution
end

Base.nameof(sol::FocusedTransientSolution) = sol.spec.name

function Base.getproperty(s::FocusedTransientSolution, n::Symbol)
    n in fieldnames(FocusedTransientSolution) ? getfield(s, n) : getproperty(getfield(s, :transient), n)
end

function DyadInterface.run_analysis(spec::FocusedTransientSpec)
    tspec = TransientAnalysisSpec(; spec.name, spec.model, spec.overrides, spec.__system,
        spec.alg, spec.start, spec.stop, spec.abstol, spec.reltol, spec.dtmax)
    FocusedTransientSolution(spec, DyadInterface.run_analysis(tspec))
end

DyadInterface.symbolic_container(sol::FocusedTransientSolution) = symbolic_container(sol.transient)
DyadInterface.rebuild_sol(sol::FocusedTransientSolution) = DyadInterface.rebuild_sol(sol.transient)

"""
Panels from a `plot_vars` string: panels are separated by `;`, each is
`Title: var, var, ...` (the title is optional) with dotted variable paths.
"""
function parse_panels(str)
    panels = Tuple{String, Vector{String}}[]
    for part in split(str, ';')
        part = strip(part)
        isempty(part) && continue
        title, vars = occursin(':', part) ? strip.(split(part, ':'; limit = 2)) : ("", part)
        push!(panels, (String(title), String.(strip.(split(vars, ',')))))
    end
    panels
end

function time_axis(t)
    span = t[end] - t[1]
    span > 2 * 86400 ? (t ./ 86400, "time (days)") :
    span > 2 * 3600 ? (t ./ 3600, "time (h)") :
    span > 120 ? (t ./ 60, "time (min)") : (t, "time (s)")
end

function focused_plot(sol::FocusedTransientSolution)
    full = DyadInterface.rebuild_sol(sol.transient)
    isempty(strip(sol.spec.plot_vars)) && return plot(full)
    sys = symbolic_container(sol.transient)
    ts = collect(range(full.t[begin], full.t[end]; length = 1000))
    x, xlabel = time_axis(ts)
    groups = parse_panels(sol.spec.plot_vars)
    allvars = unique(reduce(vcat, last.(groups)))
    color(v) = SERIES[mod1(findfirst(==(v), allvars), length(SERIES))]
    panels = map(groups) do (title, vars)
        syms = [ModelingToolkit.parse_variable(sys, v) for v in vars]
        m = sample(full, ts, syms)
        any(isnan, m) && error("FocusedTransient could not evaluate one of $(vars).")
        Panel(title, [Line(v, m[:, j], color(v)) for (j, v) in enumerate(vars)])
    end
    plot(CityFigure(string(sol.spec.name), x, nothing, panels, xlabel))
end

function DyadInterface.AnalysisSolutionMetadata(sol::FocusedTransientSolution)
    m = AnalysisSolutionMetadata(sol.transient)
    arts = map(m.artifacts) do a
        a.name === :SimulationSolutionPlot || return a
        ArtifactMetadata(a.name, a.type, "Solution plot",
            "The variables chosen in the analysis's `plot_vars` parameter, one panel per group.")
    end
    AnalysisSolutionMetadata(arts, m.symbol_groups)
end

function DyadInterface.artifacts(sol::FocusedTransientSolution, name::Symbol)
    name === :SimulationSolutionPlot && return focused_plot(sol)
    DyadInterface.artifacts(sol.transient, name)
end

function DyadInterface.customizable_visualization(sol::FocusedTransientSolution, viz::PlotlyVisualizationSpec)
    DyadInterface.customizable_visualization(sol.transient, viz)
end

end # module CityAnalyses
