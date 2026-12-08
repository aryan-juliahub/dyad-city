# Plot the CSVs written by scripts/run_lisbon.jl into assets/results/.
#
# Usage, from the repo root (separate plotting environment):
#
#   julia +1.13.2 --project=scripts -e 'using Pkg; Pkg.instantiate()'
#   julia +1.13.2 --project=scripts scripts/make_figures.jl
#
# Also writes results/parish_summary.csv, the per-parish numbers behind the
# choropleth maps (scripts/maps/map_results.py) and the README headlines.

using CairoMakie, CSV, DataFrames, Printf, Statistics

const ROOT = normpath(joinpath(@__DIR__, ".."))
const RES = joinpath(ROOT, "results")
const OUT = joinpath(ROOT, "assets", "results")
mkpath(OUT)

# Palette shared with the maps (scripts/maps/style.py).
const INK = colorant"#1D2433"
const INK2 = colorant"#5B6475"
const PAPER = colorant"#F7F5F0"
const GRID = colorant"#E4DFD6"
const C_BASE = colorant"#257DE0"
const C_HVAC = colorant"#F47230"
const C_PV = colorant"#F2A600"
const C_NET = colorant"#1D2433"
const C_BATT = colorant"#6A4CE2"
const C_WATER = colorant"#00B894"
const ZONE_COLORS = Dict(
    "Centro Histórico" => colorant"#F47230",
    "Avenidas Novas/Centro" => colorant"#257DE0",
    "Ocidental" => colorant"#00B894",
    "Oriental" => colorant"#EE7FAC",
    "Norte" => colorant"#F2A600",
)
const ZONE_ORDER = ["Centro Histórico", "Avenidas Novas/Centro", "Norte", "Oriental", "Ocidental"]

fontdir = joinpath(ROOT, "assets", "raw", "fonts", "inter", "extras", "ttf")
fonts = isdir(fontdir) ?
    (; regular = joinpath(fontdir, "Inter-Regular.ttf"), bold = joinpath(fontdir, "Inter-SemiBold.ttf")) :
    (; regular = "TeX Gyre Heros Makie", bold = "TeX Gyre Heros Makie Bold")

set_theme!(Theme(
    fonts = fonts, fontsize = 15, textcolor = INK, backgroundcolor = PAPER,
    Axis = (backgroundcolor = PAPER, xgridcolor = GRID, ygridcolor = GRID,
        leftspinevisible = false, rightspinevisible = false, topspinevisible = false,
        bottomspinecolor = INK2, xtickcolor = INK2, ytickcolor = INK2,
        xticklabelcolor = INK2, yticklabelcolor = INK2, titlealign = :left,
        titlefont = :bold, titlesize = 17, ylabelcolor = INK2, xlabelcolor = INK2),
    Legend = (framevisible = false, backgroundcolor = PAPER, labelcolor = INK),
    Colorbar = (ticklabelcolor = INK2, labelcolor = INK2, spinewidth = 0),
))

rd(name) = CSV.read(joinpath(RES, name), DataFrame)
parishes = rd("parishes.csv")
ids = String.(parishes.id)
names_ = Dict(zip(ids, String.(parishes.name)))
zone = Dict(zip(ids, String.(parishes.zone)))
ord = sortperm(ids; by = id -> (findfirst(==(zone[id]), ZONE_ORDER), names_[id]))
ids_z = ids[ord]

wc, sc = rd("winter_city.csv"), rd("summer_city.csv")
wp(v) = rd("winter_parish_$(v).csv")
sp(v) = rd("summer_parish_$(v).csv")

title!(fig, t, sub) = (Label(fig[-1, :], t; fontsize = 22, font = :bold, halign = :left, tellwidth = false);
    Label(fig[0, :], sub; fontsize = 14, color = INK2, halign = :left, tellwidth = false, padding = (0, 0, 8, 0)))
credit!(fig, row) = Label(fig[row, :], "DyadCity · LisbonWinterWeek / LisbonSummerDay simulation output · results/*.csv";
    fontsize = 11, color = INK2, halign = :right, tellwidth = false)
