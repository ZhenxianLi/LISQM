"""LISQM's own runs (data/validation/): the shared test set, the settings and the results of each runner, and the
comparison of the values that the website shows. Pure Python: the build never needs the harness or the projects.

The results are written by validation/run.py (collect); see validation/README.md. Here they are read, checked
against the list data, and compared: every two implementations sample by sample (the largest difference of one
from the other over all the samples), and for each sample every value against the median of all the
implementations that returned one. Values published with some samples (data/validation/published.yaml: a
standard's reference values, the definitions of units, values computed by a dataset's authors) are compared apart:
they are not part of the median.
"""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path
from typing import Any

import yaml

# Differences (in per cent) that the tables mark: from the first, and more strongly from the second.
MARKS = (1.0, 5.0)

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
    for m in v["settings"].get("metrics") or []:
        where = f"data/validation/settings.yaml: {m.get('metric')}"
        if m.get("metric") not in index.metric:
            add(f"{where}: unknown metric")
            continue
        if m.get("reference") not in (index.metric[m["metric"]].get("references") or []):
            add(f"{where}: reference {m.get('reference')!r} is not listed under the metric")
        quantities[m["metric"]] = {q.get("id") for q in m.get("quantities") or []}
    for same in (s.get("same_as") or [] for s in samples.values()):
        for x in same:
            if x.get("sample") and x["sample"] not in samples:
                add(f"data/validation/samples.yaml: same_as names an unknown sample {x['sample']!r}")
    published = v.get("published") or {}
    sources = {}
    for src in published.get("sources") or []:
        where = f"data/validation/published.yaml: {src.get('id')}"
        sources[src.get("id")] = src
        if src.get("kind") not in ("standard", "definition", "dataset"):
            add(f"{where}: kind must be standard, definition or dataset")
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
            rows = [i for i in index.project[r["project"]].get("implements") or []
                    if i["metric"] == mid and i["reference"] == res.get("reference")]
            if not rows:
                add(f"{where}: {r['project']} has no row for {mid} ({res.get('reference')}) in its project file")
            for sample, values in (res.get("values") or {}).items():
                if sample not in samples:
                    add(f"{where}: {mid}: unknown sample {sample!r}")
                for q, x in values.items():
                    if q not in quantities[mid]:
                        add(f"{where}: {mid}: quantity {q!r} is not in settings.yaml")
                    elif isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
                        add(f"{where}: {mid}: {sample} {q} is not a number")
    return problems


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


def percent(value: float, reference: float) -> float | None:
    return None if not reference else 100.0 * (value - reference) / reference


