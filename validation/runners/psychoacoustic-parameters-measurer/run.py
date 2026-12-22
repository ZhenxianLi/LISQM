"""LISQM runner for PsychoacousticParametersMeasurer: python -I run.py SOURCE INPUTS OUTPUT (see validation/README.md).

SOURCE is a checkout of the repository at the commit named in runner.yaml; its modules lie at its top level, which is
put on the import path (the project is not a package). Reads INPUTS/manifest.json and the prepared WAV files (sound
pressure in Pa, 48 kHz), calls the project's functions as listed in runner.yaml, and writes the raw values to OUTPUT
as JSON.
"""

import json
import platform
import sys
import time
from importlib import metadata

import numpy as np

sys.path.insert(0, sys.argv[1])

import ThirdOctaveFilters as TOF  # noqa: E402
import loudness_ISO532  # noqa: E402

DIFFUSE = {"free": 0, "diffuse": 1}  # the project's SoundFieldDiffuse argument
_TV = {}  # the time-varying loudness of the current sample, by sound field


def time_varying(x, fs, field):
    """loudness_ISO532_time of the whole signal (total and specific loudness, 2 ms steps), as the project's script
    Main_WAV.py (mainVarianteTiempo) computes it."""
    if field not in _TV:
        levels = TOF.ThirdOctaveLevelTime(x, RATE=fs, CHUNK=len(x))[0]
        _TV[field] = loudness_ISO532.loudness_ISO532_time(levels, SoundFieldDiffuse=DIFFUSE[field])
    return _TV[field]


CALLS = {
    "loudness-zwicker": {
        "N": lambda x, fs, field: loudness_ISO532.loudness_ISO532(
            TOF.ThirdOctaveSPL(TOF.ThirdOctaveBandFilter(x, CHUNK=len(x)), CHUNK=len(x), RATE=fs, TimeSkip=0),
            SoundFieldDiffuse=DIFFUSE[field])[0],
        "N_t": lambda x, fs, field: time_varying(x, fs, field)[0],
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
        _TV.clear()
        for metric, calls in CALLS.items():
            if "metrics" in sample and metric not in sample["metrics"]:
                continue  # the manifest limits the metrics that this sample is run for
            for quantity, call in calls.items():
                start = time.process_time()
                try:
                    values[metric].setdefault(sample["id"], {})[quantity] = plain(call(x, fs, sample.get("field", "free")))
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
