# LISQM runner for PsychoacousticMetrics.jl: julia run.jl INPUTS OUTPUT (see validation/README.md).
#
# Reads INPUTS/manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz), calls the package as listed in
# runner.yaml (for the sound field the manifest names), and writes the raw values to OUTPUT as JSON.

import JSON
import TOML
using PsychoacousticMetrics: fluctuation_strength_osses, psychoacoustic_annoyance_widmann, roughness_dw, sharpness
using ZwickerLoudnessAudio: loudness_zwst, loudness_zwtv

const CALLS = Dict(
    "sharpness" => Dict(
        "S" => (x, fs, field) -> sharpness(loudness_zwst(x, fs; field_type=field)),
    ),
    "roughness-daniel-weber" => Dict(
        "R_t" => (x, fs, field) -> roughness_dw(x, fs).roughness_over_time,
    ),
    "fluctuation-strength-osses" => Dict(
        "FS_t" => (x, fs, field) -> fluctuation_strength_osses(x, fs).fluctuation_strength_over_time,
    ),
    "psychoacoustic-annoyance--widmann-1992" => Dict(
        "PA" => (x, fs, field) ->
            psychoacoustic_annoyance_widmann(x, fs, loudness_zwtv(x, fs; field_type=field)).pa,
    ),
)

"The rate and the signal of a prepared input: a 32-bit float WAV file (one channel, Pa)."
function read_input(path)
    data = read(path)
    text(at) = String(data[at:(at + 3)])
    number(type, at) = Int(ltoh(reinterpret(type, data[at:(at + sizeof(type) - 1)])[1]))
    text(1) == "RIFF" && text(9) == "WAVE" || error("$path: not a WAV file")
    fs, at = 0, 13
    while at + 7 <= length(data)
        name, size, body = text(at), number(UInt32, at + 4), at + 8
        if name == "fmt "
            (number(UInt16, body), number(UInt16, body + 2), number(UInt16, body + 14)) == (3, 1, 32) ||
                error("$path: not a one-channel 32-bit float WAV file")
            fs = number(UInt32, body + 4)
        elseif name == "data"
            return fs, Float64.(ltoh.(reinterpret(Float32, data[body:(body + size - 1)])))
        end
        at = body + size + size % 2
    end
    error("$path: no signal")
end

"The packages of the locked environment, without those that come with Julia."
function packages()
    listed = TOML.parsefile(joinpath(dirname(Base.active_project()), "Manifest.toml"))["deps"]
    return Dict(name => first(entries)["version"] for (name, entries) in listed
                if haskey(first(entries), "git-tree-sha1"))
end

function main(inputs, output)
    values = Dict(metric => Dict{String, Any}() for metric in keys(CALLS))
    errors = Dict(metric => Dict{String, Any}() for metric in keys(CALLS))
    for sample in JSON.parsefile(joinpath(inputs, "manifest.json"))["samples"]
        id = sample["id"]
        fs, signal = read_input(joinpath(inputs, sample["file"]))
        for (metric, calls) in CALLS, (quantity, call) in calls
            metric in get(sample, "metrics", keys(CALLS)) || continue
            started = time()
            try
                value = call(signal, fs, Symbol(sample["field"]))
                get!(values[metric], id, Dict{String, Any}())[quantity] = value
            catch e
                why = join(split(first(sprint(showerror, e), 500)), " ")
                get!(errors[metric], id, Dict{String, Any}())[quantity] = why
            end
            println("$id $metric $quantity: $(round(time() - started; digits=2)) s")
            flush(stdout)
        end
    end
    raw = Dict("runtime" => "Julia $VERSION", "platform" => Sys.MACHINE, "packages" => packages(),
               "values" => values, "errors" => errors)
    write(output, JSON.json(raw; allownan=true))
end

main(ARGS...)