def enrich(index) -> None:
    """Derived fields: index.runs (by metric id), and on each project its runs (p['_runs']) and on each row the run
    of its code (impl['_run'])."""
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
    # Results computed from another set of inputs than the current one are not compared (they are listed apart).
    current = (v["inputs"] or {}).get("set_sha256")
    v["stale"] = [r for r in v["results"] if current and r.get("inputs") != current]
    for spec in v["settings"].get("metrics") or []:
        m = index.metric[spec["metric"]]
        runs = []
        for r in v["results"]:
            if r in v["stale"]:
                continue
            res = (r.get("metrics") or {}).get(m["id"])
            if not res:
                continue
            p = index.project[r["project"]]
            row = next((i for i in p["_impls"] if i["metric"] == m["id"] and i["reference"] == res["reference"]), None)
            runs.append({"result": r, "project": p, "row": row, "values": res.get("values") or {},
                         "errors": res.get("errors") or {}, "calls": res.get("calls") or {}})
        if not runs:
            continue
        # The order of the metric's implementations (by group, the bold projects first).
        order = {id(i): n for n, i in enumerate(m["_impls"])}
        runs.sort(key=lambda run: (order.get(id(run["row"]), 1_000), run["project"]["name"].lower()))
        ids = [run["result"]["runner"] for run in runs]
        used = [s for s in samples if any(s["id"] in run["values"] or s["id"] in run["errors"] for run in runs)]
        quantities = spec.get("quantities") or []
        table: dict[str, dict[str, dict[str, float]]] = {}
        median: dict[str, dict[str, float]] = {}
        diff: dict[str, dict[str, dict[str, float]]] = {}
        for q in quantities:
            qid = q["id"]
            table[qid], median[qid], diff[qid] = {}, {}, {}
            for s in used:
                values = {run["result"]["runner"]: run["values"][s["id"]][qid] for run in runs
                          if qid in run["values"].get(s["id"], {})}
                if not values:
                    continue
                table[qid][s["id"]] = values
                med = statistics.median(values.values())
                median[qid][s["id"]] = med
                diff[qid][s["id"]] = {k: d for k, x in values.items() if (d := percent(x, med)) is not None}
        # Every pair: the largest difference of one implementation from another (in per cent of the other's
        # value) over the samples that both returned a value for. pairs[q][(a, b)]: b compared with a.
        pairs: dict[str, dict[tuple[str, str], dict]] = {}
        for q in quantities:
            qid = q["id"]
            pairs[qid] = {}
            for a in ids:
                for b in ids:
                    if a == b:
                        continue
                    ds = [(abs(d), sid) for sid, values in table[qid].items() if a in values and b in values
                          and (d := percent(values[b], values[a])) is not None]
                    if ds:
                        worst = max(ds)
                        pairs[qid][(a, b)] = {"max": worst[0], "worst": worst[1], "n": len(ds)}
        for run in runs:
            rid = run["result"]["runner"]
            # The other implementations, from the closest to the farthest (by the largest difference of this one's
            # values from theirs over every quantity, as in its row of the pairwise tables), and per quantity the
            # largest difference from any of them.
            reach = {}
            for other in ids:
                if other != rid:
                    found = [pairs[q["id"]][(other, rid)]["max"] for q in quantities if (other, rid) in pairs[q["id"]]]
                    if found:
                        reach[other] = max(found)
            run["closest"] = sorted(reach.items(), key=lambda kv: kv[1])
            run["farthest"] = {q["id"]: max((pairs[q["id"]][(o, rid)]["max"] for o in ids
                                             if (o, rid) in pairs[q["id"]]), default=None) for q in quantities}
            summary = {}
            for q in quantities:
                ds = [(abs(d[rid]), sid) for sid, d in diff[q["id"]].items() if rid in d]
                others = [sid for sid, d in diff[q["id"]].items() if rid in d and len(table[q["id"]][sid]) > 1]
                if ds:
                    worst = max(ds)
                    summary[q["id"]] = {"n": len(ds), "compared": len(others),
                                        "median": statistics.median(a for a, _ in ds),
                                        "max": worst[0], "worst": worst[1]}
            run["summary"] = summary
            # Code ported from, or to, another implementation that was run: their agreement is not independent.
            run["related"] = [(other["project"], rel) for other in runs if other is not run
                              and (rel := relation(index, run["project"]["id"], other["project"]["id"], m["id"]))]
            if run["row"]:
                run["row"]["_run"] = run
            run["project"]["_runs"].append({"metric": m, **run})
        # Values published with the samples, and each implementation's difference from them (and whether it lies
        # within the published tolerance, where there is one).
        published: dict[str, list[dict]] = {}
        used_ids = {s["id"]: s for s in used}
        for x in (v.get("published") or {}).get("values") or []:
            if x["metric"] != m["id"] or x["sample"] not in used_ids:
                continue
            values = table.get(x["quantity"], {}).get(x["sample"], {})
            entry = {**x, "_sample": used_ids[x["sample"]], "_source": sources.get(x["source"], {}),
                     "_diff": {k: d for k, y in values.items() if (d := percent(y, x["value"])) is not None},
                     "_within": ({k: x["low"] <= y <= x["high"] for k, y in values.items()} if "low" in x else {})}
            published.setdefault(x["quantity"], []).append(entry)
        index.runs[m["id"]] = {"metric": m, "spec": spec, "reference": index.ref.get(spec["reference"]),
                               "runs": runs, "ids": ids, "samples": used, "quantities": quantities,
                               "table": table, "median": median, "diff": diff, "pairs": pairs,
                               "published": published,
                               "by_id": {run["result"]["runner"]: run for run in runs},
                               "date": max(run["result"]["date"] for run in runs)}


def chart_data(index, mid: str) -> dict:
    """What the comparison charts of a metric's results page read: compact, numbers only."""
    r = index.runs[mid]
    return {
        "runners": [{"id": run["result"]["runner"], "name": run["project"]["name"],
                     "version": run["result"]["version"]} for run in r["runs"]],
        # Samples are marked in the charts by the class of what they are, not by where they come from.
        "samples": [{"id": s["id"], "title": s["title"], "group": s["_category"]["_class"]["id"],
                     "category": s["_category"]["name"]} for s in r["samples"]],
        "quantities": [{"id": q["id"], "name": q["name"], "unit": q["unit"]} for q in r["quantities"]],
        "values": r["table"],
    }
