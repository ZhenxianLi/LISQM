"""LISQM runner for NumpyLibforPsychoAcoustic: python -I run.py SOURCE INPUTS OUTPUT (see validation/README.md).

SOURCE is a checkout of the repository at the commit named in runner.yaml; Models/model.py is imported from it. Reads
INPUTS/manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz), calls the project as listed in
runner.yaml, and writes the raw values to OUTPUT as JSON.
"""

import json
import multiprocessing
import os
import platform
import resource
import sys
import tempfile
from importlib import metadata
from pathlib import Path

import numpy as np

STATIONARY = "loudness-moore-glasberg--moore-1997"
TIME_VARYING = "loudness-moore-glasberg-time-varying--glasberg-moore-2002"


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
    return fs, samples


def stationary(model, x, fs, field):
    return {"N": 2 * float(model(free=field == "free").moore1997(x, fs=fs).Loudness.monauralLoudness)}


def time_varying(model, x, fs, field):
    result = model(free=field == "free").glasberg2002(x, fs=fs)
    return {"LTL_t": [float(v) for v in result.LTL], "STL_t": [float(v) for v in result.STL]}


CALLS = {STATIONARY: (stationary, ["N"]), TIME_VARYING: (time_varying, ["LTL_t", "STL_t"])}


def limit_memory():
    """Let a call that needs more memory than there is (the container's limit, else the machine's) fail with a
    MemoryError, which is recorded for its sample, instead of the system ending the whole run."""
    limit = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    for path in ("memory.max", "memory/memory.limit_in_bytes"):  # control groups, version 2 and version 1
        try:
            with open(f"/sys/fs/cgroup/{path}", encoding="ascii") as f:
                limit = min(limit, int(f.read()))
        except (OSError, ValueError):
            pass  # not this version, or no limit
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def alone(call, *args):
    """Make a call in a process of its own, a copy of this one: ("value", what it returned) or ("error", why there is
    none). So a call that ends for lack of memory leaves none of it behind for the calls after it, and one that the
    system ends takes no other with it."""
    receive, send = multiprocessing.Pipe(duplex=False)
    sys.stdout.flush()
    sys.stderr.flush()
    pid = os.fork()
    if pid == 0:
        status = 1
        try:
            receive.close()
            try:
                result = ("value", call(*args))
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


def main(source, inputs, output):
    limit_memory()
    with open(f"{inputs}/manifest.json", encoding="utf-8") as f:
        manifest = json.load(f)
    values = {m: {} for m in CALLS}
    errors = {m: {} for m in CALLS}
    with tempfile.TemporaryDirectory() as work:
        # The code reads data/Glasberg2002.json from the working folder, and writes gfg.txt to it.
        os.symlink(f"{source}/data", f"{work}/data")
        back = os.getcwd()
        os.chdir(work)
        os.environ["MPLCONFIGDIR"] = work  # matplotlib, which the module imports, wants a folder that it can write to
        sys.path.insert(0, source)
        from Models.model import model
        for sample in manifest["samples"]:
            fs, x = read(f"{inputs}/{sample['file']}")
            for metric, (call, quantities) in CALLS.items():
                if "metrics" in sample and metric not in sample["metrics"]:
                    continue  # the manifest limits the metrics that this sample is run for
                kind, result = alone(call, model, x, fs, sample.get("field", "free"))
                if kind == "value":
                    values[metric][sample["id"]] = result
                else:
                    errors[metric][sample["id"]] = {q: result for q in quantities}
        os.chdir(back)
    packages = {d.metadata["Name"]: d.version for d in metadata.distributions()}
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"runtime": f"Python {platform.python_version()}", "platform": platform.platform(),
                   "packages": packages, "values": values, "errors": errors}, f)


if __name__ == "__main__":
    main(*(str(Path(p).resolve()) for p in sys.argv[1:4]))
