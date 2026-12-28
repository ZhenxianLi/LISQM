"""Check the raw output of a runner and write its results to data/validation/results/<runner>.json.

This is the only step that writes to the repository, and it runs none of the project's code: it reads a JSON file,
accepts only what the settings ask for (known metrics, samples and quantities, finite numbers, short texts), and
derives the statistics that LISQM computes the same way for every implementation, as settings.yaml says for each
quantity (`from`: N5, N50 and Nmax from a loudness-time series, K and K5 from a tonality-time series, R from a
roughness-time series ...). Anything else in the file is refused, so a runner cannot put more than numbers on the
website. The values of a metric are left out for the samples that are not run for it (`metrics` in samples.yaml,
`samples` in settings.yaml), and the values of samples that are not in the inputs (removed from samples.yaml since
the run) are left out too.

A metric that is run in more than one edition has one entry per edition in settings.yaml, each with an `id` of its
own: the raw output, runner.yaml and the results name the entry by that id (by the metric's id where the entry has
none).

A raw output says what made it (`made`, written by the harness): collect and compare first check that it was made by
the runner as it is now and from the input files of the manifest, so that no number is published under the name of
another version or of other inputs.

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
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import yaml

from . import DATA, ROOT
from . import runners
from .prepare import allowed_blocks, load_samples
from .settings import blocks
from .settings import load as settings  # noqa: F401 - also used by the tests

MAX_SERIES = 200_000  # values in one time series
MAX_TEXT = 300  # characters of an error message or a package version
SAFE = re.compile(r"[^\w .,:;=+\-()\[\]/'\"<>%*^!?#@]")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def _text(value: object) -> str:
    """A short, plain text: control characters and anything unusual removed."""
    return SAFE.sub(" ", str(value))[:MAX_TEXT].strip()


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"not a finite number: {str(value)[:40]!r}")
    return float(value)


def _number_or_none(value: object) -> float | None:
    """The value of a quantity with `none` in settings.yaml: None says that the implementation found nothing to
    measure in the sound (no tone, no impulse), which is a result and not an error."""
    return None if value is None else _number(value)


def _round(x: float | None, digits: int = 6) -> float | None:
    """Six significant digits: more than any implementation agrees with another, and stable in the diff."""
    if x is None:
        return None
    return 0.0 if x == 0 else round(x, digits - 1 - int(math.floor(math.log10(abs(x)))))


def _series(value: object) -> np.ndarray:
    """The values of a time series. A number stands for a series of one value (a signal of one frame): MATLAB and
    GNU Octave do not tell the two apart, and an adapter in their language writes a number."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = [value]
    if not isinstance(value, list):
        raise ValueError("a time series must be a list of numbers")
    if len(value) > MAX_SERIES:  # cut, it would give the statistics of its start only
        raise ValueError(f"a time series of more than {MAX_SERIES:,} values")
    return np.asarray([_number(v) for v in value], dtype=float)


def _statistic(series: np.ndarray, rule: dict, sample: dict | None) -> float:
    """One statistic of a time series, as the quantity's `from` says: `statistic` mean, max or percentile (with
    `percentile`, NumPy's linear interpolation). With `skip_edges`, the seconds that the sample skips at its start
    and at its end (silent edges) are left out first; the series is taken to span the whole input evenly."""
    if series.size == 0:
        raise ValueError(f"empty time series {rule['series']} (the signal may be shorter than a frame)")
    kept = series
    if rule.get("skip_edges"):
        start, end = (sample or {}).get("skip", [0, 0])
        duration = (sample or {}).get("duration") or 0
        if (start or end) and duration > 0:
            per_second = series.size / duration
            kept = series[int(round(start * per_second)):series.size - int(round(end * per_second))]
            if kept.size == 0:
                raise ValueError(f"no value of {rule['series']} outside the skipped edges")
    kind = rule.get("statistic", "mean")
    if kind == "mean":
        return float(kept.mean())
    if kind == "max":
        return float(kept.max())
    if kind == "percentile":
        return float(np.percentile(kept, float(rule["percentile"])))
    raise ValueError(f"unknown statistic {kind!r}")


