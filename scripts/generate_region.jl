# Generate one Dyad component per municipality, plus a region component that
# wires them together, from municipality data files in the data/lisbon.json
# schema.
#
# Usage, from the repo root:
#
#   julia +1.13.2 --project=. scripts/generate_region.jl data/lisbon.json \
#       data/sintra.json data/cascais.json data/oeiras.json data/amadora.json
#
#   Writes dyad/<municipality>.dyad for each file (component named by
#   meta.component, else the capitalised municipality key) and
#   dyad/lisbon_region.dyad (component `LisbonRegion`). Options:
#     --region NAME    region component name (default LisbonRegion)
#     --region-out F   region output file (default dyad/lisbon_region.dyad)
#     --no-region      only write the municipality components
#
# Commuters follow Lisbon's convention: a municipality's daytime targets add up
# to residents plus its gross in-commuters, and residents working elsewhere stay
# home. In the region, commuters between modelled municipalities become
# endogenous: the destination drops them from its gateways and the origin's
# parishes send them out through `out_modelled` (added to each parish's f_out
# by its share of the out-commuters, see `od_flows`).
#
# Extra keys a non-Lisbon file may carry on top of the Lisbon schema:
#   meta.municipality (string or {name}), meta.component, meta.display_name
#   climate:        LisbonClimate parameters (T_mean, T_amp, ...) or <param>_offset
#   power.gsp or power.transmission[1]: {name, lat, lon, V_hv, R_th} REN supply point
#   waste.plant.shared = true, or the same plant id in several files: the plant
#                   lives in the region, or in a file that owns it unshared
#   mobility.gateways / gateways: [{id, name, parish, inflow_daily, municipalities}]
#                   gross inflows from unmodelled municipalities
#   mobility.census_2021.{employed_in_by_origin, employed_out_by_destination}
#   or mobility.commuting_od.{Muni: {in_employed, out_employed}}: the commuter
#                   matrix between municipalities (destination's figure wins)
#   boundary_links: [{from, to, to_municipality, kind = "adjacent" | "corridor",
#                     name, mode, capacity_per_hour, terminus{municipality, parish},
#                     commuters_daily{outbound, inbound} or out_daily/in_daily,
#                     replaces_gateway}]
#                   each link is a `MobilityCorridor` (a corridor ends at its
#                   terminus when that is modelled); link flows are a fallback
#                   for the matrix and set a floor on capacity. An unknown far
#                   parish falls back to the nearest one, with a warning.
#
# A file without `boundary_links` (data/lisbon.json) is "embedded": its gateways
# already carry the in-commuters from the other modelled municipalities, so the
# region reduces them. Other files get a synthetic gateway per modelled origin
# for standalone use, which the region sets to zero.

using JSON

const ROOT = normpath(joinpath(@__DIR__, ".."))

const ALIASES = Dict("lisboa" => "lisbon")
const PLANT_ALIASES = Dict("tratolixo" => "tratolixo_trajouce")
plant_id(m) = (id = ident(m.d["waste"]["plant"]["id"]); get(PLANT_ALIASES, id, id))
const DEFAULT_REPLACES = Dict(
    ("lisbon", "sintra") => ["gw_ic19_sintra", "gw_a8_oeste"],
    ("lisbon", "cascais") => ["gw_a5_cascais"],
    ("lisbon", "amadora") => ["gw_ic19_sintra", "gw_a8_oeste"],
    ("lisbon", "oeiras") => ["gw_a5_cascais", "gw_ic19_sintra"],
)
const CORRIDOR_CAPACITY = Dict("rail" => 20000.0, "road" => 6000.0, "rail+road" => 26000.0, "metro" => 10800.0)
const GSP_DROP = 0.02             # REN Thevenin sag at the estimated peak, when power.gsp.R_th is absent
const TIE_R_PER_M = 1.0e-4        # Ohm/m per 60 kV circuit
const TIE_N_PARALLEL = 4.0
const TIE_DETOUR = 1.2
# Placeholder charging demand of agent vehicles per resident (W), the
# default of each `CoupledParish`'s `ev.P_ext` until the agents set it.
const EV_W_PER_RESIDENT = 10.0
const CLIMATE_PARAMS = Set(["T_mean", "T_amp", "day_T_peak", "dT_day_mean", "dT_day_amp", "day_dT_peak",
    "hour_T_peak", "latitude", "G_sc", "Kt_mean", "Kt_amp", "day_Kt_peak"])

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

ident(s) = replace(lowercase(String(s)), r"[^a-z0-9]+" => "_") |> x -> strip(x, '_')

function munikey(s)
    k = ident(Base.Unicode.normalize(String(s); stripmark = true))
    return get(ALIASES, k, k)
end

# ---------------------------------------------------------------------------
# Loading

struct Muni
    key::String
    comp::String
    path::String
    out::String
    d::Dict{String,Any}
    embedded::Bool
end

function load_muni(path)
    d = JSON.parsefile(path; dicttype = Dict{String,Any})
    meta = get(d, "meta", Dict{String,Any}())
    stem = splitext(basename(path))[1]
    mm = get(meta, "municipality", stem)
    key = munikey(mm isa AbstractDict ? get(mm, "name", stem) : mm)
    comp = get(meta, "component", uppercasefirst(key))
    out = joinpath(ROOT, "dyad", key * ".dyad")
    normalise!(d)
    return Muni(key, comp, path, out, d, !haskey(d, "boundary_links"))
end

const LINK_OUT_KEYS = ["commuters_daily", "out_daily", "commuters_out_daily", "persons_out_daily", "commuters", "flow_daily"]
const LINK_IN_KEYS = ["commuters_reverse_daily", "in_daily", "commuters_in_daily", "persons_in_daily", "commuters_reverse"]

"""
Bring the per-file schema variants to one form: every rail line under
`mobility.metro_lines`, `kind = "metro"` links as metro corridors, and
`mobility.remote_flows` (flows to modelled, non-adjacent municipalities) as
flow-only boundary links without a physical link.
"""
function normalise!(d)
    mb = get!(d, "mobility", Dict{String,Any}())
    lines = get!(mb, "metro_lines", Any[])
    append!(lines, get(mb, "rail_lines", []))
    delete!(mb, "rail_lines")
    for l in get(d, "boundary_links", [])
        if get(l, "kind", "") == "metro"
            l["kind"] = "corridor"
            l["mode"] = "metro"
            haskey(l, "name") || (l["name"] = "Metro " * string(get(l, "line", "")))
        end
    end
    flows = get!(d, "flow_only_links", Any[])
    for r in get(mb, "remote_flows", [])
        push!(flows, Dict{String,Any}("to_municipality" => r["municipality"],
            "out_daily" => get(r, "persons_out_daily", 0.0), "in_daily" => get(r, "persons_in_daily", 0.0)))
    end
    return d
end

"Gross daily inflow through a gateway; outflows of residents are not modelled (they stay home)."
function gateway_inflow(g)
    haskey(g, "inflow_daily") && return Float64(g["inflow_daily"])
    return Float64(get(g, "commuters_in", get(g, "inflow", 0.0)))
end

"Gateways of a file: `mobility.gateways` plus top-level `gateways`, by id."
function own_gateways(m::Muni)
    gws = Dict{String,Any}[]
    seen = Set{String}()
    for g in vcat(get(get(m.d, "mobility", Dict()), "gateways", []), get(m.d, "gateways", []))
        g["id"] in seen && continue
        push!(seen, g["id"])
        ms = haskey(g, "municipalities") ? String.(g["municipalities"]) :
             haskey(g, "municipality") ? [String(g["municipality"])] : String[]
        push!(gws, Dict{String,Any}("id" => ident(g["id"]), "name" => get(g, "name", g["id"]),
            "parish" => g["parish"], "inflow_daily" => gateway_inflow(g),
            "municipalities" => munikey.(ms)))
    end
    return gws
end

"Commuter dict `{outbound: {Muni: n}, inbound: {...}}` or plain numbers, as (a->b, b->a) totals."
function link_flows(l)
    cd = get(l, "commuters_daily", nothing)
    if cd isa AbstractDict
        tot(k) = sum(Float64(v) for v in values(get(cd, k, Dict())); init = 0.0)
        return tot("outbound"), tot("inbound")
    end
    get1(keys) = (for k in keys; haskey(l, k) && l[k] isa Number && return Float64(l[k]); end; 0.0)
    ab = get1(LINK_OUT_KEYS)
    ba = get1(LINK_IN_KEYS)
    return ab, ba
