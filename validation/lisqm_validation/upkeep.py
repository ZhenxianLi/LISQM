"""Keeps the runs up to date with the projects: which runners are behind, the runner of a new version, how its values
compare with the published ones, and what is published of it. No code of a project runs here, and no model is asked.

The steps of the Review workflow (docs/maintaining/validation.md, "New versions") pass a folder on from job to job:
`state.json` with one item per runner that is behind, and `changes/<runner>.patch` with the changes made for it.

  plan     finds the runners behind the latest release of their project, and moves each one to it: the version, the
           tag, the commit and the locked packages.
  judge    compares the values of a run with the published ones: "same" (within TOLERANCE), "changed" or "failed".
  publish  commits the runner and the results of each version that was accepted, one after the other, each with the
           data check and the tests; a version that was given up is recorded in data/validation/stopped.yaml, so that
           it is not tried again.

What a check with Claude decides in between (scripts/validation_agent.py) is one of: "publish" (the changed values are
explained), "run_again" (the runner was corrected; once only) and "stop".
"""

from __future__ import annotations

import ast
import io
import json
import os
import re
import subprocess
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

import yaml

from . import DATA, ROOT, RUNNERS
from . import collect, runners, status

TOLERANCE = 1e-3  # the relative difference up to which a value counts as the same (the owner's 0.1 %)
SMALL = 0.01  # values below this are compared in proportion to it, in the unit of the quantity
STOPPED = DATA / "stopped.yaml"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+/-]*")  # a version, a tag or a branch
SHA = re.compile(r"[0-9a-f]{40}")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
LOCKS = {"requirements.txt", "Manifest.toml"}  # written by `lock` only
MAX_ADDED_LINES = 1500  # of the files of a runner that are written by hand
MAX_LISTED = 25  # samples listed per quantity
SETTINGS = "data/validation/settings.yaml"


class Problem(Exception):
    """A runner that cannot be moved to a new version, with the reason."""


class Later(Exception):
    """A version that cannot be run yet, or a source that did not answer: it is tried again at the next check."""


