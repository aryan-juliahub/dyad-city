# The compiler names an analysis spec `<Name>__Spec`; DyadOrchestrator 0.11, which
# Dyad Studio pins for Run Analysis, looks up `<Name>Spec`. Alias every runnable
# spec under the second name too, so both toolchains find it.
for name in names(@__MODULE__; all = true)
    s = string(name)
    endswith(s, "__Spec") || continue
    T = getfield(@__MODULE__, name)
    T isa Type && T <: DyadInterface.AbstractAnalysisSpec || continue
    alias = Symbol(chopsuffix(s, "__Spec"), "Spec")
    isdefined(@__MODULE__, alias) || @eval const $alias = $T
end