end

# ---------------------------------------------------------------------------
# Region plan: links, commuter matrix, gateway adjustments, shared plants

struct Link
    kind::String
    name::String
    mode::String
    capacity::Float64
    a::Tuple{String,String}     # (municipality key, parish id)
    b::Tuple{String,String}
    ab::Float64                 # commuters a -> b per day, as given on the link
    ba::Float64
    replaces::Vector{String}
    road_k::Float64
end

parish_of(m::Muni, pid) = findfirst(p -> p["id"] == pid, m.d["parishes"])

"Parish `pid` of municipality `mk`, or the one nearest `near` (lat, lon) when `pid` is unknown there."
function resolve_parish(byk, mk, pid, near)
    m = byk[mk]
    parish_of(m, pid) !== nothing && return (mk, String(pid))
    near === nothing && error("unknown parish $mk:$pid")
    q = argmin(p -> haversine_m(near..., p["lat"], p["lon"]), m.d["parishes"])
    println("  WARNING: $mk has no parish '$pid'; linking to nearest parish $(q["id"])")
    return (mk, String(q["id"]))
end

function endpoint(ep, own, side_muni, byk)
    occursin(':', ep) && return (munikey(split(ep, ':'; limit = 2)[1]), String(split(ep, ':'; limit = 2)[2]))
    side_muni !== nothing && return (munikey(side_muni), String(ep))
    hits = [k for (k, m) in byk if parish_of(m, ep) !== nothing]
    own in hits && return (own, String(ep))
    length(hits) == 1 && return (hits[1], String(ep))
    error("boundary link endpoint '$ep' (from $own) matches municipalities $hits")
end

"""
Commuters per day between modelled municipalities, `F[(origin, destination)]`.
The destination's own census figure wins, then the origin's, then link flows,
so each file's standalone commuter balance matches the region's.
"""
function commuter_matrix(munis, keys_)
    best = Dict{Tuple{String,String},Tuple{Int,Float64}}()
    acc = Dict{Tuple{Int,String,String},Float64}()
    add!(prio, o, d, v) = (o != d && o in keys_ && d in keys_) && (acc[(prio, o, d)] = get(acc, (prio, o, d), 0.0) + Float64(v))
    for m in munis
        c = get(get(m.d, "mobility", Dict()), "census_2021", Dict())
        for (k, v) in get(c, "employed_in_by_origin", Dict()); add!(1, munikey(k), m.key, v); end
        for (k, v) in get(c, "employed_out_by_destination", Dict()); add!(2, m.key, munikey(k), v); end
        for (k, v) in get(get(m.d, "mobility", Dict()), "in_commuters_by_municipality", Dict()); add!(1, munikey(k), m.key, v); end
        for (k, v) in get(get(m.d, "mobility", Dict()), "commuting_od", Dict())
            v isa AbstractDict || continue
            haskey(v, "in_employed") && add!(1, munikey(k), m.key, v["in_employed"])
            haskey(v, "out_employed") && add!(2, m.key, munikey(k), v["out_employed"])
        end
        for l in vcat(get(m.d, "boundary_links", []), get(m.d, "flow_only_links", []))
            cd = get(l, "commuters_daily", nothing)
            if cd isa AbstractDict
                for (k, v) in get(cd, "outbound", Dict()); add!(3, m.key, munikey(k), v); end
                for (k, v) in get(cd, "inbound", Dict()); add!(4, munikey(k), m.key, v); end
            elseif cd isa Number || any(k -> haskey(l, k), LINK_OUT_KEYS)
                other = munikey(get(l, "to_municipality", occursin(':', get(l, "to", "")) ? split(l["to"], ':')[1] : m.key))
                ab, ba = link_flows(l)
                add!(3, m.key, other, ab)
                add!(4, other, m.key, ba)
            end
        end
    end
    for ((prio, o, d), v) in acc
        (!haskey(best, (o, d)) || best[(o, d)][1] > prio) && (best[(o, d)] = (prio, v))
    end
    return Dict(k => v[2] for (k, v) in best)
end

function region_plan(munis)
    keys_ = Set(m.key for m in munis)
    byk = Dict(m.key => m for m in munis)
    links = Link[]
    seen = Set{Tuple}()
    for m in munis, l in get(m.d, "boundary_links", [])
        a = endpoint(l["from"], m.key, get(l, "from_municipality", nothing), byk)
        b = endpoint(l["to"], m.key, get(l, "to_municipality", nothing), byk)
        kind = get(l, "kind", "corridor")
        t = get(l, "terminus", nothing)
        if kind == "corridor" && t isa AbstractDict && haskey(t, "municipality") && munikey(t["municipality"]) in keys_
            b = (munikey(t["municipality"]), String(t["parish"]))
        end
        (a[1] in keys_ && b[1] in keys_) || (println("  skipping link to unmodelled ", a, " - ", b); continue)
        a[1] == b[1] && error("boundary link inside one municipality: $a - $b")
        a = resolve_parish(byk, a..., nothing)
        pa = byk[a[1]].d["parishes"][parish_of(byk[a[1]], a[2])]
        b = resolve_parish(byk, b..., (pa["lat"], pa["lon"]))
        key = (minmax(a, b)..., kind, kind == "adjacent" ? "" : get(l, "name", ""))
        key in seen && continue
        push!(seen, key)
        mode = get(l, "mode", kind == "adjacent" ? "road" : "rail")
        ab, ba = link_flows(l)
        cap = Float64(get(l, "capacity_per_hour", get(l, "capacity", get(CORRIDOR_CAPACITY, mode, 6000.0))))
        cap = max(cap, round((ab + ba) / 2))
        rep = get(l, "replaces_gateway", String[])
        rep = rep isa AbstractString ? [rep] : String.(rep)
        rk = Float64(get(get(m.d, "mobility", Dict()), "road_k", 150.0))
        push!(links, Link(kind, get(l, "name", "$(a[2]) - $(b[2])"), mode, cap, a, b, ab, ba, rep, rk))
    end
    F = commuter_matrix(munis, keys_)
    flows, out_share = od_flows(munis, F)

    # A gateway naming only modelled municipalities already stands for their commuters.
    covers(g, o) = !isempty(g["municipalities"]) && all(in(keys_), g["municipalities"]) && o in g["municipalities"]
    function anchor(m, o)
        for l in links
            l.a[1] == m.key && l.b[1] == o && return l.a[2]
            l.b[1] == m.key && l.a[1] == o && return l.b[2]
        end
        for l in links
            l.a[1] == m.key && return l.a[2]
            l.b[1] == m.key && return l.b[2]
        end
        return m.d["parishes"][1]["id"]
    end

    # Standalone gateways for commuters from the other modelled municipalities
    # (files with boundary_links); the region zeroes them.
    synth = Dict(m.key => Dict{String,Any}[] for m in munis)
    for m in munis, o in munis
        (m.embedded || o.key == m.key) && continue
        v = get(F, (o.key, m.key), 0.0)
        v == 0 && continue
        any(g -> covers(g, o.key), own_gateways(m)) && continue
        push!(synth[m.key], Dict{String,Any}("id" => "gwx_$(o.key)", "name" => "commuters from $(o.comp) (modelled in the region)",
            "parish" => anchor(m, o.key), "inflow_daily" => v, "municipalities" => [o.key], "synthetic" => true))
    end

    overrides = Dict(m.key => Dict{String,Float64}() for m in munis)
    out_modelled = Dict(m.key => sum((get(F, (m.key, o.key), 0.0) for o in munis); init = 0.0) for m in munis)
    for m in munis
        for g in synth[m.key]
            overrides[m.key][g["id"]] = 0.0
        end
        for g in own_gateways(m)
            all(in(keys_), g["municipalities"]) && !isempty(g["municipalities"]) && (overrides[m.key][g["id"]] = 0.0)
        end
        m.embedded || continue
        # Embedded files (Lisbon) carry every in-commuter in their gateways:
        # take the modelled ones off, along `replaces_gateway` or DEFAULT_REPLACES,
        # spilling to the largest remaining gateways when those run out.
        gw = Dict(g["id"] => g["inflow_daily"] for g in own_gateways(m))
        remaining = copy(gw)
        for o in munis
            o.key == m.key && continue
            into = get(F, (o.key, m.key), 0.0)
            into == 0 && continue
            rep = unique(vcat(String[], [l.replaces for l in links if Set([l.a[1], l.b[1]]) == Set([m.key, o.key])]...))
            order = isempty(rep) ? get(DEFAULT_REPLACES, (m.key, o.key), String[]) : rep
            for gid in order
                haskey(remaining, gid) || error("$(m.key) has no gateway $gid (replacing commuters from $(o.key))")
            end
            left = into
            for gid in order
                take = min(left, remaining[gid])
                remaining[gid] -= take
                left -= take
            end
            while left > 0.5
                gid = argmax(k -> remaining[k], collect(keys(remaining)))
                remaining[gid] <= 0 && error("$(m.key): gateways cannot absorb $(left) more commuters from $(o.key)")
                take = min(left, remaining[gid])
                println("  WARNING $(m.key): $(round(take)) commuters from $(o.key) taken off $gid (preferred gateways exhausted)")
                remaining[gid] -= take
                left -= take
            end
            println("  $(m.key): $(into) commuters/day from $(o.key) become endogenous")
        end
        for (gid, v) in remaining
            v != gw[gid] && (overrides[m.key][gid] = round(v))
        end
    end

    # Waste plants: a municipality flagged `shared` (or one of several naming
    # the same plant, unless embedded) sends its waste out through `waste_plant`
    # to a host municipality that owns the plant, or to a region-level plant.
    plants = Dict{String,Vector{String}}()
    for m in munis
        push!(get!(plants, plant_id(m), String[]), m.key)
    end
    shared = Dict(m.key => !m.embedded && (get(m.d["waste"]["plant"], "shared", false) == true ||
                                           length(plants[plant_id(m)]) > 1) for m in munis)
    hosts = Dict{String,String}()
    for (pid, ks) in plants, k in ks
        shared[k] || (hosts[pid] = k)
    end
    return (; links, flows, out_share, synth, overrides, out_modelled, F, shared, hosts, byk)
