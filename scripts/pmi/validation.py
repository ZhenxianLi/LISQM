"""LISQM's own runs (data/validation/): the shared test set, the settings and the results of each runner, and the
comparison of the values that the website shows. Pure Python: the build never needs the harness or the projects.

The results are written by validation/run.py (collect); see validation/README.md. Here they are read, checked
against the list data, and compared: for each sample every value against the median of all the implementations
that returned one, and every two implementations sample by sample (their difference in per cent of the mean of
the two values, so that a pair has one difference, whichever way round). Each comparison is summed up by its
typical difference (the median over the samples), its largest difference (with the sample, and how many samples
have a difference of that size) and the number of samples on which the difference is marked. A value that is not 0
against a median of 0 has no difference in per cent: it is kept as an infinite one, marked by its difference in
the unit alone. Values published with some samples (data/validation/published.yaml: a standard's reference values,
the definitions of units, values calculated from the parameters of a synthetic signal, values computed by a
dataset's authors) are compared apart: they are not part of the median.

A level (a quantity in dB, or another number on a logarithmic scale: `level: true` in settings.yaml) is compared by
its difference in its own unit, not in per cent. A quantity with `none` ("no tone") can have no value as a result:
null in the results, left out of the median and of the pairs, and counted.

A metric is run against one edition or against several: each entry of settings.yaml (`metrics`) is one metric in
one edition, named by its `id` (the metric's id where it gives none), and compared by itself. Here such an entry is
called a block: index.runs holds one comparison per block that has results.
"""

from __future__ import annotations

import json
import math
import re
import statistics
from pathlib import Path
from typing import Any

import yaml

# Differences (in per cent) that the tables mark: from the first, and more strongly from the second, when the two
# values also differ by at least the matching amount in the unit of the quantity (FLOORS: 0.01 and 0.1 sone, acum
# or t.u.), so that a difference between very small values, or one that rounding of the output makes, is not
# marked.
MARKS = (1.0, 5.0)
FLOORS = (0.01, 0.1)
# The same for levels, whose differences are in dB.
DB_MARKS = (0.1, 1.0)

# The kinds of sources of the samples (samples.yaml): what licence and download checks apply to their files.
KINDS = {"synthetic": "LISQM's synthetic signals", "standard": "Test signals of a standard",
         "recording": "Recordings and other sound files"}


def categories(samples_file: dict) -> dict[str, dict]:
    """The categories of samples.yaml by id, in order, each with its class (`_class`) and its place (`_order`)."""
    out = {}
    for k in samples_file.get("classes") or []:
        for c in k.get("categories") or []:
            out[c.get("id")] = {**c, "_class": k, "_order": len(out)}
    return out


def block_id(spec: dict) -> str:
    """The id of an entry of settings.yaml: its own, or that of its metric."""
    return spec.get("id") or spec.get("metric")


def diff_unit(q: dict) -> str:
    """The unit of the differences of a quantity: per cent or, for a level, the unit of the quantity itself."""
    return q.get("unit", "") if q.get("level") else "%"


def covers(spec: dict, s: dict) -> bool:
    """Whether an entry of settings.yaml is run on a sample: its `samples` limit it to some (`only`) or leave some
    out (`leave_out`), by category or by id."""
    rule = spec.get("samples") or {}
    names = {s.get("id"), s.get("category")}
    if rule.get("only"):
        return bool(names & set(rule["only"]))
    return not names & set(rule.get("leave_out") or [])


def _yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def load(root: Path) -> dict:
    """The raw validation data, or an empty dict when the repository has none."""
    folder = root / "data" / "validation"
    if not (folder / "samples.yaml").exists():
        return {}
    results = []
    for path in sorted((folder / "results").glob("*.json")):
        r = json.loads(path.read_text(encoding="utf-8"))
        r["_file"] = path.name
        results.append(r)
    inputs = folder / "inputs.json"
    published = folder / "published.yaml"
    return {"samples": _yaml(folder / "samples.yaml") or {}, "settings": _yaml(folder / "settings.yaml") or {},
            "inputs": json.loads(inputs.read_text(encoding="utf-8")) if inputs.exists() else {},
            "published": (_yaml(published) or {}) if published.exists() else {},
            "results": results}


