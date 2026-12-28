"""LISQM runner for phonometry: python -I run.py INPUTS OUTPUT (see validation/README.md).

Reads INPUTS/manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz), calls phonometry as listed in
runner.yaml, and writes the raw values to OUTPUT as JSON.
"""

import json
import math
import os
import platform
import resource
import sys
from importlib import metadata

import numpy as np

from phonometry.environment import impulsive_sound_adjustment
from phonometry.psychoacoustics import (
    fluctuation_strength,
    fluctuation_strength_ecma,
    loudness_ecma,
    loudness_moore_glasberg,
    loudness_moore_glasberg_time,
    loudness_zwicker,
    prominence_ratio,
    psychoacoustic_annoyance_from_signal,
    roughness_ecma,
    sharpness_din,
    tonality_ecma,
    tone_to_noise_ratio,
)


def last(function):
    """The function, computed once for the same arguments in a row: two keys of a block read the same result."""
    kept = {}

    def call(x, *args, **kwargs):
        key = (args, tuple(sorted(kwargs.items())))
        if kept.get("x") is not x or kept.get("key") != key:
            kept.clear()
            kept.update(x=x, key=key, result=function(x, *args, **kwargs))
        return kept["result"]

    return call


loudness_moore_glasberg_time = last(loudness_moore_glasberg_time)

CALLS = {
    "loudness-zwicker": {
        "N": lambda x, fs, field: loudness_zwicker(x, fs, field=field, stationary=True).loudness,
        "N_t": lambda x, fs, field: loudness_zwicker(x, fs, field=field).loudness_vs_time,
    },
    "sharpness": {
        "S": lambda x, fs, field: sharpness_din(x, fs, field=field, method="din"),
    },
    "loudness-moore-glasberg": {
        "N": lambda x, fs, field: loudness_moore_glasberg(x, fs, field=field).loudness,
    },
    "loudness-moore-glasberg-time-varying": {
        "LTL_t": lambda x, fs, field: loudness_moore_glasberg_time(x, fs, field=field).long_term_loudness,
        "STL_t": lambda x, fs, field: loudness_moore_glasberg_time(x, fs, field=field).short_term_loudness,
    },
    "loudness-ecma-418-2": {
        "N": lambda x, fs, field: loudness_ecma(x, fs, field=field).loudness,
    },
    "roughness-ecma-418-2": {
        "R": lambda x, fs, field: roughness_ecma(x, fs, field=field).roughness,
    },
    "tonality-ecma-418-2": {
        "T": lambda x, fs, field: tonality_ecma(x, fs, field=field).tonality,
    },
    "fluctuation-strength-ecma-418-2": {
        "FS": lambda x, fs, field: fluctuation_strength_ecma(x, fs, field=field).fluctuation_strength,
    },
    "fluctuation-strength-osses": {
        "FS_t": lambda x, fs, field: fluctuation_strength(x, fs).time_dependent,
    },
    "psychoacoustic-annoyance": {
        "PA": lambda x, fs, field: psychoacoustic_annoyance_from_signal(x, fs, field=field).annoyance,
    },
    "tone-to-noise-prominence-ratio": {
        "TNR": lambda x, fs, field: ratio("TNR", tone_to_noise_ratio(x, fs)),
        "PR": lambda x, fs, field: ratio("PR", prominence_ratio(x, fs)),
    },
    "impulsiveness": {
        "P": lambda x, fs, field: impulses(impulsive_sound_adjustment(x, fs)),
    },
}


def ratio(name, tone):
    """The ratio of the tone that phonometry assesses, and the frequency of that tone (`name`_f)."""
    return {name: tone.ratio_db, f"{name}_f": tone.frequency}


def impulses(result):
    """The prominence and the adjustment of a sound. The prominence is not a number when no onset rises faster than
    10 dB/s: None then, and the adjustment is 0 dB."""
    return {"P": None if math.isnan(result.prominence) else result.prominence, "KI": result.adjustment}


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
    """A float, a list of floats, or several of them by the names of their quantities (None stays None). A single
    value that is not a finite number is an error."""
    if isinstance(value, dict):
        return {k: None if v is None else plain(v) for k, v in value.items()}
    a = np.asarray(value, dtype=float)
    if a.ndim == 0 and not np.isfinite(a):
        raise ValueError(f"the result is {float(a)}")
    return float(a) if a.ndim == 0 else [float(v) for v in a.ravel()]


def limit_memory():
    """Let a call that needs more memory than there is (the container's limit, else the machine's) fail with a
    MemoryError, which is recorded for its sample, instead of the system ending the whole run: tonality_ecma and
    loudness_ecma need more than 8 GB for a sound of 30 s."""
    limit = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    for path in ("memory.max", "memory/memory.limit_in_bytes"):  # control groups, version 2 and version 1
        try:
            with open(f"/sys/fs/cgroup/{path}", encoding="ascii") as f:
                limit = min(limit, int(f.read()))
        except (OSError, ValueError):
            pass  # not this version, or no limit
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def main(inputs, output):
    limit_memory()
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
                    result = plain(call(x, fs, sample.get("field", "free")))
                    values[metric].setdefault(sample["id"], {}).update(
                        result if isinstance(result, dict) else {quantity: result})
                except Exception as e:  # noqa: BLE001 - every failure is reported, not raised
                    errors[metric].setdefault(sample["id"], {})[quantity] = f"{type(e).__name__}: {e}"
    packages = {d.metadata["Name"]: d.version for d in metadata.distributions()}
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"runtime": f"Python {platform.python_version()}", "platform": platform.platform(),
                   "packages": packages, "values": values, "errors": errors}, f)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