def reported(block: dict) -> set[str]:
    """What the results of an entry of settings.yaml may hold for a sample: its quantities, and the frequency of the
    tone that a quantity is the value of (its `frequency`)."""
    return {q["id"] for q in block["quantities"]} | {q["frequency"] for q in block["quantities"] if q.get("frequency")}


def derive(block: dict | str, raw: dict, sample: dict | None = None,
           problems: dict[str, str] | None = None) -> dict[str, float | None]:
    """The reported quantities of one sample from the raw values of a runner, for one entry of settings.yaml (or
    its id). A quantity with `from` is computed by LISQM from the time series that it names, the same way for every
    implementation; `sample` is the sample's entry in the manifest (its skipped edges and its duration, for the
    statistics that leave the edges out, as the reference values of ISO 532-1 Annex B leave them out). A quantity
    that the raw values give directly is taken as it is; where they give both, the series counts. The value of a
    quantity with `none` may be None: nothing found. Keys that the entry does not name are returned as they are, for
    the caller to refuse. A value that is not a finite number, or a series that gives no statistic, raises a
    ValueError; with `problems`, its message is put there under the id of each quantity that it concerns, and the
    other quantities are returned."""
    if isinstance(block, str):
        block = blocks()[block]
    rules = {q["id"]: q["from"] for q in block["quantities"] if q.get("from")}
    names = {rule["series"] for rule in rules.values()}
    may_be_none = {q["id"] for q in block["quantities"] if q.get("none")}
    out: dict[str, float | None] = {}

    def keep(quantity: str, compute: Callable[..., float | None], *given: object) -> None:
        # The last one counts: the series, where the raw values give the quantity directly too.
        out.pop(quantity, None)
        if problems is not None:
            problems.pop(quantity, None)
        try:
            out[quantity] = compute(*given)
        except (ValueError, TypeError, OverflowError) as e:
            if problems is None:
                raise
            problems[quantity] = str(e)

    for key, value in raw.items():
        if key not in names:
            keep(key, _number_or_none if key in may_be_none else _number, value)
    for name in sorted(names & set(raw)):
        try:
            series, refused = _series(raw[name]), None
        except (ValueError, OverflowError) as e:
            if problems is None:
                raise
            series, refused = None, str(e)
        for quantity, rule in rules.items():
            if rule["series"] != name:
                continue
            if refused is None:
                keep(quantity, _statistic, series, rule, sample)
            else:
                out.pop(quantity, None)
                problems[quantity] = refused
    return out


def origin_problems(spec: dict, raw: dict, manifest: dict) -> list[str]:
    """Why a raw output must not be read as one of this runner (runner.yaml and its folder as they are now) on these
    inputs, from what the harness recorded in it (`made`); empty when it may. Samples that are no longer in the
    manifest are not checked, as their values are left out."""
    made = runners.made_of(raw)
    if made is None:
        return ["it does not say what made it (`made`): run the runner again"]
    problems = []
    current = runners.runner_record(spec)
    for key in runners.differing(made["runner"], current):
        both = f" ({_text(made['runner'].get(key))[:60]}, now {current[key]})" if key == "version" else ""
        problems.append(f"it was made with another {key} of the runner{both}" if key != "files" else
                        "it was made with other files in the runner's folder (the adapter, the locked packages)")
    for part in ("values", "errors"):
        by_metric = raw.get(part) or {}
        if not isinstance(by_metric, dict) or not all(isinstance(x or {}, dict) for x in by_metric.values()):
            return [*problems, f"its {part} are not listed per metric and sample"]
    given = {s for part in ("values", "errors") for by_sample in (raw.get(part) or {}).values()
             for s in by_sample or {}}
    changed = sorted(s["id"] for s in manifest["samples"]
                     if s["id"] in given and made["samples"].get(s["id"]) != s["sha256"])
    if changed:
        problems.append(f"these samples were computed from other input files: {runners.some(changed)}")
    return problems