def check(index) -> list[str]:
    """Problems in data/validation/: unknown ids, results for samples or quantities that the settings do not
    have, values that are not numbers."""
    v = index.validation
    if not v:
        return []
    problems: list[str] = []
    add = problems.append
    sources = {g.get("id") for g in v["samples"].get("sources") or []}
    for g in v["samples"].get("sources") or []:
        if g.get("kind", "recording") not in KINDS:
            add(f"data/validation/samples.yaml: source {g.get('id')}: kind must be one of {', '.join(KINDS)}")
        if not (g.get("name") and g.get("short") and g.get("text")):
            add(f"data/validation/samples.yaml: source {g.get('id')}: give name, short and text")
    cats = categories(v["samples"])
    ids = [c.get("id") for k in v["samples"].get("classes") or [] for c in k.get("categories") or []]
    for k in v["samples"].get("classes") or []:
        if not (k.get("id") and k.get("name") and k.get("categories")):
            add(f"data/validation/samples.yaml: class {k.get('id')}: give id, name and categories")
        for c in k.get("categories") or []:
            if not (c.get("id") and c.get("name")):
                add(f"data/validation/samples.yaml: class {k.get('id')}: a category needs an id and a name")
    for c in {c for c in ids if ids.count(c) > 1}:
        add(f"data/validation/samples.yaml: category {c} is given twice")
    if len(v["samples"].get("classes") or []) > 4:
        add("data/validation/samples.yaml: the charts mark at most 4 classes")
    samples = {}
    for s in v["samples"].get("samples") or []:
        where = f"data/validation/samples.yaml: {s.get('id')}"
        if s.get("id") in samples:
            add(f"{where}: duplicate id")
        samples[s.get("id")] = s
        if s.get("source") not in sources:
            add(f"{where}: unknown source {s.get('source')!r}")
        if s.get("category") not in cats:
            add(f"{where}: unknown category {s.get('category')!r}")
        if not s.get("title"):
            add(f"{where}: missing title")
        if ("make" in s) == ("file" in s):
            add(f"{where}: give either make (a synthetic signal) or file (a downloaded one)")
        if "file" in s:
            for field in ("licence", "credit", "calibration"):
                if not s.get(field):
                    add(f"{where}: missing {field}")
            if not (s.get("calibration") or {}).get("pa_per_full_scale"):
                add(f"{where}: calibration needs pa_per_full_scale")
            if not (s.get("file") or {}).get("sha256"):
                add(f"{where}: file needs its sha256")
        if s.get("field", "free") not in ("free", "diffuse"):
            add(f"{where}: field must be free or diffuse")
        skip = s.get("skip", [0, 0])
        if not (isinstance(skip, list) and len(skip) == 2 and all(isinstance(x, (int, float)) and x >= 0 for x in skip)):
            add(f"{where}: skip must be [seconds at the start, seconds at the end]")
        for same in s.get("same_as") or []:
            if same.get("reference") not in index.ref:
                add(f"{where}: same_as names an unknown reference {same.get('reference')!r}")
            if not same.get("text"):
                add(f"{where}: same_as needs a text")
    quantities: dict[str, set[str]] = {}
    frequencies: dict[str, set[str]] = {}  # keys of the results that hold the frequency of a quantity's tone
    absent: dict[str, set[str]] = {}  # quantities that can have no value as a result ("no tone")
    blocks: dict[str, dict] = {}
    editions: set[tuple[str, str]] = set()
    for m in v["settings"].get("metrics") or []:
        bid = block_id(m)
        where = f"data/validation/settings.yaml: {bid}"
        if m.get("metric") not in index.metric:
            add(f"{where}: unknown metric")
            continue
        if m.get("reference") not in (index.metric[m["metric"]].get("references") or []):
            add(f"{where}: reference {m.get('reference')!r} is not listed under the metric")
        if bid in blocks:
            add(f"{where}: this id is given twice (a metric that is run in several editions needs an id for each "
                "but one)")
        if bid != m["metric"] and bid in index.metric:
            add(f"{where}: the id of an entry cannot be the id of another metric")
        if (m["metric"], m.get("reference")) in editions:
            add(f"{where}: {m['metric']} is run against {m.get('reference')} twice")
        editions.add((m["metric"], m.get("reference")))
        blocks[bid] = m
        quantities[bid] = {q.get("id") for q in m.get("quantities") or []}
        for q in m.get("quantities") or []:
            rule = q.get("from")
            if rule is None:
                continue
            if not (isinstance(rule, dict) and isinstance(rule.get("series"), str)
                    and rule.get("statistic", "mean") in ("mean", "max", "percentile")):
                add(f"{where} {q.get('id')}: from needs a series and a statistic (mean, max or percentile)")
            elif rule.get("statistic") == "percentile" and not isinstance(rule.get("percentile"), (int, float)):
                add(f"{where} {q.get('id')}: a percentile statistic needs its percentile")
        for q in m.get("quantities") or []:
            for field, kind, what in (("level", bool, "true or false"), ("none", str, "a text (no tone)"),
                                      ("frequency", str, "the key of the frequency in the results")):
                if field in q and not (isinstance(q[field], kind) and (kind is bool or q[field].strip())):
                    add(f"{where} {q.get('id')}: {field} must be {what}")
            if isinstance(q.get("none"), str) and not re.fullmatch(r"no [a-z]+", q["none"]):
                add(f"{where} {q.get('id')}: none must be \"no\" and what is not found (no tone)")
        if len({bool(q.get("level")) for q in m.get("quantities") or []}) > 1:
            add(f"{where}: either all of its quantities are levels or none is, as a page compares them in one way")
        frequencies[bid] = {q["frequency"] for q in m.get("quantities") or [] if q.get("frequency")}
        absent[bid] = {q.get("id") for q in m.get("quantities") or [] if q.get("none")}
        rule = m.get("samples")
        if rule is not None:
            names = rule.get("only") or rule.get("leave_out") if isinstance(rule, dict) else None
            if not (isinstance(names, list) and names and ("only" in rule) != ("leave_out" in rule)
                    and isinstance(rule.get("text"), str) and rule["text"].strip()):
                add(f"{where}: samples needs either only or leave_out, a list, and a text that says why")
            else:
                for x in names:
                    if x not in cats and x not in samples:
                        add(f"{where}: samples names {x!r}, which is neither a category nor a sample")
    run_metrics = {m["metric"] for m in blocks.values()}
    # Which metrics a source or a sample is run for (all when not given), sounds outside the range of a method,
    # categories of sounds that are not stationary, and quantities computed by a stationary method.
    limited = [(f"data/validation/samples.yaml: source {g.get('id')}", g) for g in v["samples"].get("sources") or []]
    limited += [(f"data/validation/samples.yaml: {s.get('id')}", s) for s in samples.values()]
    for where, x in limited:
        if "metrics" in x:
            ms = x["metrics"]
            if not (isinstance(ms, list) and ms):
                add(f"{where}: metrics must be a list of ids of entries of settings.yaml (leave it out for all)")
            else:
                for mid in ms:
                    if mid not in blocks:
                        add(f"{where}: metrics names {mid!r}, which settings.yaml does not run")
    for s in samples.values():
        if "outside" in s and not (isinstance(s["outside"], str) and s["outside"].strip()):
            add(f"data/validation/samples.yaml: {s.get('id')}: outside must say which range the sample lies outside")
        if "outside_of" in s:
            of = s["outside_of"]
            if "outside" not in s or not (isinstance(of, list) and of):
                add(f"data/validation/samples.yaml: {s.get('id')}: outside_of is a list of metric ids, beside outside")
            else:
                for mid in of:
                    if mid not in run_metrics:
                        add(f"data/validation/samples.yaml: {s.get('id')}: outside_of names {mid!r}, which "
                            "settings.yaml does not run")
    for k in v["samples"].get("classes") or []:
        for c in k.get("categories") or []:
            if not isinstance(c.get("stationary", True), bool):
                add(f"data/validation/samples.yaml: category {c.get('id')}: stationary must be true or false")
    for m in v["settings"].get("metrics") or []:
        for q in m.get("quantities") or []:
            if not isinstance(q.get("stationary", False), bool):
                add(f"data/validation/settings.yaml: {block_id(m)} {q.get('id')}: stationary must be true or false")
        if not all(isinstance(t, str) and t.strip() for t in m.get("differences") or []):
            add(f"data/validation/settings.yaml: {block_id(m)}: each of the differences is a text")
    # Why listed implementations are not run: a text, and what it holds for.
    for n, e in enumerate(v["settings"].get("not_run") or [], 1):
        where = f"data/validation/settings.yaml: not_run, entry {n}"
        if not (isinstance(e, dict) and isinstance(e.get("text"), str) and e["text"].strip()):
            add(f"{where}: an entry needs a text")
            continue
        for key, known in (("projects", index.project), ("metrics", index.metric), ("references", index.ref)):
            for x in e.get(key) or []:
                if x not in known:
                    add(f"{where}: {key} names {x!r}, which the list does not have")
        if not (isinstance(e.get("short"), str) and e["short"].strip()):
            add(f"{where}: an entry needs the reason in short (short)")
        if not isinstance(e.get("missing", False), bool):
            add(f"{where}: missing must be true or false")
        if unknown := set(e) - {"text", "short", "missing", "projects", "metrics", "references", "via"}:
            add(f"{where}: unknown field {', '.join(sorted(unknown))}")
    for same in (s.get("same_as") or [] for s in samples.values()):
        for x in same:
            if x.get("sample") and x["sample"] not in samples:
                add(f"data/validation/samples.yaml: same_as names an unknown sample {x['sample']!r}")
    published = v.get("published") or {}
    sources = {}
    for src in published.get("sources") or []:
        where = f"data/validation/published.yaml: {src.get('id')}"
        sources[src.get("id")] = src
        if src.get("kind") not in ("standard", "definition", "calculated", "dataset"):
            add(f"{where}: kind must be standard, definition, calculated or dataset")
        if src.get("reference") and src["reference"] not in index.ref:
            add(f"{where}: unknown reference {src['reference']!r}")
        if not src.get("name") or not src.get("text"):
            add(f"{where}: a source needs a name and a text")
    seen_values = set()
    for x in published.get("values") or []:
        where = f"data/validation/published.yaml: {x.get('sample')} {x.get('quantity')}"
        if x.get("sample") not in samples:
            add(f"{where}: unknown sample")
        if x.get("source") not in sources:
            add(f"{where}: unknown source {x.get('source')!r}")
        if x.get("quantity") not in quantities.get(x.get("metric"), set()):
            add(f"{where}: {x.get('metric')} {x.get('quantity')} is not in settings.yaml")
        key = (x.get("sample"), x.get("metric"), x.get("quantity"))
        if key in seen_values:
            add(f"{where}: given twice")
        seen_values.add(key)
        numbers = [x.get(k) for k in ("value", "low", "high") if k in x]
        if any(isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) for n in numbers):
            add(f"{where}: value, low and high must be numbers")
        elif ("low" in x) != ("high" in x) or ("low" in x and not x["low"] <= x["value"] <= x["high"]):
            add(f"{where}: give low and high together, around the value")
    runners = set()
    for r in v["results"]:
        where = f"data/validation/results/{r['_file']}"
        if r.get("runner") in runners:
            add(f"{where}: runner {r.get('runner')!r} appears twice")
        runners.add(r.get("runner"))
        if r.get("project") not in index.project:
            add(f"{where}: unknown project {r.get('project')!r}")
            continue
        for mid, res in (r.get("metrics") or {}).items():
            if mid not in quantities:
                add(f"{where}: metric {mid!r} is not in settings.yaml")
                continue
            if res.get("reference") != blocks[mid].get("reference"):
                add(f"{where}: {mid} is run against {blocks[mid].get('reference')}, not {res.get('reference')}")
            rows = [i for i in index.project[r["project"]].get("implements") or []
                    if i["metric"] == blocks[mid]["metric"] and i["reference"] == res.get("reference")]
            if not rows:
                add(f"{where}: {r['project']} has no row for {blocks[mid]['metric']} ({res.get('reference')}) in "
                    "its project file")
            for sample, values in (res.get("values") or {}).items():
                if sample not in samples:
                    add(f"{where}: {mid}: unknown sample {sample!r}")
                elif not covers(blocks[mid], samples[sample]):
                    add(f"{where}: {mid} is not run on {sample} (its samples in settings.yaml)")
                for q, x in values.items():
                    if q not in quantities[mid] | frequencies[mid]:
                        add(f"{where}: {mid}: quantity {q!r} is not in settings.yaml")
                    elif x is None and q in absent[mid]:
                        continue  # nothing was found: a result
                    elif isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
                        add(f"{where}: {mid}: {sample} {q} is not a number")
    return problems


