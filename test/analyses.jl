using DyadCity, DyadInterface, DataFrames, Plots, Test

@testset "Run Analysis lookup names" begin
    for a in (:LisbonWinterWeek, :LisbonSummerDay, :LisbonHeatwaveWeek, :LisbonColdSnapWeek,
              :LisbonSubstationOutageWeek, :ParishPairTransient, :SmokeWaterTransient,
              :RegionWinterWeek, :RegionSummerDay, :RegionHeatwaveWeek, :RegionColdSnapWeek)
        @test isdefined(DyadCity, Symbol(a, :Spec))
        @test getfield(DyadCity, Symbol(a, :Spec)) === getfield(DyadCity, Symbol(a, :__Spec))
    end
end

@testset "CityAnalysis on ParishPairTransient" begin
    sol = ParishPairTransient()
    @test sol isa DyadCity.CityAnalysisSolution
    @test sort(sol.data.parishes) == ["arroios", "smm"]
    names = nameof.(AnalysisSolutionMetadata(sol).artifacts)
    for a in (:SimulationSolutionPlot, :KPITable, :ParishSummary, :MunicipalitySummary,
              :CityTimeseries, :PowerPlot, :MobilityPlot, :WaterPlot, :WastePlot)
        @test a in names
        x = artifacts(sol, a)
        @test x isa (endswith(string(a), "Plot") ? Plots.Plot : DataFrame)
    end
    k = artifacts(sol, :KPITable)
    kpi(name) = only(k[k.indicator .== name, :value])
    @test kpi("Residents") ≈ 33302 + 10051
    @test abs(kpi("Waste balance residual (generated - held - processed)")) < 1.0
    @test kpi("Parishes below 20 m service head") == 0
    @test 0 < kpi("PV share of gross demand") < 5
    m = artifacts(sol, :MunicipalitySummary)
    @test nrow(m) == 1 && m.residents[1] ≈ 33302 + 10051
end

@testset "FocusedTransient plots the chosen variables" begin
    sol = SmokeWaterTransient()
    p = artifacts(sol, :SimulationSolutionPlot)
    @test p isa Plots.Plot
    @test [s[:label] for s in p.series_list] == ["tank1.level", "tank2.level"]
    @test artifacts(sol, :SimulationSolutionTable) isa DataFrame
end

@testset "Grid supply points are not counted as substations" begin
    comps = Dict(:PowerSubstation => [[:lisbon, :gsp], [:demo, :se_a]],
                 :PowerHVSubstation => [[:lisbon, :se_b]])
    @test DyadCity.CityAnalyses.group_paths(comps, :PowerSubstation) == [[:demo, :se_a], [:lisbon, :se_b]]
end

@testset "Large component groups keep a short legend" begin
    t = collect(0.0:900.0:3600.0)
    m = repeat(collect(1.0:34.0)', length(t))
    d = DyadCity.CityData(:Test, t, 0.0, ["p"], ["p"], ["City"], Dict{String, Vector{Float64}}(),
        Dict{String, Vector{Float64}}(), Dict{String, Matrix{Float64}}(),
        Dict("substation_P" => (["s$(j)" for j in 1:34], m)), 20.0)
    p = DyadCity.CityAnalyses.group_panel(d, "substation_P", "Load")
    @test length(p.lines) == 8
    @test p.lines[1].label == "s34"
    @test p.lines[end].y ≈ fill(sum(1.0:27.0), length(t))
    @test length(DyadCity.CityAnalyses.group_panel(d, "substation_P", "Level"; lowest = true).lines) == 8
end

@testset "Commuting gateways hold their schedule through a heatwave week" begin
    d = LisbonHeatwaveWeek().data
    k = DyadCity.CityAnalyses.at_hour(d, 13, false)
    N = d.city["N"][k]
    @test length(k) == 5
    @test maximum(N) - minimum(N) < 1.0
end

@testset "Figures list each series once, in one colour" begin
    sol = ParishPairTransient()
    for kind in (:overview, :power, :mobility, :water, :waste)
        fig = DyadCity.CityAnalyses.figure(sol.data, kind)
        ls = reduce(vcat, [p.lines for p in fig.panels])
        shown = reduce(vcat, DyadCity.CityAnalyses.legend_listed(fig))
        @test allunique([l.label for (l, s) in zip(ls, shown) if s])
        @test allunique([(l.color, l.style) for (l, s) in zip(ls, shown) if s])
    end
end
