"""LISQM runner for MoSQITo-FDP: python -I run.py SOURCE INPUTS OUTPUT (see validation/README.md).

SOURCE is a checkout of MoSQITo-FDP at the commit named in runner.yaml; its package (still named `mosqito`) lies at
its top level, which is put on the import path. Reads INPUTS/manifest.json and the prepared WAV files (sound pressure
in Pa, 48 kHz), calls the functions as listed in runner.yaml, and writes the raw values to OUTPUT as JSON.
"""

import json
import platform
import sys
import time
from importlib import metadata

import numpy as np

sys.path.insert(0, sys.argv[1])

from mosqito.functions.hearing_model.comp_loudness import comp_loudness  # noqa: E402
from mosqito.functions.tonality_tnr_pr.comp_pr import comp_pr  # noqa: E402
from mosqito.functions.tonality_tnr_pr.comp_tnr import comp_tnr  # noqa: E402

CALLS = {
    "loudness-ecma-418-2--ecma-418-2-ed1": {
        "N_t": lambda x, fs, field: comp_loudness(x, validation=False)[1][:, 0],
    },
    "tone-to-noise-prominence-ratio--ecma-74-ed17": {
        "TNR": lambda x, fs, field: strongest("TNR", comp_tnr(True, x, fs, prominence=False)),
        "PR": lambda x, fs, field: strongest("PR", comp_pr(True, x, fs, prominence=False)),
    },
}


def strongest(name, result):
    """The largest ratio among the tones that comp_tnr or comp_pr finds, and the frequency of that tone (`name`_f);
    None for a sound in which it finds none."""
    if len(result["values"]) == 0:
        return {name: None}
    n = int(np.argmax(np.asarray(result["values"], dtype=float)))
    return {name: result["values"][n], f"{name}_f": result["freqs"][n]}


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
                start = time.process_time()
                try:
                    result = plain(call(x, fs, sample.get("field", "free")))
                    values[metric].setdefault(sample["id"], {}).update(
                        result if isinstance(result, dict) else {quantity: result})
                except Exception as e:  # noqa: BLE001 - every failure is reported, not raised
                    errors[metric].setdefault(sample["id"], {})[quantity] = f"{type(e).__name__}: {e}"
                print(f"{sample['id']} {metric} {quantity}: {time.process_time() - start:.1f} s for "
                      f"{len(x) / fs:.2f} s of sound", file=sys.stderr)
    packages = {d.metadata["Name"]: d.version for d in metadata.distributions()}
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"runtime": f"Python {platform.python_version()}", "platform": platform.platform(),
                   "packages": packages, "values": values, "errors": errors}, f)


if __name__ == "__main__":
    main(sys.argv[2], sys.argv[3])
