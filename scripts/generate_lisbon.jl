# Generate dyad/lisbon.dyad (component `Lisbon`) from data/lisbon.json.
#
# Usage, from the repo root:
#
#   julia +1.13.2 --project=. scripts/generate_lisbon.jl
#       Read data/lisbon.json and write dyad/lisbon.dyad.
#
#   julia +1.13.2 --project=. scripts/generate_lisbon.jl --coupled
#       Write dyad/lisbon_coupled.dyad (component `LisbonCoupled`) instead:
#       the same power and water networks, with `CoupledParish`es whose
#       people, vehicle charging and waste deliveries are inputs set by an
#       agent-based simulation (see docs/coupling.md).
#
#   julia +1.13.2 --project=. scripts/generate_lisbon.jl assemble \
#       --data lisbon-data.json --adjacency parish_adjacency.json \
#       --centroids parish_centroids.json \
#       [--elevation parish_elevation.json] [--jobs lisbon-jobs.json]
#       Rebuild data/lisbon.json from the source data files, then generate.
#       Without --elevation / --jobs the existing values in data/lisbon.json
#       are kept (placeholders on the first run).

using JSON

const ROOT = normpath(joinpath(@__DIR__, ".."))
const DATA_PATH = joinpath(ROOT, "data", "lisbon.json")
const OUT_PATH = joinpath(ROOT, "dyad", "lisbon.dyad")
const OUT_PATH_COUPLED = joinpath(ROOT, "dyad", "lisbon_coupled.dyad")

# Placeholder charging demand of agent vehicles per resident (W), the
# default of each `CoupledParish`'s `ev.P_ext` until the agents set it.
const EV_W_PER_RESIDENT = 10.0

# ---------------------------------------------------------------------------
# Helpers

function haversine_m(lat1, lon1, lat2, lon2)
    R = 6.371e6
    φ1, φ2 = deg2rad(lat1), deg2rad(lat2)
    dφ, dλ = φ2 - φ1, deg2rad(lon2 - lon1)
    a = sin(dφ / 2)^2 + cos(φ1) * cos(φ2) * sin(dλ / 2)^2
    return 2R * asin(sqrt(a))
end

fmt(x::Integer) = string(x)
function fmt(x::Real)
    x == round(x) && abs(x) < 1e15 && return string(Float64(x))
    return string(round(Float64(x); sigdigits = 7))
end

function parse_args(args)
    opts = Dict{String,String}()
    i = 1
    while i <= length(args)
        a = args[i]
        if startswith(a, "--") && (i == length(args) || startswith(args[i+1], "--"))
            opts[a[3:end]] = ""
            i += 1
        elseif startswith(a, "--")
            opts[a[3:end]] = args[i+1]
            i += 2
        else
            opts[a] = ""
            i += 1
        end
    end
    return opts
end

# ---------------------------------------------------------------------------
# Assemble data/lisbon.json from the source data files

const ZONE_JOB_WEIGHT = Dict(
    "Avenidas Novas/Centro" => 3.0,
    "Centro Histórico" => 2.0,
    "Oriental" => 1.0,
    "Ocidental" => 1.0,
    "Norte" => 1.0,
)

# EPAL pressure zones (APRH 1998): baixa 0-30 m, media 30-60, alta 60-90,
# superior > 90. A parish is served from the reservoir of its zone.
function pressure_zone(z)
    z < 30 && return "baixa"
    z < 60 && return "media"
    z < 95 && return "alta"
    return "superior"
end

function read_jobs(path)
    raw = JSON.parsefile(path)
    src = haskey(raw, "parishes") ? raw["parishes"] : raw
    jobs = Dict{String,Float64}()
    if src isa AbstractVector
        for p in src
            jobs[p["id"]] = Float64(p["jobs"])
        end
    else
        for (k, v) in src
            v isa Number && (jobs[k] = Float64(v))
            v isa AbstractDict && haskey(v, "jobs") && (jobs[k] = Float64(v["jobs"]))
        end
    end
    return jobs, raw
end

