"""LISQM runner for MetaSona: python -I run.py INPUTS OUTPUT (see validation/README.md).

Reads INPUTS/manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz), calls MetaSona as listed in
runner.yaml, and writes the raw values to OUTPUT as JSON.
"""

import json
import platform
import sys
from importlib import metadata

import numpy as np

from metasona import (ecma_tonal_analysis, roughness_daniel_weber, roughness_ecma, sharpness_din45692,
                      stationary_loudness, time_varying_loudness, tonality_aures)

_TONAL = {}  # ecma_tonal_analysis of the current sample, by sound field: loudness and tonality come from one analysis


def tonal_analysis(x, fs, field):
    """ecma_tonal_analysis(x, fs, sound_field=field), computed once per sample for ECMA-418-2 loudness and tonality,
    as MetaSona's documentation advises when both are needed (loudness_ecma and tonality_ecma each call it)."""
    if field not in _TONAL:
        _TONAL[field] = ecma_tonal_analysis(x, fs, sound_field=field)
    return _TONAL[field]


CALLS = {
    "loudness-zwicker": {
        "N": lambda x, fs, field: stationary_loudness(x, fs, sound_field=field).loudness_sone,
        "N_t": lambda x, fs, field: time_varying_loudness(x, fs, sound_field=field).loudness_sone,
    },
    "sharpness": {
        "S": lambda x, fs, field: sharpness_din45692(
            stationary_loudness(x, fs, sound_field=field).specific_loudness_sone_per_bark).sharpness_acum,
    },
    "tonality-aures": {
        "K_t": lambda x, fs, field: tonality_aures(x, fs, sound_field=field).tonality,
    },
    "roughness-daniel-weber": {
        "R_t": lambda x, fs, field: roughness_daniel_weber(x, fs).roughness_asper,
    },
    "loudness-ecma-418-2": {
        "N": lambda x, fs, field: tonal_analysis(x, fs, field).loudness.mean_loudness_sone,
    },
    "roughness-ecma-418-2": {
        "R": lambda x, fs, field: roughness_ecma(x, fs, sound_field=field).roughness_90_asper,
    },
    "tonality-ecma-418-2": {
        "T": lambda x, fs, field: tonal_analysis(x, fs, field).tonality.mean_tonality_tu,
    },
}


def read(path):
    """A prepared input: a 32-bit float WAV file (one channel, Pa). Read with NumPy alone, so that the adapter adds
    no package to the project's environment."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError(f"{path}: not a WAV file")
    pos, fs, samples = 12, None, None
    while pos + 8 <= len(data):
        chunk, size = data[pos:pos + 4], int.from_bytes(data[pos + 4:pos + 8], "little")
        body = data[pos + 8:pos + 8 + size]
        if chunk == b"fmt ":
            tag, channels, fs = (int.from_bytes(body[a:b], "little") for a, b in ((0, 2), (2, 4), (4, 8)))
            if tag != 3 or channels != 1 or int.from_bytes(body[14:16], "little") != 32:
                raise ValueError(f"{path}: not a one-channel 32-bit float WAV file")
        elif chunk == b"data":
            samples = np.frombuffer(body, dtype="<f4").astype(np.float64)
        pos += 8 + size + (size & 1)
    return fs, samples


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
        fs, x = read(f"{inputs}/{sample['file']}")
        _TONAL.clear()
        for metric, calls in CALLS.items():
            if "metrics" in sample and metric not in sample["metrics"]:
                continue  # the manifest limits the metrics that this sample is run for
            for quantity, call in calls.items():
                try:
                    values[metric].setdefault(sample["id"], {})[quantity] = plain(call(x, fs, sample.get("field", "free")))
                except Exception as e:  # noqa: BLE001 - every failure is reported, not raised
                    errors[metric].setdefault(sample["id"], {})[quantity] = f"{type(e).__name__}: {e}"
    packages = {d.metadata["Name"]: d.version for d in metadata.distributions()}
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"runtime": f"Python {platform.python_version()}", "platform": platform.platform(),
                   "packages": packages, "values": values, "errors": errors}, f)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