end

"""
Out-commuters of parish `p` to each modelled municipality, as data allow:
its own census destinations (`commuting.by_municipality`,
`commuting_2021.to_municipality`) when given, else one figure for every
destination, `employed_out_of_municipality`, then `resident_employed`,
then `population`. With `dests = nothing`, every destination the data list.
"""
function parish_out_seed(p, dests)
    for (k1, k2) in (("commuting", "by_municipality"), ("commuting_2021", "to_municipality"))
        c = get(get(p, k1, Dict()), k2, nothing)
        c isa AbstractDict || continue
        v = Dict{String,Float64}()
        for (k, x) in c
            x isa Number && (v[munikey(k)] = get(v, munikey(k), 0.0) + x)
        end
        return dests === nothing ? v : Dict(d => get(v, d, 0.0) for d in dests)
    end
    e = Float64(get(p, "employed_out_of_municipality", get(p, "resident_employed", p["population"])))
    return Dict(d => e for d in something(dests, ["all"]))
end

"""
Parish-level census commuter flows, one per origin-destination pair with
`F[(o, d)] > 0`. Origin parish i sends `X[i, d] = F[(o, d)] s[i, d] /
sum_i s[i, d]` (s from `parish_out_seed`); destination parish j receives in
proportion to its jobs. The parish-to-parish matrix is then the doubly
constrained `T[i, j] = X[i, d] jobs[j] / sum(jobs)`; every flow shares one
time profile, so a parish only feels its row and column sums, which the
flow's `w_a` and `w_b` carry. `out_share[m][pid]` is parish pid's share of
municipality m's out-commuters to the other modelled municipalities.
"""
function od_flows(munis, F)
    keys_ = [m.key for m in munis]
    X = Dict{Tuple{String,String},Vector{Pair{String,Float64}}}()
    out_share = Dict{String,Dict{String,Float64}}()
    for m in munis
        dests = [d for d in keys_ if get(F, (m.key, d), 0.0) > 0]
        P = m.d["parishes"]
        seeds = [parish_out_seed(p, dests) for p in P]
        R = Dict(String(p["id"]) => 0.0 for p in P)
        for d in dests
            S = sum(s[d] for s in seeds)
            S > 0 || error("$(m.key): no parish data for commuters to $d")
            X[(m.key, d)] = [String(p["id"]) => F[(m.key, d)] * s[d] / S for (p, s) in zip(P, seeds)]
            for (pid, v) in X[(m.key, d)]
                R[pid] += v
            end
        end
        tot = sum(values(R))
        out_share[m.key] = Dict(k => tot > 0 ? v / tot : 0.0 for (k, v) in R)
    end
    byk = Dict(m.key => m for m in munis)
    flows = [(; o, d, daily = F[(o, d)], origin = X[(o, d)],
                dest = [String(p["id"]) => Float64(p["jobs"]) for p in byk[d].d["parishes"]])
             for (o, d) in sort(collect(keys(X)))]
    return flows, out_share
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

const A_STORE = 50.0   # Parish.A_store (m^2)
const DEMAND_HARMONICS = [(0.15, 43200.0, 1), (0.49, 32400.0, 2)]   # WaterParishDemand (a1, t1), (a2, t2)

"""
Heads at time 0 on the daily periodic orbit of the linearised network (every
parish fully served): the mean solution plus the two demand harmonics as
phasors. Starting there, every reservoir and parish node is daily periodic.
Returns (parish heads, reservoir levels).
"""
function water_orbit(d, pidx, trunks, edges_R, aq, srcs)
    rs = d["water"]["reservoirs"]
    n, m = length(pidx), length(rs)
    ridx = Dict(r["id"] => n + k for (k, r) in enumerate(rs))
    G = zeros(n + m, n + m)
    b = zeros(n + m)
    C = zeros(n + m)
    C[1:n] .= A_STORE
    link!(i, j, g) = (G[i, i] += g; G[j, j] += g; G[i, j] -= g; G[j, i] -= g)
    for (a, c, R) in edges_R
        link!(pidx[a], pidx[c], 1 / R)
    end
    for (r, p, R) in trunks
        link!(ridx[r], pidx[p], 1 / R)
    end
    for r in rs
        i = ridx[r["id"]]
        G[i, i] += 1 / aq[r["id"]]
        b[i] += srcs[r["source"]]["h_source"] / aq[r["id"]]
        C[i] = r["area"]
    end
    q = zeros(n)
    for p in d["parishes"]
        q[pidx[p["id"]]] = p["Q_daily_m3"] / 86400
    end
    b[1:n] .-= q
    x = G \ b
    for (a, t, k) in DEMAND_HARMONICS
        ω = 2π * k / 86400
        B = zeros(ComplexF64, n + m)
        B[1:n] .= -q .* a .* exp(-im * ω * t)
        M = complex(G)
        for i in eachindex(C)
            M[i, i] += im * ω * C[i]
        end
        x .+= real.(M \ B)
    end
    return x[1:n], Dict(r["id"] => x[ridx[r["id"]]] - r["z_base"] for r in rs)
end

# ---------------------------------------------------------------------------
# Waste plants

"Mean waste generation of a municipality (kg/s)."
waste_rate(m) = sum(p["population"] for p in m.d["parishes"]) * m.d["city"]["kg_per_capita_day"] / 86400

"""
Waste the plant receives from municipalities outside the model (kg/s): its
annual intake minus the mean generation of the modelled municipalities it serves.
"""
function plant_external(pl, served)
    ext = pl["intake_t_per_year"] * 1e3 / (365 * 86400) - sum(waste_rate, served)
    ext >= 0 || error("plant $(pl["name"]): modelled municipalities exceed its annual intake")
    ext < pl["capacity_kg_s"] || error("plant $(pl["name"]): intake exceeds capacity")
    return ext
end

plant_args(pl, ext, S0) = "capacity = $(fmt(pl["capacity_kg_s"])), S_cap = $(fmt(pl["bunker_t"] * 1e3)), m_ext = $ext, S0 = $S0"

const PLANT_S_HALF = 2.0e4   # WasteTreatmentPlant.S_half (kg)

"Bunker stock once the night's deliveries are burned and only external waste arrives (kg)."
plant_floor(pl, ext) = PLANT_S_HALF * ext / (pl["capacity_kg_s"] - ext)

route_k(m, p) = round(m.d["waste"]["route_k_per_resident"] * p["population"]; sigdigits = 3)