save_fig(fig, name) = (save(joinpath(OUT, name * ".png"), fig; px_per_unit = 2); println("wrote ", name))

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
"Ticks at midnight; `first` is the weekday of hour 0 (1 = Monday)."
dayticks(nd, first) = ((0:nd) .* 24, [i < nd ? DAYS[mod1(first + i, 7)] * " 00:00" : "" for i in 0:nd])
mw(x) = @sprintf("%.0f MW", x)

# ---------------------------------------------------------------------------
# 1. Winter week: city electricity, stacked base / HVAC / -PV
let t = wc.t_h, base = wc.P_base_MW, hvac = wc.P_hvac_MW, pv = wc.P_pv_MW, sub = wc.P_substations_MW
    fig = Figure(size = (1400, 660))
    title!(fig, "Lisbon in a January week: electricity demand",
        "24 parishes summed. Base load and housing-stock HVAC stack up; rooftop PV is drawn below zero; the line is what the six primary substations deliver.")
    ax = Axis(fig[1, 1]; ylabel = "Power (MW)", xticks = dayticks(7, 1),
        yticks = 0:100:600, limits = (0, 168, -30, 1.05 * maximum(sub)))
    band!(ax, t, zeros(length(t)), base; color = (C_BASE, 0.75), label = "Base demand (non-HVAC)")
    band!(ax, t, base, base .+ hvac; color = (C_HVAC, 0.8), label = "HVAC (heating)")
    band!(ax, t, -pv, zeros(length(t)); color = C_PV, label = "Rooftop PV (shown negative)")
    lines!(ax, t[3:end], sub[3:end]; color = C_NET, linewidth = 1.8, label = "Substation total (incl. feeder losses)")
    hlines!(ax, 0; color = INK2, linewidth = 0.8)
    i = argmax(sub)
    scatter!(ax, [t[i]], [sub[i]]; color = C_NET, markersize = 9)
    text!(ax, t[i] + 1.5, sub[i] + 6; text = "peak $(mw(sub[i])), $(DAYS[1 + floor(Int, t[i] / 24)]) $(@sprintf("%02d:%02d", mod(floor(Int, t[i]), 24), round(Int, 60 * (t[i] % 1))))",
        fontsize = 13, color = INK)
    Legend(fig[2, 1], ax; orientation = :horizontal, labelsize = 13, tellwidth = false)
    j = argmax(pv[t .< 24])
    text!(ax, t[j], -pv[j] - 3; text = @sprintf("PV peaks at only %.1f MW on this January Monday", pv[j]),
        align = (:left, :top), fontsize = 12, color = INK2)
    credit!(fig, 3)
    save_fig(fig, "winter_power")
end