def git(*args: str, root: Path = ROOT, data: bytes | None = None) -> str:
    result = subprocess.run(["git", *args], cwd=root, input=data, capture_output=True,
                            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if result.returncode:
        raise Problem(f"git {args[0]}: {result.stderr.decode('utf-8', 'replace').strip()[-600:]}")
    return result.stdout.decode("utf-8", "replace")


# --- The folder that is passed on ---------------------------------------------------------------------------------

def load_state(folder: Path) -> dict:
    """The newest state.json under a folder (the one of the last step, where several were downloaded)."""
    states = [(json.loads(p.read_text(encoding="utf-8")), p.parent) for p in sorted(folder.rglob("state.json"))]
    if not states:
        raise SystemExit(f"no state.json in {folder}")
    state, where = max(states, key=lambda x: x[0]["step"])
    state["patches"] = {i["runner"]: (where / "changes" / f"{i['runner']}.patch").read_bytes()
                        for i in state["items"] if (where / "changes" / f"{i['runner']}.patch").exists()}
    return state


def save_state(state: dict, folder: Path) -> None:
    (folder / "changes").mkdir(parents=True, exist_ok=True)
    for runner, patch in state["patches"].items():
        (folder / "changes" / f"{runner}.patch").write_bytes(patch)
    text = json.dumps({k: v for k, v in state.items() if k != "patches"} | {"step": state["step"] + 1}, indent=1,
                      ensure_ascii=False)
    (folder / "state.json").write_text(text + "\n", encoding="utf-8")


def set_output(**values: str) -> None:
    """Outputs of a workflow step, also printed."""
    lines = "".join(f"{k}={v}\n" for k, v in values.items())
    print(lines, end="")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(lines)


# --- What is behind -----------------------------------------------------------------------------------------------

def numbers(version: str) -> tuple[int, ...] | None:
    """The numbers of a version ("v1.2.10" is (1, 2, 10)), or None for anything else ("commit 1a2b3c4", "2.0rc1")."""
    match = re.fullmatch(r"v?(\d+(?:\.\d+)*)", str(version).strip())
    if not match:
        return None
    parts = [int(n) for n in match.group(1).split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def newer(version: str, than: str) -> bool:
    """Whether a released version is newer than the one that is run. A runner at a commit is behind any release."""
    a, b = numbers(version), numbers(than)
    if a and b:
        return a > b
    return str(version).strip().removeprefix("v") != str(than).strip().removeprefix("v")


def stopped() -> list[dict]:
    """The versions that were given up (data/validation/stopped.yaml)."""
    return (yaml.safe_load(STOPPED.read_text(encoding="utf-8")) or []) if STOPPED.exists() else []


def was_stopped(runner: str, version: str, commit: str = "") -> bool:
    """Whether a version was given up. Its tag may have a "v" that the version lacks. `commit` is given for a pull
    request, of which only the state that was tried counts; the commit of a tag is not looked up for this."""
    return any(e["runner"] == runner and not newer(version, e["version"])
               and (not commit or not e.get("commit") or e["commit"] == commit) for e in stopped())


Ask = Callable[[str], "dict | list | None"]


def github(path: str) -> dict | list | None:
    """An answer of GitHub's API, or None when it gives none."""
    request = urllib.request.Request(f"https://api.github.com/{path}", headers={
        "User-Agent": "LISQM-validation", "Accept": "application/vnd.github+json"})
    if os.environ.get("GH_TOKEN"):
        request.add_header("Authorization", f"Bearer {os.environ['GH_TOKEN']}")
    try:
        with urllib.request.urlopen(request, timeout=60) as r:
            return json.load(r)
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        print(f"{path}: {e}", file=sys.stderr)
        return None


def repository(spec: dict) -> str:
    """owner/name of a runner's repository on GitHub, or ""."""
    url = str(spec["source"].get("git", "")).removesuffix(".git")
    if not url:
        project = yaml.safe_load((ROOT / "data" / "projects" / f"{spec['project']}.yaml").read_text(encoding="utf-8"))
        url = str(project.get("repository") or project.get("url") or "")
    match = re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+?)/?", url)
    return match.group(1) if match else ""


def target(spec: dict, snapshot: dict, ask: Ask = github) -> dict | None:
    """The version that a runner should be at, or None when it is there: `version`, `ref` and `url`, and for a pull
    request its `commit`, or `owner` with a sentence for the owner where the pull request is no longer open."""
    source, old = spec["source"], str(spec["version"])
    pull = re.fullmatch(r"refs/pull/(\d+)/head", str(source.get("ref", "")))
    if pull:
        answer = ask(f"repos/{repository(spec)}/pulls/{pull.group(1)}")
        if not isinstance(answer, dict) or not answer.get("state"):
            return None
        if answer["state"] != "open":
            what = "merged" if answer.get("merged_at") else "closed without being merged"
            return {"version": f"{old}, {what}", "owner": f"The pull request that is run was {what} on "
                    f"{str(answer.get('merged_at') or answer.get('closed_at'))[:10]}."}
        head = str((answer.get("head") or {}).get("sha", ""))
        if not SHA.fullmatch(head) or head == source["commit"]:
            return None
        return {"version": old, "ref": source["ref"], "commit": head, "url": str(source.get("url", ""))}
    found = status.latest(spec, snapshot)
    if not found and source.get("git") and numbers(source.get("ref", "")) and repository(spec):
        # A project that tags its versions and publishes no releases.
        tags = ask(f"repos/{repository(spec)}/tags?per_page=100")
        names = [str(t.get("name", "")) for t in tags if isinstance(t, dict)] if isinstance(tags, list) else []
        names = [n for n in names if numbers(n)]
        if names:
            tag = max(names, key=numbers)
            found = tag, f"https://github.com/{repository(spec)}/tree/{tag}"
    if not found or source.get("archive") or not newer(found[0], old):
        return None
    return {"version": found[0], "ref": found[0], "url": found[1]}


# --- The runner of a new version ----------------------------------------------------------------------------------

def _scalar(text: str) -> str:
    """A YAML scalar that is read as text (a version "1.10" is no number)."""
    return text if yaml.safe_load(text) == text else json.dumps(text)


def _set(text: str, key: str, value: str) -> str:
    """Give the first line `key: …` of a runner.yaml another value; its comments and its other lines stay."""
    new, n = re.subn(rf"^(\s*){key}: .*$", lambda m: f"{m.group(1)}{key}: {_scalar(value)}", text, count=1, flags=re.M)
    if not n:
        raise Problem(f"runner.yaml has no line `{key}:`")
    return new


def tag_commit(url: str, tag: str) -> str:
    """The commit of a tag of a repository (that of an annotated tag is what it points to)."""
    if not NAME.fullmatch(tag):
        raise Problem(f"{tag!r} is not a name of a tag")
    try:
        out = git("ls-remote", url, f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}")
    except Problem as e:
        raise Later(f"{url} did not answer: {e}") from None
    lines = [line.split("\t") for line in out.splitlines()]
    commits = {name: sha for sha, name in lines}
    commit = commits.get(f"refs/tags/{tag}^{{}}") or commits.get(f"refs/tags/{tag}")
    if not commit or not SHA.fullmatch(commit):
        raise Problem(f"{url} has no tag {tag}")
    return commit


def julia_package(spec: dict) -> str:
    """The name of a Julia runner's project in Julia's General registry: that of its repository."""
    return spec["source"]["git"].rstrip("/").rsplit("/", 1)[-1].removesuffix(".git").removesuffix(".jl")


def julia_versions(name: str) -> list[str]:
    """The versions of a package in Julia's General registry (they come there some time after the release)."""
    url = f"https://raw.githubusercontent.com/JuliaRegistries/General/master/{name[0].upper()}/{name}/Versions.toml"
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return re.findall(r'^\["?([^"\]]+)"?\]', r.read().decode("utf-8", "replace"), re.M)
    except (urllib.error.URLError, TimeoutError) as e:
        raise Later(f"Julia's General registry did not answer: {e}") from None


def pins(path: Path) -> list[str]:
    """The packages of a lock file with their versions (name==version)."""
    return re.findall(r"^([\w.-]+==[^\s\\]+)", path.read_text(encoding="utf-8"), re.M) if path.exists() else []


def bump(runner: str, new: dict) -> None:
    """Move a runner to a new version: runner.yaml (the version, and the package or the tag and its commit) and the
    locked packages, of which those of others keep their versions where the new version allows it."""
    spec = runners.load(runner)
    path = spec["dir"] / "runner.yaml"
    text = path.read_text(encoding="utf-8")
    source, version = spec["source"], new["version"]
    if source.get("package"):
        package, old = source["package"].split("==")
        name, version = package.split(":", 1)[-1], version.removeprefix("v")
        if not NAME.fullmatch(version):
            raise Problem(f"{version!r} is not a version")
        text = _set(_set(text, "version", version), "package", f"{package}=={version}")
        if source.get("url"):
            text = _set(text, "url", source["url"].replace(f"/{old}/", f"/{version}/"))
        text = re.sub(r"^\s*direct: .*$", lambda m: m.group(0).replace(f"{name}=={old}", f"{name}=={version}"), text,
                      count=1, flags=re.M)
    else:
        commit = new.get("commit") or tag_commit(source["git"], new["ref"])
        new["commit"] = commit
        if not str(spec["version"]).startswith("v") and numbers(version):
            version = version.removeprefix("v")
        text = _set(_set(_set(text, "version", version), "ref", new["ref"]), "commit", commit)
        if source.get("url"):
            text = text.replace(source["url"], source["url"].replace(source["commit"], commit), 1)
    new["version"] = version
    path.write_text(text, encoding="utf-8")
    environment = spec["environment"]
    if environment["kind"] == "julia":
        name = julia_package(spec)
        if version.removeprefix("v") not in julia_versions(name):
            raise Later(f"{name} {version} is not in Julia's General registry yet")
        project = spec["dir"] / "Project.toml"
        project.write_text(re.sub(rf'^{name} = "=.*"$', f'{name} = "={version.removeprefix("v")}"',
                                  project.read_text(encoding="utf-8"), flags=re.M), encoding="utf-8")
        head = git("ls-remote", runners.REGISTRY, "HEAD").split()[0]
        path.write_text(_set(path.read_text(encoding="utf-8"), "registry", head), encoding="utf-8")
    if environment["kind"] == "julia" or source.get("package"):
        relock(runner)
    after = runners.load(runner)
    if str(after["version"]) != version or after["metrics"] != spec["metrics"]:
        raise Problem("runner.yaml could not be changed to the new version")


def _loosen(project: Path, own: str) -> dict[str, str]:
    """Let the packages that a Julia runner's Project.toml holds at a version, except its own, take a later one."""
    text = project.read_text(encoding="utf-8")
    held = {name: version for name, version in re.findall(r'^(\w+) = "=([\w.+-]+)"$', text, re.M) if name != own}
    for name, version in held.items():
        text = text.replace(f'{name} = "={version}"', f'{name} = ">= {version}"')
    project.write_text(text, encoding="utf-8")
    return held


def _relock_julia(runner: str, folder: Path, own: str) -> None:
    """Lock a Julia runner's packages again. Another package that its Project.toml holds at a version (one of the same
    author, say) moves to a later one only when the new version of the project asks for it, and is held there."""
    try:
        runners.lock(runner)
        return
    except subprocess.CalledProcessError:
        held = _loosen(folder / "Project.toml", own)
        if not held:
            raise
    runners.lock(runner)
    found = {name: entry[0].get("version", "") for name, entry in
             tomllib.loads((folder / "Manifest.toml").read_text(encoding="utf-8")).get("deps", {}).items()}
    text = (folder / "Project.toml").read_text(encoding="utf-8")
    for name, version in held.items():
        text = text.replace(f'{name} = ">= {version}"', f'{name} = "={found[name]}"')
    (folder / "Project.toml").write_text(text, encoding="utf-8")
    runners.lock(runner)  # the lock file names the state of Project.toml that it was made from


def relock(runner: str) -> None:
    """Lock a runner's packages again, the others at the versions they have, or freely where that is not possible."""
    spec = runners.load(runner)
    lock = spec["dir"] / str(spec["environment"].get("requirements", ""))
    own = str(spec["source"].get("package", "")).split("==")[0].split(":", 1)[-1]

    def name(package: str) -> str:
        return package.split("==")[0].lower().replace("_", "-")

    fixed = {name(own), *(name(d) for d in spec["environment"].get("direct", []) if "==" in d)}
    keep = [p for p in pins(lock) if name(p) not in fixed] if lock.is_file() else []
    try:
        if spec["environment"]["kind"] == "julia":
            return _relock_julia(runner, spec["dir"], julia_package(spec))
        try:
            runners.lock(runner, keep)
        except subprocess.CalledProcessError:
            if not keep:
                raise
            runners.lock(runner)
    except subprocess.CalledProcessError as e:
        output = e.stderr.decode("utf-8", "replace") if isinstance(e.stderr, bytes) else e.stderr
        raise Problem(f"the packages could not be locked: {(output or str(e)).strip()[-1500:]}") from None


def release_notes(repo: str, tag: str, ask: Ask = github) -> str:
    """What a project writes about a release on GitHub (cut), or ""."""
    if not repo:
        return ""
    for name in dict.fromkeys([tag, f"v{tag.removeprefix('v')}", tag.removeprefix("v")]):
        answer = ask(f"repos/{repo}/releases/tags/{urllib.parse.quote(name, safe='')}")
        if isinstance(answer, dict) and answer.get("body"):
            return str(answer["body"])[:6000]
    return ""


def folder_patch(runner: str, root: Path = ROOT) -> bytes:
    """The changes of a runner's folder and of the settings against the last commit, as a patch."""
    paths = [f"validation/runners/{runner}", SETTINGS]
    subprocess.run(["git", "add", "-A", "--", *paths], cwd=root, check=True)
    out = subprocess.run(["git", "diff", "--cached", "--binary", "HEAD", "--", *paths], cwd=root, check=True,
                         capture_output=True).stdout
    subprocess.run(["git", "reset", "-q", "--", *paths], cwd=root, check=True)
    return out


def undo(runner: str, root: Path = ROOT) -> None:
    """Put a runner's folder and the settings back as they are in the last commit."""
    paths = [f"validation/runners/{runner}", SETTINGS]
    subprocess.run(["git", "checkout", "-q", "HEAD", "--", *paths], cwd=root, check=True)
    subprocess.run(["git", "clean", "-fdq", "--", paths[0]], cwd=root, check=True)


def apply(state: dict, runner: str, root: Path = ROOT) -> None:
    """Make the changes of a runner in the working tree."""
    patch = state["patches"].get(runner)
    if patch:
        try:
            git("apply", "-", root=root, data=patch)
        except Problem as e:
            raise Later(f"{runner} was changed in the repository in the meantime: {e}") from None


def plan(chosen: list[str], day: str, ask: Ask = github) -> dict:
    """The state of the first step: an item per runner that is behind, moved to the new version. `chosen` limits it
    to some runners, each as `<id>` or, for a trial with a version of one's choice, `<id>@<version>`."""
    snapshot = json.loads((ROOT / "data" / "snapshot.json").read_text(encoding="utf-8"))
    wanted = {c.split("@")[0]: c.partition("@")[2] for c in chosen}
    for runner in wanted:
        runners.load(runner)  # an unknown id stops here
    items, patches, waiting, broken = [], {}, [], ""
    for runner in wanted or runners.ids():
        spec = runners.load(runner)
        new = ({"version": wanted[runner], "ref": wanted[runner], "url": ""} if wanted.get(runner)
               else target(spec, snapshot, ask))
        if not new or (not wanted.get(runner) and was_stopped(runner, new["version"], new.get("commit", ""))):
            continue
        project = yaml.safe_load((ROOT / "data" / "projects" / f"{spec['project']}.yaml").read_text(encoding="utf-8"))
        item = {"runner": runner, "project": spec["project"], "name": project.get("name", spec["project"]),
                "from": str(spec["version"]), "url": new.get("url", ""), "repository": repository(spec),
                "to": new["version"], "commit": new.get("commit", ""), "verdict": "", "decision": "", "rounds": 0}
        items.append(item)
        if new.get("owner"):
            item.update(decision="stop", summary=new["owner"], pull_request=True)
            continue
        item["notes"] = release_notes(item["repository"], str(new["ref"]), ask)
        try:
            bump(runner, new)
        except (Later, OSError) as e:  # not a fault of the version: it is tried again after the next Refresh
            print(f"{runner}: {e!r}", file=sys.stderr)
            waiting.append(f"{item['name']} (`{runner}`) {item['to']}: {one_line(e, 300)}")
            broken = broken or ("" if isinstance(e, Later) else f"{runner}: {e!r}")
            undo(runner)
            items.remove(item)
            continue
        except (Problem, SystemExit) as e:
            item.update(verdict="failed", problem=f"The runner could not be moved to the new version: {e}")
        item.update(to=new["version"], commit=new.get("commit", ""))
        patches[runner] = folder_patch(runner)
        undo(runner)
    return {"step": 0, "date": day, "items": items, "patches": patches, "waiting": waiting, "problem": broken}


# --- The values of a run against the published ones ---------------------------------------------------------------

def value_changes(new: dict, old: dict, tolerance: float = TOLERANCE) -> list[dict]:
    """What differs between two results (their `metrics`), per metric and quantity: the samples whose value differs
    by more than the tolerance, the largest first, and those with a value on one side only. The difference of two
    levels is taken in proportion to 1 dB at least, that of other values to SMALL."""
    entries = collect.blocks()
    rows = []
    for metric in sorted(new.keys() | old.keys()):
        a, b = ((side.get(metric) or {}).get("values") or {} for side in (new, old))
        errors = (new.get(metric) or {}).get("errors") or {}
        levels = {q["id"] for q in entries.get(metric, {}).get("quantities", []) if q.get("level")}
        for quantity in sorted({q for values in (*a.values(), *b.values()) for q in values}):
            least = 1.0 if quantity in levels else SMALL
            differ, lost, gained, compared = [], {}, [], 0
            for sample in sorted(a.keys() | b.keys()):
                x, y = a.get(sample, {}).get(quantity, "none"), b.get(sample, {}).get(quantity, "none")
                if x == y:
                    compared += x != "none"
                elif x == "none":
                    lost[sample] = str(errors.get(sample, "no value"))[:300]
                elif y == "none":
                    gained.append(sample)
                elif x is None or y is None:  # "nothing found" on one side
                    differ.append((float("inf"), sample, y, x))
                else:
                    compared += 1
                    d = collect.relative(x, y, least)
                    if d > tolerance:
                        differ.append((d, sample, y, x))
            if differ or lost or gained:
                differ.sort(key=lambda d: (-d[0], d[1]))
                rows.append({"metric": metric, "quantity": quantity, "compared": compared, "differ": len(differ),
                             "largest": min(differ[0][0], 1e9) if differ else 0.0,
                             "samples": [{"sample": s, "before": y, "after": x} for _, s, y, x in differ[:MAX_LISTED]],
                             "lost": len(lost), "lost_samples": dict(list(lost.items())[:MAX_LISTED]),
                             "gained": len(gained), "gained_samples": gained[:MAX_LISTED]})
    return rows


def judge_one(item: dict, raw: Path | None, manifest: dict, log: str) -> None:
    """The verdict on the run of one runner, whose changes are in the working tree."""
    runner = item["runner"]
    item.pop("problem", None)
    item["changes"] = []
    if raw is None:
        item.update(verdict="failed", problem="The run failed and left no output."
                    + (f" The end of its log:\n{log}" if log else ""))
        return
    spec = runners.load(runner)
    try:
        output = runners.read_raw(raw)
        problems = collect.origin_problems(spec, output, manifest)
        if problems:
            raise SystemExit("; ".join(problems))
        new = collect.results(runner, output, manifest)
    except (SystemExit, runners.OutputError) as e:
        item.update(verdict="failed", problem=f"The output of the run was refused: {e}")
        return
    path = DATA / "results" / f"{runner}.json"
    old = json.loads(path.read_text(encoding="utf-8"))["metrics"] if path.exists() else {}
    item["changes"] = value_changes(new, old)
    empty = [m for m in spec["metrics"] if not (new.get(m) or {}).get("values")
             and ((old.get(m) or {}).get("values") or not old)]
    if empty:
        why = next((str(e) for m in empty for e in ((new.get(m) or {}).get("errors") or {}).values()), "no value")
        item.update(verdict="failed", problem=f"No value for any sample of {', '.join(empty)}: {why}")
    else:
        item["verdict"] = "changed" if item["changes"] else "same"


def find_raw(folder: Path, runner: str, rounds: int = 1) -> Path | None:
    """The raw output of a runner among the downloaded artifacts: `raw-<runner>`, or `again-raw-<runner>` of the
    second round. The download gives each artifact a folder of its own, but unpacks a single one without it."""
    own = folder / f"{'again-' if rounds > 1 else ''}raw-{runner}" / f"{runner}.json"
    return next((p for p in (own, folder / f"{runner}.json") if p.is_file() and not p.is_symlink()), None)


def tidy_log(text: str, lines: int = 80) -> str:
    """The end of the log of a job, without GitHub's time stamps and colours and its steps after the failure."""
    kept = []
    for line in text.splitlines():
        line = re.sub(r"\x1b\[[0-9;]*m", "", re.sub(r"^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ?", "", line))
        kept.append(line[:400])
        if line.startswith("##[error]Process completed"):
            break
    return "\n".join(kept[-lines:])


def judge(state: dict, raw: Path, inputs: Path, logs: Path) -> None:
    """The verdict on every runner of the last run: those without a decision, or that were to be run again."""
    manifest = json.loads((inputs / "manifest.json").read_text(encoding="utf-8"))
    for item in state["items"]:
        again = item["decision"] == "run_again"
        if not again and (item["rounds"] or item["verdict"] or item["decision"]):
            continue  # not part of the last run
        item.update(rounds=2 if again else 1, decision="")
        log = logs / f"{item['runner']}.txt"
        apply(state, item["runner"])
        try:
            judge_one(item, find_raw(raw, item["runner"], item["rounds"]), manifest,
                      tidy_log(log.read_text(encoding="utf-8", errors="replace")) if log.is_file() else "")
        finally:
            undo(item["runner"])
        if again and item["verdict"] == "failed":  # corrected once: that is all
            item.update(decision="stop", summary=" ".join(filter(None, [
                item.get("summary"), "After this correction the run failed again:", item["problem"].splitlines()[0]])))


def open_items(state: dict) -> list[dict]:
    """The items that a check has to decide on: a failed run or changed values, and no decision yet."""
    return [i for i in state["items"] if i["verdict"] in ("changed", "failed") and not i["decision"]]


# --- What may change ----------------------------------------------------------------------------------------------

def guard(item: dict, root: Path = ROOT) -> list[str]:
    """Why the changes in the working tree must not be published as those of this runner's new version; empty when
    they may: only files of the runner's folder and the texts on the differences of its project change, and the
    project, its source, the metrics, their editions, the images and the way the adapter is started stay as they
    were, apart from the version that the plan found."""
    runner, folder = item["runner"], f"validation/runners/{item['runner']}/"
    problems = []
    changed = [e[3:] for e in git("status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames",
                                  root=root).split("\0") if e]
    for path in changed:
        if not path.startswith(folder) and path != SETTINGS:
            problems.append(f"{path}: only the files of {folder} and the differences in {SETTINGS} may change")
        elif not (root / path).is_file() or (root / path).is_symlink():
            problems.append(f"{path}: files are not removed or replaced by links here")
    if problems:
        return problems

    def before(path: str) -> dict:
        return yaml.safe_load(git("show", f"HEAD:{path}", root=root))

    try:
        old, new = before(folder + "runner.yaml"), yaml.safe_load((root / folder / "runner.yaml").read_text("utf-8"))
        source, was = dict(new["source"]), dict(old["source"])
        if str(new["version"]) != item["to"] or (item["commit"] and source.get("commit") != item["commit"]):
            problems.append(f"runner.yaml: the version is {item['to']}, as the project released it")
        package = str(was.get("package", "")).split("==")[0]
        if package and source.get("package") != f"{package}=={item['to']}":
            problems.append("runner.yaml: the package is the one that was run before, in the new version")
        for key in ("version", "ref", "commit", "url", "package"):
            source.pop(key, None), was.pop(key, None)
        if source != was or new["project"] != old["project"]:
            problems.append("runner.yaml: the project and its source stay as they are")
        if ({m: x.get("reference") for m, x in new["metrics"].items()}
                != {m: x.get("reference") for m, x in old["metrics"].items()}):
            problems.append("runner.yaml: the metrics and their editions stay as they are")
        for key in ("command", "call"):
            if new.get(key) != old.get(key):
                problems.append(f"runner.yaml: `{key}` stays as it is")
        a, b = new["environment"], old["environment"]
        others = [yaml.safe_load(p.read_text(encoding="utf-8"))["environment"]
                  for p in (root / "validation" / "runners").glob("*/runner.yaml") if p.parent.name != runner]
        images = {i for e in others for i in (e.get("image"), (e.get("build") or {}).get("image")) if i}
        for env, was in ((a, b), (a.get("build") or {}, b.get("build") or {})):
            if env.get("image") != was.get("image") and env.get("image") not in images:
                problems.append("runner.yaml: an image that no other runner uses")
        if a["kind"] != b["kind"] or (a.get("build") or {}).get("binaries") != (b.get("build") or {}).get("binaries"):
            problems.append("runner.yaml: the kind of the environment and the build tools stay as they are")
    except (yaml.YAMLError, KeyError, TypeError, AttributeError, OSError) as e:
        problems.append(f"runner.yaml cannot be read: {e!r}")
    if SETTINGS in changed:
        problems += settings_problems(before(SETTINGS), (root / SETTINGS).read_text(encoding="utf-8"), item)
    added = 0
    for path in changed:
        text = (root / path).read_bytes()
        if b"\0" in text or len(text) > 400_000:
            problems.append(f"{path}: not a text file of a reasonable size")
            continue
        diff = git("diff", "-U0", "HEAD", "--", path, root=root)
        lines = ([x[1:] for x in diff.splitlines() if x.startswith("+") and not x.startswith("+++")] if diff else
                 text.decode("utf-8", "replace").splitlines())
        if Path(path).name not in LOCKS:
            added += len(lines)
        if any(EMAIL.search(x) for x in lines):
            problems.append(f"{path}: an added line carries an e-mail address")
        if path.endswith(".py"):
            try:
                ast.parse(text)
            except SyntaxError as e:
                problems.append(f"{path}: {e}")
    if added > MAX_ADDED_LINES:
        problems.append(f"{added} added lines, more than the {MAX_ADDED_LINES} allowed")
    return problems


def settings_problems(old: dict, text: str, item: dict) -> list[str]:
    """Of settings.yaml, only the texts under `differences` that name the runner's project may change."""
    try:
        new = yaml.safe_load(text)
        pairs = [([dict(m) for m in side["metrics"]], {k: v for k, v in side.items() if k != "metrics"})
                 for side in (old, new)]
        texts = [[[str(t) for t in m.pop("differences", None) or []] for m in metrics] for metrics, _ in pairs]
    except (yaml.YAMLError, KeyError, TypeError, AttributeError) as e:
        return [f"{SETTINGS} cannot be read: {e}"]
    if pairs[0] != pairs[1]:
        return [f"{SETTINGS}: only the texts under `differences` may change"]
    others = [[[t for t in entry if item["name"] not in t] for entry in side] for side in texts]
    if others[0] != others[1]:
        return [f"{SETTINGS}: only texts on {item['name']} may change"]
    return []


# --- Publishing ---------------------------------------------------------------------------------------------------

def one_line(text: object, limit: int = 600) -> str:
    """A text of others for a public note or an issue: one line, no address, cut at a word."""
    line = " ".join(EMAIL.sub("[address]", str(text or "")).split())
    return line if len(line) <= limit else line[:limit].rsplit(" ", 1)[0] + " …"


def note(item: dict) -> str:
    """The sentence of the update note on a new version."""
    head = (f"The validation runs {item['name']} {item['to']}" if item["from"] != item["to"] else
            f"The validation runs {item['name']}, {item['to']}, at its current state")
    before = f" in place of {item['from']}" if item["from"] != item["to"] else ""
    if item["verdict"] == "same":
        return f"{head}{before}: its values are the same within 0.1 %."
    return f"{head}{before}. {one_line(item.get('public_note') or 'Some of its values have changed.')}"


def update_title(items: list[dict]) -> str:
    names = [f"{i['name']} {i['to']}" for i in items]
    title = f"{' and '.join(names)} in the validation"
    return title if len(names) <= 2 and len(title) <= 80 else "new versions in the validation"


def write_stopped(items: list[dict], day: str) -> None:
    """Record versions that were given up, so that they are not tried again."""
    head = ("# Versions of projects that the validation does not run: a run of them failed, or their values changed "
            "without an\n# explanation that could be checked. They are not tried again. To try one again, delete its "
            "entry and run the\n# Review workflow with `validation` (docs/maintaining/validation.md). Written by "
            "validation/upkeep.py.\n")
    entries = stopped() + [
        {"runner": i["runner"], "version": i["to"], **({"commit": i["commit"]} if i["commit"] else {}), "date": day,
         "reason": one_line(i.get("summary") or i.get("problem"))} for i in items]
    out = io.StringIO()
    yaml.safe_dump(entries, out, sort_keys=False, allow_unicode=True, width=116)
    STOPPED.write_text(head + out.getvalue(), encoding="utf-8")


def issue(item: dict, run_url: str) -> tuple[str, str]:
    """The title and the text of the issue that tells the owner about a version that was given up."""
    if item.get("pull_request"):
        return f"Validation: {item['name']}, {item['to']}", (
            f"{item['summary']} The validation still runs it as `{item['runner']}`, at the commit it had. Decide "
            "whether this runner stays, or is removed or replaced by a release that holds the change.\n")
    title = f"Validation: {item['name']} {item['to']} is not run"
    why = one_line(item.get("summary") or item.get("problem"), 1200)
    changed = [f"- `{c['metric']}`, {c['quantity']}: {c['differ']} values differ"
               + (f", by up to {min(c['largest'], 1e6):.2%}" if c["differ"] and c["largest"] < 1e6 else "")
               + (f"; {c['lost']} samples have no value any more" if c["lost"] else "")
               for c in item.get("changes") or []]
    lines = [f"**{item['name']}** (`{item['runner']}`) is at version {item['to']}"
             + (f" ([release]({item['url']}))" if item["url"] else "")
             + f". The validation stays at {item['from']}.", "",
             re.sub(r"(?<![\w/])([@#])(?=\w)", "\\1\u200b", why), "",  # notifies nobody, links no other issue
             *([*changed[:12], ""] if changed else []),
             *([f"[Workflow run]({run_url}).", ""] if run_url else []),
             "This version is not tried again. To try it again, delete its entry in `data/validation/stopped.yaml` and "
             "run the Review workflow with *validation*. The next version is tried as usual."]
    return title, "\n".join(lines) + "\n"


def accepted(item: dict) -> bool:
    return (item["verdict"] == "same" and item["decision"] != "stop") or (
        item["verdict"] == "changed" and item["decision"] == "publish")


def read_items(state: dict) -> tuple[list[dict], list[dict], list[dict]]:
    """The items of a state in three groups: those to publish, those that were given up, and those that no check
    has decided on (they are tried again at the next check)."""
    publish = [i for i in state["items"] if accepted(i)]
    given_up = [i for i in state["items"] if i["decision"] == "stop"]
    return publish, given_up, [i for i in state["items"] if i not in publish and i not in given_up]


def commit(message: str, paths: list[str]) -> bool:
    """Commit the changes of some paths in the name that git is configured with; False when there are none."""
    subprocess.run(["git", "add", "-A", "--", *paths], cwd=ROOT, check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
        return False
    subprocess.run(["git", "commit", "-q", "-F", "-"], cwd=ROOT, check=True, input=message.encode())
    return True


def checks() -> str:
    """The end of the output of the data check and the tests when one fails, else an empty text."""
    for command in (["scripts/build.py", "--check"], ["-m", "unittest", "discover", "-s", "tests"]):
        result = subprocess.run([sys.executable, *command], cwd=ROOT, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        if result.returncode:
            return result.stdout.strip()[-3000:] or f"{command[0]} failed"
    return ""


def publish_one(state: dict, item: dict, raw: Path, inputs: Path, run_url: str) -> str:
    """Commit the runner of a new version and its results, each in a commit of its own, as the results name the
    commit of the harness that made them. Returns why this was not possible, with nothing committed, or ""."""
    runner = item["runner"]
    start = git("rev-parse", "HEAD").strip()
    try:
        apply(state, runner)
        problems = guard(item)
        if problems:
            raise Problem("; ".join(problems))
        commit(f"Validation: runner of {item['name']} {item['to']}\n",
               [f"validation/runners/{runner}", SETTINGS])
        output = find_raw(raw, runner, item["rounds"])
        if output is None:
            raise Problem("the output of the run is missing")
        collect.collect(runner, output, inputs / "manifest.json", run_url=run_url)
        failed = checks()
        if failed:
            raise Problem(f"the checks of the website failed: {failed}")
        commit(f"Validation: results of {item['name']} {item['to']}\n\nRun: {run_url}\n",
               ["data/validation/results", "data/validation/inputs.json"])
        return ""
    except (Problem, Later, SystemExit, OSError) as e:
        print(f"{runner}: {e}", file=sys.stderr)
        git("reset", "-q", "--hard", start)
        git("clean", "-fdq", "--", f"validation/runners/{runner}")
        if isinstance(e, Later):
            raise
        return str(e)


def publish(state: dict, raw: Path, inputs: Path, run_url: str, bump_version: Callable[..., str]) -> dict:
    """Publish what was accepted on the current commit, and record what was given up. Returns `version` (the new
    version of the website, or ""), `title` and `issues` (title and text of each)."""
    accepted_, given_up, _ = read_items(state)
    done = []
    for item in accepted_:
        try:
            problem = publish_one(state, item, raw, inputs, run_url)
        except Later:
            continue  # tried again at the next check
        if problem:
            item.update(decision="stop", summary=f"The new results could not be published: {one_line(problem, 900)}")
            given_up.append(item)
        else:
            done.append(item)
    given_up = [i for i in given_up if not was_stopped(i["runner"], i["to"], i["commit"])]
    if given_up:
        write_stopped(given_up, state["date"])
    out = {"version": "", "title": "", "issues": [issue(i, run_url) for i in given_up]}
    if done:
        out["title"] = update_title(done)
        out["version"] = bump_version(ROOT, state["date"], [note(i) for i in done], out["title"])
    return out


def summary(state: dict) -> str:
    """What became of each runner so far, as a list in Markdown for the page of the workflow run."""
    lines = [f"- To try again after the next Refresh: {w}" for w in state.get("waiting") or []]
    if not state["items"] and not lines:
        return "Every runner is at the latest version of its project."
    for i in state["items"]:
        worst = max((c["largest"] for c in i.get("changes") or []), default=0.0)
        what = {"same": "values the same within 0.1 %", "failed": "the run failed", "changed": "values differ"
                + (f" by up to {worst:.2%}" if 0 < worst < 1e6 else "")}.get(i["verdict"], "to run")
        then = {"publish": "accepted", "run_again": "corrected, to run once more", "stop": "given up"}.get(
            i["decision"], "")
        lines.append(f"- {i['name']} (`{i['runner']}`), {i['from']} to {i['to']}: "
                     + "; ".join(filter(None, [what if i["decision"] != "stop" or i["verdict"] else "", then]))
                     + (f". {one_line(i.get('summary'))}" if i.get("summary") else ""))
    return "\n".join(lines)
