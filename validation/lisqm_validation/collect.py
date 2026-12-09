"""Check the raw output of a runner and write its results to data/validation/results/<runner>.json.

This is the only step that writes to the repository, and it runs none of the project's code: it reads a JSON file,
accepts only what the settings ask for (known metrics, samples and quantities, finite numbers, short texts), and
derives the statistics that LISQM computes the same way for every implementation (N5, N50 and Nmax from a
loudness-time series). Anything else in the file is refused, so a runner cannot put more than numbers on the website.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import yaml

from . import DATA, ROOT
from . import runners

MAX_SERIES = 200_000  # values in one time series
MAX_TEXT = 300  # characters of an error message or a package version
SAFE = re.compile(r"[^\w .,:;=+\-()\[\]/'\"<>%*!?#@]")


def settings() -> dict:
    with open(DATA / "settings.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _text(value: object) -> str:
    """A short, plain text: control characters and anything unusual removed."""
    return SAFE.sub(" ", str(value))[:MAX_TEXT].strip()


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"not a finite number: {str(value)[:40]!r}")
    return float(value)


def _round(x: float, digits: int = 6) -> float:
    """Six significant digits: more than any implementation agrees with another, and stable in the diff."""
    return 0.0 if x == 0 else round(x, digits - 1 - int(math.floor(math.log10(abs(x)))))


def derive(metric: str, raw: dict, sample: dict | None = None) -> dict[str, float]:
    """The reported quantities of one sample from the raw values of a runner. `sample` is the sample's entry in
    the manifest: the seconds it skips at the start and at the end (silent edges) are left out of the percentiles
    (N5, N50), as the reference values of ISO 532-1 Annex B leave them out. The series is taken to span the whole
    input evenly."""
    out: dict[str, float] = {}
    for key, value in raw.items():
        if key == "N_t" and metric == "loudness-zwicker":
            series = np.asarray([_number(v) for v in value[:MAX_SERIES]], dtype=float)
            if series.size == 0:
                raise ValueError("empty loudness-time series")
            start, end = (sample or {}).get("skip", [0, 0])
            duration = (sample or {}).get("duration") or 0
            kept = series
            if (start or end) and duration > 0:
                per_second = series.size / duration
                kept = series[int(round(start * per_second)):series.size - int(round(end * per_second))]
                if kept.size == 0:
                    raise ValueError("no loudness values outside the skipped edges")
            out["N5"] = float(np.percentile(kept, 95))
            out["N50"] = float(np.percentile(kept, 50))
            out["Nmax"] = float(series.max())
        else:
            out[key] = _number(value)
    return out


def collect(runner_id: str, raw_path: Path, manifest_path: Path, *, run_url: str = "") -> Path:
    spec = runners.load(runner_id)
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    samples = {s["id"]: s for s in manifest["samples"]}
    wanted = {m["metric"]: {q["id"] for q in m["quantities"]} for m in settings()["metrics"]}

    metrics: dict[str, dict] = {}
    for metric, by_sample in (raw.get("values") or {}).items():
        if metric not in wanted or metric not in spec["metrics"]:
            raise SystemExit(f"{runner_id}: metric {metric!r} is not in settings.yaml or runner.yaml")
        values: dict[str, dict] = {}
        errors: dict[str, str] = {}
        for sample, quantities in by_sample.items():
            if sample not in samples:
                raise SystemExit(f"{runner_id}: unknown sample {sample!r}")
            try:
                derived = derive(metric, quantities, samples[sample])
            except (ValueError, TypeError) as e:
                errors[sample] = _text(e)
                continue
            unknown = set(derived) - wanted[metric]
            if unknown:
                raise SystemExit(f"{runner_id}: {metric} has quantities not in settings.yaml: {sorted(unknown)}")
            values[sample] = {k: _round(v) for k, v in sorted(derived.items())}
        for sample, message in ((raw.get("errors") or {}).get(metric) or {}).items():
            if sample in samples:
                if isinstance(message, dict):
                    message = "; ".join(f"{k}: {v}" for k, v in message.items())
                errors[sample] = _text(message)
        metrics[metric] = {
            "reference": spec["metrics"][metric]["reference"],
            "calls": {k: _text(v) for k, v in spec["metrics"][metric]["calls"].items()},
            "values": dict(sorted(values.items())),
            "errors": dict(sorted(errors.items())),
        }

    environment = {
        "runtime": _text(raw.get("runtime", "")),
        "platform": _text(raw.get("platform", "")),
        "packages": {_text(k): _text(v) for k, v in sorted((raw.get("packages") or {}).items())[:200]},
    }
    try:
        harness = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                                 check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        harness = ""
    result = {
        "runner": runner_id,
        "project": spec["project"],
        "version": str(spec["version"]),
        "source": spec["source"],
        "environment_kind": spec["environment"]["kind"],
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "inputs": manifest["set_sha256"],
        "harness": harness,
        "run": run_url or (f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/"
                           f"{os.environ['GITHUB_RUN_ID']}" if os.environ.get("GITHUB_RUN_ID") else ""),
        "environment": environment,
        "metrics": metrics,
    }
    out = DATA / "results" / f"{runner_id}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    write_inputs(manifest)
    return out


def write_inputs(manifest: dict) -> Path:
    """data/validation/inputs.json: the prepared inputs that the results were computed from (their checksums,
    durations and levels), so that anyone who prepares them again can check that they have the same files."""
    inputs = {
        "set_sha256": manifest["set_sha256"],
        "fs": manifest["fs"],
        "format": manifest["format"],
        "made_with": {k: manifest[k] for k in ("numpy", "scipy") if k in manifest},
        "samples": [{**{k: s[k] for k in ("id", "sha256", "duration", "level")},
                     **({"field": s["field"]} if s.get("field", "free") != "free" else {}),
                     **({"skip": s["skip"]} if s.get("skip", [0, 0]) != [0, 0] else {})}
                    for s in manifest["samples"]],
    }
    out = DATA / "inputs.json"
    out.write_text(json.dumps(inputs, indent=1) + "\n", encoding="utf-8")
    return out