# ---------------------------------------------------------------------------
# 2. Summer: PV vs demand (duck curve) and battery state of charge
E_cap_MWh = 2 * sum(parishes.P_peak_Wp) / 1e6   # community batteries hold 2 Wh per Wp of PV
let t = sc.t_h, dem = sc.P_base_MW .+ sc.P_hvac_MW, pv = sc.P_pv_MW, net = sc.P_net_MW
    d1 = t .< 24
    share = sum(pv[d1]) / sum(dem[d1])
    fig = Figure(size = (1400, 860))
    title!(fig, "A July Tuesday and Wednesday: solar against demand",
        @sprintf("Gross demand (base + cooling) vs. net load after rooftop PV and batteries. With %.0f MWp the duck is shallow: PV peaks at %.1f MW and covers %.1f %% of Tuesday's demand.",
            E_cap_MWh / 2, maximum(pv), 100share))
    k = 3:length(t)
    ax1 = Axis(fig[1, 1]; ylabel = "Power (MW)", xticks = dayticks(2, 2), limits = (0, 48, nothing, nothing))
    band!(ax1, t[k], net[k], dem[k]; color = (C_PV, 0.55), label = "Covered by PV + battery")
    lines!(ax1, t[k], dem[k]; color = C_BASE, linewidth = 2, label = "Gross demand")
    lines!(ax1, t[k], net[k]; color = C_NET, linewidth = 2, linestyle = :dash, label = "Net load on the grid")
    axislegend(ax1; position = :lt, labelsize = 13)
    ax2 = Axis(fig[2, 1]; ylabel = "PV output (MW)", xticks = dayticks(2, 2), limits = (0, 48, 0, nothing))
    band!(ax2, t, zeros(length(t)), pv; color = (C_PV, 0.85))
    ax3 = Axis(fig[2, 1]; ylabel = "Battery state of charge", yaxisposition = :right,
        limits = (0, 48, 0, 1), ytickformat = v -> ["$(round(Int, 100x)) %" for x in v],
        ygridvisible = false, xgridvisible = false)
    hidexdecorations!(ax3)
    lines!(ax3, t, sc.E_batt_MWh ./ E_cap_MWh; color = C_BATT, linewidth = 2.2)
    Legend(fig[3, 1], [PolyElement(color = (C_PV, 0.85)), LineElement(color = C_BATT, linewidth = 2.2)],
        [@sprintf("Rooftop PV, %.0f MWp city-wide (left axis)", E_cap_MWh / 2), @sprintf("Community batteries, %.0f MWh total (right axis)", E_cap_MWh)];
        orientation = :horizontal, labelsize = 13, tellwidth = false)
    rowsize!(fig.layout, 1, Relative(0.55))
    linkxaxes!(ax1, ax2)
    credit!(fig, 4)
    save_fig(fig, "summer_solar")
end

# ---------------------------------------------------------------------------
# 3. Commuting: people present per parish over Monday
let df = wp("people_N"), sel = wc.t_h .<= 24
    t = df.t_h[sel]
    M = hcat([df[sel, id] ./ parishes.population[findfirst(==(id), ids)] for id in ids_z]...)
    commuters = maximum(wc.people_present[sel]) - sum(parishes.population)
    fig = Figure(size = (1400, 820), figure_padding = (12, 28, 12, 12))
    title!(fig, "A Monday of commuting: who is where",
        @sprintf("People present in each parish over its resident population. At midday %s commuters are in from six gateways and residents have moved between parishes.",
            replace(string(round(Int, commuters)), r"(\d)(?=(\d{3})+$)" => s"\1,")))
    ax = Axis(fig[1, 1]; xticks = (0:3:24, [@sprintf("%02d:00", h) for h in 0:3:24]),
        yticks = (1:length(ids_z), [names_[i] for i in ids_z]), yreversed = true,
        xgridvisible = false, ygridvisible = false, yticklabelsize = 13)
    hm = heatmap!(ax, t, 1:length(ids_z), M; colormap = Reverse(:RdBu), colorscale = log10,
        colorrange = (0.2, 5.0))
    # zone strip right of the heatmap
    axz = Axis(fig[1, 2]; yreversed = true, limits = (0, 1, 0.5, length(ids_z) + 0.5))
    hidedecorations!(axz); hidespines!(axz)
    for (j, id) in enumerate(ids_z)
        poly!(axz, Rect(0, j - 0.5, 1, 1); color = ZONE_COLORS[zone[id]], strokecolor = PAPER, strokewidth = 0.5)
    end
    colsize!(fig.layout, 2, Fixed(12))
    colgap!(fig.layout, 1, 3)
    Colorbar(fig[1, 3], hm; label = "present / residents", ticks = ([0.2, 0.5, 1, 2, 5], ["⅕×", "½×", "1×", "2×", "5×"]))
    # Avenidas Novas line
    an = df[sel, "avenidas_novas"]
    ax2 = Axis(fig[1, 4]; xticks = (0:6:24, [@sprintf("%02d", h) for h in 0:6:24]),
        xlabel = "hour of day", ylabel = "Avenidas Novas: people present (thousands)", limits = (0, 24, 0, 95))
    band!(ax2, t, zeros(length(t)), an ./ 1e3; color = (ZONE_COLORS["Avenidas Novas/Centro"], 0.3))
    lines!(ax2, t, an ./ 1e3; color = ZONE_COLORS["Avenidas Novas/Centro"], linewidth = 2.5)
    pop_an = parishes.population[findfirst(==("avenidas_novas"), ids)]
    hlines!(ax2, pop_an / 1e3; color = INK2, linestyle = :dash)
    i = argmax(an)
    text!(ax2, 0.6, pop_an / 1e3; text = @sprintf("%s residents", replace(string(pop_an), r"(\d)(?=(\d{3})+$)" => s"\1,")),
        align = (:left, :bottom), offset = (0, 4), fontsize = 12, color = INK)
    text!(ax2, t[i], an[i] / 1e3; text = @sprintf("peak %.1fk at %02d:%02d", an[i] / 1e3, floor(Int, t[i]), round(Int, 60 * (t[i] % 1))),
        align = (:center, :bottom), offset = (0, 6), fontsize = 13)
    colsize!(fig.layout, 4, Relative(0.27))
    colgap!(fig.layout, 3, 30)
    Legend(fig[2, 1:4], [PolyElement(color = ZONE_COLORS[z]) for z in ZONE_ORDER], ZONE_ORDER;
        orientation = :horizontal, labelsize = 13, tellwidth = false, title = "Zone (data/lisbon.json)", titleposition = :left)
    credit!(fig, 3)
    save_fig(fig, "commuting")