"""
Bin stocks and bunker stock at 00:00 on the daily periodic orbit of one plant
and the parishes it serves, from the equations of `WasteGeneration`,
`WasteCollectionRoute` and `WasteTreatmentPlant` integrated (RK4, 30 s) over
20 days from the default start. Returns (parish id => M0, S0).
"""
function waste_orbit(pl, served, ext)
    par = [((m.key, p["id"]), p["population"] * m.d["city"]["kg_per_capita_day"], route_k(m, p)) for m in served for p in m.d["parishes"]]
    g = [x[2] / 86400 for x in par]
    Mc = [2 * x[2] for x in par]
    k = [x[3] for x in par]
    cap, Sc = pl["capacity_kg_s"], pl["bunker_t"] * 1e3
    win(t) = 0.5 * (1 + tanh((cos(2π * (t - 3600) / 86400) - cos(π * 28800 / 86400)) / 0.05))
    function f(t, M, S)
        gen = 1 + 0.5 * cos(2π * (t - 72000) / 86400)
        r = k .* win(t) .* (M ./ Mc .- S / Sc)
        return g .* gen .- r, sum(r) + ext - cap * S / (S + PLANT_S_HALF)
    end
    M, S, dt = 0.25 .* Mc, 0.0, 30.0
    for n in 0:(20 * 2880 - 1)
        t = n * dt
        k1 = f(t, M, S)
        k2 = f(t + dt / 2, M .+ dt / 2 .* k1[1], S + dt / 2 * k1[2])
        k3 = f(t + dt / 2, M .+ dt / 2 .* k2[1], S + dt / 2 * k2[2])
        k4 = f(t + dt, M .+ dt .* k3[1], S + dt * k3[2])
        M = M .+ dt / 6 .* (k1[1] .+ 2 .* k2[1] .+ 2 .* k3[1] .+ k4[1])
        S += dt / 6 * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2])
    end
    return Dict(x[1] => round(Mi; sigdigits = 6) for (x, Mi) in zip(par, M)), round(S; sigdigits = 6)
end

"""
Waste start state: a file that owns its plant (Lisbon's Valorsul) starts on
its standalone orbit, and the region on the orbit with every modelled
municipality each plant serves (the host's bins and bunker are overridden there).
"""
function waste_plan(munis, plan)
    served = Dict{String,Vector{Muni}}()
    for m in munis
        push!(get!(served, plant_id(m), Muni[]), m)
    end
    M0 = Dict{Tuple{String,String},Float64}()
    S0_host = Dict{String,Float64}()
    region = Dict{String,NamedTuple}()
    for (pid, ms) in served
        hosts = [m for m in ms if plan === nothing || !plan.shared[m.key]]
        for h in hosts
            pl = h.d["waste"]["plant"]
            ext = round(plant_external(pl, [h]); sigdigits = 6)
            bins, S0 = waste_orbit(pl, [h], ext)
            merge!(M0, bins)
            S0_host[h.key] = S0
        end
        (plan === nothing || length(ms) == length(hosts)) && continue
        pl = argmax(m -> m.d["waste"]["plant"]["capacity_kg_s"], ms).d["waste"]["plant"]
        ext = round(plant_external(pl, ms); sigdigits = 6)
        bins, S0 = waste_orbit(pl, ms, ext)
        for m in ms, p in m.d["parishes"]
            plan.shared[m.key] && (M0[(m.key, p["id"])] = bins[(m.key, p["id"])])
        end
        region[pid] = (; ext, S0, bins, floor = plant_floor(pl, ext), rate = sum(waste_rate, ms))
        println("waste pre-solve $pid: modelled ", round(region[pid].rate; digits = 4), " kg/s, external $ext kg/s, ",
                "bunker at 00:00 $S0 kg, floor ", round(region[pid].floor; digits = 1), " kg")
    end
    return (; M0, S0_host, region)
end

# ---------------------------------------------------------------------------
# Municipality component

function gsp_info(m::Muni)
    d = m.d
    byid = Dict(p["id"] => p for p in d["parishes"])
    tr = get(d["power"], "transmission", [])
    g = get(d["power"], "gsp", isempty(tr) ? Dict{String,Any}() : tr[1])
    hosts = [byid[s["host"]] for s in d["power"]["substations"]]
    lat = get(g, "lat", sum(p["lat"] for p in hosts) / length(hosts))
    lon = get(g, "lon", sum(p["lon"] for p in hosts) / length(hosts))
    return (; name = get(g, "name", "REN grid supply point"), lat, lon,
        V_hv = Float64(get(g, "V_hv", 60e3)), R_th = Float64(get(g, "R_th", 0.0)))
end

"Thevenin resistance giving a `GSP_DROP` sag at 1.6 x the mean demand, so each supply point is sized for its load."
function region_R_gsp(m::Muni, gsp)
    gsp.R_th > 0 && return gsp.R_th
    P_est = 1.6 * sum(p["E_annual_MWh"] for p in m.d["parishes"]) * 1e6 / 8760
    return round(GSP_DROP * gsp.V_hv^2 / P_est; sigdigits = 3)
end

function climate_args(d)
    c = get(d, "climate", Dict{String,Any}())
    args = ["day_of_year = day_of_year"]
    base = Dict("T_mean" => 290.61, "Kt_mean" => 0.5863, "T_amp" => 5.739, "latitude" => 38.7223)
    for (k, v) in sort(collect(c); by = first)
        v isa Number || continue
        k in CLIMATE_PARAMS || (endswith(k, "_offset") && k[1:end-7] in CLIMATE_PARAMS) || continue
        if endswith(k, "_offset") && haskey(base, k[1:end-7])
            push!(args, "$(k[1:end-7]) = $(fmt(base[k[1:end-7]] + v))")
        elseif !endswith(k, "_offset")
            push!(args, "$k = $(fmt(v))")
        end
    end
    return join(args, ", ")
end

"Rescale f_out so daytime targets add up to residents plus net gateway inflow."
function check_commuters!(m::Muni, gws)
    P = m.d["parishes"]
    D = sum(p["jobs"] - p["f_out"] * p["population"] for p in P)
    G = sum((g["inflow_daily"] for g in gws); init = 0.0)
    out = sum(p["f_out"] * p["population"] for p in P)
    rel = abs(D - G) / max(out, 1.0)
    println("  $(m.key): jobs - out-commuters = $(round(D; digits = 1)), net gateway inflow = $(round(G; digits = 1))")
    if rel > 1e-3
        need = sum(p["jobs"] for p in P) - G
        need > 0 || error("$(m.key): gateways exceed jobs; cannot balance commuters")
        s = need / out
        println("  WARNING $(m.key): rescaling f_out by $(round(s; digits = 4)) to balance commuters")
        for p in P
            p["f_out"] = round(s * p["f_out"]; digits = 4)
        end
    end
end

