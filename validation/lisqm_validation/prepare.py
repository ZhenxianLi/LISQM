"""Turn the samples of data/validation/samples.yaml into the inputs that every runner receives.

For each sample: make the synthetic signal, or download the file (checked against its SHA-256), take the named
channel, scale it to pascals with its calibration, resample it to 48 kHz, and write it as a 32-bit float WAV file.
A manifest (manifest.json) lists the files with their SHA-256, so that every result names the exact inputs it was
computed from. Downloaded files are only read as audio, never executed.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import shutil
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import scipy
import yaml
from scipy.io import wavfile
from scipy.signal import resample_poly

from . import CACHE, DATA, FS
from .signals import P_REF, make

USER_AGENT = "LISQM-validation (+https://github.com/ZhenxianLi/LISQM)"


def load_samples() -> dict:
    with open(DATA / "samples.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _download(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=600) as response, open(tmp, "wb") as out:
        shutil.copyfileobj(response, out, 1 << 20)
    tmp.replace(target)


def _cached(url: str, digest: str, cache: Path) -> bytes:
    """The bytes at url, from the cache when present; refuses anything whose SHA-256 differs."""
    path = cache / "downloads" / digest
    if not path.exists():
        _download(url, path)
    data = path.read_bytes()
    if sha256(data) != digest:
        path.unlink()
        raise RuntimeError(f"{url}: SHA-256 differs from the one recorded in samples.yaml")
    return data


def fetch(sample: dict, cache: Path) -> bytes:
    """The original file of a sample that is not synthetic, checked against its SHA-256."""
    f = sample["file"]
    if "archive" in f:
        archive = _cached(f["archive"], f["archive_sha256"], cache)
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            data = z.read(f["member"])
    else:
        data = _cached(f["url"], f["sha256"], cache)
    if sha256(data) != f["sha256"]:
        raise RuntimeError(f"{sample['id']}: SHA-256 of {f.get('member') or f['url']} differs from samples.yaml")
    return data


def to_pascal(sample: dict, data: bytes) -> tuple[np.ndarray, int]:
    """Read a WAV file, take the sample's channel (1 = first, the left one of a binaural pair) and scale it to Pa.
    Integer PCM is divided by 2**(bits - 1), so that full scale is 1, then multiplied by `pa_per_full_scale`."""
    fs, x = wavfile.read(io.BytesIO(data))
    if x.ndim > 1:
        x = x[:, sample.get("channel", 1) - 1]
    if np.issubdtype(x.dtype, np.integer):
        if x.dtype == np.uint8:
            x = (x.astype(np.float64) - 128) / 128
        else:
            x = x.astype(np.float64) / float(2 ** (8 * x.dtype.itemsize - 1))
    else:
        x = x.astype(np.float64)
    return x * float(sample["calibration"]["pa_per_full_scale"]), int(fs)


def to_48k(x: np.ndarray, fs: int) -> np.ndarray:
    if fs == FS:
        return x
    g = math.gcd(FS, fs)
    return resample_poly(x, FS // g, fs // g)


def prepare(out: Path, cache: Path = CACHE, only: list[str] | None = None) -> dict:
    """Write every input and the manifest into out; return the manifest."""
    spec = load_samples()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    entries = []
    for sample in spec["samples"]:
        if only and sample["id"] not in only:
            continue
        if "make" in sample:
            x = make(sample["make"], FS)
        else:
            x, fs = to_pascal(sample, fetch(sample, cache))
            x = to_48k(x, fs)
        path = out / f"{sample['id']}.wav"
        wavfile.write(path, FS, x.astype(np.float32))
        rms = float(np.sqrt(np.mean(x**2)))
        entries.append({
            "id": sample["id"],
            "file": path.name,
            "sha256": sha256(path.read_bytes()),
            "fs": FS,
            "duration": round(len(x) / FS, 6),
            "level": round(20 * math.log10(rms / P_REF), 2) if rms > 0 else None,
        })
    manifest = {
        "prepared": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fs": FS,
        "format": "32-bit float WAV, one channel, sound pressure in Pa",
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "samples": entries,
    }
    manifest["set_sha256"] = sha256("".join(e["sha256"] for e in entries).encode())
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return manifest