function assemble(opts)
    src = JSON.parsefile(opts["data"])
    adj = JSON.parsefile(opts["adjacency"])
    cen = JSON.parsefile(opts["centroids"])
    old = isfile(DATA_PATH) ? JSON.parsefile(DATA_PATH) : nothing
    oldp = old === nothing ? Dict() : Dict(p["id"] => p for p in old["parishes"])

    elev = haskey(opts, "elevation") ? JSON.parsefile(opts["elevation"]) : nothing
    jobs = haskey(opts, "jobs") ? read_jobs(opts["jobs"]) : nothing

    city = src["city"]
    in_commuters = jobs === nothing ? get(get(old === nothing ? Dict() : old, "mobility", Dict()), "in_commuters", 322407.0) :
                   Float64(jobs[2]["city_jobs_notes"]["census_2021_breakdown"]["in_commuters_employed_from_other_municipalities"])
    pv_total_Wp = city["rooftop_solar"]["installed_MWp_est"] * 1e6
    hh_total = sum(p["households"] for p in src["parishes"])

    # Placeholder jobs: about 650,000 jobs in Lisbon, split by population
    # weighted towards the central business zones.
    J_total = 650_000.0
    wsum = sum(p["population_2021"] * ZONE_JOB_WEIGHT[p["zone"]] for p in src["parishes"])

    parishes = []
    for p in sort(src["parishes"]; by = p -> p["id"])
        id = p["id"]
        c = cen[id]
        P_peak = pv_total_Wp * p["households"] / hh_total
        prev = get(oldp, id, Dict())
        z, z_src = if elev !== nothing
            elev[id]["z_mean"], "parish_elevation.json: mean of Copernicus GLO-90 DEM samples (Open-Meteo), $(elev[id]["n_samples"]) points"
        elseif haskey(prev, "z")
            prev["z"], prev["z_source"]
        else
            50.0, "PLACEHOLDER: elevation file not yet available"
        end
        j, j_src = if jobs !== nothing && haskey(jobs[1], id)
            jobs[1][id], "lisbon-jobs.json (estimated, +-25%): 0.6 x expert prior + 0.4 x OSM workplace index, city total 560,000"
        elseif haskey(prev, "jobs") && !startswith(prev["jobs_source"], "PLACEHOLDER")
            prev["jobs"], prev["jobs_source"]
        else
            round(J_total * p["population_2021"] * ZONE_JOB_WEIGHT[p["zone"]] / wsum),
            "PLACEHOLDER: 650,000 jobs split by population x zone weight (CBD 3, historic centre 2, else 1)"
        end
        push!(parishes, Dict(
            "id" => id,
            "name" => p["name"],
            "zone" => p["zone"],
            "lat" => c["centroid"][1],
            "lon" => c["centroid"][2],
            "area_km2" => c["area_km2"],
            "population" => p["population_2021"],
            "households" => p["households"],
            "E_annual_MWh" => p["electricity_MWh_per_year"],
            "Q_daily_m3" => p["water_m3_per_day"],
            "z" => z,
            "z_source" => z_src,
            "pressure_zone" => pressure_zone(z),
            "jobs" => j,
            "jobs_source" => j_src,
            "P_peak_Wp" => round(P_peak),
            "E_batt_Wh" => round(2.0 * P_peak),
            "P_batt_W" => round(0.5 * P_peak),
        ))
    end

    # Out-commuting share: daytime targets must add up to residents plus
    # in-commuters, so sum(f_out x residents) = sum(jobs) - in-commuters.
    J = sum(p["jobs"] for p in parishes)
    out_total = J - in_commuters
    emp = Dict{String,Float64}()
    for p in parishes
        prev = get(oldp, p["id"], Dict())
        emp[p["id"]] = if jobs !== nothing && haskey(jobs[2]["parishes"][p["id"]], "resident_employed_2021")
            jobs[2]["parishes"][p["id"]]["resident_employed_2021"]
        else
            get(prev, "resident_employed", 0.44 * p["population"])
        end
    end
    scale = out_total / sum(values(emp))
    for p in parishes
        p["resident_employed"] = emp[p["id"]]
        p["f_out"] = round(scale * emp[p["id"]] / p["population"]; digits = 4)
    end

    edges = Set{Tuple{String,String}}()
    for (a, ns) in adj, b in ns
        push!(edges, a < b ? (a, b) : (b, a))
    end
    edges = sort(collect(edges))
    length(edges) == 54 || error("expected 54 adjacency edges, got $(length(edges))")

    # Metro: drop stations outside the city, merge consecutive stations in the
    # same parish, keep each parish pair once per line.
    lines = []
    for l in src["transport"]["metro"]["lines"]
        seq = String[]
        for s in l["stations"]
            par = s["parish"]
            startswith(par, "outside:") && continue
            (isempty(seq) || seq[end] != par) && push!(seq, par)
        end
        push!(lines, Dict("name" => l["name"], "parish_sequence" => seq,
            "daily_ridership_est" => l["daily_ridership_est"]))
    end

    # Commuter gateways carry the INE 2021 in-commuters (persons), split across
    # corridors by the CML car-corridor shares; the south-bank share is split
    # between the two bridges by their AADT.
    corr = src["transport"]["car_commuter_inflow"]["by_corridor"]
    br = Dict(b["name"] => b["vehicles_per_day"] for b in src["transport"]["bridges"])
    s25 = br["Ponte 25 de Abril"] / (br["Ponte 25 de Abril"] + br["Ponte Vasco da Gama"])
    veh_total = sum(values(corr))
    gw(id, name, parish, veh, how) = Dict("id" => id, "name" => name, "parish" => parish,
        "vehicles_per_day" => round(veh), "inflow_daily" => round(in_commuters * veh / veh_total),
        "source" => how * "; persons = INE 2021 in-commuters x corridor share of 370k vehicles/day")
    gateways = [
        gw("gw_ponte_25_abril", "Ponte 25 de Abril (A2)", "alcantara",
            corr["south_bank_bridges"] * s25, "south_bank_bridges split by bridge AADT 150,000 : 62,435"),
        gw("gw_ponte_vasco_da_gama", "Ponte Vasco da Gama", "parque_das_nacoes",
            corr["south_bank_bridges"] * (1 - s25), "south_bank_bridges split by bridge AADT 150,000 : 62,435"),
        gw("gw_a1_norte", "A1 Norte", "olivais", corr["A1_north"], "CML corridor count A1_north"),
        gw("gw_a5_cascais", "A5 Cascais (Duarte Pacheco)", "campolide", corr["A5_Cascais"], "CML corridor count A5_Cascais"),
        gw("gw_ic19_sintra", "IC19 Sintra / 2a Circular", "benfica", corr["IC19_Sintra"], "CML corridor count IC19_Sintra"),
        gw("gw_a8_oeste", "A8 / IC17 north (Calcada de Carriche)", "lumiar", corr["A8_west"], "CML corridor count A8_west"),
    ]

    # Water: reservoirs per EPAL pressure zone. Heads and capacities are
    # estimates; storage is the 1998 total (433,875 m^3) split by zone demand.
    reservoirs_meta = [
        ("res_monsanto", "Monsanto (Zona Superior)", "superior", 38.7290, -9.1890, 156.0),
        ("res_campo_de_ourique", "Campo de Ourique (Zona Alta, west)", "alta", 38.7175, -9.1655, 118.0),
        ("res_telheiras", "Telheiras (Zona Alta, north; VFX-Telheiras main)", "alta", 38.7600, -9.1670, 126.0),
        ("res_amoreiras", "Mae d'Agua das Amoreiras (Zona Media)", "media", 38.7224, -9.1551, 90.0),
        ("res_barbadinhos", "Barbadinhos (Zona Baixa, Alviela aqueduct end)", "baixa", 38.7228, -9.1186, 55.0),
    ]
    serves = Dict(r[1] => String[] for r in reservoirs_meta)
    for p in parishes
        cands = [r for r in reservoirs_meta if r[3] == p["pressure_zone"]]
        r = argmin(r -> haversine_m(p["lat"], p["lon"], r[4], r[5]), cands)
        push!(serves[r[1]], p["id"])
        p["reservoir"] = r[1]
    end
    Qp = Dict(p["id"] => p["Q_daily_m3"] for p in parishes)
    Qtot = sum(values(Qp))
    storage_total = 433875.0
    depth = 6.0
    reservoirs = []
    for (id, name, zone, lat, lon, zb) in reservoirs_meta
        share = sum(Qp[s] for s in serves[id]; init = 0.0) / Qtot
        cap = storage_total * share
        push!(reservoirs, Dict("id" => id, "name" => name, "pressure_zone" => zone,
            "lat" => lat, "lon" => lon, "z_base" => zb, "h0" => 4.0,
            "area" => round(cap / depth), "capacity_m3" => round(cap),
            "serves" => serves[id], "source" => id == "res_barbadinhos" ? "src_alviela" : "src_castelo_do_bode",
            "provenance" => "ESTIMATED: zone floor level from EPAL pressure bands and parish z_mean; capacity = 433,875 m^3 (EPAL 1998 total) x zone demand share, 6 m deep"))
    end
    sources = [
        Dict("id" => "src_castelo_do_bode", "name" => "Castelo do Bode via Asseiceira WTP (VFX-Telheiras main)",
            "lat" => 38.7950, "lon" => -9.1600, "h_source" => 200.0,
            "provenance" => "ESTIMATED head: pumped to fill the Zona Superior; entry at the north boundary"),
        Dict("id" => "src_alviela", "name" => "Alviela aqueduct (Olhos de Agua)",
            "lat" => 38.7750, "lon" => -9.1050, "h_source" => 90.0,
            "provenance" => "ESTIMATED head: gravity aqueduct ending at Barbadinhos; entry in the north-east"),
    ]

    substations = [
        Dict("id" => "se_alto_sao_joao", "name" => "Alto de Sao Joao (Oriental)", "host" => "penha_de_franca"),
        Dict("id" => "se_sete_rios", "name" => "Sete Rios (Benfica)", "host" => "sao_domingos_de_benfica"),
        Dict("id" => "se_alcantara", "name" => "Alcantara (Zona Ocidental)", "host" => "alcantara"),
        Dict("id" => "se_lumiar", "name" => "Lumiar (Norte)", "host" => "lumiar"),
        Dict("id" => "se_avenida", "name" => "Avenida (Centro)", "host" => "santo_antonio"),
        Dict("id" => "se_cabo_ruivo", "name" => "Cabo Ruivo (Olivais / Parque das Nacoes)", "host" => "olivais"),
    ]

    data = Dict(
        "meta" => Dict(
            "description" => "Per-parish parameters and network topology for the DyadCity Lisbon model",
            "assembled_by" => "scripts/generate_lisbon.jl assemble",
            "sources" => Dict(
                "parishes" => "lisbon-data.json (INE Censos 2021 population/households; DGEG 2023 electricity disaggregated; ERSAR 2016 water per capita)",
                "adjacency" => "parish_adjacency.json (shared OSM boundary ways, CAOP 2022 import), 54 edges",
                "centroids" => "parish_centroids.json (area-weighted OSM polygon centroids)",
                "elevation" => elev === nothing ? "PLACEHOLDER or previous run" : "parish_elevation.json (Copernicus GLO-90 via Open-Meteo)",
                "jobs" => jobs === nothing ? "see per-parish jobs_source" : "lisbon-jobs.json",
                "metro" => "lisbon-data.json transport.metro station->parish lists",
                "commuters" => "lisbon-data.json transport.car_commuter_inflow (CML c.2016-2019) and bridges",
                "waste" => "CML Higiene Urbana 2021: 284,412 t / 545,796 residents",
                "rooftop_pv" => "17 MWp city estimate (DGEG self-consumption), split by households",
            ),
            "assumptions" => Dict(
                "hvac_share" => "0.15 of parish E_annual is space heating/cooling, modelled by BuildingStock",
                "f_out" => "per-parish resident employed / population, scaled so sum(f_out x residents) = jobs - in-commuters",
                "battery" => "community battery 2 Wh per Wp of PV, rated at 0.5 W per Wp",
                "substations" => "6 primary substations placed in plausible zones; hosts are estimates, not E-REDES data",
            ),
        ),
        "city" => Dict(
            "population" => city["population_2021"],
            "households" => city["households_2021"],
            "hvac_share" => 0.15,
            "kg_per_capita_day" => 284412e3 / 545796 / 365,
            "pv_total_Wp" => pv_total_Wp,
        ),
        "parishes" => parishes,
        "edges" => [[a, b] for (a, b) in edges],
        "power" => Dict(
            "V_nom" => 10e3,
            "substations" => substations,
            "substation_feeder" => Dict("length" => 500.0, "n_parallel" => 40.0),
            "edge_feeder" => Dict("detour" => 1.3, "n_parallel" => 6.0),
        ),
        "water" => Dict(
            "sources" => sources,
            "reservoirs" => reservoirs,
            "trunk_R_per_km" => 10.0,
            "edge_R_per_km" => 1000.0,
            "detour" => 1.3,
        ),
        "mobility" => Dict(
            "in_commuters" => in_commuters,
            "out_commuting_total" => out_total,
            "road_k" => 150.0,
            "metro_k" => 300.0,
            "metro_lines" => lines,
            "gateways" => gateways,
        ),
        "waste" => Dict(
            "plant" => Dict("id" => "valorsul", "name" => "Valorsul, Sao Joao da Talha (Loures)", "capacity_kg_s" => 23.0),
            "route_k_per_resident" => 4.4e-4,
        ),
    )
    mkpath(dirname(DATA_PATH))
    open(DATA_PATH, "w") do io
        JSON.json(io, data; pretty = 2)
        println(io)
    end
    println("wrote ", DATA_PATH)