end

# ---------------------------------------------------------------------------
# 4. Water: reservoir levels and minimum service head
head = wp("water_head_m")
skip = wc.t_h .>= 1          # first hour: node tanks settle from their initial head
minhead = Dict(id => minimum(head[skip, id]) for id in ids)
let t = wc.t_h
    res = [("res_monsanto", "Monsanto"), ("res_campo_de_ourique", "Campo de Ourique"),
        ("res_telheiras", "Telheiras"), ("res_amoreiras", "Amoreiras"), ("res_barbadinhos", "Barbadinhos")]
    cols = [colorant"#257DE0", colorant"#F47230", colorant"#00B894", colorant"#EE7FAC", colorant"#6A4CE2"]
    fig = Figure(size = (1400, 700))
    title!(fig, "Water: five EPAL zone reservoirs feed 24 parishes",
        "January week. Reservoir levels swing by about 0.2 m a day, refilling at night; every parish stays above its 20 m service head.")
    ax = Axis(fig[1, 1]; title = "Reservoir water level", ylabel = "level above floor (m)", xticks = dayticks(7, 1),
        limits = (0, 168, nothing, nothing))
    for ((r, nm), c) in zip(res, cols)
        lines!(ax, t, wc[!, "level_$(r)_m"]; color = c, linewidth = 1.8, label = nm)
    end
    Legend(fig[2, 1], ax; orientation = :horizontal, labelsize = 12, tellwidth = false)
    o = sortperm(ids; by = id -> minhead[id])
    ax2 = Axis(fig[1, 2]; title = "Lowest pressure head over the week", xlabel = "head above ground (m)",
        yticks = (1:24, [names_[ids[j]] for j in o]), yreversed = true, ygridvisible = false,
        yticklabelsize = 12, limits = (0, 70, -0.9, 24.7))
    barplot!(ax2, 1:24, [minhead[ids[j]] for j in o]; direction = :x,
        color = [ZONE_COLORS[zone[ids[j]]] for j in o], gap = 0.25)
    lines!(ax2, [20, 20], [-0.9, 24.7]; color = colorant"#C0392B", linestyle = :dash, linewidth = 1.5)
    text!(ax2, 20.8, -0.2; text = "service minimum h_min = 20 m", color = colorant"#C0392B", fontsize = 12, align = (:left, :center))
    for (k, j) in enumerate(o)
        text!(ax2, minhead[ids[j]] + 0.8, k; text = @sprintf("%.1f", minhead[ids[j]]), align = (:left, :center), fontsize = 11, color = INK2)
    end
    colsize!(fig.layout, 2, Relative(0.36))
    credit!(fig, 3)
    save_fig(fig, "water")
end