def called_rows(rows: list[dict], calls: dict[str, str]) -> list[dict]:
    """The rows of a project that a run covers, of all its rows for the metric and edition: where there are several
    (stationary and time-varying loudness), those with a function that the run calls, or the first if none has."""
    if len(rows) < 2:
        return rows
    words = {w for call in calls.values() for w in re.findall(r"\w+", call)}
    return [i for i in rows if words & {f.split(".")[-1] for f in i.get("functions") or []}] or rows[:1]


def lineage(index, pid: str, mid: str, seen: frozenset = frozenset()) -> list[str]:
    """Listed projects whose code for this metric the project's code was ported or adapted from, through ports of
    ports (the rows' `derived_from`, else the project's `based_on`), nearest first."""
    out: list[str] = []
    for i in index.project[pid]["_impls"]:
        if i["metric"] != mid:
            continue
        for c in i["_derived_ids"]:
            if c in index.project and c not in seen and c not in out and c != pid:
                out.append(c)
                out += [a for a in lineage(index, c, mid, seen | {pid, c}) if a not in out]
    return out


def relation(index, a: str, b: str, mid: str) -> tuple[str, dict | None] | None:
    """How the code of project a for a metric is related to that of project b: ("source", None) when a was ported
    from b, ("port", None) when b was ported from a, ("shared", c) when both come from c; None when independent."""
    la, lb = lineage(index, a, mid), lineage(index, b, mid)
    if b in la:
        return ("source", None)
    if a in lb:
        return ("port", None)
    shared = [c for c in la if c in lb]
    return ("shared", index.project[shared[0]]) if shared else None


