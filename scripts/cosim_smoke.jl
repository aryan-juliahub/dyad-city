# Co-simulation smoke test: drive LisbonCoupled from Julia the way an
# agent-based simulator does, and check it against LisbonWinterWeek.
#
# Usage, from the repo root (library environment, no extra packages):
#
#   julia +1.13.2 --project=. scripts/cosim_smoke.jl
#
# The loop exchanges data every DT = 300 s for one day (Monday, day 15).
# Instead of agents, the inputs follow dyad-city's own aggregate profiles:
# people present = MobilityDistrict's N_target, waste delivered = the
# city's WasteGeneration rate (interval mean), vehicle charging = 0. Power
# in LisbonCoupled is then the same model as in Lisbon, so substation
# power, every parish's P_net and every bus voltage must match
# LisbonWinterWeek's day 1, and the waste delivered must match its waste
# generated. A last step adds 1 MW of charging in one parish and checks
# that its net load rises by exactly that.

using DyadCity, DyadInterface, JSON, Printf
using ModelingToolkit
using ModelingToolkit: setp, getu, SciMLBase
using OrdinaryDiffEqDefault: DefaultODEAlgorithm

const ROOT = normpath(joinpath(@__DIR__, ".."))
const DT = 300.0
const T_END = 86400.0
const RTOL_POWER = 1e-4   # substation power and P_net, relative
const ATOL_VOLT = 0.1     # bus voltage, V (on 10 kV)
const RTOL_WASTE = 1e-6   # waste delivered vs generated, relative

data = JSON.parsefile(joinpath(ROOT, "data", "lisbon.json"))
parishes = data["parishes"]
ids = [String(p["id"]) for p in parishes]
residents = [Float64(p["population"]) for p in parishes]
jobs = [Float64(p["jobs"]) for p in parishes]
f_out = [Float64(p["f_out"]) for p in parishes]
kg_pc = round(data["city"]["kg_per_capita_day"]; sigdigits = 7)

# MobilityDistrict's working-hours profile and occupancy target.
function w_work(t; t_start = 28800.0, t_end = 64800.0, beta = 4.0, T = 86400.0)
    0.5 * (1 + tanh(beta * (cos(2pi * (t - 0.5 * (t_start + t_end)) / T) - cos(pi * (t_end - t_start) / T))))
end
N_target(t) = residents .* (1 .- f_out .* w_work(t)) .+ jobs .* w_work(t)

# WasteGeneration summed over the city, averaged over [t, t + dt], so the
# delivered mass over each exchange interval equals the generated mass.
function m_city_mean(t, dt; amplitude = 0.5, t_peak = 72000.0)
    M_day = sum(residents) * kg_pc
    ph(x) = sin(2pi * (x - t_peak) / 86400) * 86400 / (2pi)
    M_day / 86400 * (1 + amplitude * (ph(t + dt) - ph(t)) / dt)
end

# --- Coupled city: setup ---------------------------------------------------
println("Building LisbonCoupled ...")
t0 = time()
@named city = DyadCity.LisbonCoupled()   # day 15, Monday 00:00, T_in0 291.65 K
sys = DyadInterface.simplify_model(city)
prob = ODEProblem(sys, [], (0.0, T_END + 2DT))
integ = SciMLBase.init(prob, DefaultODEAlgorithm(); abstol = 1e-6, reltol = 1e-6,
    save_everystep = false)
t_build = time() - t0

# Accessors, built once outside the loop. Inputs are plain (unbound)
# parameters; readbacks are states or observed variables.
t0 = time()
parish(id) = getproperty(sys, Symbol(id))
set_N = setp(integ, [parish(id).district.N_ext for id in ids])   # people present (24)
set_P = setp(integ, [parish(id).ev.P_ext for id in ids])         # vehicle charging, W (24)
set_m = setp(integ, sys.trucks.m_ext)                             # waste to Valorsul, kg/s
get_v = getu(integ, [parish(id).v_bus for id in ids])            # bus voltage, V (24)
get_Pn = getu(integ, [parish(id).P_net for id in ids])           # parish net load, W (24)
get_T = getu(integ, sys.climate.T_amb)                            # outdoor air, K
get_S = getu(integ, sys.valorsul.S)                               # bunker stock, kg
get_Psub = getu(integ, sys.P_substations)
get_Mdel = getu(integ, sys.waste_delivered)
t_access = time() - t0
@printf("  setup %.1f s (build, compile, ODEProblem, init), accessors %.2f s\n", t_build, t_access)