# ---------------------------------------------------------------------------
# 5. Waste: bin contents over two days
let df = wp("waste_fill"), sel = wc.t_h .<= 48
    t = df.t_h[sel]
    pick = [("lumiar", colorant"#F2A600"), ("marvila", colorant"#EE7FAC"),
        ("avenidas_novas", colorant"#257DE0"), ("santa_maria_maior", colorant"#F47230")]
    # WasteGeneration: bin capacity M_cap = 2 days of the parish's waste
    mcap(id) = (k = findfirst(==(id), ids); 2 * parishes.population[k] * parishes.kg_per_capita_day[k] / 1e3)
    fig = Figure(size = (1400, 600), figure_padding = (12, 34, 12, 12))
    title!(fig, "Waste: street bins fill by day, empty overnight",
        @sprintf("Waste waiting in street bins, Monday and Tuesday. Night routes (shaded, 21:00 to 05:00) haul it to Valorsul; fill swings between %.0f %% and %.0f %% of bin capacity.",
            100 * minimum(df[sel, "lumiar"][5:end]), 100 * maximum(df[sel, "lumiar"])))
    ax = Axis(fig[1, 1]; ylabel = "waste in bins (tonnes)",
        xticks = (0:6:48, [@sprintf("%s %02d:00", DAYS[1 + h ÷ 24], mod(h, 24)) for h in 0:6:48]),
        limits = (0, 48, 0, nothing), xticklabelsize = 12)
    for (a, b) in ((0, 5), (21, 29), (45, 48))
        vspan!(ax, a, b; color = (INK, 0.07))
    end
    text!(ax, 25, 0; text = "collection shift", align = (:center, :bottom), offset = (0, 4), fontsize = 12, color = INK2)
    for (id, c) in pick
        lines!(ax, t, df[sel, id] .* mcap(id); color = c, linewidth = 2.3,
            label = @sprintf("%s (%s residents)", names_[id], replace(string(parishes.population[findfirst(==(id), ids)]), r"(\d)(?=(\d{3})+$)" => s"\1,")))
    end
    axislegend(ax; position = :lt, labelsize = 13)
    credit!(fig, 2)
    save_fig(fig, "waste")
end

# ---------------------------------------------------------------------------
# 6. Region: peak net demand per municipality in four scenarios, and the
#    commuters present at weekday 13:00 against the census (scripts/run_region.jl)
if isfile(joinpath(RES, "region_winter_municipalities.csv"))
    let scen = [("winter", "January week"), ("summer", "July days"), ("heatwave", "Heatwave"), ("coldsnap", "Cold snap")],
        colors = [C_BASE, C_PV, C_HVAC, C_BATT]
        tabs = [rd("region_$(k)_municipalities.csv") for (k, _) in scen]
        munis = String.(filter(!=("All"), tabs[1].municipality))
        fig = Figure(size = (1400, 640))
        ax = Axis(fig[1, 1]; title = "Peak net electricity demand per municipality (MW)",
            xticks = (1:length(munis), munis))
        for (k, (t, (_, lab))) in enumerate(zip(tabs, scen))
            v = [only(t[t.municipality .== m, :peak_P_net_MW]) for m in munis]
            barplot!(ax, (1:length(munis)) .+ (k - 2.5) * 0.2, v; width = 0.19, color = colors[k], label = lab)
        end
        axislegend(ax; position = :rt)
        ylims!(ax, 0, nothing)
        od = rd("region_commuters_13h.csv")
        od = od[od.destination .== "Lisbon", :]
        ax2 = Axis(fig[1, 2]; title = "Commuters in Lisbon at weekday 13:00",
            xticks = (1:nrow(od), String.(od.origin)), ylabel = "people",
            ytickformat = vs -> [replace(string(round(Int, v)), r"(\d)(?=(\d{3})+$)" => s"\1,") for v in vs])
        barplot!(ax2, 1:nrow(od), od.model_weekday_13h; color = C_BASE, label = "model")
        scatter!(ax2, 1:nrow(od), od.census_daily; color = INK, marker = :hline, markersize = 40, label = "INE Censos 2021")
        axislegend(ax2; position = :rt)
        ylims!(ax2, 0, nothing)
        colsize!(fig.layout, 1, Relative(0.62))
        Label(fig[2, :], "DyadCity · RegionWinterWeek / SummerDay / HeatwaveWeek / ColdSnapWeek simulation output · results/region_*.csv";
            fontsize = 11, color = INK2, halign = :right)
        save_fig(fig, "region")
    end
