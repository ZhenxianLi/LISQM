"""LISQM runner for Mosqito.NET: python -I run.py INPUTS OUTPUT (see validation/README.md).

Reads INPUTS/manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz), starts the program that was built
from program/ and the project's source once for every value, as listed in runner.yaml, and writes the raw values to
OUTPUT as JSON.
"""

import json
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np

PROGRAM = Path(sys.executable).parent / "lisqm-mosqito-net"
CALLS = {
    "loudness-zwicker": ["N", "N_t"],
    "sharpness": ["S"],
    "roughness-daniel-weber": ["R_t"],
    "loudness-ecma-418-2--ecma-418-2-ed2": ["N"],
    "roughness-ecma-418-2--ecma-418-2-ed2": ["R"],
    "tone-to-noise-prominence-ratio--ecma-74-ed17": ["TNR", "PR"],
}


def read(path):
    """A prepared input: a 32-bit float WAV file (one channel, Pa)."""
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
    if fs != 48000:
        raise ValueError(f"{path}: not at 48 kHz")
    return samples


def call(x, field, name):
    """What the program returns for one quantity of a signal: the runtime that it names, and the value (for the tones
    of a sound, the largest of their ratios and the frequency of that tone)."""
    done = subprocess.run([str(PROGRAM), field, name], input=x.astype("<f8").tobytes(), capture_output=True)
    if done.returncode:
        text = " ".join(done.stderr.decode(errors="replace").split())
        raise RuntimeError(text[:300] or f"the program ended with status {done.returncode}")
    result = json.loads(done.stdout)
    return result["runtime"], result["value"]


def main(inputs, output):
    with open(f"{inputs}/manifest.json", encoding="utf-8") as f:
        manifest = json.load(f)
    values = {m: {} for m in CALLS}
    errors = {m: {} for m in CALLS}
    runtimes = set()
    for sample in manifest["samples"]:
        x = read(f"{inputs}/{sample['file']}")
        for metric, quantities in CALLS.items():
            if "metrics" in sample and metric not in sample["metrics"]:
                continue  # the manifest limits the metrics that this sample is run for
            for quantity in quantities:
                try:
                    runtime, value = call(x, sample.get("field", "free"), f"{metric}/{quantity}")
                    runtimes.add(runtime)
                    if isinstance(value, dict):  # the ratio (None: no tone found) and the frequency of the tone
                        found = {quantity: value["ratio"]}
                        if "frequency" in value:
                            found[f"{quantity}_f"] = value["frequency"]
                    else:
                        found = {quantity: value}
                    values[metric].setdefault(sample["id"], {}).update(found)
                except Exception as e:  # noqa: BLE001 - every failure is reported, not raised
                    errors[metric].setdefault(sample["id"], {})[quantity] = f"{type(e).__name__}: {e}"
    # The packages of this adapter are not the project's, so they are not recorded as such.
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"runtime": ", ".join(sorted(runtimes)), "platform": platform.platform(), "packages": {},
                   "values": values, "errors": errors}, f)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
