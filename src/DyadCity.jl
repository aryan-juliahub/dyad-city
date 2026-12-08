module DyadCity

include("city_analysis.jl")
using .CityAnalyses
include("../generated/module.jl")
include("studio_compat.jl")

end # module DyadCity