def _with_problems(message: str, problems: dict[str, str]) -> str:
    """The error text of a sample: the adapter's own, then the quantities that could not be derived. The adapter's is
    shortened where both do not fit."""
    if not problems:
        return _text(message)
    added = _text("; ".join(f"{quantity}: {why}" for quantity, why in sorted(problems.items())))
    own = _text(message)[:max(0, MAX_TEXT - len(added) - 2)].strip()
    return f"{own}; {added}" if own else added


def results(runner_id: str, raw: dict, manifest: dict, allowed: dict[str, list[str]] | None = None) -> dict:
    """The `metrics` of a runner's results, from its raw output: per metric, the edition and the calls that
    runner.yaml names, and per sample the values (derived, six significant digits) and the errors: of the calls that
    failed, and of the quantities that could not be derived from what the calls gave. Stops at anything the settings
    do not ask for. The values and errors of a metric are left out for the samples that are not run for it; `allowed`
    gives the entries of settings.yaml that each sample is run for (by default those that `allowed_blocks` finds).
    Samples that are not in the manifest are left out: a run on an earlier, larger set of the same files gives the
    same values for the samples that remain. A metric without a value or an error for any sample was not run, and
    is left out."""
    spec = runners.load(runner_id)
    samples = {s["id"]: s for s in manifest["samples"]}
    entries = blocks()
    wanted = {block: reported(m) for block, m in entries.items()}
    if allowed is None:
        allowed = allowed_blocks(load_samples())

    def run_for(sample: str, block: str) -> bool:
        return sample not in allowed or block in allowed[sample]

    metrics: dict[str, dict] = {}
    given, failed = raw.get("values") or {}, raw.get("errors") or {}
    for metric in dict.fromkeys([*given, *failed]):  # one that only failed has no values
        if metric not in wanted or metric not in spec["metrics"]:
            raise SystemExit(f"{runner_id}: metric {metric!r} is not in settings.yaml or runner.yaml")
        if spec["metrics"][metric]["reference"] != entries[metric]["reference"]:
            raise SystemExit(f"{runner_id}: {metric} is run against {entries[metric]['reference']}, but runner.yaml "
                             f"names {spec['metrics'][metric]['reference']}")
        values: dict[str, dict] = {}
        errors: dict[str, str] = {}
        refused: dict[str, dict[str, str]] = {}  # per sample, the quantities that could not be derived
        for sample, quantities in (given.get(metric) or {}).items():
            if sample not in samples or not run_for(sample, metric):
                continue
            problems: dict[str, str] = {}
            try:
                derived = derive(entries[metric], quantities, samples[sample], problems)
            except (ValueError, TypeError, KeyError, AttributeError) as e:  # not an object of quantities
                errors[sample] = _text(e)
                continue
            unknown = (set(derived) | set(problems)) - wanted[metric]
            if unknown:
                raise SystemExit(f"{runner_id}: {metric} has quantities not in settings.yaml: {sorted(unknown)}")
            if derived:
                values[sample] = {k: _round(v) for k, v in sorted(derived.items())}
            if problems:
                errors[sample] = _with_problems("", problems)
                refused[sample] = problems
        for sample, message in (failed.get(metric) or {}).items():
            if sample in samples and run_for(sample, metric):
                if isinstance(message, dict):
                    message = "; ".join(f"{k}: {v}" for k, v in message.items())
                errors[sample] = _with_problems(message, refused.get(sample, {}))
        if not values and not errors:
            continue  # not run: the raw output of a run of some metrics only (--blocks) names the others, empty
        metrics[metric] = {
            "reference": spec["metrics"][metric]["reference"],
            # LISQM's own text, in full: no part of what the project's code returned
            "calls": {k: " ".join(str(v).split()) for k, v in spec["metrics"][metric]["calls"].items()},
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


def _read(runner_id: str, raw_path: Path) -> dict:
    try:
        return runners.read_raw(raw_path)
    except runners.OutputError as e:
        raise SystemExit(f"{runner_id}: {e}") from None


def collect(runner_id: str, raw_path: Path, manifest_path: Path, *, run_url: str = "") -> Path:
    """Check a raw output and write the results. Both files are made in memory first, and written only when every
    check has passed: an output that is refused leaves the results as they were."""
    spec = runners.load(runner_id)
    raw = _read(runner_id, raw_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    problems = origin_problems(spec, raw, manifest)
    if problems:
        raise SystemExit(f"{runner_id}: {raw_path} is not collected:\n" + "\n".join(f"  {p}" for p in problems))
    harness = harness_commit()
    metrics = results(runner_id, raw, manifest)
    inputs = inputs_text(manifest)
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
    runners.write_file(out, json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    runners.write_file(DATA / "inputs.json", inputs)
    return out


def inputs_text(manifest: dict) -> str:
    """The text of data/validation/inputs.json: the prepared inputs that the results were computed from (their
    checksums, durations and levels), so that anyone who prepares them again can check that they have the same files."""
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
    return json.dumps(inputs, indent=1) + "\n"


# --- compare: a run against the published results, writing nothing ----------------------------------------------

def relative(a: float, b: float, least: float = 0.0) -> float:
    """The difference of two values in proportion to the larger of them (0 when both are 0), or to `least` where
    both are smaller."""
    scale = max(abs(a), abs(b), least)
    return abs(a - b) / scale if scale else 0.0


def differences(new: dict, old: dict) -> list[dict]:
    """The values of two results side by side (their `metrics`: those derived from a raw output, and the published
    ones), per metric and quantity: how many samples have a value in both, the largest relative difference and its
    sample, and the samples with a value in one of them only. The difference of two levels in dB, which may be close
    to 0 dB, is taken in proportion to 1 dB at least. A sample in which nothing was found (None) has no value."""
    entries = blocks()
    rows = []
    for metric in sorted(new.keys() | old.keys()):
        a, b = ((side.get(metric) or {}).get("values") or {} for side in (new, old))
        levels = {q["id"] for q in entries.get(metric, {}).get("quantities", []) if q.get("level")}
        for quantity in sorted({q for values in (*a.values(), *b.values()) for q in values}):
            x = {sample: v[quantity] for sample, v in a.items() if v.get(quantity) is not None}
            y = {sample: v[quantity] for sample, v in b.items() if v.get(quantity) is not None}
            both = sorted(x.keys() & y.keys())
            largest, where = 0.0, ""
            for sample in both:
                difference = relative(x[sample], y[sample], 1.0 if quantity in levels else 0.0)
                if difference > largest:
                    largest, where = difference, sample
            rows.append({"metric": metric, "quantity": quantity, "compared": len(both), "largest": largest,
                         "sample": where, "only_new": sorted(x.keys() - y.keys()),
                         "only_old": sorted(y.keys() - x.keys())})
    return rows


def agree(rows: list[dict], tolerance: float) -> bool:
    """Whether every value agrees within the tolerance (a relative difference), and none is on one side only."""
    return all(r["largest"] <= tolerance and not r["only_new"] and not r["only_old"] for r in rows)


def compare(runner_id: str, raw_path: Path, manifest_path: Path, tolerance: float) -> tuple[str, bool]:
    """Derive a runner's values from its raw output as collect does, and compare them with its published results
    (data/validation/results/<runner>.json), writing nothing. Returns the report, and whether the values agree. A raw
    output that was made by another state of the runner or from other input files is not compared: the report says
    why, and the values do not agree."""
    raw = _read(runner_id, raw_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    problems = origin_problems(runners.load(runner_id), raw, manifest)
    if problems:
        return f"{runner_id}: {raw_path} is not compared:\n" + "".join(f"  {p}\n" for p in problems), False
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
                lines.append(f"    {len(r[key])} only in {side}: {runners.some(r[key])}")
    problems = []
    if any(r["largest"] > tolerance for r in rows):
        problems.append(f"some values differ by more than {tolerance:g} (relative)")
    if any(r["only_new"] or r["only_old"] for r in rows):
        problems.append("some samples have values on one side only")
    summary = "; ".join(problems) or f"every value agrees within {tolerance:g} (relative)"
    lines.append(f"{runner_id}: {summary}.")
    return "\n".join(lines) + "\n", agree(rows, tolerance)