end

# ---------------------------------------------------------------------------
# Water pre-solve: mean-demand heads, used to size the aqueduct mains so that
# each reservoir's inflow equals its mean outflow at the initial level.

function water_presolve(d, pidx, trunks, edges_R; factor = 1.0)
    n = length(pidx)
    A = zeros(n, n)
    b = zeros(n)
    res_head = Dict(r["id"] => r["z_base"] + r["h0"] for r in d["water"]["reservoirs"])
    for p in d["parishes"]
        b[pidx[p["id"]]] -= factor * p["Q_daily_m3"] / 86400
    end
    for (a, c, R) in edges_R
        i, j = pidx[a], pidx[c]
        g = 1 / R
        A[i, i] += g; A[j, j] += g; A[i, j] -= g; A[j, i] -= g
    end
    for (r, p, R) in trunks
        i = pidx[p]
        A[i, i] += 1 / R
        b[i] += res_head[r] / R
    end
    h = A \ b
    outflow = Dict(r => 0.0 for r in keys(res_head))
    for (r, p, R) in trunks
        outflow[r] += (res_head[r] - h[pidx[p]]) / R
    end
    return h, outflow, res_head
end

# ---------------------------------------------------------------------------
# Generate dyad/lisbon.dyad, or dyad/lisbon_coupled.dyad with `coupled`