function generate_muni(m::Muni, plan, wp = waste_plan([m], nothing); coupled = false)
    coupled && plan !== nothing && error("the coupled component is generated for a standalone municipality only")
    comp = coupled ? m.comp * "Coupled" : m.comp
    out = coupled ? replace(m.out, r"\.dyad$" => "_coupled.dyad") : m.out
    d = m.d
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
    gsp = gsp_info(m)
    shared_plant = plan === nothing ? false : plan.shared[m.key]
    gws = vcat(own_gateways(m), plan === nothing ? Dict{String,Any}[] : plan.synth[m.key])
    m.embedded || check_commuters!(m, gws)
    popM = Float64(sum(p["population"] for p in P))
    seed_tot = Dict(p["id"] => sum(values(parish_out_seed(p, nothing))) for p in P)
    oshare(p) = plan === nothing ? seed_tot[p["id"]] / sum(values(seed_tot)) : plan.out_share[m.key][p["id"]]
    display = get(get(d, "meta", Dict()), "display_name", m.key == "lisbon" ? "The city of Lisbon" : m.comp)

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
        (q > 0 && dh > 0) || error("$(m.key) reservoir $(r["id"]): outflow $q m^3/s, source head margin $dh m")
        aq[r["id"]] = dh / q
    end
    pmin, pmin_id = findmin(i -> h[i] - byid[ids[i]]["z"], 1:length(ids))
    println("$(m.key) water pre-solve: min mean-demand pressure head ", round(pmin; digits = 1), " m at ", ids[pmin_id])
    hpk, _, _ = water_presolve(d, pidx, trunks, edges_R; factor = 1.65)
    ppk, ppk_id = findmin(i -> hpk[i] - byid[ids[i]]["z"], 1:length(ids))
    println("  at peak demand (x1.65, initial levels): ", round(ppk; digits = 1), " m at ", ids[ppk_id])
    h0_node, h0_res = water_orbit(d, pidx, trunks, edges_R, aq, srcs)
    for r in wt["reservoirs"]
        println("  ", r["id"], ": mean outflow ", round(outflow[r["id"]]; digits = 4), " m^3/s, aqueduct R ",
                round(aq[r["id"]]; digits = 1), ", mean level ", r["h0"], " m, level at 00:00 ", round(h0_res[r["id"]]; digits = 4), " m")
    end

    # Metro (or suburban rail) links inside the municipality
    metro = Tuple{String,String,String}[]
    for l in get(mb, "metro_lines", [])
        seen = Set{Tuple{String,String}}()
        seq = l["parish_sequence"]
        for k in 1:length(seq)-1
            a, b = seq[k], seq[k+1]
            key = a < b ? (a, b) : (b, a)
            key in seen && continue
            push!(seen, key)
            push!(metro, (ident(l["name"]), a, b))
        end
    end

    feeders = String[]
    pl = ws["plant"]
    script = "scripts/generate_region.jl"
    w("# GENERATED FILE - do not edit by hand.")
    w("# Written by $script from $(relpath(m.path, ROOT));")
    w("# rerun the generator after editing the data (see CONTRIBUTING.md).")
    if get(get(d, "meta", Dict()), "synthetic", false) == true
        w("# SYNTHETIC FIXTURE DATA: placeholder until the real municipality file lands.")
    end
    w()
    w("\"\"\"")
    m_city = parse(Float64, fmt(waste_rate(m)))
    ext = round(plant_external(pl, [m]); sigdigits = 6)
    if coupled
    w("$display, for co-simulation with an agent-based simulation.")
    w()
    w("The power and water networks are those of `$(m.comp)`: $(length(pw["substations"])) substations on one")
    w("REN grid supply point (`gsp`) and a `PowerFeeder` on each of the $(length(edges)) adjacency edges;")
    w("bulk sources, $(length(wt["reservoirs"])) zone reservoirs and the trunk and distribution mains. The")
    w("$(length(P)) parishes are `CoupledParish`es. The agents set, between integration steps:")
    w("- `<parish>.district.N_ext`, people present (default: residents);")
    w("- `<parish>.ev.P_ext`, vehicle charging demand (default: $(fmt(EV_W_PER_RESIDENT)) W per resident);")
    w("- `trucks.m_ext`, waste unloaded at $(pl["name"]) (default: the")
    w("  municipality's mean generation).")
    w("They read back `<parish>.v_bus`, `<parish>.P_net`, `climate.T_amb` and")
    w("`$(plant_id(m)).S`. The agents move the people, so there are no roads, rail")
    w("links or gateways, and they collect the waste, so there are no bins or")
    w("routes. The bunker starts at the steady stock for the default deliveries.")
    w("City-level balances are computed for the tests.")
    w("\"\"\"")
    w("component $comp")
    else
    w("$display: all $(length(P)) freguesias wired into four city networks.")
    w()
    w("One `LisbonClimate` drives every parish. Power: $(length(pw["substations"])) primary substations feed")
    w("their host parishes, and a `PowerFeeder` along each of the $(length(edges)) adjacency edges")
    w("meshes the 10 kV distribution. The substations hang off one REN grid supply point")
    w("(`gsp`, stiff unless `R_gsp > 0`), whose `p` pin is the municipality's HV bus.")
    w("Water: bulk sources fill $(length(wt["reservoirs"])) zone")
    w("reservoirs through aqueduct mains; reservoir-to-parish trunk mains and a `WaterMain`")
    w("on every adjacency edge distribute it. Mobility: a road on every edge, $(length(metro))")
    w("rail/metro links and $(length(gws)) commuter gateways (inflows set by `inflow_<gateway>`).")
    if shared_plant
        w("Waste: one overnight collection route per parish to the shared plant $(pl["name"]),")
        w("which lives outside this component: connect `waste_plant` to it.")
    else
        w("Waste: one overnight collection route per parish to the $(pl["name"]) plant.")
    end
    w("City-level balance variables (people, water, waste, energy) and integrated voltage")
    w("and pressure violations are computed for the tests.")
    w("\"\"\"")
    w("component $comp")
    end
    if shared_plant
        w("  \"Collection routes' delivery point, to the shared waste plant\"")
        w("  waste_plant = WastePort()")
    end
    w("  \"Day of year at time = 0 (1 = 1 January)\"")
    w("  parameter day_of_year::Real = 15.0")
    w("  \"Time since Monday 00:00 at simulation time 0 (s)\"")
    w("  parameter t_week::Time = 0.0")
    w("  \"Initial indoor temperature of every housing stock (K)\"")
    w("  parameter T_in0::Temperature = 291.65")
    w("  \"Nominal bus voltage for the voltage-band check (V)\"")
    w("  parameter V_nom::Voltage = $(fmt(pw["V_nom"]))")
    w("  \"Allowed relative deviation of bus voltages (1)\"")
    w("  parameter V_band::Real(units = \"1\") = 0.1")
    w("  \"Open-circuit voltage of the REN grid supply point (V)\"")
    w("  parameter V_hv::Voltage = $(fmt(gsp.V_hv))")
    w("  \"Thevenin resistance of the REN grid at the supply point (Ohm); 0 = stiff\"")
    w("  parameter R_gsp::Resistance = $(fmt(gsp.R_th))")
    if !shared_plant
        w("  \"Waste delivered to $(pl["name"]) by municipalities outside this component (kg/s)\"")
        w("  parameter waste_ext::MassFlowRate = $(fmt(ext))")
        w("  \"Waste in the $(pl["name"]) bunker at t = 0 (kg)\"")
        w("  parameter waste_S0::Mass = $(fmt(coupled ? round(plant_floor(pl, ext + m_city); sigdigits = 7) : wp.S0_host[m.key]))")
    end
    if !coupled
    w("  \"Residents commuting to other modelled municipalities, added to each parish's f_out by its share of them (people/day)\"")
    w("  parameter out_modelled::Real = 0.0")
    for g in gws
        w("  \"Commuters entering through $(g["name"]) (people/day, negative = net outflow)\"")
        w("  parameter inflow_$(g["id"])::Real = $(fmt(g["inflow_daily"]))")
    end
    end
    w("  \"Municipality-wide outdoor climate\"")
    w("  climate = LisbonClimate($(climate_args(d)))")
    w("  \"Common electrical reference\"")
    w("  ground = ElectricalComponents.Analog.Basic.Ground()")
    w("  \"$(gsp.name)\"")
    w("  gsp = PowerSubstation(V_nom = V_hv, R_int = R_gsp)")
    for p in P
        w("  \"$(p["name"]) ($(get(p, "zone", "")))\"")
        coupled && (w("  $(p["id"]) = CoupledParish(residents = $(fmt(p["population"])), households = $(fmt(p["households"])), " *
          "E_annual = $(fmt(p["E_annual_MWh"] * 1e6)), t_week = t_week, T_in0 = T_in0, " *
          "P_peak = $(fmt(p["P_peak_Wp"])), E_batt = $(fmt(p["E_batt_Wh"])), P_batt = $(fmt(p["P_batt_W"])), " *
          "Q_daily = $(fmt(p["Q_daily_m3"])), z = $(fmt(p["z"])), h0_water = $(fmt(round(h0_node[pidx[p["id"]]]; digits = 3))), jobs = $(fmt(p["jobs"])), f_out = $(fmt(p["f_out"])), " *
          "district(N_ext = $(fmt(Float64(p["population"])))), ev(P_ext = $(fmt(round(EV_W_PER_RESIDENT * p["population"])))))"); continue)
        w("  $(p["id"]) = Parish(population = $(fmt(p["population"])), households = $(fmt(p["households"])), " *
          "E_annual = $(fmt(p["E_annual_MWh"] * 1e6)), t_week = t_week, T_in0 = T_in0, " *
          "P_peak = $(fmt(p["P_peak_Wp"])), E_batt = $(fmt(p["E_batt_Wh"])), P_batt = $(fmt(p["P_batt_W"])), " *
          "Q_daily = $(fmt(p["Q_daily_m3"])), z = $(fmt(p["z"])), h0_water = $(fmt(round(h0_node[pidx[p["id"]]]; digits = 3))), jobs = $(fmt(p["jobs"])), f_out = $(fmt(p["f_out"])) + out_modelled * $(fmt(oshare(p))) / $(fmt(p["population"])), " *
          "kg_per_capita_day = $(fmt(city["kg_per_capita_day"])), bins(M0 = $(fmt(wp.M0[(m.key, p["id"])]))))")
    end
    sf = pw["substation_feeder"]
    for s in pw["substations"]
        w("  \"Primary substation $(s["name"])\"")
        w("  $(s["id"]) = PowerHVSubstation(V_nom = V_nom, V_hv_nom = V_hv)")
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
    for s in wt["sources"]
        w("  \"$(s["name"])\"")
        w("  $(s["id"]) = WaterSource(h_source = $(fmt(s["h_source"])))")
    end
    for r in wt["reservoirs"]
        w("  \"Reservoir $(r["name"])\"")
        w("  $(r["id"]) = WaterReservoir(area = $(fmt(r["area"])), h0 = $(fmt(round(h0_res[r["id"]]; digits = 4))), z_base = $(fmt(r["z_base"])))")
        w("  \"Aqueduct main $(r["source"]) to $(r["id"]), sized for the mean zone demand at mean level $(fmt(r["h0"])) m\"")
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
    for g in gws
        coupled && break
        w("  \"Commuter corridor $(g["name"]) into $(byid[g["parish"]]["name"]), $(fmt(g["inflow_daily"])) people/day by default\"")
        w("  $(g["id"]) = MobilityGateway(inflow_daily = inflow_$(g["id"]), t_week = t_week)")
    end
    if !shared_plant
        w("  \"$(pl["name"])\"")
        w("  $(plant_id(m)) = WasteTreatmentPlant($(plant_args(pl, "waste_ext", "waste_S0")))")
    end
    if coupled
        w("  \"Waste unloaded at $(pl["name"]) by the agent trucks\"")
        w("  trucks = CoupledWasteInflow(m_ext = $(fmt(m_city)))")
    end
    for p in P
        coupled && break
        w("  \"Overnight collection route from $(p["name"])\"")
        w("  route_$(p["id"]) = WasteCollectionRoute(k = $(fmt(route_k(m, p))))")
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
    w("  \"Power delivered by the REN grid supply point (W)\"")
    w("  variable P_gsp::Power")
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
    w("  \"Waste delivered plus external deliveries minus waste in the bunker and processed (kg)\"")
    else
    w("  \"People in all parishes minus people held in the city by the gateways (people)\"")
    w("  variable people_total::Real")
    w("  \"People present in all parishes (people)\"")
    w("  variable people_present::Real")
    w("  \"Occupancy the parishes aim for at this hour, summed (people)\"")
    w("  variable people_target::Real")
    w("  \"Waste generated by all parishes since the start (kg)\"")
    w("  variable waste_generated::Mass")
    if shared_plant
        w("  \"Waste delivered to the shared plant since the start (kg)\"")
        w("  variable M_exported::Mass")
        w("  \"Waste generated minus waste in bins and delivered to the shared plant (kg)\"")
    else
        w("  \"Waste generated plus external deliveries minus waste in bins, in the bunker and processed (kg)\"")
    end
    end
    w("  variable waste_balance::Mass")
    w("relations")
    w("  initial E_base = 0")
    w("  initial E_hvac = 0")
    w("  initial E_net = 0")
    coupled && w("  initial E_ev = 0")
    w("  initial V_violation = 0")
    w("  initial p_violation = 0")
    shared_plant && w("  initial M_exported = 0")
    w("  connect(climate.T_amb, ", join(["$(id).T_amb" for id in ids], ", "), ")")
    w("  connect(climate.G, ", join(["$(id).G" for id in ids], ", "), ")")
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
    w("  connect(gsp.p, ", join(["$(s["id"]).hv_p" for s in pw["substations"]], ", "), ")")
    w("  connect(ground.g, gsp.n, ", join(vcat(["$(s["id"]).hv_n" for s in pw["substations"]],
        ["$(s["id"]).n" for s in pw["substations"]], ["$(id).n" for id in ids]), ", "), ")")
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
    mnode = Dict(id => ["$(id).people"] for id in ids)
    for (a, b) in edges
        push!(mnode[a], "road_$(a)_$(b).a")
        push!(mnode[b], "road_$(a)_$(b).b")
    end
    for (l, a, b) in metro
        push!(mnode[a], "metro_$(l)_$(a)_$(b).a")
        push!(mnode[b], "metro_$(l)_$(a)_$(b).b")
    end
    for g in gws
        push!(mnode[g["parish"]], "$(g["id"]).port")
    end
    for id in ids
        coupled && break
        w("  connect(", join(mnode[id], ", "), ")")
    end
    sink = shared_plant ? "waste_plant" : "$(plant_id(m)).port"
    if coupled
        w("  connect(trucks.port, $sink)")
    else
        for id in ids
            w("  connect($(id).waste, route_$(id).a)")
        end
        w("  connect(", join(vcat(["route_$(id).b" for id in ids], [sink]), ", "), ")")
    end
    subs = [s["id"] for s in pw["substations"]]
    w("  der(E_base) = ", sumof(p -> "$(p["id"]).P_base"))
    w("  der(E_hvac) = ", sumof(p -> "$(p["id"]).P_hvac"))
    w("  der(E_net) = ", sumof(p -> "$(p["id"]).P_net"))
    w("  E_pv = ", sumof(p -> "$(p["id"]).pv.E"))
    w("  E_batt = ", sumof(p -> "$(p["id"]).battery.E"))
    w("  P_net = ", sumof(p -> "$(p["id"]).P_net"))
    w("  P_pv = ", sumof(p -> "$(p["id"]).P_pv"))
    w("  P_substations = ", join(["$(s).P" for s in subs], " + "))
    w("  P_gsp = gsp.P")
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
        w("  waste_balance = waste_delivered - ($(plant_id(m)).S - $(plant_id(m)).S0) - $(plant_id(m)).M_processed + $(plant_id(m)).M_external")
        w("end")
        write(out, String(take!(io)))
        println("wrote ", out)
        println("  default inputs: people ", sum(p["population"] for p in P), ", vehicle charging ",
                fmt(sum(round(EV_W_PER_RESIDENT * p["population"]) for p in P)), " W, waste ", fmt(m_city),
                " kg/s; bunker steady stock ", fmt(round(plant_floor(pl, ext + m_city); sigdigits = 7)), " kg")
        return gws
    end
    w("  people_total = people_present - (", join(["$(g["id"]).C" for g in gws], " + "), ")")
    w("  people_target = ", sumof(p -> "$(p["id"]).district.N_target"))
    w("  waste_generated = ", sumof(p -> "$(p["id"]).bins.M_generated"))
    if shared_plant
        w("  der(M_exported) = -(", join(["route_$(id).b.m" for id in ids], " + "), ")")
        w("  waste_balance = waste_generated - (", sumof(p -> "$(p["id"]).bins.M - $(p["id"]).bins.M0"), ") - M_exported")
    else
        w("  waste_balance = waste_generated - (", sumof(p -> "$(p["id"]).bins.M - $(p["id"]).bins.M0"),
          ") - ($(plant_id(m)).S - $(plant_id(m)).S0) - $(plant_id(m)).M_processed + $(plant_id(m)).M_external")
    end
    w("end")

    write(m.out, String(take!(io)))
    println("wrote ", m.out)
    println("  parishes ", length(P), ", substations ", length(pw["substations"]), ", power feeders ", length(feeders),
            ", water sources ", length(wt["sources"]), ", reservoirs ", length(wt["reservoirs"]),
            ", water mains ", length(trunks) + length(edges) + length(wt["reservoirs"]), ", roads ", length(edges),
            ", rail links ", length(metro), ", gateways ", length(gws), shared_plant ? ", shared waste plant" : "")
    println("  expected sums: E_annual ", sum(p["E_annual_MWh"] for p in P), " MWh, Q_daily ",
            sum(p["Q_daily_m3"] for p in P), " m^3/day, population ", sum(p["population"] for p in P),
            ", households ", sum(p["households"] for p in P))
    return gws
