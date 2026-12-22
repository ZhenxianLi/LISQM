"""LISQM runner for sottek-hearing-model: python -I run.py INPUTS OUTPUT (see validation/README.md).

Reads INPUTS/manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz), calls sottek-hearing-model as
listed in runner.yaml, and writes the raw values to OUTPUT as JSON.
"""

import json
import platform
import sys
from importlib import metadata

import numpy as np

from sottek_hearing_model import shm_loudness_ecma_from_comp, shm_roughness_ecma, shm_tonality_ecma

SOUNDFIELD = {"free": "free_frontal", "diffuse": "diffuse"}  # the package's names of the sound fields
_TONAL = {}  # shm_tonality_ecma of the current sample, by sound field: tonality and loudness come from one call


def tonality(x, fs, field):
    """shm_tonality_ecma of the sample, computed once for ECMA-418-2 tonality and loudness: the README gives
    shm_loudness_ecma_from_comp for loudness when tonality is also computed (shm_loudness_ecma calls
    shm_tonality_ecma itself)."""
    if field not in _TONAL:
        _TONAL[field] = shm_tonality_ecma(x, fs, axis=0, soundfield=SOUNDFIELD[field], wait_bar=False,
                                          parallel_cores=1)
    return _TONAL[field]


CALLS = {
    "loudness-ecma-418-2": {
        "N": lambda x, fs, field: shm_loudness_ecma_from_comp(
            tonality(x, fs, field)["spec_tonal_loudness"],
            tonality(x, fs, field)["spec_noise_loudness"])["loudness_powavg"][0],
    },
    "roughness-ecma-418-2": {
        "R": lambda x, fs, field: shm_roughness_ecma(x, fs, axis=0, soundfield=SOUNDFIELD[field], wait_bar=False,
                                                     parallel_cores=1)["roughness90pc"][0],
    },
    "tonality-ecma-418-2": {
        "T": lambda x, fs, field: tonality(x, fs, field)["tonality_avg"][0],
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
                    errors[metric].setdefault(sample["id"], {})[quantity] = f"{type(e).__name__}: {str(e).strip()}"
    packages = {d.metadata["Name"]: d.version for d in metadata.distributions()}
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"runtime": f"Python {platform.python_version()}", "platform": platform.platform(),
                   "packages": packages, "values": values, "errors": errors}, f)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