function generate(; coupled = false)
    d = JSON.parsefile(DATA_PATH)
    P = d["parishes"]
    ids = [p["id"] for p in P]
    byid = Dict(p["id"] => p for p in P)
    pidx = Dict(id => i for (i, id) in enumerate(ids))
    dist(a, b) = haversine_m(a["lat"], a["lon"], b["lat"], b["lon"])
    city = d["city"]
    io = IOBuffer()
    w(s...) = println(io, s...)

    edges = [(e[1], e[2]) for e in d["edges"]]
    pw = d["power"]
    wt = d["water"]
    mb = d["mobility"]
    ws = d["waste"]

    # Water mains
    trunks = Tuple{String,String,Float64}[]
    for r in wt["reservoirs"], s in r["serves"]
        L = wt["detour"] * dist(r, byid[s]) / 1000
        push!(trunks, (r["id"], s, max(wt["trunk_R_per_km"] * L, 2.0)))
    end
    edges_R = [(a, b, wt["edge_R_per_km"] * wt["detour"] * dist(byid[a], byid[b]) / 1000) for (a, b) in edges]
    h, outflow, res_head = water_presolve(d, pidx, trunks, edges_R)
    srcs = Dict(s["id"] => s for s in wt["sources"])
    aq = Dict{String,Float64}()
    for r in wt["reservoirs"]
        q = outflow[r["id"]]
        dh = srcs[r["source"]]["h_source"] - res_head[r["id"]]
        (q > 0 && dh > 0) || error("reservoir $(r["id"]): outflow $q m^3/s, source head margin $dh m")
        aq[r["id"]] = dh / q
    end
    pmin, pmin_id = findmin(i -> h[i] - byid[ids[i]]["z"], 1:length(ids))
    println("water pre-solve: min mean-demand pressure head ", round(pmin; digits = 1), " m at ", ids[pmin_id])
    hpk, _, _ = water_presolve(d, pidx, trunks, edges_R; factor = 1.65)
    ppk, ppk_id = findmin(i -> hpk[i] - byid[ids[i]]["z"], 1:length(ids))
    println("  at peak demand (x1.65, initial levels): ", round(ppk; digits = 1), " m at ", ids[ppk_id])
    for r in wt["reservoirs"]
        println("  ", r["id"], ": mean outflow ", round(outflow[r["id"]]; digits = 4), " m^3/s, aqueduct R ", round(aq[r["id"]]; digits = 1))
    end

    # Metro links
    metro = Tuple{String,String,String}[]
    for l in mb["metro_lines"]
        seen = Set{Tuple{String,String}}()
        seq = l["parish_sequence"]
        for k in 1:length(seq)-1
            a, b = seq[k], seq[k+1]
            key = a < b ? (a, b) : (b, a)
            key in seen && continue
            push!(seen, key)
            push!(metro, (lowercase(l["name"]), a, b))
        end
    end

    feeders = String[]   # every PowerFeeder instance name, for the loss sum

    w("# GENERATED FILE - do not edit by hand.")
    w("# Written by scripts/generate_lisbon.jl from data/lisbon.json;")
    w("# rerun `julia +1.13.2 --project=. scripts/generate_lisbon.jl$(coupled ? " --coupled" : "")` after editing the data.")
    w()
    w("\"\"\"")
    if coupled
    w("Lisbon for co-simulation with an agent-based simulation.")
    w()
    w("The power and water networks are those of `Lisbon`: $(length(pw["substations"])) substations and a")
    w("`PowerFeeder` on each of the $(length(edges)) adjacency edges; EPAL sources, $(length(wt["reservoirs"])) zone")
    w("reservoirs and the trunk and distribution mains. The 24 parishes are")
    w("`CoupledParish`es. The agents set, between integration steps:")
    w("- `<parish>.district.N_ext`, people present (default: residents);")
    w("- `<parish>.ev.P_ext`, vehicle charging demand (default: $(fmt(EV_W_PER_RESIDENT)) W per resident);")
    w("- `trucks.m_ext`, waste unloaded at Valorsul (default: the city's mean")
    w("  generation).")
    w("They read back `<parish>.v_bus`, `<parish>.P_net`, `climate.T_amb` and")
    w("`$(ws["plant"]["id"]).S`. The agents move the people, so there are no roads, metro")
    w("links or gateways, and they collect the waste, so there are no bins or")
    w("routes. City-level balances are computed for the tests.")
    w("\"\"\"")
    w("component LisbonCoupled")
    else
    w("The city of Lisbon: all 24 freguesias wired into four city networks.")
    w()
    w("One `LisbonClimate` drives every parish. Power: $(length(pw["substations"])) primary substations feed")
    w("their host parishes, and a `PowerFeeder` along each of the $(length(edges)) adjacency edges")
    w("meshes the 10 kV distribution. Water: EPAL sources fill $(length(wt["reservoirs"])) zone")
    w("reservoirs through aqueduct mains; reservoir-to-parish trunk mains and a `WaterMain`")
    w("on every adjacency edge distribute it. Mobility: a road on every edge, $(length(metro))")
    w("metro links along the four Metro lines and $(length(mb["gateways"])) commuter gateways.")
    w("Waste: one overnight collection route per parish to the Valorsul plant.")
    w("City-level balance variables (people, water, waste, energy) and integrated voltage")
    w("and pressure violations are computed for the tests.")
    w("\"\"\"")
    w("component Lisbon")
    end
    w("  \"Day of year at time = 0 (1 = 1 January)\"")
    w("  parameter day_of_year::Real = 15.0")
    w("  \"Time since Monday 00:00 at simulation time 0 (s)\"")
    w("  parameter t_week::Time = 0.0")
    w("  \"Initial indoor temperature of every housing stock (K)\"")
    w("  parameter T_in0::Temperature = 291.65")
    w("  \"Share of parish electricity used for heating and cooling (1)\"")
    w("  parameter hvac_share::Real(units = \"1\") = $(fmt(city["hvac_share"]))")
    w("  \"Nominal bus voltage for the voltage-band check (V)\"")
    w("  parameter V_nom::Voltage = $(fmt(pw["V_nom"]))")
    w("  \"Allowed relative deviation of bus voltages (1)\"")
    w("  parameter V_band::Real(units = \"1\") = 0.1")
    w("  \"City-wide outdoor climate\"")
    w("  climate = LisbonClimate(day_of_year = day_of_year)")
    w("  \"Common electrical reference\"")
    w("  ground = ElectricalComponents.Analog.Basic.Ground()")
    for p in P
        w("  \"$(p["name"]) ($(p["zone"]))\"")
        coupled && (w("  $(p["id"]) = CoupledParish(households = $(fmt(p["households"])), " *
          "E_annual = $(fmt(p["E_annual_MWh"] * 1e6)), hvac_share = hvac_share, t_week = t_week, T_in0 = T_in0, " *
          "P_peak = $(fmt(p["P_peak_Wp"])), E_batt = $(fmt(p["E_batt_Wh"])), P_batt = $(fmt(p["P_batt_W"])), " *
          "Q_daily = $(fmt(p["Q_daily_m3"])), z = $(fmt(p["z"])), h0_water = $(fmt(round(h[pidx[p["id"]]]; digits = 2))), " *
          "capacity = $(fmt(2 * (p["population"] + p["jobs"]))), " *
          "district(N_ext = $(fmt(Float64(p["population"])))), ev(P_ext = $(fmt(round(EV_W_PER_RESIDENT * p["population"])))))"); continue)
        w("  $(p["id"]) = Parish(population = $(fmt(p["population"])), households = $(fmt(p["households"])), " *
          "E_annual = $(fmt(p["E_annual_MWh"] * 1e6)), hvac_share = hvac_share, t_week = t_week, T_in0 = T_in0, " *
          "P_peak = $(fmt(p["P_peak_Wp"])), E_batt = $(fmt(p["E_batt_Wh"])), P_batt = $(fmt(p["P_batt_W"])), " *
          "Q_daily = $(fmt(p["Q_daily_m3"])), z = $(fmt(p["z"])), h0_water = $(fmt(round(h[pidx[p["id"]]]; digits = 2))), jobs = $(fmt(p["jobs"])), f_out = $(fmt(p["f_out"])), " *
          "kg_per_capita_day = $(fmt(city["kg_per_capita_day"])))")
    end
    # Power
    sf = pw["substation_feeder"]
    for s in pw["substations"]
        w("  \"Primary substation $(s["name"])\"")
        w("  $(s["id"]) = PowerSubstation()")
        name = "pf_$(s["id"])"
        push!(feeders, name)
        w("  \"Substation $(s["name"]) to $(byid[s["host"]]["name"])\"")
        w("  $name = PowerFeeder(length = $(fmt(sf["length"])), n_parallel = $(fmt(sf["n_parallel"])))")
    end
    ef = pw["edge_feeder"]
    for (a, b) in edges
        name = "pf_$(a)_$(b)"
        push!(feeders, name)
        L = ef["detour"] * dist(byid[a], byid[b])
        w("  \"10 kV feeder $(byid[a]["name"]) - $(byid[b]["name"])\"")
        w("  $name = PowerFeeder(length = $(fmt(round(L))), n_parallel = $(fmt(ef["n_parallel"])))")
    end
    # Water
    for s in wt["sources"]
        w("  \"$(s["name"])\"")
        w("  $(s["id"]) = WaterSource(h_source = $(fmt(s["h_source"])))")
    end
    for r in wt["reservoirs"]
        w("  \"Reservoir $(r["name"])\"")
        w("  $(r["id"]) = WaterReservoir(area = $(fmt(r["area"])), h0 = $(fmt(r["h0"])), z_base = $(fmt(r["z_base"])))")
        w("  \"Aqueduct main $(r["source"]) to $(r["id"]), sized for the mean zone demand\"")
        w("  aq_$(r["id"]) = WaterMain(R = $(fmt(aq[r["id"]])))")
    end
    for (r, s, R) in trunks
        w("  \"Trunk main $r to $(byid[s]["name"])\"")
        w("  wm_$(r)_$(s) = WaterMain(R = $(fmt(R)))")
    end
    for (a, b, R) in edges_R
        w("  \"Distribution main $(byid[a]["name"]) - $(byid[b]["name"])\"")
        w("  wm_$(a)_$(b) = WaterMain(R = $(fmt(R)))")
    end
    # Mobility
    for (a, b) in edges
        coupled && break
        w("  \"Roads $(byid[a]["name"]) - $(byid[b]["name"])\"")
        w("  road_$(a)_$(b) = MobilityRoad(k = $(fmt(mb["road_k"])))")
    end
    for (l, a, b) in metro
        coupled && break
        w("  \"Metro line $l, $(byid[a]["name"]) - $(byid[b]["name"])\"")
        w("  metro_$(l)_$(a)_$(b) = MobilityMetroLink(k = $(fmt(mb["metro_k"])))")
    end
    for g in mb["gateways"]
        coupled && break
        w("  \"Commuter corridor $(g["name"]) into $(byid[g["parish"]]["name"]), $(fmt(g["inflow_daily"])) people/day\"")
        w("  $(g["id"]) = MobilityGateway(inflow_daily = $(fmt(g["inflow_daily"])))")
    end
    # Waste
    pl = ws["plant"]
    w("  \"$(pl["name"])\"")
    w("  $(pl["id"]) = WasteTreatmentPlant(capacity = $(fmt(pl["capacity_kg_s"])))")
    m_city = sum(p["population"] for p in P) * round(city["kg_per_capita_day"]; sigdigits = 7) / 86400
    if coupled
        w("  \"Waste unloaded at $(pl["name"]) by the agent trucks\"")
        w("  trucks = CoupledWasteInflow(m_ext = $(fmt(m_city)))")
    end
    for p in P
        coupled && break
        w("  \"Overnight collection route from $(p["name"])\"")
        w("  route_$(p["id"]) = WasteCollectionRoute(k = $(fmt(round(ws["route_k_per_resident"] * p["population"]; sigdigits = 3))))")
    end

    sumof(f) = join([f(p) for p in P], " + ")
    w("  \"Base (non-HVAC) electricity of all parishes since the start (J)\"")
    w("  variable E_base::Energy")
    w("  \"HVAC electricity of all parishes since the start (J)\"")
    w("  variable E_hvac::Energy")
    w("  \"Net electricity drawn by all parishes since the start (J)\"")
    w("  variable E_net::Energy")
    w("  \"Rooftop PV energy of all parishes since the start (Wh)\"")
    w("  variable E_pv::Real(units = \"W*h\")")
    w("  \"Energy stored in all community batteries (Wh)\"")
    w("  variable E_batt::Real(units = \"W*h\")")
    w("  \"Substation energy minus parish load energy minus feeder losses (J)\"")
    w("  variable E_balance::Energy")
    w("  \"Total net parish load (W)\"")
    w("  variable P_net::Power")
    w("  \"Total power delivered by the substations (W)\"")
    w("  variable P_substations::Power")
    w("  \"Total feeder losses (W)\"")
    w("  variable P_loss::Power")
    w("  \"Total rooftop PV output (W)\"")
    w("  variable P_pv::Power")
    w("  \"Integrated bus-voltage excursion outside V_nom (1 +- V_band) (V.s)\"")
    w("  variable V_violation::Real(units = \"V.s\")")
    w("  \"Integrated pressure-head shortfall below each parish's h_min (m.s)\"")
    w("  variable p_violation::Real(units = \"m.s\")")
    w("  \"Water delivered to all parishes since the start (m^3)\"")
    w("  variable V_served::Real(units = \"m3\")")
    w("  \"Source volume minus delivered volume minus reservoir storage change (m^3)\"")
    w("  variable water_balance::Real(units = \"m3\")")
    if coupled
    w("  \"Vehicle charging energy of all parishes since the start (J)\"")
    w("  variable E_ev::Energy")
    w("  \"Total vehicle charging demand (W)\"")
    w("  variable P_ev::Power")
    w("  \"People present in all parishes (people)\"")
    w("  variable people_present::Real")
    w("  \"People handed over by the agent simulation since the start, summed (people)\"")
    w("  variable people_exchanged::Real")
    w("  \"People present minus people handed over by the agents (people)\"")
    w("  variable people_total::Real")
    w("  \"Waste unloaded by the agent trucks since the start (kg)\"")
    w("  variable waste_delivered::Mass")
    w("  \"Waste delivered minus waste in the bunker and processed (kg)\"")
    w("  variable waste_balance::Mass")
    else
    w("  \"People in all parishes minus people held in the city by the gateways (people)\"")
    w("  variable people_total::Real")
    w("  \"People present in all parishes (people)\"")
    w("  variable people_present::Real")
    w("  \"Occupancy the parishes aim for at this hour, summed (people)\"")
    w("  variable people_target::Real")
    w("  \"Waste generated by all parishes since the start (kg)\"")
    w("  variable waste_generated::Mass")
    w("  \"Waste generated minus waste in bins, in the bunker and processed (kg)\"")
    w("  variable waste_balance::Mass")
    end
    w("relations")
    w("  initial E_base = 0")
    w("  initial E_hvac = 0")
    w("  initial E_net = 0")
    coupled && w("  initial E_ev = 0")
    w("  initial V_violation = 0")
    w("  initial p_violation = 0")
    w("  connect(climate.T_amb, ", join(["$(id).T_amb" for id in ids], ", "), ")")
    w("  connect(climate.G, ", join(["$(id).G" for id in ids], ", "), ")")
    # Power connections: each bus collects parish.p, feeder ends.
    bus = Dict(id => ["$(id).p"] for id in ids)
    for s in pw["substations"]
        w("  connect($(s["id"]).p, pf_$(s["id"]).p)")
        push!(bus[s["host"]], "pf_$(s["id"]).n")
    end
    for (a, b) in edges
        push!(bus[a], "pf_$(a)_$(b).p")
        push!(bus[b], "pf_$(a)_$(b).n")
    end
    for id in ids
        w("  connect(", join(bus[id], ", "), ")")
    end
    w("  connect(ground.g, ", join(vcat(["$(s["id"]).n" for s in pw["substations"]], ["$(id).n" for id in ids]), ", "), ")")
    # Water connections
    wnode = Dict(id => ["$(id).water"] for id in ids)
    resnode = Dict(r["id"] => ["$(r["id"]).port", "aq_$(r["id"]).b"] for r in wt["reservoirs"])
    srcnode = Dict(s["id"] => ["$(s["id"]).port"] for s in wt["sources"])
    for r in wt["reservoirs"]
        push!(srcnode[r["source"]], "aq_$(r["id"]).a")
    end
    for (r, s, _) in trunks
        push!(resnode[r], "wm_$(r)_$(s).a")
        push!(wnode[s], "wm_$(r)_$(s).b")
    end
    for (a, b, _) in edges_R
        push!(wnode[a], "wm_$(a)_$(b).a")
        push!(wnode[b], "wm_$(a)_$(b).b")
    end
    for s in wt["sources"]
        w("  connect(", join(srcnode[s["id"]], ", "), ")")
    end
    for r in wt["reservoirs"]
        w("  connect(", join(resnode[r["id"]], ", "), ")")
    end
    for id in ids
        w("  connect(", join(wnode[id], ", "), ")")
    end
    # Mobility connections (none when coupled: the agents move the people)
    mnode = Dict(id => ["$(id).people"] for id in ids)
    for (a, b) in edges
        push!(mnode[a], "road_$(a)_$(b).a")
        push!(mnode[b], "road_$(a)_$(b).b")
    end
    for (l, a, b) in metro
        push!(mnode[a], "metro_$(l)_$(a)_$(b).a")
        push!(mnode[b], "metro_$(l)_$(a)_$(b).b")
    end
    for g in mb["gateways"]
        push!(mnode[g["parish"]], "$(g["id"]).port")
    end
    for id in ids
        coupled && break
        w("  connect(", join(mnode[id], ", "), ")")
    end
    # Waste connections
    if coupled
        w("  connect(trucks.port, $(pl["id"]).port)")
    else
        for id in ids
            w("  connect($(id).waste, route_$(id).a)")
        end
        w("  connect(", join(vcat(["route_$(id).b" for id in ids], ["$(pl["id"]).port"]), ", "), ")")
    end
    # City balances
    subs = [s["id"] for s in pw["substations"]]
    w("  der(E_base) = ", sumof(p -> "$(p["id"]).P_base"))
    w("  der(E_hvac) = ", sumof(p -> "$(p["id"]).P_hvac"))
    w("  der(E_net) = ", sumof(p -> "$(p["id"]).P_net"))
    w("  E_pv = ", sumof(p -> "$(p["id"]).pv.E"))
    w("  E_batt = ", sumof(p -> "$(p["id"]).battery.E"))
    w("  P_net = ", sumof(p -> "$(p["id"]).P_net"))
    w("  P_pv = ", sumof(p -> "$(p["id"]).P_pv"))
    w("  P_substations = ", join(["$(s).P" for s in subs], " + "))
    w("  P_loss = ", join(["$(f).P_loss" for f in feeders], " + "))
    w("  E_balance = ", join(["$(s).E" for s in subs], " + "), " - (", sumof(p -> "$(p["id"]).load.E"), ") - (",
      join(["$(f).E_loss" for f in feeders], " + "), ")")
    w("  der(V_violation) = ", sumof(p -> "max(0, (1 - V_band) * V_nom - $(p["id"]).load.v) + max(0, $(p["id"]).load.v - (1 + V_band) * V_nom)"))
    w("  der(p_violation) = ", sumof(p -> "max(0, $(p["id"]).h_min - $(p["id"]).p_water)"))
    w("  V_served = ", sumof(p -> "$(p["id"]).tap.V_served"))
    w("  water_balance = ", join(["$(s["id"]).V_supplied" for s in wt["sources"]], " + "), " - V_served - (",
      join(vcat(["$(r["id"]).V - $(r["id"]).area * $(r["id"]).h0" for r in wt["reservoirs"]],
           ["$(p["id"]).storage.V - $(p["id"]).storage.area * $(p["id"]).storage.h0" for p in P]), " + "), ")")
    w("  people_present = ", sumof(p -> "$(p["id"]).district.N"))
    if coupled
        w("  der(E_ev) = ", sumof(p -> "$(p["id"]).P_ev"))
        w("  P_ev = ", sumof(p -> "$(p["id"]).P_ev"))
        w("  people_exchanged = ", sumof(p -> "$(p["id"]).district.C_ext"))
        w("  people_total = people_present - people_exchanged")
        w("  waste_delivered = trucks.M_delivered")
        w("  waste_balance = waste_delivered - ($(pl["id"]).S - $(pl["id"]).S0) - $(pl["id"]).M_processed")
        w("end")
        write(OUT_PATH_COUPLED, String(take!(io)))
        println("wrote ", OUT_PATH_COUPLED)
        println("  default inputs: people ", sum(p["population"] for p in P), ", vehicle charging ",
                fmt(sum(round(EV_W_PER_RESIDENT * p["population"]) for p in P)), " W, waste ", fmt(m_city), " kg/s")
        return
    end
    w("  people_total = people_present - (", join(["$(g["id"]).C" for g in mb["gateways"]], " + "), ")")
    w("  people_target = ", sumof(p -> "$(p["id"]).district.N_target"))
    w("  waste_generated = ", sumof(p -> "$(p["id"]).bins.M_generated"))
    w("  waste_balance = waste_generated - (", sumof(p -> "$(p["id"]).bins.M - $(p["id"]).bins.M0"),
      ") - ($(pl["id"]).S - $(pl["id"]).S0) - $(pl["id"]).M_processed")
    w("end")

    write(OUT_PATH, String(take!(io)))
    ncomp = 2 + length(P) + 2 * length(pw["substations"]) + length(edges) + length(wt["sources"]) +
            2 * length(wt["reservoirs"]) + length(trunks) + length(edges) + length(edges) + length(metro) +
            length(mb["gateways"]) + 1 + length(P)
    println("wrote ", OUT_PATH)
    println("  components: ", ncomp, " (parishes ", length(P), ", substations ", length(pw["substations"]),
            ", power feeders ", length(feeders), ", water sources ", length(wt["sources"]), ", reservoirs ",
            length(wt["reservoirs"]), ", water mains ", length(trunks) + length(edges) + length(wt["reservoirs"]),
            ", roads ", length(edges), ", metro links ", length(metro), ", gateways ", length(mb["gateways"]),
            ", waste routes ", length(P), ")")
    println("  expected sums: E_annual ", sum(p["E_annual_MWh"] for p in P), " MWh, Q_daily ",
            sum(p["Q_daily_m3"] for p in P), " m^3/day, population ", sum(p["population"] for p in P),
            ", households ", sum(p["households"] for p in P))
end

opts = parse_args(ARGS)
haskey(opts, "assemble") && assemble(opts)
generate(; coupled = haskey(opts, "coupled"))