end

# ---------------------------------------------------------------------------
# Region component

"Interties between municipalities that share a border; corridors only join grids not yet connected."
function intertie_pairs(links)
    root = Dict{String,String}()
    find(k) = (r = get!(root, k, k); r == k ? k : find(r))
    pairs = Tuple{String,String}[]
    for adjacent_pass in (true, false), l in links
        (l.kind == "adjacent") == adjacent_pass || continue
        pr = minmax(l.a[1], l.b[1])
        pr in pairs && continue
        ra, rb = find(pr[1]), find(pr[2])
        (adjacent_pass || ra != rb) || continue
        push!(pairs, pr)
        root[ra] = rb
    end
    return sort(pairs)
end

function generate_region(munis, plan, gws_of, name, out, wp)
    io = IOBuffer()
    w(s...) = println(io, s...)
    byk = plan.byk
    links = plan.links
    pairs = intertie_pairs(links)
    gsps = Dict(m.key => gsp_info(m) for m in munis)
    shared_plants = Dict{String,Any}()
    for m in munis
        plan.shared[m.key] || continue
        pl = m.d["waste"]["plant"]
        get!(shared_plants, plant_id(m), Dict("plant" => pl, "munis" => String[]))
        push!(shared_plants[plant_id(m)]["munis"], m.key)
        pl["capacity_kg_s"] > shared_plants[plant_id(m)]["plant"]["capacity_kg_s"] && (shared_plants[plant_id(m)]["plant"] = pl)
    end

    w("# GENERATED FILE - do not edit by hand.")
    w("# Written by scripts/generate_region.jl from ", join([relpath(m.path, ROOT) for m in munis], ", "), ";")
    w("# rerun the generator after editing the data (see CONTRIBUTING.md).")
    w()
    w("\"\"\"")
    w("The region ", join([m.comp for m in munis], " + "), ": one component per municipality,")
    w("wired together.")
    w()
    w("Power: each municipality's REN grid supply point gets a Thevenin resistance (2 % sag")
    w("at its estimated peak) and")
    w("$(length(pairs)) 60 kV interties join the supply points of neighbouring municipalities.")
    w("Mobility: $(length(plan.flows)) `MobilityCommuterFlow`s, one per origin-destination pair, carry the")
    w("INE Censos 2021 commuters between modelled municipalities: out of every origin parish")
    w("by its out-commuters (per-parish census destinations where the data have them) and")
    w("into every destination parish by its jobs. The gateways they replace are zeroed or")
    w("reduced, and gateways to unmodelled municipalities stay. Water stays per municipality.")
    w("Waste: ", isempty(shared_plants) ? "per municipality." :
        join(["$(v["plant"]["name"]) also serves " * join(v["munis"], ", ") *
              (haskey(plan.hosts, k) ? " (plant inside $(plan.hosts[k]))" : "") for (k, v) in sort(collect(shared_plants); by = first)], "; ") * ".")
    w("Region totals are the sums of the municipality totals; `E_balance` adds the HV level.")
    w("\"\"\"")
    w("component $name")
    w("  \"Day of year at time = 0 (1 = 1 January)\"")
    w("  parameter day_of_year::Real = 15.0")
    w("  \"Time since Monday 00:00 at simulation time 0 (s)\"")
    w("  parameter t_week::Time = 0.0")
    w("  \"Initial indoor temperature of every housing stock (K)\"")
    w("  parameter T_in0::Temperature = 291.65")
    for m in munis
        args = ["day_of_year = day_of_year", "t_week = t_week", "T_in0 = T_in0",
                "R_gsp = $(fmt(region_R_gsp(m, gsps[m.key])))"]
        plan.out_modelled[m.key] > 0 && push!(args, "out_modelled = $(fmt(plan.out_modelled[m.key]))")
        nested = String[]
        for (pid, k) in plan.hosts
            (k == m.key && haskey(wp.region, pid)) || continue
            push!(args, "waste_ext = $(fmt(wp.region[pid].ext))", "waste_S0 = $(fmt(wp.region[pid].S0))")
            append!(nested, ["$(p["id"])(bins(M0 = $(fmt(wp.region[pid].bins[(m.key, p["id"])]))))" for p in m.d["parishes"]])
        end
        for (gid, v) in sort(collect(plan.overrides[m.key]); by = first)
            push!(args, "inflow_$gid = $(fmt(v))")
        end
        append!(args, nested)
        w("  \"$(m.comp)\"")
        w("  $(m.key) = $(m.comp)(", join(args, ", "), ")")
    end
    for (a, b) in pairs
        L = TIE_DETOUR * haversine_m(gsps[a].lat, gsps[a].lon, gsps[b].lat, gsps[b].lon)
        w("  \"60 kV intertie $(byk[a].comp) - $(byk[b].comp)\"")
        w("  tie_$(a)_$(b) = PowerTransmissionLine(length = $(fmt(round(L))), r_per_length = $(fmt(TIE_R_PER_M)), n_parallel = $(fmt(TIE_N_PARALLEL)))")
    end
    fnames = ["od_$(r.o)_to_$(r.d)" for r in plan.flows]
    vec(x) = "[" * join([fmt(round(v; digits = 1)) for v in x], ", ") * "]"
    for (nm, r) in zip(fnames, plan.flows)
        w("  \"Commuters $(byk[r.o].comp) -> $(byk[r.d].comp): from $(join(first.(r.origin), ", ")) to $(join(first.(r.dest), ", "))\"")
        w("  $nm = MobilityCommuterFlow(daily = $(fmt(round(r.daily; digits = 1))), n_a = $(length(r.origin)), n_b = $(length(r.dest)), " *
          "w_a = $(vec(last.(r.origin))), w_b = $(vec(last.(r.dest))), t_week = t_week)")
    end
    for (pid, v) in sort(collect(shared_plants); by = first)
        haskey(plan.hosts, pid) && continue
        w("  \"$(v["plant"]["name"])\"")
        w("  $pid = WasteTreatmentPlant($(plant_args(v["plant"], fmt(wp.region[pid].ext), fmt(wp.region[pid].S0))))")
    end
    vars = [
        ("E_base", "Energy", "Base (non-HVAC) electricity since the start (J)"),
        ("E_hvac", "Energy", "HVAC electricity since the start (J)"),
        ("E_net", "Energy", "Net electricity drawn by all parishes since the start (J)"),
        ("E_pv", "Real(units = \"W*h\")", "Rooftop PV energy since the start (Wh)"),
        ("E_batt", "Real(units = \"W*h\")", "Energy stored in all community batteries (Wh)"),
        ("E_balance", "Energy", "Grid supply energy minus load energy minus all losses, MV and HV (J)"),
        ("P_net", "Power", "Total net parish load (W)"),
        ("P_substations", "Power", "Total power delivered by the primary substations (W)"),
        ("P_gsp", "Power", "Total power delivered by the REN grid supply points (W)"),
        ("P_loss", "Power", "Total MV feeder and HV intertie losses (W)"),
        ("P_pv", "Power", "Total rooftop PV output (W)"),
        ("V_violation", "Real(units = \"V.s\")", "Integrated bus-voltage excursion outside the band (V.s)"),
        ("p_violation", "Real(units = \"m.s\")", "Integrated pressure-head shortfall (m.s)"),
        ("V_served", "Real(units = \"m3\")", "Water delivered to all parishes since the start (m^3)"),
        ("water_balance", "Real(units = \"m3\")", "Source volume minus delivered volume minus storage change (m^3)"),
        ("people_total", "Real", "People in all parishes minus people held in the region by the gateways (people)"),
        ("people_present", "Real", "People present in all parishes (people)"),
        ("people_target", "Real", "Occupancy the parishes aim for at this hour, summed (people)"),
        ("waste_generated", "Mass", "Waste generated by all parishes since the start (kg)"),
        ("waste_balance", "Mass", "Waste generated plus external deliveries minus waste in bins, bunkers and processed (kg)"),
    ]
    for m in munis
        push!(vars, ("net_commuters_into_$(m.key)", "Real", "Net commuters moved into $(m.comp) from the other modelled municipalities (people)"))
    end
    for (v, t, doc) in vars
        w("  \"$doc\"")
        w("  variable $v::$t")
    end
    w("relations")
    for (a, b) in pairs
        w("  connect(tie_$(a)_$(b).p, $(a).gsp.p)")
        w("  connect(tie_$(a)_$(b).n, $(b).gsp.p)")
    end
    for (nm, r) in zip(fnames, plan.flows)
        for (i, (pid, _)) in enumerate(r.origin)
            w("  connect($nm.a[$i], $(r.o).$pid.people)")
        end
        for (j, (pid, _)) in enumerate(r.dest)
            w("  connect($nm.b[$j], $(r.d).$pid.people)")
        end
    end
    for (pid, v) in sort(collect(shared_plants); by = first)
        sink = haskey(plan.hosts, pid) ? "$(plan.hosts[pid]).$pid.port" : "$pid.port"
        w("  connect($sink, ", join(["$(k).waste_plant" for k in v["munis"]], ", "), ")")
    end
    keys_ = [m.key for m in munis]
    msum(v) = join(["$(k).$v" for k in keys_], " + ")
    for v in ["E_base", "E_hvac", "E_net", "E_pv", "E_batt", "P_net", "P_substations", "P_gsp", "P_pv",
              "V_violation", "p_violation", "V_served", "water_balance", "people_total", "people_present",
              "people_target", "waste_generated"]
        w("  $v = ", msum(v))
    end
    for m in munis
        terms = String[]
        for (nm, r) in zip(fnames, plan.flows)
            r.d == m.key && push!(terms, "+ $nm.transferred")
            r.o == m.key && push!(terms, "- $nm.transferred")
        end
        isempty(terms) && push!(terms, "+ 0")
        w("  net_commuters_into_$(m.key) = ", lstrip(join(terms, " "), ['+', ' ']))
    end
    ties = ["tie_$(a)_$(b)" for (a, b) in pairs]
    w("  P_loss = ", msum("P_loss"), isempty(ties) ? "" : " + " * join(["$t.P_loss" for t in ties], " + "))
    hv_subs = String[]
    for m in munis, s in m.d["power"]["substations"]
        push!(hv_subs, "$(m.key).$(s["id"]).E_hv")
    end
    w("  E_balance = ", msum("E_balance"), " + (", join(["$(k).gsp.E" for k in keys_], " + "), ") - (",
      join(hv_subs, " + "), ")", isempty(ties) ? "" : " - (" * join(["$t.E_loss" for t in ties], " + ") * ")")
    exported = ["$(k).M_exported" for k in keys_ if plan.shared[k]]
    plants_ = ["($pid.S - $pid.S0) + $pid.M_processed - $pid.M_external" for pid in sort(collect(keys(shared_plants))) if !haskey(plan.hosts, pid)]
    w("  waste_balance = ", msum("waste_balance"),
      isempty(exported) ? "" : " + " * join(exported, " + "), isempty(plants_) ? "" : " - (" * join(plants_, " + ") * ")")
    w("end")
    write(out, String(take!(io)))
    println("wrote ", out)
    println("  interties ", length(pairs), ", commuter flows ", length(plan.flows), ", shared plants ", length(shared_plants))
