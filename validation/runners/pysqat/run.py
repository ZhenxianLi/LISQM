"""LISQM runner for pySQAT: python -I run.py SOURCE INPUTS OUTPUT (see validation/README.md).

pySQAT is not published as a package: SOURCE is a checkout of its repository at the commit named in runner.yaml,
whose modules (metrics_loudness.py, metrics_sharpness.py ...) lie at its root. The adapter adds SOURCE to the
import path, reads INPUTS/manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz), calls pySQAT as
listed in runner.yaml (for the sound field the manifest names), and writes the raw values to OUTPUT as JSON. The
blocks of LATER (runner.yaml, `later`) are run only for the samples whose `metrics` in the manifest name them.
Each call gets its own copy of the signal, and starts from the same state of NumPy's random numbers: the Aures
tonality draws random phases, so that its values would change from run to run.
"""

import json
import platform
import sys
import time
from importlib import metadata

import numpy as np

sys.path.append(sys.argv[1])  # the checkout of pySQAT (read-only)

from metrics_annoyance import (  # noqa: E402
    PsychoacousticAnnoyance_Di2016, PsychoacousticAnnoyance_More2010, PsychoacousticAnnoyance_Zwicker1999)
from metrics_epnl import EPNL_FAR_Part36  # noqa: E402
from metrics_fluctuation import FluctuationStrength_Osses2016  # noqa: E402
from metrics_loudness import Loudness_ISO532_1  # noqa: E402
from metrics_roughness import Roughness_Daniel1997  # noqa: E402
from metrics_sharpness import Sharpness_DIN45692  # noqa: E402
from metrics_tonality import Tonality_Aures1985  # noqa: E402

# field: pySQAT's 0 (free field) or 1 (diffuse field), from the sample's sound field.
CALLS = {
    "loudness-zwicker": {
        "N": lambda x, fs, field: Loudness_ISO532_1(x, fs, field, 1, 0, False)["Loudness"],
        "N_t": lambda x, fs, field: Loudness_ISO532_1(x, fs, field, 2, 0, False)["InstantaneousLoudness"],
    },
    "sharpness": {
        "S": lambda x, fs, field: Sharpness_DIN45692(x, fs, "DIN45692", field, 1, 0, False, False)["Sharpness"],
    },
    "roughness-daniel-weber": {
        "R_t": lambda x, fs, field: Roughness_Daniel1997(x, fs, 0, False)["InstantaneousRoughness"],
    },
    "fluctuation-strength-osses": {
        "FS_t": lambda x, fs, field: FluctuationStrength_Osses2016(
            x, fs, 1, 0, False)["InstantaneousFluctuationStrength"],
    },
    "tonality-aures": {
        "K_t": lambda x, fs, field: Tonality_Aures1985(x, fs, field, 0, False)["InstantaneousTonality"],
    },
    "psychoacoustic-annoyance": {
        "PA": lambda x, fs, field: PsychoacousticAnnoyance_Zwicker1999(x, fs, field, 0, False, False)["ScalarPA"],
    },
    "psychoacoustic-annoyance--more-2010": {
        "PA": lambda x, fs, field: PsychoacousticAnnoyance_More2010(x, fs, field, 0, False, False)["ScalarPA"],
    },
    "psychoacoustic-annoyance--di-2016": {
        "PA": lambda x, fs, field: PsychoacousticAnnoyance_Di2016(x, fs, field, 0, False, False)["ScalarPA"],
    },
}

# The second step (levels in dB; runner.yaml, `later`): run only for the samples whose `metrics` in the manifest
# name the block.
LATER = {
    "epnl--cfr-14-part-36": {
        "EPNL": lambda x, fs, field: EPNL_FAR_Part36(x, fs)["EPNL"],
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


def plain(quantity, value):
    """A list of floats for a series (a key ending in _t), else one float: pySQAT returns some single values as
    arrays of one element, which are written as the number they hold."""
    a = np.asarray(value, dtype=float)
    if quantity.endswith("_t"):
        return [float(v) for v in a.ravel()]
    if a.size != 1:
        raise ValueError(f"{a.size} values where one was expected")
    return float(a.ravel()[0])


def main(inputs, output):
    with open(f"{inputs}/manifest.json", encoding="utf-8") as f:
        manifest = json.load(f)
    values = {m: {} for m in CALLS}
    errors = {m: {} for m in CALLS}
    for sample in manifest["samples"]:
        fs, x = read(f"{inputs}/{sample['file']}")
        field = 1 if sample.get("field", "free") == "diffuse" else 0
        for metric, quantities in {**CALLS, **LATER}.items():
            if metric in LATER and metric not in sample.get("metrics", []):
                continue  # a block of the second step, run only where the manifest names it
            if "metrics" in sample and metric not in sample["metrics"]:
                continue  # the manifest limits the metrics that this sample is run for
            values.setdefault(metric, {})
            errors.setdefault(metric, {})
            for quantity, call in quantities.items():
                start = time.perf_counter()
                try:
                    np.random.seed(0)
                    value = plain(quantity, call(x.copy(), fs, field))
                    values[metric].setdefault(sample["id"], {})[quantity] = value
                except Exception as e:  # noqa: BLE001 - every failure is reported, not raised
                    errors[metric].setdefault(sample["id"], {})[quantity] = f"{type(e).__name__}: {e}"
                # The seconds of each call, for planning the runs (not part of the output).
                print(f"{sample['id']} {metric} {quantity}: {time.perf_counter() - start:.2f} s", file=sys.stderr)
    packages = {d.metadata["Name"]: d.version for d in metadata.distributions()}
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"runtime": f"Python {platform.python_version()}", "platform": platform.platform(),
                   "packages": packages, "values": values, "errors": errors}, f)


if __name__ == "__main__":
    main(sys.argv[2], sys.argv[3])