end

# ---------------------------------------------------------------------------
# Per-parish summary for the maps and README
let
    wN, wcrowd, wnet = wp("people_N"), wp("crowding"), wp("P_net_MW")
    spv, sbase, shvac = sp("P_pv_MW"), sp("P_base_MW"), sp("P_hvac_MW")
    i13 = findfirst(==(13.0), wc.t_h)
    d1 = sc.t_h .< 24
    peak = Dict(id => maximum(wnet[skip, id]) for id in ids)
    out = DataFrame(id = ids, name = [names_[i] for i in ids], zone = [zone[i] for i in ids],
        area_km2 = parishes.area_km2, population = parishes.population,
        people_13h = [wN[i13, id] for id in ids],
        crowding_13h = [wcrowd[i13, id] for id in ids],
        peak_net_MW = [peak[id] for id in ids],
        peak_net_MW_per_km2 = [peak[id] / a for (id, a) in zip(ids, parishes.area_km2)],
        pv_share_summer = [sum(spv[d1, id]) / sum(sbase[d1, id] .+ shvac[d1, id]) for id in ids],
        min_head_m = [minhead[id] for id in ids])
    CSV.write(joinpath(RES, "parish_summary.csv"), out)

    # hourly frames for the animation: Monday, people present / residents and net load per km2
    frames = DataFrame(hour = Int[], id = String[], presence = Float64[], net_MW_per_km2 = Float64[])
    for h in 0:23
        i = findfirst(==(Float64(h)), wc.t_h)
        for (id, a, p) in zip(ids, parishes.area_km2, parishes.population)
            push!(frames, (h, id, wN[i, id] / p, wnet[i, id] / a))
        end
    end
    CSV.write(joinpath(RES, "monday_hourly.csv"), frames)

    isub, isub_s = argmax(wc.P_substations_MW), argmax(sc.P_substations_MW)
    an = out[out.id .== "avenidas_novas", :][1, :]
    lo = out[argmin(out.min_head_m), :]
    d1 = sc.t_h .< 24
    println("\nHeadline numbers")
    @printf("  winter peak substation load: %.1f MW at t = %.2f h\n", wc.P_substations_MW[isub], wc.t_h[isub])
    @printf("  summer peak substation load: %.1f MW at t = %.2f h\n", sc.P_substations_MW[isub_s], sc.t_h[isub_s])
    @printf("  winter max HVAC: %.1f MW; summer max HVAC: %.1f MW\n", maximum(wc.P_hvac_MW), maximum(sc.P_hvac_MW))
    @printf("  winter week energy: base %.1f GWh, HVAC %.1f GWh, PV %.2f GWh\n",
        sum(wc.P_base_MW[1:end-1]) * 0.25 / 1e3, sum(wc.P_hvac_MW[1:end-1]) * 0.25 / 1e3, sum(wc.P_pv_MW[1:end-1]) * 0.25 / 1e3)
    @printf("  Avenidas Novas at 13:00: %.0f people (%d residents), crowding %.3f\n", an.people_13h, an.population, an.crowding_13h)
    @printf("  people present city-wide at 13:00: %.0f\n", wc.people_present[findfirst(==(13.0), wc.t_h)])
    @printf("  summer Tuesday PV share of demand: %.2f %%; PV peak %.2f MW\n",
        100 * sum(sc.P_pv_MW[d1]) / sum(sc.P_base_MW[d1] .+ sc.P_hvac_MW[d1]), maximum(sc.P_pv_MW))
    @printf("  lowest pressure head: %.1f m in %s\n", lo.min_head_m, lo.name)
    @printf("  max feeder losses: %.2f MW\n", maximum(wc.P_loss_MW))
end
