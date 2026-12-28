// LISQM's program for deeuu/loudness (see validation/README.md):
//
//     lisqm-deeuu-loudness FIELD PARAMETERS < SIGNAL
//
// FIELD is free or diffuse; PARAMETERS is a parameter set of DynamicLoudnessGM2002; SIGNAL is the sound pressure in Pa
// at 48 kHz, as little-endian 64-bit floats. It runs the model as the project's Python class DynamicLoudnessExtractor
// does: one hop of the signal after the other, with 0.2 s of silence after the signal. It prints the long-term and
// the short-term loudness as JSON.
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

#include "src/models/DynamicLoudnessGM2002.h"

namespace {

// Every digit of the values; NaN and Infinity as Python's json module reads them.
void print(const char *name, const std::vector<double> &values) {
    std::printf("\"%s\": [", name);
    for (std::size_t i = 0; i < values.size(); ++i) {
        const double x = values[i];
        std::printf(i ? ", " : "");
        if (std::isnan(x)) {
            std::printf("NaN");
        } else if (std::isinf(x)) {
            std::printf(x > 0 ? "Infinity" : "-Infinity");
        } else {
            std::printf("%.17g", x);
        }
    }
    std::printf("]");
}

} // namespace

int main(int argc, char **argv) {
    if (argc != 3) {
        std::fprintf(stderr, "usage: lisqm-deeuu-loudness FIELD PARAMETERS < SIGNAL\n");
        return 1;
    }
    const int fs = 48000;
    std::vector<double> signal;
    double x;
    while (std::fread(&x, sizeof x, 1, stdin) == 1) {
        signal.push_back(x);
    }

    loudness::DynamicLoudnessGM2002 model;
    model.configureModelParameters(argv[2]);
    model.setOuterEarFilter(std::string(argv[1]) == "diffuse" ? loudness::OME::ANSIS342007_DIFFUSEFIELD
                                                              : loudness::OME::ANSIS342007_FREEFIELD);
    const std::size_t hop = static_cast<std::size_t>(std::round(fs / model.getRate()));
    signal.resize(signal.size() + fs / 5, 0.0);                       // 0.2 s of silence after the signal
    signal.resize((signal.size() + hop - 1) / hop * hop, 0.0);        // a whole number of hops
    loudness::SignalBank input;
    input.initialize(1, 1, 1, static_cast<int>(hop), fs);
    if (!model.initialize(input)) {
        return 1;
    }
    std::vector<double> ltl, stl;
    for (std::size_t start = 0; start < signal.size(); start += hop) {
        input.copySamples(0, 0, 0, 0, &signal[start], static_cast<int>(hop));
        model.process(input);
        ltl.push_back(model.getOutput("LongTermLoudness").getSample(0, 0, 0, 0));
        stl.push_back(model.getOutput("ShortTermLoudness").getSample(0, 0, 0, 0));
    }
    std::printf("{\"runtime\": \"C++ (GCC %s)\", \"value\": {", __VERSION__);
    print("LTL_t", ltl);
    std::printf(", ");
    print("STL_t", stl);
    std::printf("}}\n");
    return 0;
}