end

# ---------------------------------------------------------------------------
# Hand-check numbers for region tests

wprof(t; t_start = 28800.0, t_end = 64800.0, beta = 4.0, T = 86400.0) =
    0.5 * (1 + tanh(beta * (cos(2π * (t - 0.5 * (t_start + t_end)) / T) - cos(π * (t_end - t_start) / T))))

const E_HVAC_HOUSEHOLD = 666.5e3   # Wh/yr, Parish.e_hvac_household
const A_JOB_AC = 20.0              # m^2 per job, Parish.a_job_ac
const E_HVAC_SERVICES = 12.64e3    # Wh/m^2/yr, Parish.e_hvac_services

"DGEG 2023 'Não doméstico' + 'Edifícios do Estado' per municipality (MWh), dgeg-ect-2023.xlsx."
const E_SERVICES_DGEG = Dict("lisbon" => 1_903_370, "sintra" => 306_777, "cascais" => 283_243,
                             "oeiras" => 356_790, "amadora" => 176_970)

"Commuting activity of `MobilityGateway`/`MobilityDistrict` at time `t` (s since Monday 00:00)."
function activity(t; f_weekend = 0.36)
    weekend = 0.5 * (1 + tanh((cos(2π * (t - 518400.0) / 604800.0) - cos(2π / 7)) / 0.05))
    return (1 - (1 - f_weekend) * weekend) * wprof(t)