def percent(value: float, reference: float) -> float:
    """The difference of a value from a reference in per cent of the reference: 0 for equal values (also for two
    zeros), infinite, with the sign of the difference, for another value than 0 against a reference of 0."""
    if value == reference:
        return 0.0
    if not reference:
        return math.copysign(math.inf, value - reference)
    return 100.0 * (value - reference) / reference


def pair_percent(a: float, b: float) -> float:
    """The difference of b from a in per cent of their mean: the same size, with the other sign, either way round.
    0 for equal values, infinite where the mean is 0 and the values differ."""
    if a == b:
        return 0.0
    mean = (a + b) / 2
    if not mean:
        return math.copysign(math.inf, b - a)
    return 100.0 * (b - a) / mean


def difference(value: float, reference: float, unit: str = "%") -> float:
    """The difference of a value from a reference (the median, a published value): in per cent of the reference or,
    for a level, in its unit."""
    return percent(value, reference) if unit == "%" else value - reference


def pair_difference(a: float, b: float, unit: str = "%") -> float:
    """The difference of b from a: in per cent of their mean or, for a level, in its unit."""
    return pair_percent(a, b) if unit == "%" else b - a


def level(d: float | None, gap: float | None = None, unit: str = "%") -> int:
    """How strongly a difference is marked: 0, 1 or 2. In per cent from MARKS[0] and FLOORS[0] in the unit, and from
    MARKS[1] and FLOORS[1]; `gap` is the difference in the unit of the quantity, None does not limit. An infinite
    difference (from a median of 0) is marked by the floors alone. For a level from DB_MARKS[0] and DB_MARKS[1],
    compared to 9 decimals, without the noise of binary fractions (32.6 − 32.5)."""
    if d is None:
        return 0
    if unit != "%":
        size = round(abs(d), 9)
        return 2 if size >= DB_MARKS[1] else 1 if size >= DB_MARKS[0] else 0
    g = float("inf") if gap is None else abs(gap)
    return 2 if abs(d) >= MARKS[1] and g >= FLOORS[1] else 1 if abs(d) >= MARKS[0] and g >= FLOORS[0] else 0


