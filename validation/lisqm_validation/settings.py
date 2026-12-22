"""data/validation/settings.yaml: what every runner is given, and the metrics that are run.

A metric is run against one edition, or against several: each entry under `metrics` is one metric in one edition,
with the quantities reported for it. An entry is named by its `id`, or by the id of its metric where it gives none
(a metric that is run in one edition only). runner.yaml, the raw outputs and the results name the entries by these
ids, and the manifest of the inputs lists them for the samples that are not run for every metric.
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


def of_metrics(metrics: list[str], spec: dict | None = None) -> list[str]:
    """The ids of the entries that run one of these metrics (every edition of each)."""
    return [block for block, m in blocks(spec).items() if m["metric"] in metrics]
