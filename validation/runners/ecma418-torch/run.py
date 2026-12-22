"""LISQM runner for ecma418-torch: python -I run.py SOURCE INPUTS OUTPUT (see validation/README.md).

SOURCE is a checkout of ecma418-torch at the commit named in runner.yaml; its package (src/ecma418_torch) is put on
the import path. Reads INPUTS/manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz), calls
ecma418-torch as listed in runner.yaml, and writes the raw values to OUTPUT as JSON.
"""

import json
import platform
import resource
import sys
import time
from importlib import metadata

sys.path.insert(0, f"{sys.argv[1]}/src")

import torch  # noqa: E402

from ecma418_torch import fluctuation_strength, roughness  # noqa: E402

torch.set_num_threads(1)  # the CPU, one thread

CALLS = {
    "roughness-ecma-418-2": {
        "R": lambda x, fs, field: roughness(x, fs, soundfield=field)["single"],
    },
    "fluctuation-strength-ecma-418-2": {
        "FS": lambda x, fs, field: fluctuation_strength(x, fs, soundfield=field)["single"],
    },
}


def read(path):
    """A prepared input: a 32-bit float WAV file (one channel, Pa), as a float64 tensor. Read with PyTorch alone (the
    project's only dependency; NumPy is not installed), so that the adapter adds no package to its environment."""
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
            if sys.byteorder != "little":
                raise ValueError("a WAV file is little-endian")
            samples = torch.frombuffer(bytearray(body), dtype=torch.float32).to(torch.float64)
        pos += 8 + size + (size & 1)
    return fs, samples


def plain(value):
    """A float or a list of floats."""
    a = torch.as_tensor(value).detach().cpu().to(torch.float64)
    return float(a) if a.ndim == 0 else [float(v) for v in a.ravel().tolist()]


def main(inputs, output):
    with open(f"{inputs}/manifest.json", encoding="utf-8") as f:
        manifest = json.load(f)
    values = {m: {} for m in CALLS}
    errors = {m: {} for m in CALLS}
    seconds = {m: [0.0, 0.0] for m in CALLS}  # computing time and duration of sound, reported on stderr
    for sample in manifest["samples"]:
        fs, signal = read(f"{inputs}/{sample['file']}")  # one channel, float64, Pa
        for metric, calls in CALLS.items():
            if "metrics" in sample and metric not in sample["metrics"]:
                continue  # the manifest limits the metrics that this sample is run for
            for quantity, call in calls.items():
                started = time.process_time()
                try:
                    values[metric].setdefault(sample["id"], {})[quantity] = plain(call(signal, fs, sample.get("field", "free")))
                except Exception as e:  # noqa: BLE001 - every failure is reported, not raised
                    errors[metric].setdefault(sample["id"], {})[quantity] = f"{type(e).__name__}: {e}"
                seconds[metric][0] += time.process_time() - started
                seconds[metric][1] += len(signal) / fs
    for metric, (cpu, sound) in seconds.items():
        print(f"{metric}: {cpu:.1f} s of computing for {sound:.1f} s of sound", file=sys.stderr)
    print(f"peak memory: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB", file=sys.stderr)
    packages = {d.metadata["Name"]: d.version for d in metadata.distributions()}
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"runtime": f"Python {platform.python_version()}", "platform": platform.platform(),
                   "packages": packages, "values": values, "errors": errors}, f)


if __name__ == "__main__":
    main(sys.argv[2], sys.argv[3])
