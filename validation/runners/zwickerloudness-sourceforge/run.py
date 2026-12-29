"""LISQM runner for zwickerloudness: python -I run.py INPUTS OUTPUT (see validation/README.md).

Reads INPUTS/manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz), starts the project's two tools for
every sound, as listed in runner.yaml, and writes the raw values to OUTPUT as JSON.
"""

import json
import math
import platform
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

PROGRAM = Path(sys.executable).parent / "lisqm-zwickerloudness"
METRIC = "loudness-zwicker--din-45631-1991"
# The bands of the tools, as bandsplitter names them (its array FR).
BANDS = [25, 31, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150,
         4000, 5000, 6300, 8000, 10000, 12500]
FULL_SCALE = 32767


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


def write(path, x):
    """A stereo WAV file at 44.1 kHz with 16-bit samples, the same signal in both channels, with a header of 44 bytes,
    which bandsplitter counts on."""
    data = np.repeat(np.rint(x * FULL_SCALE).astype("<i2"), 2).tobytes()
    header = b"RIFF" + (36 + len(data)).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little")
    for value, size in ((1, 2), (2, 2), (44100, 4), (176400, 4), (4, 2), (16, 2)):
        header += value.to_bytes(size, "little")
    path.write_bytes(header + b"data" + len(data).to_bytes(4, "little") + data)


def tool(folder, answers, *arguments):
    """What one of the project's tools prints, with the answers to its questions."""
    done = subprocess.run([str(PROGRAM), *arguments], input="\n".join(answers) + "\n", capture_output=True, text=True,
                          errors="replace", cwd=folder)
    if done.returncode:
        raise RuntimeError(" ".join(done.stderr.split())[:300] or f"the program ended with status {done.returncode}")
    return done.stdout


def loudness(x, field):
    """The loudness of a signal in Pa at 48 kHz: the runtime that the program names, and N in sone."""
    x = resample_poly(x, 147, 160)
    largest = float(np.max(np.abs(x))) or 20e-6 * math.sqrt(2)  # silence: full scale is a tone of 0 dB
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        write(folder / "sound.wav", x / largest)
        level = 20 * math.log10(largest / math.sqrt(2) / 20e-6)
        (folder / "speaker.csv").write_text("FREQ;SPL\n" + "".join(f"{f};{level:.6f}\n" for f in BANDS))
        # The voltage at which the levels of the loudspeaker hold, and that of the sound: the same.
        tool(folder, ["1", "1"], "bandsplitter", "sound.wav", "speaker.csv")
        levels = (folder / "sound.csv").read_text().split()
        if len(levels) != 1 + len(BANDS):
            raise RuntimeError(f"bandsplitter wrote {len(levels) - 1} levels, not {len(BANDS)}")
        text = tool(folder, ["D" if field == "diffuse" else "F"], "zwicker", "sound.csv")
    result = json.loads(text.splitlines()[-1])
    printed = re.search(r"Loudness  N : (\S+) Sones", text)
    if not printed or printed.group(1) != f"{result['N']:.2f}":
        raise RuntimeError("the loudness that zwicker printed is not that of its variable N")
    return result["runtime"], result["N"]


def main(inputs, output):
    with open(f"{inputs}/manifest.json", encoding="utf-8") as f:
        manifest = json.load(f)
    values, errors, runtimes = {}, {}, set()
    for sample in manifest["samples"]:
        if "metrics" in sample and METRIC not in sample["metrics"]:
            continue  # the manifest limits the metrics that this sample is run for
        try:
            runtime, value = loudness(read(f"{inputs}/{sample['file']}"), sample.get("field", "free"))
            runtimes.add(runtime)
            values[sample["id"]] = {"N": value}
        except Exception as e:  # noqa: BLE001 - every failure is reported, not raised
            errors[sample["id"]] = {"N": f"{type(e).__name__}: {e}"}
    # The packages of this adapter are not the project's, so they are not recorded as such.
    with open(output, "w", encoding="utf-8") as f:
        json.dump({"runtime": ", ".join(sorted(runtimes)), "platform": platform.platform(), "packages": {},
                   "values": {METRIC: values}, "errors": {METRIC: errors}}, f)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