def summed(found: list[tuple[float, float, str]], unit: str = "%") -> dict | None:
    """A comparison over the samples, from (difference, difference in the unit, sample id) for each, in the order of
    the page's samples; the difference is in per cent or, for a level, the same as that in the unit (`unit`). It
    gives the typical difference (the median), the largest (signed, with its difference in the unit and its sample),
    how many samples were compared, on how many the difference is marked (`marked`) or marked strongly (`strong`),
    and on how many it is infinite (`zero`: from a median of 0). The largest leaves out the infinite differences, and
    those from 1 % between values too close in the unit to be marked (0 and 0.0005 sone are 200 % apart), unless
    there are no others; `max`, `gap` and `worst` are None when there is none. Sizes are compared rounded to 9
    decimals, without the noise of binary fractions: of several samples with the largest size the one whose values
    lie farthest apart in the unit is taken, else the first; `ties` says how many there are (1 when it is alone, 0
    when there is none) and `both` whether they lie on both sides. `typical` is None when the median is not a finite
    number."""
    if not found:
        return None
    typical = statistics.median(d for d, _, _ in found)
    finite = [x for x in found if math.isfinite(x[0])]
    if unit == "%":
        finite = [x for x in finite if abs(x[0]) < MARKS[0] or level(x[0], x[1])] or finite
    size = max((round(abs(d), 9) for d, _, _ in finite), default=None)
    top = [x for x in finite if round(abs(x[0]), 9) == size]
    largest, gap, worst = max(top, key=lambda x: abs(x[1]), default=(None, None, None))
    levels = [level(d, g, unit) for d, g, _ in found]
    return {"unit": unit, "n": len(found), "typical": typical if math.isfinite(typical) else None, "max": largest,
            "gap": gap, "worst": worst, "ties": len(top),
            "both": any(d > 0 for d, _, _ in top) and any(d < 0 for d, _, _ in top),
            "marked": sum(x >= 1 for x in levels),
            "strong": sum(x >= 2 for x in levels), "zero": sum(math.isinf(d) for d, _, _ in found)}


