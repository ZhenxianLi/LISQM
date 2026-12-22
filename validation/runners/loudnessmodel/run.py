"""LISQM runner for LoudnessModel: python -I run.py SOURCE INPUTS OUTPUT (see validation/README.md).

SOURCE is a checkout of the repository at the commit named in runner.yaml; tvl2018.py and transfer_functions.py
are imported from it. Reads INPUTS/manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz), calls
the project as listed in runner.yaml, and writes the raw values to OUTPUT as JSON.
"""

import json
import platform
import sys
from importlib import metadata

import numpy as np

sys.path.insert(0, sys.argv[1])

import transfer_functions  # noqa: E402
from tvl2018 import compute_loudness, read_and_resample  # noqa: E402

# The level of a sinusoid with a peak amplitude of 1 (here 1 Pa), in dB SPL: 90.97 dB.
DB_MAX = 20 * np.log10(1 / (np.sqrt(2) * 2e-5))
FILTERS = {"free": transfer_functions.ff_32000, "diffuse": transfer_functions.df_32000}

# One call per sample; each key takes one output of it (loudness, short-term, long-term).
CALLS = {
    "loudness-moore-glasberg-time-varying--moore-2018": {"LTL_t": 2, "STL_t": 1},
}


def tvl(path, field):
    x, rate = read_and_resample(path)
    return compute_loudness(np.column_stack((x, x)), DB_MAX, FILTERS[field], rate)


def plain(value):
    """A float or a list of floats."""
    a = np.asarray(value, dtype=float)
    return float(a) if a.ndim == 0 else [float(v) for v in a.ravel()]


def main(inputs, output):
    with open(f"{inputs}/manifest.json", encoding="utf-8") as f:
        manifest = json.load(f)
    values = {m: {} for m in CALLS}
    errors = {m: {} for m in CALLS}
    for sample in manifest["samples"]:
        for metric, keys in CALLS.items():
            if "metrics" in sample and metric not in sample["metrics"]:
                continue  # the manifest limits the metrics that this sample is run for
            try:
                result = tvl(f"{inputs}/{sample['file']}", sample.get("field", "free"))
                values[metric][sample["id"]] = {key: plain(result[i]) for key, i in keys.items()}
            except Exception as e:  # noqa: BLE001 - every failure is reported, not raised
                errors[metric][sample["id"]] = {key: f"{type(e).__name__}: {e}" for key in keys}
    packages = {d.metadata["Name"]: d.version for d in metadata.distributions()}
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"runtime": f"Python {platform.python_version()}", "platform": platform.platform(),
                   "packages": packages, "values": values, "errors": errors}, f)


if __name__ == "__main__":
    main(sys.argv[2], sys.argv[3])
