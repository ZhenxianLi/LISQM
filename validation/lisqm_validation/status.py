"""Which runners are behind the latest release of their project, and which results are missing or out of date: a
report in the format of the review issue (one line when there is nothing to do, else one "- " item per runner).

The latest releases come from data/snapshot.json, which the Refresh workflow keeps; nothing is fetched here.
"""

from __future__ import annotations

import json

import yaml

from . import DATA, ROOT
from . import runners


def _plain(version: str) -> str:
    return str(version).strip().removeprefix("v")


def latest(spec: dict, snapshot: dict) -> tuple[str, str] | None:
    """The latest version of the runner's project as (version, URL): from its package index when the runner
    installs a package, else its latest GitHub release."""
    entry = snapshot.get("projects", {}).get(spec["project"])
    if not entry:
        return None
    package = str(spec["source"].get("package", ""))
    if package:
        key = package.split("==")[0]
        info = (entry.get("packages") or {}).get(key) or {}
        if info.get("version"):
            name = key.split(":", 1)[-1]
            return str(info["version"]), f"https://pypi.org/project/{name}/{info['version']}/"
    release = (entry.get("github") or {}).get("latest_release") or {}
    if release.get("tag"):
        return str(release["tag"]), str(release.get("url", ""))
    return None


def report() -> str:
    snapshot_path = ROOT / "data" / "snapshot.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8")) if snapshot_path.exists() else {}
    inputs_path = DATA / "inputs.json"
    current = json.loads(inputs_path.read_text(encoding="utf-8")).get("set_sha256") if inputs_path.exists() else None
    items = []
    for rid in runners.ids():
        spec = runners.load(rid)
        project = ROOT / "data" / "projects" / f"{spec['project']}.yaml"
        name = yaml.safe_load(project.read_text(encoding="utf-8")).get("name", spec["project"])
        head = f"- **{name}** (`{rid}`): "
        if str(spec["source"].get("ref", "")).startswith("refs/pull/"):
            # A pull request that is not merged: no release to compare with, but it can be merged or change.
            items.append(f"{head}runs the pull request [{spec['version']}]({spec['source'].get('url', '')}) at "
                         f"`{spec['source']['commit'][:7]}`. Check whether it was merged, closed or changed; once it "
                         f"is in a release, run that release instead.")
            continue
        new = latest(spec, snapshot)
        if new and _plain(new[0]) != _plain(spec["version"]):
            if spec["source"].get("package"):
                how = (f"update `version` and `direct` in `validation/runners/{rid}/runner.yaml`, run "
                       f"`python validation/run.py lock {rid}`")
            else:
                how = (f"update `version`, `ref` and `commit` in `validation/runners/{rid}/runner.yaml`")
            items.append(f"{head}the runner is at {spec['version']}; the latest release is [{new[0]}]({new[1]}). "
                         f"Read the release notes, {how}, check that the adapter still calls the same functions, "
                         f"and run the Validation workflow.")
            continue
        result_path = DATA / "results" / f"{rid}.json"
        if not result_path.exists():
            items.append(f"{head}no results yet; run the Validation workflow.")
            continue
        result = json.loads(result_path.read_text(encoding="utf-8"))
        if _plain(result.get("version", "")) != _plain(spec["version"]):
            items.append(f"{head}the results are of {result.get('version')}, the runner is at {spec['version']}; "
                         f"run the Validation workflow.")
        elif current and result.get("inputs") != current:
            items.append(f"{head}the results were computed from other inputs than the current ones (the shared "
                         f"set of samples changed); run the Validation workflow.")
    if not items:
        return "Every runner is at the latest release of its project, and its results are up to date.\n"
    return "Runners and results to update:\n\n" + "\n".join(items) + "\n"
