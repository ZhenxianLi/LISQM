"""LISQM runner for PySQA Web: python -I run.py SOURCE INPUTS OUTPUT (see validation/README.md).

PySQA Web is a web application: SOURCE is a checkout of its repository at the commit named in runner.yaml, and the
adapter calls the functions of its Python server (`backend/psychoacoustics/`) without starting the server. It adds
SOURCE/backend to the import path, reads INPUTS/manifest.json and the prepared WAV files (sound pressure in Pa,
48 kHz), calls the functions as listed in runner.yaml (for the sound field the manifest names), and writes the raw
values to OUTPUT as JSON.
"""

import json
import os
import platform
import sys
import time
from importlib import metadata

os.environ["PYSQA_ECMA_THREADS"] = "1"  # one thread for its ECMA-418-2 metrics; read at the import

import numpy as np  # noqa: E402

sys.path.append(sys.argv[1] + "/backend")  # the checkout of PySQA Web (read-only)

from psychoacoustics.extra_metrics import tonal_ratio  # noqa: E402
from psychoacoustics.fluctuation_ecma import fluctuation_strength  # noqa: E402
from psychoacoustics.loudness import Loudness  # noqa: E402
from psychoacoustics.roughness import Roughness  # noqa: E402
from psychoacoustics.tonal_audibility import tonal_audibility  # noqa: E402
from psychoacoustics.tonality import TonalityECMA  # noqa: E402
from psychoacoustics.tonality_aures import tonality_aures  # noqa: E402

# field: "free" or "diffuse", from the sample's sound field.
CALLS = {
    "loudness-ecma-418-2": {
        "N": lambda x, fs, field: Loudness().loudnessECMA(x, fs, field_type=field)[1],
    },
    "roughness-ecma-418-2": {
        "R": lambda x, fs, field: Roughness().roughnessECMA_Shm(x, fs, field_type=field)[1],
    },
    "tonality-ecma-418-2": {
        "T": lambda x, fs, field: TonalityECMA().tonalityECMA_Shm(x, fs, field_type=field)[1],
    },
    "fluctuation-strength-ecma-418-2": {
        "FS": lambda x, fs, field: fluctuation_strength(x, fs, soundfield=field)["single"],
    },
    "tonality-aures": {
        "K_t": lambda x, fs, field: tonality_aures(x, fs, field_type=field)["time_data"]["values"],
    },
    "tone-to-noise-prominence-ratio--ecma-74-ed17": {
        "TNR": lambda x, fs, field: strongest("TNR", tonal_ratio(x, fs, "tnr")),
        "PR": lambda x, fs, field: strongest("PR", tonal_ratio(x, fs, "pr")),
    },
    "tonal-audibility-iso-20065": {
        "dL": lambda x, fs, field: audibility(tonal_audibility(x, fs)),
    },
}


def strongest(name, tones):
    """The largest ratio of the tones that PySQA Web finds, and the frequency of that tone (`name`_f); None for a
    sound in which it finds none."""
    if tones["global"] is None:
        return {name: None}
    return {name: tones["global"], f"{name}_f": tones["max_tone_hz"]}


def audibility(result):
    """The mean audibility, and the frequency of the tone with the largest audibility (`dL_f`); None for a sound in
    which PySQA Web finds no tone."""
    if result["global"] is None:
        return {"dL": None}
    return {"dL": result["global"], "dL_f": result["decisive"]["f"]}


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
    """A float, a list of floats, or several of them by the names of their quantities (None stays None)."""
    if isinstance(value, dict):
        return {k: None if v is None else plain(v) for k, v in value.items()}
    a = np.asarray(value, dtype=float)
    return float(a) if a.ndim == 0 else [float(v) for v in a.ravel()]


def main(inputs, output):
    with open(f"{inputs}/manifest.json", encoding="utf-8") as f:
        manifest = json.load(f)
    values = {m: {} for m in CALLS}
    errors = {m: {} for m in CALLS}
    for sample in manifest["samples"]:
        fs, x = read(f"{inputs}/{sample['file']}")
        for metric, calls in CALLS.items():
            if "metrics" in sample and metric not in sample["metrics"]:
                continue  # the manifest limits the metrics that this sample is run for
            for quantity, call in calls.items():
                start = time.perf_counter()
                try:
                    value = plain(call(x.copy(), fs, sample.get("field", "free")))
                    values[metric].setdefault(sample["id"], {}).update(
                        value if isinstance(value, dict) else {quantity: value})
                except Exception as e:  # noqa: BLE001 - every failure is reported, not raised
                    errors[metric].setdefault(sample["id"], {})[quantity] = f"{type(e).__name__}: {str(e).strip()}"
                # The seconds of each call, for planning the runs (not part of the output).
                print(f"{sample['id']} {metric} {quantity}: {time.perf_counter() - start:.2f} s", file=sys.stderr)
    packages = {d.metadata["Name"]: d.version for d in metadata.distributions()}
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"runtime": f"Python {platform.python_version()}", "platform": platform.platform(),
                   "packages": packages, "values": values, "errors": errors}, f)


if __name__ == "__main__":
    main(sys.argv[2], sys.argv[3])
