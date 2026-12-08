"""LISQM's own runs (data/validation/): the shared test set, the settings and the results of each runner, and the
comparison of the values that the website shows. Pure Python: the build never needs the harness or the projects.

The results are written by validation/run.py (collect); see validation/README.md. Here they are read, checked
against the list data, and compared: every two implementations sample by sample (the largest difference of one
from the other over all the samples), and for each sample every value against the median of all the
implementations that returned one.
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
    return {"samples": _yaml(folder / "samples.yaml") or {}, "settings": _yaml(folder / "settings.yaml") or {},
            "inputs": json.loads(inputs.read_text(encoding="utf-8")) if inputs.exists() else {},
            "results": results}


def check(index) -> list[str]:
    """Problems in data/validation/: unknown ids, results for samples or quantities that the settings do not
    have, values that are not numbers."""
    v = index.validation
    if not v:
        return []
    problems: list[str] = []
    add = problems.append
    groups = {g.get("id") for g in v["samples"].get("groups") or []}
    samples = {}
    for s in v["samples"].get("samples") or []:
        where = f"data/validation/samples.yaml: {s.get('id')}"
        if s.get("id") in samples:
            add(f"{where}: duplicate id")
        samples[s.get("id")] = s
        if s.get("group") not in groups:
            add(f"{where}: unknown group {s.get('group')!r}")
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
    quantities: dict[str, set[str]] = {}
    for m in v["settings"].get("metrics") or []:
        where = f"data/validation/settings.yaml: {m.get('metric')}"
        if m.get("metric") not in index.metric:
            add(f"{where}: unknown metric")
            continue
        if m.get("reference") not in (index.metric[m["metric"]].get("references") or []):
            add(f"{where}: reference {m.get('reference')!r} is not listed under the metric")
        quantities[m["metric"]] = {q.get("id") for q in m.get("quantities") or []}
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
    samples = v["samples"].get("samples") or []
    group_names = {g["id"]: g["name"] for g in v["samples"].get("groups") or []}
    inputs = {s["id"]: s for s in (v["inputs"] or {}).get("samples") or []}
    for s in samples:
        s["_group_name"] = group_names.get(s["group"], s["group"])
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
        index.runs[m["id"]] = {"metric": m, "spec": spec, "reference": index.ref.get(spec["reference"]),
                               "runs": runs, "ids": ids, "samples": used, "quantities": quantities,
                               "table": table, "median": median, "diff": diff, "pairs": pairs,
                               "by_id": {run["result"]["runner"]: run for run in runs},
                               "date": max(run["result"]["date"] for run in runs)}


def chart_data(index, mid: str) -> dict:
    """What the comparison charts of a metric's results page read: compact, numbers only."""
    r = index.runs[mid]
    return {
        "runners": [{"id": run["result"]["runner"], "name": run["project"]["name"],
                     "version": run["result"]["version"]} for run in r["runs"]],
        "samples": [{"id": s["id"], "title": s["title"], "group": s["group"], "groupName": s["_group_name"]}
                    for s in r["samples"]],
        "quantities": [{"id": q["id"], "name": q["name"], "unit": q["unit"]} for q in r["quantities"]],
        "values": r["table"],
    }
