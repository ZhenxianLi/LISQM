// LISQM's program for SoundPalette (see validation/README.md):
//
//     lisqm-soundpalette FIELD METRIC/QUANTITY < SIGNAL
//
// FIELD is free or diffuse (SoundPalette has no setting for it); SIGNAL is the sound pressure in Pa at 48 kHz, as
// little-endian 64-bit floats. It calls the function that runner.yaml names for the quantity and prints what it
// returned as JSON.
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

#include "psycho_internal.h"
#include "soundpalette/psycho.h"

namespace {

// Every digit of a value; NaN and Infinity as Python's json module reads them.
void print(double x) {
    if (std::isnan(x)) {
        std::printf("NaN");
    } else if (std::isinf(x)) {
        std::printf(x > 0 ? "Infinity" : "-Infinity");
    } else {
        std::printf("%.17g", x);
    }
}

} // namespace

int main(int argc, char **argv) {
    const std::string quantity = argc == 3 ? argv[2] : "";
    std::vector<float> signal; // SoundPalette's own type for samples
    double x;
    while (std::fread(&x, sizeof x, 1, stdin) == 1) {
        signal.push_back(static_cast<float>(x));
    }
    std::vector<double> series;
    double value = 0.0;
    if (quantity == "loudness-zwicker/N") {
        // As the project's tests compute it (stationary_sones in tests/unit/test_psycho.cpp).
        const sp::psycho::TvAnalysis analysis = sp::psycho::analyze_time_varying(signal, 48000);
        value = sp::psycho::loudness_from_third_octave(analysis.stationary_levels, nullptr);
    } else if (quantity == "loudness-zwicker/N_t") {
        series = sp::psycho::analyze_time_varying(signal, 48000).n_track;
    } else {
        sp::AudioBuffer buffer;
        buffer.samples48k_mono = signal;
        sp::MappingConfig config;
        // compute_psycho multiplies the samples by kP0 * 10^((ref_spl + 23) / 20): with this ref_spl, by 1.
        config.ref_spl = 20.0 * std::log10(1.0 / sp::psycho::kP0) - 23.0;
        const sp::PsychoFeatures features = sp::compute_psycho(buffer, config);
        if (quantity == "sharpness/S") {
            value = features.sharpness_acum;
        } else if (quantity == "roughness-daniel-weber/R") {
            value = features.roughness_asper;
        } else {
            std::fprintf(stderr, "%s is not a quantity of this program\n", quantity.c_str());
            return EXIT_FAILURE;
        }
    }
    std::printf("{\"runtime\": \"C++ (GCC %s)\", \"value\": ", __VERSION__);
    if (quantity == "loudness-zwicker/N_t") {
        std::printf("[");
        for (std::size_t i = 0; i < series.size(); ++i) {
            std::printf(i ? ", " : "");
            print(series[i]);
        }
        std::printf("]");
    } else {
        print(value);
    }
    std::printf("}\n");
    return EXIT_SUCCESS;
}
