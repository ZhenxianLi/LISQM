"""Check the raw output of a runner and write its results to data/validation/results/<runner>.json.

This is the only step that writes to the repository, and it runs none of the project's code: it reads a JSON file,
accepts only what the settings ask for (known metrics, samples and quantities, finite numbers, short texts), and
derives the statistics that LISQM computes the same way for every implementation (N5, N50 and Nmax from a
loudness-time series, K and K5 from a tonality-time series). Anything else in the file is refused, so a runner cannot put more than numbers on the website.
The values of a metric are left out for the samples that are not run for it (`metrics` in samples.yaml), and the
values of samples that are not in the inputs (removed from samples.yaml since the run) are left out too.

The results name the commit of the harness that made them, so collect refuses to run while validation/ or
data/validation/ has changes that are not committed, apart from the files it writes itself. `compare` derives the
values in the same way and compares them with the published results, without writing anything.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import yaml

from . import DATA, ROOT
from . import runners
from .prepare import allowed_metrics, load_samples

MAX_SERIES = 200_000  # values in one time series
MAX_TEXT = 300  # characters of an error message or a package version
SAFE = re.compile(r"[^\w .,:;=+\-()\[\]/'\"<>%*!?#@]")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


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
        elif key == "K_t" and metric == "tonality-aures":
            # The frame-wise tonality: its mean over the whole signal (K) and the value exceeded 5 % of the time.
            series = np.asarray([_number(v) for v in value[:MAX_SERIES]], dtype=float)
            if series.size == 0:
                raise ValueError("no tonality frame (the signal may be shorter than a frame)")
            out["K"] = float(series.mean())
            out["K5"] = float(np.percentile(series, 95))
        else:
            out[key] = _number(value)
    return out


def results(runner_id: str, raw: dict, manifest: dict, allowed: dict[str, list[str] | None] | None = None) -> dict:
    """The `metrics` of a runner's results, from its raw output: per metric, the edition and the calls that
    runner.yaml names, and per sample the values (derived, six significant digits) and the error of a call that
    failed. Stops at anything the settings do not ask for. The values and errors of a metric are left out for the
    samples that are not run for it; `allowed` gives the metrics of each sample (by default from samples.yaml).
    Samples that are not in the manifest are left out: a run on an earlier, larger set of the same files gives the
    same values for the samples that remain."""
    spec = runners.load(runner_id)
    samples = {s["id"]: s for s in manifest["samples"]}
    wanted = {m["metric"]: {q["id"] for q in m["quantities"]} for m in settings()["metrics"]}
    if allowed is None:
        allowed = allowed_metrics(load_samples())

    def run_for(sample: str, metric: str) -> bool:
        return allowed.get(sample) is None or metric in allowed[sample]

    metrics: dict[str, dict] = {}
    for metric, by_sample in (raw.get("values") or {}).items():
        if metric not in wanted or metric not in spec["metrics"]:
            raise SystemExit(f"{runner_id}: metric {metric!r} is not in settings.yaml or runner.yaml")
        values: dict[str, dict] = {}
        errors: dict[str, str] = {}
        for sample, quantities in by_sample.items():
            if sample not in samples or not run_for(sample, metric):
                continue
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
            if sample in samples and run_for(sample, metric):
                if isinstance(message, dict):
                    message = "; ".join(f"{k}: {v}" for k, v in message.items())
                errors[sample] = _text(message)
        metrics[metric] = {
            "reference": spec["metrics"][metric]["reference"],
            "calls": {k: _text(v) for k, v in spec["metrics"][metric]["calls"].items()},
            "values": dict(sorted(values.items())),
            "errors": dict(sorted(errors.items())),
        }
    return metrics


def uncommitted(porcelain: str) -> list[str]:
    """The files of the harness and its data (validation/, data/validation/) that the output of `git status
    --porcelain -z` lists as changed, new or removed, apart from those that collect writes itself."""
    fields = porcelain.split("\0")
    paths: list[str] = []
    i = 0
    while i < len(fields):
        entry, i = fields[i], i + 1
        if len(entry) < 4:  # the empty field after the last NUL
            continue
        names = [entry[3:]]
        if ("R" in entry[:2] or "C" in entry[:2]) and i < len(fields):  # renamed or copied: then the old path
            names.append(fields[i])
            i += 1
        paths += [name for name in names if name.startswith(("validation/", "data/validation/"))
                  and not name.startswith("data/validation/results/") and name != "data/validation/inputs.json"]
    return paths


def harness_commit() -> str:
    """The commit of the harness that the results are made with (HEAD). Stops while validation/ or
    data/validation/ has changes that are not committed, as the results would then name a commit that did not make
    them. Outside a git checkout, an empty text."""
    try:
        status = subprocess.run(["git", "status", "--porcelain", "-z", "--untracked-files=all"], cwd=ROOT,
                                capture_output=True, encoding="utf-8", errors="replace", check=True).stdout
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""
    changed = uncommitted(status)
    if changed:
        raise SystemExit("collect: these files of the harness have changes that are not committed:\n"
                         + "".join(f"  {path}\n" for path in changed)
                         + "Commit them first: the results name the commit of the harness that made them.")
    return head


def run_date(raw: dict, raw_path: Path) -> str:
    """The day of the run (UTC): the `date` that the raw output gives (YYYY-MM-DD), else the day on which the raw
    file was last modified."""
    if "date" not in raw:
        return datetime.fromtimestamp(raw_path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%d")
    value = raw["date"]
    try:
        if not isinstance(value, str) or not DAY.fullmatch(value):
            raise ValueError
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise SystemExit(f"{raw_path}: the date {_text(value)[:40]!r} is not a day (YYYY-MM-DD)") from None


def collect(runner_id: str, raw_path: Path, manifest_path: Path, *, run_url: str = "") -> Path:
    harness = harness_commit()
    spec = runners.load(runner_id)
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    metrics = results(runner_id, raw, manifest)
    gone = {s for by_sample in (raw.get("values") or {}).values() for s in by_sample} - {
        s["id"] for s in manifest["samples"]}
    if gone:
        print(f"{runner_id}: left out {len(gone)} samples that are not in the inputs", file=sys.stderr)
    environment = {
        "runtime": _text(raw.get("runtime", "")),
        "platform": _text(raw.get("platform", "")),
        "packages": {_text(k): _text(v) for k, v in sorted((raw.get("packages") or {}).items())[:200]},
    }
    result = {
        "runner": runner_id,
        "project": spec["project"],
        "version": str(spec["version"]),
        "source": spec["source"],
        "environment_kind": spec["environment"]["kind"],
        "date": run_date(raw, raw_path),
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


# --- compare: a run against the published results, writing nothing ----------------------------------------------

def relative(a: float, b: float) -> float:
    """The difference of two values in proportion to the larger of them (0 when both are 0)."""
    scale = max(abs(a), abs(b))
    return abs(a - b) / scale if scale else 0.0


def differences(new: dict, old: dict) -> list[dict]:
    """The values of two results side by side (their `metrics`: those derived from a raw output, and the published
    ones), per metric and quantity: how many samples have a value in both, the largest relative difference and its
    sample, and the samples with a value in one of them only."""
    rows = []
    for metric in sorted(new.keys() | old.keys()):
        a, b = ((side.get(metric) or {}).get("values") or {} for side in (new, old))
        for quantity in sorted({q for values in (*a.values(), *b.values()) for q in values}):
            x = {sample: v[quantity] for sample, v in a.items() if quantity in v}
            y = {sample: v[quantity] for sample, v in b.items() if quantity in v}
            both = sorted(x.keys() & y.keys())
            largest, where = 0.0, ""
            for sample in both:
                difference = relative(x[sample], y[sample])
                if difference > largest:
                    largest, where = difference, sample
            rows.append({"metric": metric, "quantity": quantity, "compared": len(both), "largest": largest,
                         "sample": where, "only_new": sorted(x.keys() - y.keys()),
                         "only_old": sorted(y.keys() - x.keys())})
    return rows


def agree(rows: list[dict], tolerance: float) -> bool:
    """Whether every value agrees within the tolerance (a relative difference), and none is on one side only."""
    return all(r["largest"] <= tolerance and not r["only_new"] and not r["only_old"] for r in rows)


def _some(ids: list[str], shown: int = 10) -> str:
    return ", ".join(ids[:shown]) + (f" and {len(ids) - shown} more" if len(ids) > shown else "")


def compare(runner_id: str, raw_path: Path, manifest_path: Path, tolerance: float) -> tuple[str, bool]:
    """Derive a runner's values from its raw output as collect does, and compare them with its published results
    (data/validation/results/<runner>.json), writing nothing. Returns the report, and whether the values agree."""
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    path = DATA / "results" / f"{runner_id}.json"
    published = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    new = results(runner_id, raw, manifest)
    old = published.get("metrics") or {}
    rows = differences(new, old)
    lines = [f"{runner_id}: {raw_path} compared with {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}"]
    if not published:
        lines.append("  There are no published results.")
    elif published.get("inputs") != manifest["set_sha256"]:
        lines.append(f"  The results were computed from other inputs (set {str(published.get('inputs'))[:12]}) than "
                     f"these (set {manifest['set_sha256'][:12]}).")
    for metric in sorted(new.keys() & old.keys()):
        if (new[metric]["reference"], new[metric]["calls"]) != (old[metric].get("reference"), old[metric].get("calls")):
            lines.append(f"  {metric}: the edition or the calls in runner.yaml differ from those in the results.")
    width = max((len(r["metric"]) + 1 + len(r["quantity"]) for r in rows), default=0)
    for r in rows:
        line = f"  {(r['metric'] + ' ' + r['quantity']).ljust(width)}  {r['compared']} samples compared"
        if r["compared"]:
            line += f", largest relative difference {r['largest']:.2g}" + (f" ({r['sample']})" if r["sample"] else "")
        lines.append(line)
        for key, side in (("only_new", "the raw output"), ("only_old", "the published results")):
            if r[key]:
                lines.append(f"    {len(r[key])} only in {side}: {_some(r[key])}")
    problems = []
    if any(r["largest"] > tolerance for r in rows):
        problems.append(f"some values differ by more than {tolerance:g} (relative)")
    if any(r["only_new"] or r["only_old"] for r in rows):
        problems.append("some samples have values on one side only")
    summary = "; ".join(problems) or f"every value agrees within {tolerance:g} (relative)"
    lines.append(f"{runner_id}: {summary}.")
    return "\n".join(lines) + "\n", agree(rows, tolerance)