# Cost of one exchange's accessor calls (no integration).
let N = N_target(0.0), n = 1000
    tic = time_ns()
    for _ in 1:n
        get_v(integ); get_T(integ); get_S(integ); get_Pn(integ)
        set_N(integ, N); set_m(integ, 9.0)
    end
    @printf("  accessor calls per exchange (4 reads, 2 writes): %.1f us\n", (time_ns() - tic) / 1e3 / n)
end

# --- Reference: the stand-alone city (run after the coupled setup, so the
# setup time above is a cold build) ----------------------------------------
println("Running LisbonWinterWeek (reference) ...")
t0 = time()
ref = LisbonWinterWeek()
rc = symbolic_container(ref).city
rsol = ref.sol
@printf("  done in %.1f s, retcode %s\n", time() - t0, rsol.retcode)

# Reference readbacks at the same instants.
ref_v(t) = [rsol(t; idxs = getproperty(rc, Symbol(id)).load.v) for id in ids]
ref_Pn(t) = [rsol(t; idxs = getproperty(rc, Symbol(id)).P_net) for id in ids]
ref_Psub(t) = rsol(t; idxs = rc.P_substations)
ref_Mgen(t) = rsol(t; idxs = rc.waste_generated)

# --- Exchange loop -----------------------------------------------------------
set_P(integ, zeros(length(ids)))
nsteps = round(Int, T_END / DT)
err_P = 0.0; err_Pn = 0.0; err_v = 0.0; err_M = 0.0
vmin, vmax, Smax = Inf, -Inf, 0.0
t_loop = 0.0
for k in 0:nsteps-1
    global err_P, err_Pn, err_v, err_M, vmin, vmax, Smax, t_loop
    t = integ.t
    tic = time_ns()
    # 1. read physics (the agents would see voltages, temperature, bunker)
    v = get_v(integ); T_amb = get_T(integ); S = get_S(integ)
    # 2. agents step here; 3. write their inputs
    set_N(integ, N_target(t))
    set_m(integ, m_city_mean(t, DT))
    SciMLBase.u_modified!(integ, true)
    # 4. advance the physics to the next exchange time
    SciMLBase.step!(integ, DT, true)
    t_loop += (time_ns() - tic) / 1e9

    t1 = integ.t
    Pn = get_Pn(integ); v1 = get_v(integ)
    err_P = max(err_P, abs(get_Psub(integ) / ref_Psub(t1) - 1))
    err_Pn = max(err_Pn, maximum(abs.(Pn .- ref_Pn(t1)) ./ abs.(ref_Pn(t1))))
    err_v = max(err_v, maximum(abs.(v1 .- ref_v(t1))))
    err_M = max(err_M, abs(get_Mdel(integ) / ref_Mgen(t1) - 1))
    vmin = min(vmin, minimum(v1)); vmax = max(vmax, maximum(v1)); Smax = max(Smax, get_S(integ))
end
SciMLBase.successful_retcode(integ.sol) || error("integration failed: $(integ.sol.retcode)")

@printf("\n%d exchange steps of %g s: %.2f s, %.1f ms per step\n", nsteps, DT, t_loop, 1e3 * t_loop / nsteps)
@printf("max relative error, substation power  %.2e  (tol %.0e)\n", err_P, RTOL_POWER)
@printf("max relative error, parish P_net      %.2e  (tol %.0e)\n", err_Pn, RTOL_POWER)
@printf("max abs error, bus voltage            %.2e V (tol %g V)\n", err_v, ATOL_VOLT)
@printf("max relative error, waste delivered   %.2e  (tol %.0e)\n", err_M, RTOL_WASTE)
@printf("bus voltages %.1f to %.1f V; bunker peak %.0f kg; T_amb at 24 h %.2f K\n",
    vmin, vmax, Smax, get_T(integ))

# --- EV input check: +1 MW of charging in the first parish ----------------
P_ev = zeros(length(ids)); P_ev[1] = 1e6
set_P(integ, P_ev)
SciMLBase.u_modified!(integ, true)
SciMLBase.step!(integ, DT, true)
dP = get_Pn(integ)[1] - ref_Pn(integ.t)[1]
@printf("+1 MW charging in %s raises its P_net by %.1f W\n", ids[1], dP)

ok = err_P < RTOL_POWER && err_Pn < RTOL_POWER && err_v < ATOL_VOLT && err_M < RTOL_WASTE &&
     abs(dP - 1e6) < 1e6 * RTOL_POWER
println(ok ? "\ncosim smoke: PASS" : "\ncosim smoke: FAIL")
ok || exit(1)
