"""LISQM runner for torch_amt: python -I run.py INPUTS OUTPUT (see validation/README.md).

Reads INPUTS/manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz), calls torch_amt as listed in
runner.yaml, and writes the raw values to OUTPUT as JSON.
"""

import json
import platform
import resource
import sys
import time
from importlib import metadata

import numpy as np
import torch
import torchaudio

from torch_amt.models import Glasberg2002, Moore2016

torch.set_num_threads(1)  # the CPU, one thread


def at_32k(signal, fs):
    """The signal at 32 kHz, the rate that both models are made for, resampled as the documentation of Moore2016
    shows."""
    return torchaudio.functional.resample(signal, fs, 32000)


def glasberg2002(signal, fs, field):
    """(LTL, stages): long-term loudness and the stages, among them the short-term loudness (sone). The model is
    made for 32 kHz (its documentation says that other rates may give incorrect results). The signal is given as a
    batch of one, the form of the documentation's examples: version 0.2.0 raises an IndexError for a signal
    without the batch dimension, a form that its documentation also names."""
    return Glasberg2002(fs=32000, return_stages=True)(at_32k(signal, fs)[None])


def moore2016(signal, fs, field):
    """(sLoud, lLoud, mLoud): short-term and long-term binaural loudness (sone) and the maximum of the latter. The
    model accepts only 32 kHz, and is given the same signal at both ears."""
    signal32 = at_32k(signal, fs)
    return Moore2016(fs=32000, outer_middle_ear_kwargs={"field_type": field})(torch.stack([signal32, signal32])[None])


# block -> (the model run once per signal, {key: what is taken from its result})
CALLS = {
    "loudness-moore-glasberg-time-varying--glasberg-moore-2002": (glasberg2002, {
        "LTL_t": lambda result: result[0][0],
        "STL_t": lambda result: result[1]["stl"][0],
    }),
    "loudness-moore-glasberg-time-varying--moore-2016": (moore2016, {
        "LTL_t": lambda result: result[1][0],
        "STL_t": lambda result: result[0][0],
    }),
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
    a = np.asarray(value.detach().cpu() if isinstance(value, torch.Tensor) else value, dtype=float)
    return float(a) if a.ndim == 0 else [float(v) for v in a.ravel()]


def main(inputs, output):
    with open(f"{inputs}/manifest.json", encoding="utf-8") as f:
        manifest = json.load(f)
    values = {m: {} for m in CALLS}
    errors = {m: {} for m in CALLS}
    seconds = {m: [0.0, 0.0] for m in CALLS}  # computing time and duration of sound, reported on stderr
    for sample in manifest["samples"]:
        fs, x = read(f"{inputs}/{sample['file']}")
        signal = torch.from_numpy(x.astype(np.float32))  # one channel, Pa, float32 as the models' defaults
        for metric, (model, keys) in CALLS.items():
            if "metrics" in sample and metric not in sample["metrics"]:
                continue  # the manifest limits the metrics that this sample is run for
            started = time.process_time()
            try:
                result = model(signal, fs, sample.get("field", "free"))
            except Exception as e:  # noqa: BLE001 - every failure is reported, not raised
                errors[metric][sample["id"]] = {k: f"{type(e).__name__}: {e}" for k in keys}
                result = None
            seconds[metric][0] += time.process_time() - started
            seconds[metric][1] += len(x) / fs
            for quantity, take in keys.items() if result is not None else ():
                try:
                    values[metric].setdefault(sample["id"], {})[quantity] = plain(take(result))
                except Exception as e:  # noqa: BLE001
                    errors[metric].setdefault(sample["id"], {})[quantity] = f"{type(e).__name__}: {e}"
    for metric, (cpu, sound) in seconds.items():
        print(f"{metric}: {cpu:.1f} s of computing for {sound:.1f} s of sound", file=sys.stderr)
    print(f"peak memory: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB", file=sys.stderr)
    packages = {d.metadata["Name"]: d.version for d in metadata.distributions()}
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"runtime": f"Python {platform.python_version()}", "platform": platform.platform(),
                   "packages": packages, "values": values, "errors": errors}, f)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