end

function print_expectations(munis, plan, gws_of)
    P = vcat([m.d["parishes"] for m in munis]...)
    E_svc = sum(p["jobs"] for p in P) * A_JOB_AC * E_HVAC_SERVICES
    E = (sum(p["E_annual_MWh"] for p in P) * 1e6 - sum(p["households"] for p in P) * E_HVAC_HOUSEHOLD - E_svc) * 3600
    Q = sum(p["Q_daily_m3"] for p in P)
    pop = sum(p["population"] for p in P)
    W = sum(p["population"] * m.d["city"]["kg_per_capita_day"] for m in munis for p in m.d["parishes"])
    G = 0.0
    for m in munis, g in gws_of[m.key]
        G += get(plan.overrides[m.key], g["id"], g["inflow_daily"])
    end
    a13, a0 = activity(46800.0), activity(0.0)
    tgt = sum(p["population"] * (1 - p["f_out"] * a13) + p["jobs"] * a13 for p in P) - sum(values(plan.out_modelled)) * a13
    println("region expectations (Monday 00:00 start):")
    println("  population ", pop, ", households ", sum(p["households"] for p in P))
    println("  E_base week ", E * 168 / 8760, " J; two weekdays ", E * 48 / 8760 / (1 - 0.1 * 0.285277), " J")
    println("  V_served per day ", Q, " m^3; waste per day ", W, " kg")
    println("  services HVAC carved from the base: ", E_svc / 1e6, " MWh/yr")
    for m in munis
        Ps = m.d["parishes"]
        e = sum(p["jobs"] for p in Ps) * A_JOB_AC * E_HVAC_SERVICES / 1e6
        worst = maximum(p -> p["jobs"] * A_JOB_AC * E_HVAC_SERVICES / (p["E_annual_MWh"] * 1e6 - p["households"] * E_HVAC_HOUSEHOLD), Ps)
        println("    $(m.key): ", round(e), " MWh/yr = ", round(100 * e / E_SERVICES_DGEG[m.key]; digits = 1),
                " % of DGEG non-domestic + state; largest share of a parish's base ", round(100 * worst; digits = 1), " %")
    end
    for m in munis
        net = sum((get(plan.F, (o.key, m.key), 0.0) for o in munis); init = 0.0) - plan.out_modelled[m.key]
        println("  net_commuters_into_$(m.key) at Monday 13:00 = ", net, " x (a13 - a0) = ", net * (a13 - a0))
    end
    for m in munis, o in munis
        v = get(plan.F, (o.key, m.key), 0.0)
        v > 0 && println("  OD $(o.key) -> $(m.key): ", v, "/day, ", round(v * (a13 - a0); digits = 1), " by Monday 13:00")
    end
    for r in plan.flows
        println("  flow $(r.o) -> $(r.d): ", r.daily, "/day over ", length(r.origin), " x ", length(r.dest), " parishes")
    end
    for m in munis, p in m.d["parishes"]
        sh = plan.out_share[m.key][p["id"]]
        sh > 0 && println("  out-commuters $(m.key).$(p["id"]): share ", round(sh; sigdigits = 7), " = ",
                          round(sh * plan.out_modelled[m.key]; digits = 1), "/day; Monday 13:00 N_target ",
                          round(p["population"] * (1 - p["f_out"] * a13) + p["jobs"] * a13 - sh * plan.out_modelled[m.key] * a13; digits = 2))
    end
    println("  region gateways net inflow ", G, "/day; Monday 13:00 people_present ", pop + G * (a13 - a0),
            ", people_target ", tgt, " (a13 = ", a13, ", a0 = ", a0, ")")
end

# ---------------------------------------------------------------------------

function main(args)
    files = String[]
    name = "LisbonRegion"
    out = joinpath(ROOT, "dyad", "lisbon_region.dyad")
    region = true
    i = 1
    while i <= length(args)
        a = args[i]
        if a == "--region"
            name = args[i+1]; i += 2
        elseif a == "--region-out"
            out = abspath(args[i+1]); i += 2
        elseif a == "--no-region"
            region = false; i += 1
        else
            push!(files, abspath(a)); i += 1
        end
    end
    isempty(files) && error("usage: generate_region.jl data/lisbon.json other.json ... [--region NAME] [--no-region]")
    munis = [load_muni(f) for f in files]
    length(unique(m.key for m in munis)) == length(munis) || error("duplicate municipality keys")
    plan = region_plan(munis)
    wp = waste_plan(munis, region && length(munis) > 1 ? plan : nothing)
    gws_of = Dict(m.key => generate_muni(m, plan, wp) for m in munis)
    if region && length(munis) > 1
        generate_region(munis, plan, gws_of, name, out, wp)
        for m in munis, (gid, v) in sort(collect(plan.overrides[m.key]); by = first)
            println("  region gateway $(m.key).$gid: ", v)
        end
        print_expectations(munis, plan, gws_of)
    end
end

abspath(PROGRAM_FILE) == (@__FILE__) && main(ARGS)
