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

include(joinpath(@__DIR__, "generate_region.jl"))

const DATA_PATH = joinpath(ROOT, "data", "lisbon.json")
const OUT_PATH = joinpath(ROOT, "dyad", "lisbon.dyad")

# ---------------------------------------------------------------------------
# Helpers (haversine_m, fmt and the generator come from generate_region.jl)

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
                "hvac" => "BuildingStock models residential heating/cooling; Parish removes households x 666.3 kWh/yr of it from E_annual",
                "f_out" => "per-parish resident employed / population, scaled so sum(f_out x residents) = jobs - in-commuters",
                "battery" => "community battery 2 Wh per Wp of PV, rated at 0.5 W per Wp",
                "substations" => "6 primary substations placed in plausible zones; hosts are estimates, not E-REDES data",
            ),
        ),
        "city" => Dict(
            "population" => city["population_2021"],
            "households" => city["households_2021"],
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
            "plant" => isfile(DATA_PATH) ? JSON.parsefile(DATA_PATH)["waste"]["plant"] :
                       Dict("id" => "valorsul", "name" => "Valorsul, Sao Joao da Talha (Loures)", "capacity_kg_s" => 23.33,
                            "bunker_t" => 6048.0, "intake_t_per_year" => 662000.0),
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

generate(; coupled = false) = generate_muni(load_muni(DATA_PATH), nothing; coupled)

opts = parse_args(ARGS)
haskey(opts, "assemble") && assemble(opts)
generate(; coupled = haskey(opts, "coupled"))
