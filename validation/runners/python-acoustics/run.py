"""LISQM runner for python-acoustics: python -I run.py SOURCE INPUTS OUTPUT (see validation/README.md).

python-acoustics is published on PyPI as a source archive only, without a wheel: SOURCE is a checkout of its
repository at the commit of the release named in runner.yaml. The adapter adds SOURCE to the import path, reads
INPUTS/manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz), calls python-acoustics as listed in
runner.yaml, and writes the raw values to OUTPUT as JSON.
"""

import json
import platform
import sys
from importlib import metadata

import numpy as np

sys.path.append(sys.argv[1])  # the checkout of python-acoustics (read-only)

from acoustics.standards.iso_1996_2_2007 import Tonality  # noqa: E402

CALLS = {
    "tonal-audibility-iso-1996-2": {
        "dLta": lambda x, fs, field: dominant(
            Tonality(x, fs).determine_noise_pauses(end=20000).analyse().dominant_tone),
    },
}


def dominant(tone):
    """The tonal audibility and the adjustment of the critical band around the tone with the largest audibility, and
    the frequency of that tone (`dLta_f`); None for a sound in which the function finds no tone."""
    if tone is None:
        return {"dLta": None, "Kt": None}
    band = tone.critical_band
    return {"dLta": band.tonal_audibility, "dLta_f": tone.center, "Kt": band.adjustment}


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
                try:
                    result = plain(call(x.copy(), fs, sample.get("field", "free")))
                    values[metric].setdefault(sample["id"], {}).update(
                        result if isinstance(result, dict) else {quantity: result})
                except Exception as e:  # noqa: BLE001 - every failure is reported, not raised
                    errors[metric].setdefault(sample["id"], {})[quantity] = f"{type(e).__name__}: {e}"
    packages = {d.metadata["Name"]: d.version for d in metadata.distributions()}
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"runtime": f"Python {platform.python_version()}", "platform": platform.platform(),
                   "packages": packages, "values": values, "errors": errors}, f)


if __name__ == "__main__":
    main(sys.argv[2], sys.argv[3])
