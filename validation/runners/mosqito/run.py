"""LISQM runner for MoSQITo: python -I run.py INPUTS OUTPUT (see validation/README.md).

Reads INPUTS/manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz), calls MoSQITo as listed in
runner.yaml (for the sound field the manifest names), and writes the raw values to OUTPUT as JSON. The blocks of
LATER (runner.yaml, `later`) are run only for the samples whose `metrics` in the manifest name them.
"""

import json
import multiprocessing
import os
import platform
import resource
import sys
from importlib import metadata

import numpy as np

from mosqito import (loudness_ecma, loudness_zwst, loudness_zwtv, pr_ecma_st, roughness_dw, roughness_ecma,
                     sharpness_din_st, tnr_ecma_st)

CALLS = {
    "loudness-zwicker": {
        "N": lambda x, fs, field: loudness_zwst(x, fs, field_type=field)[0],
        "N_t": lambda x, fs, field: loudness_zwtv(x, fs, field_type=field)[0],
    },
    "sharpness": {
        "S": lambda x, fs, field: sharpness_din_st(x, fs, weighting="din", field_type=field),
    },
    "roughness-daniel-weber": {
        "R_t": lambda x, fs, field: roughness_dw(x, fs)[0],
    },
    "loudness-ecma-418-2--ecma-418-2-ed2": {
        "N": lambda x, fs, field: loudness_ecma(x, fs)[0],
    },
    "roughness-ecma-418-2--ecma-418-2-ed2": {
        "R": lambda x, fs, field: roughness_ecma(x, fs)[0],
    },
}


def largest(values):
    """The largest of the values that MoSQITo returns for the tones it finds."""
    if len(values) == 0:
        raise ValueError("no tone found")
    return max(values)


LATER = {
    "tone-to-noise-prominence-ratio": {
        "TNR": lambda x, fs, field: largest(tnr_ecma_st(x, fs)[1]),
        "PR": lambda x, fs, field: largest(pr_ecma_st(x, fs)[1]),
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


def limit_memory():
    """Let a call that needs more memory than there is (the container's limit, else the machine's) fail with a
    MemoryError, which is recorded for its sample, instead of the system ending the whole run: roughness_ecma needs
    8 GB for a sound of 19 s, and more for a longer one."""
    limit = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    for path in ("memory.max", "memory/memory.limit_in_bytes"):  # control groups, version 2 and version 1
        try:
            with open(f"/sys/fs/cgroup/{path}", encoding="ascii") as f:
                limit = min(limit, int(f.read()))
        except (OSError, ValueError):
            pass  # not this version, or no limit
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def alone(call, x, fs, field):
    """Make a call in a process of its own, a copy of this one: ("value", what it returned) or ("error", why there
    is none). A call that ends for lack of memory leaves memory behind in its process, and the calls after it would
    then fail where they need not (in a run in December 2026, a sound of 15 s after two longer ones). So every call
    starts from the same state, and one that the system ends takes no other with it."""
    receive, send = multiprocessing.Pipe(duplex=False)
    sys.stdout.flush()
    sys.stderr.flush()
    pid = os.fork()
    if pid == 0:
        status = 1
        try:
            receive.close()
            try:
                result = ("value", plain(call(x, fs, field)))
            except Exception as e:  # noqa: BLE001 - every failure is reported, not raised
                result = ("error", f"{type(e).__name__}: {e}")
            send.send(result)
            status = 0
        finally:
            os._exit(status)  # the copy ends here, without the clean-up of the process that it was copied from
    send.close()
    try:
        result = receive.recv()
    except EOFError:
        result = None
    receive.close()
    _, status = os.waitpid(pid, 0)
    if result is None:
        by = f" (ended by signal {os.WTERMSIG(status)})" if os.WIFSIGNALED(status) else ""
        result = ("error", f"the call ended without a result{by}")
    return result


def main(inputs, output):
    limit_memory()
    with open(f"{inputs}/manifest.json", encoding="utf-8") as f:
        manifest = json.load(f)
    values = {m: {} for m in CALLS}
    errors = {m: {} for m in CALLS}
    for sample in manifest["samples"]:
        fs, x = read(f"{inputs}/{sample['file']}")
        for metric, calls in {**CALLS, **LATER}.items():
            if metric in LATER and metric not in sample.get("metrics", []):
                continue  # a block of the second step, run only where the manifest names it
            if "metrics" in sample and metric not in sample["metrics"]:
                continue  # the manifest limits the metrics that this sample is run for
            values.setdefault(metric, {})
            errors.setdefault(metric, {})
            for quantity, call in calls.items():
                # In a process of its own, each call also has its own copy of the signal: the ECMA-418-2 functions
                # fade in the first 5 ms of the array they are given in place, which would change the input of the
                # calls after them.
                kind, result = alone(call, x, fs, sample.get("field", "free"))
                (values if kind == "value" else errors)[metric].setdefault(sample["id"], {})[quantity] = result
    packages = {d.metadata["Name"]: d.version for d in metadata.distributions()}
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"runtime": f"Python {platform.python_version()}", "platform": platform.platform(),
                   "packages": packages, "values": values, "errors": errors}, f)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
