"""data/validation/settings.yaml: what every runner is given, and the metrics that are run.

A metric is run against one edition, or against several: each entry under `metrics` is one metric in one edition,
with the quantities reported for it. An entry is named by its `id`, or by the id of its metric where it gives none
(a metric that is run in one edition only). runner.yaml, the raw outputs and the results name the entries by these
ids, and the manifest of the inputs lists for each sample the entries that it is run for.
"""

from __future__ import annotations

import yaml

from . import DATA


def load() -> dict:
    with open(DATA / "settings.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def blocks(spec: dict | None = None) -> dict[str, dict]:
    """The entries of settings.yaml by their id, in their order."""
    return {m.get("id") or m["metric"]: m for m in (spec or load())["metrics"]}


def covers(entry: dict, sample: dict) -> bool:
    """Whether an entry is run on a sample of samples.yaml, by the entry's `samples`: on those of the categories and
    ids that `only` names, or on all but those that `leave_out` names. Without `samples`, on every one."""
    chosen = entry.get("samples") or {}
    names = {sample["id"], sample.get("category")}
    if "only" in chosen:
        return bool(names & set(chosen["only"]))
    return not names & set(chosen.get("leave_out", []))