def turned(x: dict) -> dict:
    """The summary of a pair the other way round: the same differences with the other sign, the same counts and
    the same sample (a largest difference that occurs on both sides does so either way round)."""
    return {**x, **{k: None if x[k] is None else -x[k] for k in ("typical", "max", "gap")},
            **({"only": x["only"][::-1]} if "only" in x else {})}


def allowed(s: dict, spec: dict) -> bool:
    """Whether a sample is run for an entry of settings.yaml: a sample's `metrics`, else its source's, limit the
    entries (the test signals of a standard, which its licence allows for the purposes of that standard only, not for
    another edition or method), and the entry's `samples` limit the samples."""
    limit = s.get("metrics") or (s.get("_source") or {}).get("metrics")
    return (not limit or block_id(spec) in limit) and covers(spec, s)


def outside(s: dict, r: dict) -> str:
    """Why a sample lies outside the range of the method of a comparison (empty when it does not): what the sample
    says, for the metrics it says it for (all when it names none)."""
    return s["_outside"] if not s["_outside_of"] or r["metric"]["id"] in s["_outside_of"] else ""


def enrich(index) -> None:
    """Derived fields: index.runs (by block: the id of an entry of settings.yaml), and on each project its runs
    (p['_runs']) and on each row the run of its code (impl['_run'])."""
    index.runs = {}
    for p in index.projects:
        p["_runs"] = []
        for i in p["_impls"]:
            i["_run"] = None
    v = index.validation
    if not v:
        return
    # The samples by what they are: in the order of their categories, within a category as samples.yaml gives them.
    cats = categories(v["samples"])
    unknown = {"id": "", "name": "", "_class": {"id": "", "name": ""}, "_order": len(cats)}
    samples = sorted(v["samples"].get("samples") or [], key=lambda s: cats.get(s.get("category"), unknown)["_order"])
    origins = {g["id"]: g for g in v["samples"].get("sources") or []}
    sources = {src["id"]: src for src in (v.get("published") or {}).get("sources") or []}
    inputs = {s["id"]: s for s in (v["inputs"] or {}).get("samples") or []}
    for s in samples:
        s["_source"] = origins.get(s.get("source"), {"id": "", "name": "", "short": "", "text": ""})
        s["_category"] = cats.get(s.get("category"), unknown)
        s["_input"] = inputs.get(s["id"], {})
        # Outside the range of the methods (a tone beyond their bands), or not a stationary sound, which the
        # stationary methods are not meant for: shown with the values, which are compared all the same.
        s["_outside"] = s.get("outside", "")
        s["_outside_of"] = set(s.get("outside_of") or [])
        s["_stationary"] = s["_category"].get("stationary", True)
    # Results computed from another set of inputs than the current one are not compared (they are listed apart).
    current = (v["inputs"] or {}).get("set_sha256")
    v["stale"] = [r for r in v["results"] if current and r.get("inputs") != current]
    for spec in v["settings"].get("metrics") or []:
        m = index.metric[spec["metric"]]
        bid = block_id(spec)
        runs = []
        for r in v["results"]:
            if r in v["stale"]:
                continue
            res = (r.get("metrics") or {}).get(bid)
            if not res:
                continue
            p = index.project[r["project"]]
            rows = called_rows([i for i in p["_impls"] if i["metric"] == m["id"]
                                and i["reference"] == res["reference"]], res.get("calls") or {})
            # Only the samples that are run for this metric (the results may hold others from earlier runs).
            ok = {s["id"] for s in samples if allowed(s, spec)}
            runs.append({"result": r, "project": p, "row": rows[0] if rows else None, "rows": rows, "block": bid,
                         "values": {k: x for k, x in (res.get("values") or {}).items() if k in ok},
                         "errors": {k: x for k, x in (res.get("errors") or {}).items() if k in ok},
                         "calls": res.get("calls") or {}})
        if not runs:
            continue
        # The order of the metric's implementations (by group, the bold projects first).
        order = {id(i): n for n, i in enumerate(m["_impls"])}
        runs.sort(key=lambda run: (order.get(id(run["row"]), 1_000), run["project"]["name"].lower()))
        ids = [run["result"]["runner"] for run in runs]
        used = [s for s in samples if allowed(s, spec)
                and any(s["id"] in run["values"] or s["id"] in run["errors"] for run in runs)]
        quantities = spec.get("quantities") or []
        table: dict[str, dict[str, dict[str, float]]] = {}
        median: dict[str, dict[str, float]] = {}
        diff: dict[str, dict[str, dict[str, float]]] = {}
        gap: dict[str, dict[str, dict[str, float]]] = {}
        # Who found nothing ("no tone"), and the frequency of the tone that a value belongs to, in Hz.
        absent: dict[str, dict[str, list[str]]] = {}
        frequency: dict[str, dict[str, dict[str, float]]] = {}
        for q in quantities:
            qid, unit = q["id"], diff_unit(q)
            table[qid], median[qid], diff[qid], gap[qid], absent[qid], frequency[qid] = {}, {}, {}, {}, {}, {}
            for s in used:
                values = {run["result"]["runner"]: run["values"][s["id"]][qid] for run in runs
                          if qid in run["values"].get(s["id"], {})}
                nothing = [k for k, x in values.items() if x is None]
                if nothing:
                    absent[qid][s["id"]] = nothing
                    values = {k: x for k, x in values.items() if x is not None}
                found = {run["result"]["runner"]: f for run in runs
                         if (f := run["values"].get(s["id"], {}).get(q.get("frequency"))) is not None}
                if found:
                    frequency[qid][s["id"]] = found
                if not values:
                    continue
                table[qid][s["id"]] = values
                if len(values) < 2:
                    continue  # a median needs two values: a single one would be compared with itself
                med = statistics.median(values.values())
                median[qid][s["id"]] = med
                diff[qid][s["id"]] = {k: difference(x, med, unit) for k, x in values.items()}
                gap[qid][s["id"]] = {k: x - med for k, x in values.items()}
        # Every two implementations, sample by sample: pairs[q][(a, b)] sums up the difference of b from a (in per
        # cent of their mean, or in dB) over the samples that both returned a value for; (b, a) holds the same, signs
        # turned. `only`: on how many samples only a, and only b, found something, where the other found nothing.
        pairs: dict[str, dict[tuple[str, str], dict]] = {}
        # The spread of each sample: its largest value against its smallest, as the same pair difference.
        spread: dict[str, dict | None] = {}
        for q in quantities:
            qid, unit = q["id"], diff_unit(q)
            pairs[qid] = {}
            for n, a in enumerate(ids):
                for b in ids[n + 1:]:
                    found = [(pair_difference(values[a], values[b], unit), values[b] - values[a], sid)
                             for sid, values in table[qid].items() if a in values and b in values]
                    x = summed(found, unit)
                    if x:
                        if q.get("none"):
                            x["only"] = tuple(sum(k in table[qid].get(sid, {}) and other in who
                                                  for sid, who in absent[qid].items()) for k, other in ((a, b), (b, a)))
                        pairs[qid][(a, b)] = x
                        pairs[qid][(b, a)] = turned(x)
            found = [(pair_difference(min(values.values()), max(values.values()), unit),
                      max(values.values()) - min(values.values()), sid)
                     for sid, values in table[qid].items() if len(values) > 1]
            spread[qid] = summed(found, unit)
        for run in runs:
            rid = run["result"]["runner"]
            # Per quantity: this implementation against the median of all, over the samples that others ran too.
            run["summary"] = {}
            for q in quantities:
                qid = q["id"]
                x = summed([(d[rid], gap[qid][sid][rid], sid) for sid, d in diff[qid].items() if rid in d],
                           diff_unit(q))
                if x:
                    run["summary"][qid] = x
            # On how many of its samples it found something (a tone), for the quantities that can have no value.
            run["found"] = {q["id"]: (sum(rid in values for values in table[q["id"]].values()),
                                      sum(q["id"] in values for values in run["values"].values()))
                            for q in quantities if q.get("none")}
            # Code ported from, or to, another implementation that was run: their agreement is not independent.
            run["related"] = [(other["project"], rel) for other in runs if other is not run
                              and (rel := relation(index, run["project"]["id"], other["project"]["id"], m["id"]))]
            for i in run["rows"]:
                i["_run"] = run
            run["project"]["_runs"].append({"metric": m, **run})
        # Values published with the samples, and each implementation's difference from them (and whether it lies
        # within the published tolerance, where there is one).
        published: dict[str, list[dict]] = {}
        used_ids = {s["id"]: s for s in used}
        for x in (v.get("published") or {}).get("values") or []:
            if x["metric"] != bid or x["sample"] not in used_ids:
                continue
            values = table.get(x["quantity"], {}).get(x["sample"], {})
            unit = next(diff_unit(q) for q in quantities if q["id"] == x["quantity"])
            entry = {**x, "_sample": used_ids[x["sample"]], "_source": sources.get(x["source"], {}), "_unit": unit,
                     "_diff": {k: difference(y, x["value"], unit) for k, y in values.items()},
                     "_gap": {k: y - x["value"] for k, y in values.items()},
                     "_median": median.get(x["quantity"], {}).get(x["sample"]),
                     "_within": ({k: x["low"] <= y <= x["high"] for k, y in values.items()} if "low" in x else {})}
            published.setdefault(x["quantity"], []).append(entry)
        # Each implementation against the values of a standard, of the definitions of units and those calculated from
        # the parameters of a signal (not those of datasets, whose methods are not always stated):
        # checks[source id][quantity][runner].
        checks: dict[str, dict[str, dict[str, dict]]] = {}
        for qid, rows in published.items():
            for x in rows:
                if x["_source"].get("kind") not in ("standard", "definition", "calculated"):
                    continue
                for rid, d in x["_diff"].items():
                    c = checks.setdefault(x["source"], {}).setdefault(qid, {}).setdefault(
                        rid, {"n": 0, "tolerance": 0, "within": 0, "unit": x["_unit"], "found": []})
                    c["n"] += 1
                    c["found"].append((d, x["_gap"][rid], x["sample"]))
                    if rid in x["_within"]:
                        c["tolerance"] += 1
                        c["within"] += x["_within"][rid]
        place = {s["id"]: n for n, s in enumerate(used)}
        for by_q in checks.values():
            for by_run in by_q.values():
                for c in by_run.values():
                    x = summed(sorted(c.pop("found"), key=lambda f: place[f[2]]), c["unit"])
                    c.update({k: x[k] for k in ("max", "gap", "worst", "ties", "both")})
        index.runs[bid] = {"id": bid, "metric": m, "spec": spec, "reference": index.ref.get(spec["reference"]),
                               "runs": runs, "ids": ids, "samples": used, "quantities": quantities,
                               "table": table, "median": median, "diff": diff, "gap": gap, "pairs": pairs,
                               "absent": absent, "frequency": frequency,
                               "level": all(q.get("level") for q in quantities),
                               "spread": spread, "published": published, "checks": checks,
                               "sources": sources,
                               "by_id": {run["result"]["runner"]: run for run in runs},
                               "date": max(run["result"]["date"] for run in runs)}
    # A metric that is run in several editions: its blocks are named with their edition.
    for r in index.runs.values():
        r["several"] = sum(x["metric"] is r["metric"] for x in index.runs.values()) > 1
        r["name"] = r["metric"]["name"] + (f", {r['reference']['label']}" if r["several"] and r["reference"]
                                           else "")


