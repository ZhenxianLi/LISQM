"""Turn the samples of data/validation/samples.yaml into the inputs that every runner receives.

For each sample: read LISQM's own signal from validation/sounds/, or download the file (checked against its
SHA-256), take the named channel, scale it to pascals with its calibration, resample it to 48 kHz, and write it as a
32-bit float WAV file. A manifest (manifest.json) lists the files with their SHA-256, the sound field of each sample,
the seconds left out of its percentiles at its edges and the metrics it is run for (the ids of their entries in
settings.yaml), so that every result names the exact inputs it was computed from. Downloaded files are only read as
audio, never executed.

`write_sounds` makes LISQM's own signals from their parameters (signals.py) and writes them to validation/sounds/,
where they are kept in the repository; `check_sounds` tells whether the kept files are still what the parameters
make.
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

from . import CACHE, DATA, FS, ROOT
from . import settings
from .signals import P_REF, make

USER_AGENT = "LISQM-validation (+https://github.com/ZhenxianLi/LISQM)"
SOUNDS = ROOT / "validation" / "sounds"
TOLERANCE = 1e-6  # Pa: how far a kept signal may be from what its parameters make (float32 rounding)


def load_samples() -> dict:
    with open(DATA / "samples.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def allowed_metrics(spec: dict) -> dict[str, list[str] | None]:
    """The entries of settings.yaml that each sample of samples.yaml may be used for: the sample's own `metrics`,
    else those of its source, else every entry (None). The test signals of ISO 532-1, for example, may be used for
    the loudness of that standard only."""
    sources = {s["id"]: s for s in spec.get("sources", [])}
    allowed = {}
    for sample in spec["samples"]:
        metrics = sample.get("metrics")
        if metrics is None:
            metrics = sources.get(sample.get("source"), {}).get("metrics")
        if metrics is not None and not (isinstance(metrics, list) and metrics
                                        and all(isinstance(m, str) for m in metrics)):
            raise SystemExit(f"samples.yaml: the metrics of {sample['id']} (or of its source) are not a list of ids")
        allowed[sample["id"]] = metrics
    return allowed


def allowed_blocks(spec: dict, run: dict | None = None) -> dict[str, list[str]]:
    """The entries of settings.yaml that each sample of samples.yaml is run for, by their ids: those that it may be
    used for (`allowed_metrics`), without those whose `samples` leave it out."""
    entries = settings.blocks(run)
    metrics = allowed_metrics(spec)
    return {s["id"]: [block for block, m in entries.items()
                      if (metrics[s["id"]] is None or block in metrics[s["id"]]) and settings.covers(m, s)]
            for s in spec["samples"]}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def set_sha256(entries: list[dict]) -> str:
    """The checksum that names a set of inputs (the entries of a manifest): of their files, and of what else a runner
    is told about them that changes its values, the sound field and the skipped edges where they are not the
    default. `metrics` is not part of it: it only leaves values out, and collect leaves out the same ones."""
    return sha256("".join(
        e["sha256"] + ("" if e["field"] == "free" else ":" + e["field"]) + ("" if e["skip"] == [0, 0] else f":{e['skip']}")
        for e in entries).encode())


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


_ARCHIVES: dict[str, zipfile.ZipFile] = {}


def fetch(sample: dict, cache: Path) -> bytes:
    """The original file of a sample that is not synthetic, checked against its SHA-256."""
    f = sample["file"]
    if "archive" in f:
        if f["archive_sha256"] not in _ARCHIVES:  # read once, however many samples it holds
            _ARCHIVES[f["archive_sha256"]] = zipfile.ZipFile(io.BytesIO(_cached(f["archive"], f["archive_sha256"], cache)))
        data = _ARCHIVES[f["archive_sha256"]].read(f["member"])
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


def sound_path(sample: dict) -> Path:
    return SOUNDS / f"{sample['id']}.wav"


def write_sounds() -> list[Path]:
    """Make LISQM's own signals from their parameters and write them to validation/sounds/ (32-bit float, Pa)."""
    SOUNDS.mkdir(parents=True, exist_ok=True)
    written = []
    wanted = set()
    for sample in load_samples()["samples"]:
        if "make" in sample:
            path = sound_path(sample)
            wanted.add(path.name)
            wavfile.write(path, FS, make(sample["make"], FS).astype(np.float32))
            written.append(path)
    for path in SOUNDS.glob("*.wav"):
        if path.name not in wanted:
            path.unlink()
    return written


def check_sounds() -> list[str]:
    """The problems of the kept signals: missing, or no longer what their parameters make."""
    problems = []
    wanted = set()
    for sample in load_samples()["samples"]:
        if "make" not in sample:
            continue
        path = sound_path(sample)
        wanted.add(path.name)
        if not path.exists():
            problems.append(f"{path.name} is missing: run `python validation/run.py sounds`")
            continue
        fs, kept = wavfile.read(path)
        x = make(sample["make"], FS)
        if fs != FS or kept.dtype != np.float32 or kept.shape != x.shape or np.max(np.abs(kept - x), initial=0) > TOLERANCE:
            problems.append(f"{path.name} is not what its parameters make: run `python validation/run.py sounds`")
    problems += [f"{p.name} belongs to no sample" for p in SOUNDS.glob("*.wav") if p.name not in wanted]
    return problems


def prepare(out: Path, cache: Path = CACHE, only: list[str] | None = None) -> dict:
    """Write every input and the manifest into out; return the manifest."""
    spec = load_samples()
    allowed = allowed_blocks(spec)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    entries = []
    for sample in spec["samples"]:
        if only and sample["id"] not in only:
            continue
        if "make" in sample:
            fs, x = wavfile.read(sound_path(sample))
            x = x.astype(np.float64)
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
            "field": sample.get("field", "free"),
            "skip": sample.get("skip", [0, 0]),
            "metrics": allowed[sample["id"]],  # the entries of settings.yaml that the sample is run for
        })
    manifest = {
        "prepared": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fs": FS,
        "format": "32-bit float WAV, one channel, sound pressure in Pa",
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "samples": entries,
    }
    manifest["set_sha256"] = set_sha256(entries)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return manifest