def chart_data(index, mid: str) -> dict:
    """What the comparison charts of a results page (one block) read: compact, numbers only."""
    r = index.runs[mid]
    return {
        "runners": [{"id": run["result"]["runner"], "name": run["project"]["name"],
                     "version": run["result"]["version"]} for run in r["runs"]],
        # Samples are marked in the charts by the class of what they are, not by where they come from. `outside`:
        # beyond the range of the method; `moving`: not a stationary sound (for the stationary quantities).
        "samples": [{"id": s["id"], "title": s["title"], "group": s["_category"]["_class"]["id"],
                     "category": s["_category"]["name"], **({"outside": 1} if outside(s, r) else {}),
                     **({} if s["_stationary"] else {"moving": 1})} for s in r["samples"]],
        # `level`: compared in its unit, not in per cent; `none`: what a sample without a value has ("no tone").
        "quantities": [{"id": q["id"], "name": q["name"], "unit": q["unit"],
                        **({"stationary": 1} if q.get("stationary") else {}),
                        **({"level": 1} if q.get("level") else {}),
                        **({"none": q["none"]} if q.get("none") else {})} for q in r["quantities"]],
        "marks": list(MARKS), "floors": list(FLOORS), "db": list(DB_MARKS),
        "values": r["table"],
        **({"frequency": r["frequency"]} if any(r["frequency"].values()) else {}),
        **({"absent": r["absent"]} if any(r["absent"].values()) else {}),
    }
