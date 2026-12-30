"""Tests for the upkeep of the validation: validation/lisqm_validation/upkeep.py on a copy of one runner and its
results in a git repository of its own, and scripts/validation_agent.py without the API. Nothing is fetched, and no
code of a project runs. They need NumPy, from validation/requirements.txt, and are skipped without it."""

from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "validation"), str(ROOT / "tests")]

try:
    import numpy  # noqa: F401
except ImportError:
    numpy = None

NEEDS = "the harness needs NumPy and SciPy (pip install -r validation/requirements.txt)"
RUNNER, PROJECT = "soneflow", "soneflow"  # one metric; a source on GitHub with release tags
NEW = "b" * 40
FOLDER = f"validation/runners/{RUNNER}"


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args], cwd=root, check=True,
                          capture_output=True, text=True).stdout.strip()


def small_repository(folder: Path) -> tuple[Path, ModuleType]:
    """A repository with the harness, one runner, its project and its results; and the upkeep module that works on
    it (the harness finds its files from where it is)."""
    root = folder / "repo"
    ignore = shutil.ignore_patterns("__pycache__")
    for name in ("validation/lisqm_validation", FOLDER):
        shutil.copytree(ROOT / name, root / name, ignore=ignore)
    for name in ("data/validation/settings.yaml", "data/validation/samples.yaml", "data/validation/inputs.json",
                 f"data/validation/results/{RUNNER}.json", f"data/projects/{PROJECT}.yaml", "data/site.yaml",
                 "data/updates.yaml", "CITATION.cff", "validation/README.md", "docs/maintaining/validation.md"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, root / name)
    (root / "data/snapshot.json").write_text(json.dumps({"projects": {PROJECT: {"github": {"latest_release": {
        "tag": "v999.1.0", "url": "https://github.com/a/b/releases/tag/v999.1.0"}}}}}), encoding="utf-8")
    shutil.copyfile(ROOT / ".gitignore", root / ".gitignore")
    git(root, "init", "-q")
    git(root, "config", "user.name", "t")
    git(root, "config", "user.email", "t@example.org")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "start")
    name = "lisqm_validation_copy"
    for old in [m for m in sys.modules if m.split(".")[0] == name]:
        del sys.modules[old]
    where = root / "validation" / "lisqm_validation"
    spec = importlib.util.spec_from_file_location(name, where / "__init__.py", submodule_search_locations=[str(where)])
    package = importlib.util.module_from_spec(spec)
    sys.modules[name] = package
    spec.loader.exec_module(package)
    return root, importlib.import_module(f"{name}.upkeep")


def no_answer(path: str) -> None:
    return None


@unittest.skipIf(numpy is None, NEEDS)
class VersionsTest(unittest.TestCase):
    """Which version a runner should be at."""

    def setUp(self) -> None:
        from lisqm_validation import upkeep
        self.up = upkeep

    def spec(self, version: str, **source: str) -> dict:
        return {"project": PROJECT, "version": version, "source": source}

    def test_newer(self) -> None:
        for version, than, expected in (("v1.2.10", "1.2.9", True), ("1.2.0", "v1.2", False), ("1.1", "1.2", False),
                                        ("v0.7.0", "0.7.0", False), ("v1.0", "commit 1a2b3c4", True)):
            self.assertEqual(self.up.newer(version, than), expected, (version, than))

    def test_release_package_and_tags(self) -> None:
        snapshot = {"projects": {PROJECT: {"packages": {"pypi:x": {"version": "2.0"}},
                                           "github": {"latest_release": {"tag": "v1.1", "url": "u"}}}}}
        github = {"git": "https://github.com/a/b", "ref": "v1.0", "commit": "a" * 40}
        target = lambda spec, snap=snapshot, ask=no_answer: self.up.target(spec, snap, ask)  # noqa: E731
        self.assertEqual(target(self.spec("1.0", **github)), {"version": "v1.1", "ref": "v1.1", "url": "u"})
        self.assertIsNone(target(self.spec("1.1", **github)))
        self.assertEqual(target(self.spec("1.9", package="pypi:x==1.9"))["version"], "2.0")
        self.assertIsNone(target(self.spec("1.0", archive="https://example.org/a.zip", sha256="0")))
        # Tags are asked for only where there is no release, and only tags that are version numbers count.
        tags = [{"name": n} for n in ("v1.9", "v1.10", "nightly", "v2.0rc1")]
        self.assertEqual(target(self.spec("v1.0", **github), {}, lambda path: tags)["version"], "v1.10")
        self.assertIsNone(target(self.spec("v1.0", **github), {}))

    def test_pull_requests(self) -> None:
        spec = self.spec("PR #9", git="https://github.com/a/b", ref="refs/pull/9/head", commit="a" * 40)
        ask = lambda answer: self.up.target(spec, {}, lambda path: answer)  # noqa: E731
        self.assertIsNone(ask({"state": "open", "head": {"sha": "a" * 40}}))
        self.assertEqual(ask({"state": "open", "head": {"sha": NEW}})["commit"], NEW)
        merged = ask({"state": "closed", "merged_at": "2026-12-01T00:00:00Z"})
        self.assertIn("merged on 2026-12-01", merged["owner"])
        self.assertIsNone(ask(None))

    def test_differences_of_values(self) -> None:
        blocks = {"m": {"quantities": [{"id": "X"}]}, "t": {"quantities": [{"id": "L", "level": True}]}}
        old = {"m": {"values": {"a": {"X": 10.0}, "b": {"X": 1.0}, "c": {"X": 2.0}}},
               "t": {"values": {"a": {"L": 0.1}, "b": {"L": None}}}}
        new = {"m": {"values": {"a": {"X": 10.009}, "b": {"X": 1.002}, "d": {"X": 3.0}}, "errors": {"c": "E"}},
               "t": {"values": {"a": {"L": 0.1005}, "b": {"L": 4.0}}}}
        with mock.patch.object(self.up.collect, "blocks", return_value=blocks):
            self.assertEqual(self.up.value_changes(old, old), [])
            rows = self.up.value_changes(new, old)
        self.assertEqual([(r["metric"], r["differ"], r["lost_samples"], r["gained_samples"]) for r in rows],
                         [("m", 1, {"c": "E"}, ["d"]), ("t", 1, {}, [])])
        self.assertEqual(rows[0]["samples"], [{"sample": "b", "before": 1.0, "after": 1.002}])
        self.assertEqual(rows[1]["samples"], [{"sample": "b", "before": None, "after": 4.0}])

    def test_end_of_a_log(self) -> None:
        log = ("\ufeff2026-12-30T01:02:03.1234567Z start\n2026-12-30T01:02:04.1Z \x1b[31mValueError: x\x1b[0m\n"
               "2026-12-30T01:02:05.1Z ##[error]Process completed with exit code 1.\n2026-12-30T01:02:06.1Z Post\n")
        self.assertEqual(self.up.tidy_log(log), "start\nValueError: x\n##[error]Process completed with exit code 1.")


@unittest.skipIf(numpy is None, NEEDS)
class UpkeepTest(unittest.TestCase):
    """From a new release to its results, with a made-up output in place of a run."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.root, self.up = small_repository(self.folder)
        self.enterContext(mock.patch.object(self.up, "tag_commit", return_value=NEW))
        self.enterContext(mock.patch.object(self.up, "release_notes", return_value="Faster."))
        self.old = json.loads((self.root / f"data/validation/results/{RUNNER}.json").read_text(encoding="utf-8"))
        self.metric = next(iter(self.old["metrics"]))
        self.version = self.old["version"]  # not written out here: the runner moves to new versions
        self.inputs, self.logs = self.folder / "inputs", self.folder / "logs"
        self.inputs.mkdir()
        self.logs.mkdir()
        shutil.copyfile(self.root / "data/validation/inputs.json", self.inputs / "manifest.json")

    def enterContext(self, context):  # as TestCase.enterContext, which Python 3.10 does not have
        result = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        return result

    def plan(self) -> dict:
        state = self.up.plan([], "2027-01-02", no_answer)
        self.up.save_state(state, self.folder / "state-1")
        return self.up.load_state(self.folder / "state-1")

    def output(self, state: dict, rounds: int = 1, factor: float = 1.0, errors: dict | None = None) -> Path:
        """What a run of the runner of this state would leave: the published values, times a factor."""
        raw = self.folder / "raw"
        where = raw / f"{'again-' if rounds > 1 else ''}raw-{RUNNER}"
        where.mkdir(parents=True, exist_ok=True)
        manifest = json.loads((self.inputs / "manifest.json").read_text(encoding="utf-8"))
        values = {} if errors else {s: {q: v * factor for q, v in x.items()}
                                    for s, x in self.old["metrics"][self.metric]["values"].items()}
        self.up.apply(state, RUNNER)
        made = self.up.runners.made_by(self.up.runners.load(RUNNER), manifest["samples"], "container")
        self.up.undo(RUNNER)
        (where / f"{RUNNER}.json").write_text(json.dumps({
            "runtime": "Python 3.13", "platform": "Linux", "packages": {}, "date": "2027-01-02", "made": made,
            "values": {self.metric: values}, "errors": {self.metric: errors or {}}}), encoding="utf-8")
        return raw

    def judge(self, state: dict, raw: Path) -> dict:
        with contextlib.redirect_stderr(io.StringIO()):
            self.up.judge(state, raw, self.inputs, self.logs)
        return state["items"][0]

    def publish(self, state: dict, checks: str = "") -> dict:
        from review_guard import bump_version
        with mock.patch.object(self.up, "checks", return_value=checks), contextlib.redirect_stderr(io.StringIO()):
            return self.up.publish(state, self.folder / "raw", self.inputs, "https://example.org/run/7", bump_version)

    def test_plan_moves_the_runner_and_leaves_the_tree_as_it_was(self) -> None:
        before = (self.root / FOLDER / "runner.yaml").read_text(encoding="utf-8")
        state = self.plan()
        item = state["items"][0]
        self.assertEqual((item["to"], item["commit"], item["verdict"], item["notes"]), ("999.1.0", NEW, "", "Faster."))
        self.assertEqual(git(self.root, "status", "--porcelain"), "")
        self.up.apply(state, RUNNER)
        after = (self.root / FOLDER / "runner.yaml").read_text(encoding="utf-8")
        self.assertEqual(self.up.guard(item), [])
        changed = [(a, b) for a, b in zip(before.splitlines(), after.splitlines()) if a != b]
        self.assertEqual([b.strip() for _, b in changed], ["version: 999.1.0", "ref: v999.1.0", f"commit: {NEW}"])
        self.assertEqual(len(before.splitlines()), len(after.splitlines()))

    def test_a_version_like_a_number_stays_text(self) -> None:
        self.assertEqual(yaml.safe_load(self.up._set("version: 0.9\n", "version", "1.10")), {"version": "1.10"})

    def test_same_values_are_published_without_a_check(self) -> None:
        state = self.plan()
        item = self.judge(state, self.output(state, factor=1.0005))
        self.assertEqual((item["verdict"], self.up.open_items(state)), ("same", []))
        result = self.publish(state)
        self.assertEqual((result["title"], result["issues"]), (f"{item['name']} 999.1.0 in the validation", []))
        subjects = git(self.root, "log", "--format=%s").splitlines()
        self.assertEqual([s.split(" of ")[0] for s in subjects], ["Validation: results", "Validation: runner", "start"])
        new = json.loads((self.root / f"data/validation/results/{RUNNER}.json").read_text(encoding="utf-8"))
        self.assertEqual((new["version"], new["source"]["commit"], new["run"], new["date"]),
                         ("999.1.0", NEW, "https://example.org/run/7", "2027-01-02"))
        self.assertEqual(new["harness"], git(self.root, "rev-parse", "HEAD~1"))  # the commit of the runner
        note = yaml.safe_load((self.root / "data/updates.yaml").read_text(encoding="utf-8"))[0]
        self.assertIn(result["version"], note["title"])
        self.assertIn("same within 0.1 %", note["body"])

    def test_other_values_wait_for_a_decision(self) -> None:
        state = self.plan()
        item = self.judge(state, self.output(state, factor=1.01))
        self.assertEqual((item["verdict"], len(self.up.open_items(state))), ("changed", 1))
        self.assertAlmostEqual(item["changes"][0]["largest"], 0.01, places=3)
        self.assertLessEqual(len(item["changes"][0]["samples"]), self.up.MAX_LISTED)
        untouched = copy.deepcopy(state)
        self.assertEqual(self.publish(untouched), {"version": "", "title": "", "issues": []})  # no decision: later
        item.update(decision="publish", public_note="Its values are 1 % higher ([release](https://example.org)).")
        self.assertTrue(self.publish(state)["version"])
        note = yaml.safe_load((self.root / "data/updates.yaml").read_text(encoding="utf-8"))[0]
        self.assertIn(f"in place of {self.version}. Its values are 1 % higher", note["body"])

    def test_a_failed_run_is_corrected_once_and_then_given_up(self) -> None:
        state = self.plan()
        (self.logs / f"{RUNNER}.txt").write_text("2026-12-30T01:02:04.1Z error: no such function\n", encoding="utf-8")
        item = self.judge(state, self.folder / "raw")
        self.assertEqual(item["verdict"], "failed")
        self.assertIn("no such function", item["problem"])
        item.update(decision="run_again", summary="The function was renamed.")
        item = self.judge(state, self.output(state, 2, errors={"sine-1k-40": "TypeError: x"}))
        self.assertEqual((item["rounds"], item["decision"]), (2, "stop"))
        self.assertIn("The function was renamed. After this correction the run failed again", item["summary"])
        result = self.publish(state)
        self.assertEqual((result["version"], len(result["issues"])), ("", 1))
        self.assertIn("999.1.0 is not run", result["issues"][0][0])
        self.assertEqual(git(self.root, "log", "--format=%s"), "start")
        stopped = yaml.safe_load((self.root / "data/validation/stopped.yaml").read_text(encoding="utf-8"))
        self.assertEqual([(e["runner"], e["version"]) for e in stopped], [(RUNNER, "999.1.0")])
        self.assertEqual(self.up.plan([], "2027-02-02", no_answer)["items"], [])  # never tried again
        self.assertTrue(self.up.was_stopped(RUNNER, "v999.1.0"))
        self.assertFalse(self.up.was_stopped(RUNNER, "v999.1.1") or self.up.was_stopped("other", "999.1.0"))

    def test_items_outside_the_second_round_stay_as_they_are(self) -> None:
        state = self.plan()
        self.judge(state, self.output(state))
        self.assertEqual(self.judge(state, self.folder / "nothing")["verdict"], "same")

    def test_results_that_fail_the_tests_are_not_published(self) -> None:
        state = self.plan()
        self.judge(state, self.output(state))
        result = self.publish(state, checks="FAIL: test_x @someone")
        self.assertEqual((result["version"], len(result["issues"])), ("", 1))
        self.assertNotIn("@someone", result["issues"][0][1])  # nobody is notified
        self.assertIn("FAIL: test_x", result["issues"][0][1])
        self.assertEqual(git(self.root, "log", "--format=%s"), "start")
        self.assertEqual(git(self.root, "status", "--porcelain", "--", "validation", "data/validation/results"), "")

    def test_a_version_that_cannot_be_had_yet_is_left_for_later(self) -> None:
        with mock.patch.object(self.up, "tag_commit", side_effect=self.up.Later("no answer")), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.up.plan([], "2027-01-02", no_answer)["items"], [])
        with mock.patch.object(self.up, "tag_commit", side_effect=self.up.Problem("no such tag")):
            item = self.up.plan([], "2027-01-02", no_answer)["items"][0]
        self.assertEqual((item["verdict"], self.up.open_items({"items": [item]})), ("failed", [item]))

    def test_a_fault_of_the_tool_gives_up_no_version(self) -> None:
        with mock.patch.object(self.up, "tag_commit", side_effect=PermissionError("not permitted")), \
                contextlib.redirect_stderr(io.StringIO()):
            state = self.up.plan([], "2027-01-02", no_answer)
        self.assertEqual((state["items"], state["problem"]),
                         ([], f"{RUNNER}: PermissionError('not permitted')"))
        self.assertIn("To try again after the next Refresh", self.up.summary(state))
        self.assertEqual(git(self.root, "status", "--porcelain"), "")

    def test_a_julia_package_of_the_same_author_moves_along(self) -> None:
        folder = self.folder / "julia"
        folder.mkdir()
        project = folder / "Project.toml"
        project.write_text('[compat]\nJSON = "1"\nOwn = "=0.6.0"\nOther = "=0.3.0"\n', encoding="utf-8")
        seen = []

        def lock(_: str) -> None:
            text = project.read_text(encoding="utf-8")
            seen.append(re.findall(r'Other = "(.*)"', text)[0])
            if seen[-1] == "=0.3.0":
                raise subprocess.CalledProcessError(1, "docker", stderr="Unsatisfiable")
            (folder / "Manifest.toml").write_text('[[deps.Other]]\nversion = "0.4.0"\n', encoding="utf-8")

        with mock.patch.object(self.up.runners, "lock", side_effect=lock):
            self.up._relock_julia("own-jl", folder, "Own")
            self.assertEqual(seen, ["=0.3.0", ">= 0.3.0", "=0.4.0"])
            self.assertEqual(project.read_text(encoding="utf-8"),
                             '[compat]\nJSON = "1"\nOwn = "=0.6.0"\nOther = "=0.4.0"\n')
            self.up._relock_julia("own-jl", folder, "Own")  # nothing to loosen when it fits
        self.assertEqual(seen[3:], ["=0.4.0"])

    def test_guard(self) -> None:
        item = self.plan()["items"][0]
        runner, settings = self.root / FOLDER / "runner.yaml", self.root / "data/validation/settings.yaml"

        def problems(path: Path, change) -> str:
            text = path.read_text(encoding="utf-8")
            path.write_text(change(text), encoding="utf-8")
            found = " ".join(self.up.guard(item))
            path.write_text(text, encoding="utf-8")
            return found

        def released(text: str) -> str:
            commit = self.old["source"]["commit"]
            return self.up._set(text, "version", "999.1.0").replace(commit, NEW)

        self.assertEqual(problems(runner, released), "")
        self.assertIn("the version is 999.1.0", problems(runner, lambda t: t + "\n"))
        for change, said in ((lambda t: t.replace("git: https://github.com/", "git: https://github.com/x"),
                              "its source stay"),
                             (lambda t: t.replace("iso-532-1-2017", "din-45631-1991"), "their editions"),
                             (lambda t: t.replace('"run.py"]', '"other.py"]'), "`command` stays"),
                             (lambda t: t.replace("image: python:", "image: some/python:"), "an image that no other"),
                             (lambda t: t.replace("url: https://files", "url: https://other"), "the build tools"),
                             (lambda t: t + "# mail someone@example.org\n", "e-mail"), (lambda t: t + "a: [", "read")):
            self.assertIn(said, problems(runner, lambda t, change=change: change(released(t))))
        runner.write_text(released(runner.read_text(encoding="utf-8")), encoding="utf-8")
        self.assertIn("only the files of", problems(self.root / "CITATION.cff", lambda t: t + "x"))
        self.assertIn("run.py", problems(self.root / FOLDER / "run.py", lambda t: t + "def (\n"))
        self.assertIn("only the texts under", problems(settings, lambda t: t.replace("name:", "names:", 1)))

        def differences(name: str):
            return lambda text: text.replace("    differences:\n", f"    differences:\n      - {name} differs.\n", 1)

        self.assertEqual(problems(settings, differences(item["name"])), "")
        self.assertIn("only texts on", problems(settings, differences("MoSQITo")))
        (self.root / FOLDER / "run.py").unlink()
        self.assertIn("not removed", " ".join(self.up.guard(item)))

    def test_the_owner_is_told_about_a_merged_pull_request_once(self) -> None:
        item = {"runner": "r", "name": "Alpha", "to": "PR #9, merged", "from": "PR #9", "commit": "", "url": "",
                "verdict": "", "decision": "stop", "pull_request": True, "summary": "It was merged."}
        result = self.publish({"items": [item], "patches": {}, "date": "2027-01-02"})
        self.assertEqual(result["issues"][0][0], "Validation: Alpha, PR #9, merged")
        self.assertEqual(self.publish({"items": [item], "patches": {}, "date": "2027-01-02"})["issues"], [])

    # --- The check of a run that failed or changed (scripts/validation_agent.py) ----------------------------------

    def decide(self, state: dict, *replies: SimpleNamespace, last: bool = False):
        """The item after one conversation with these replies, and the client with its requests."""
        import review_agent
        import validation_agent
        from test_review import FakeClient
        client = FakeClient(list(replies))
        with mock.patch.object(validation_agent, "upkeep", self.up), \
                mock.patch.object(review_agent, "check_data", return_value=(True, "OK")):
            checker = validation_agent.Checker(client, review_agent.Repositories(self.folder), review_agent.Budget(9),
                                               ["claude-opus-6"], self.root, errors=((), ()))
            checker.decide(state, state["items"][0])
        return state["items"][0], client

    def test_new_values_are_accepted_with_a_note(self) -> None:
        from test_review import block, reply
        state = self.plan()
        self.judge(state, self.output(state, factor=1.02))
        report = lambda **x: reply(block("tool_use", id="r", name="report_check", input=x))  # noqa: E731
        end = reply(block("text", text="Done."), stop="end_turn")
        item, client = self.decide(
            state, report(decision="publish", summary="A fix."),
            report(decision="publish", summary="A fix.", public_note="Found by automated review."),
            report(decision="run_again", summary="Again."),
            report(decision="publish", summary="A fix.", public_note="Its values are 2 % higher."), end)
        self.assertEqual((item["decision"], item["public_note"]), ("publish", "Its values are 2 % higher."))
        errors = [r["messages"][-1]["content"][0]["content"] for r in client.requests[1:4]]
        self.assertIn("needs a public_note", errors[0])
        self.assertIn("nothing on how", errors[1])
        self.assertIn("The runner is unchanged", errors[2])
        first = client.requests[0]
        self.assertEqual((first["model"], first["output_config"]), ("claude-opus-6", {"effort": "high"}))
        self.assertIn('"largest": 0.0', first["messages"][0]["content"])
        self.assertEqual(git(self.root, "status", "--porcelain"), "")

    def test_a_correction_travels_with_the_state(self) -> None:
        from test_review import block, reply
        state = self.plan()
        self.judge(state, self.folder / "raw")
        edit = lambda path, id: block("tool_use", id=id, name="str_replace_based_edit_tool", input={  # noqa: E731
            "command": "insert", "path": path, "insert_line": 0, "insert_text": "# corrected"})
        item, client = self.decide(
            state, reply(edit(f"{FOLDER}/run.py", "a"), edit(f"{FOLDER}/requirements.txt", "b"),
                         edit("scripts/x.py", "c")),
            reply(block("tool_use", id="d", name="check_runner", input={})),
            reply(block("tool_use", id="r", name="report_check", input={"decision": "run_again", "summary": "Fix."})),
            reply(stop="end_turn"))
        results = client.requests[1]["messages"][-1]["content"]
        self.assertEqual([bool(r.get("is_error")) for r in results], [False, True, True])
        self.assertEqual(client.requests[2]["messages"][-1]["content"][0]["content"], "No problem found.")
        self.assertEqual((item["decision"], item["summary"]), ("run_again", "Fix."))
        self.assertIn(b"+# corrected", state["patches"][RUNNER])
        self.assertIn(b"+version: 999.1.0", state["patches"][RUNNER])
        # The second run gives other values: a last short check, which can only accept or stop.
        self.judge(state, self.output(state, 2, factor=1.5))
        item, client = self.decide(
            state, reply(edit(f"{FOLDER}/run.py", "a")),
            reply(block("tool_use", id="r", name="report_check", input={"decision": "run_again", "summary": "x"})),
            reply(block("tool_use", id="s", name="report_check", input={"decision": "stop", "summary": "Unclear."})),
            reply(stop="end_turn"))
        self.assertTrue(client.requests[1]["messages"][-1]["content"][0]["is_error"])
        self.assertIn("second and last run", client.requests[2]["messages"][-1]["content"][0]["content"])
        self.assertEqual(client.requests[0]["output_config"], {"effort": "medium"})
        self.assertEqual((item["decision"], item["summary"]), ("stop", "Unclear."))

    def test_without_the_api_the_version_waits(self) -> None:
        import validation_agent
        state = self.plan()
        self.judge(state, self.folder / "raw")
        self.up.save_state(state, self.folder / "judged")
        refused = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(
            stream=mock.Mock(side_effect=PermissionError("Token exchange failed")))))
        with mock.patch.object(validation_agent, "upkeep", self.up), \
                mock.patch.object(validation_agent, "REPO_ROOT", self.root), \
                mock.patch.object(validation_agent.base, "make_client", return_value=refused), \
                mock.patch.object(validation_agent.base, "api_errors", return_value=((), ())), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(validation_agent.main(["--state", str(self.folder / "judged"), "--out",
                                                    str(self.folder / "decided")]), 0)
        self.assertIn("problem=PermissionError: Token exchange failed", out.getvalue())
        self.assertEqual(self.up.load_state(self.folder / "decided")["items"][0]["decision"], "")
        self.assertEqual(git(self.root, "status", "--porcelain"), "")

    def test_a_check_without_a_result_stops_the_version(self) -> None:
        from test_review import reply
        state = self.plan()
        self.judge(state, self.folder / "raw")
        item, _ = self.decide(state, reply(stop="refusal"))
        self.assertEqual(item["decision"], "stop")
        import review_agent
        with mock.patch.object(review_agent.Budget, "exceeded", True):  # nothing was asked: tried again later
            state["items"][0]["decision"] = ""
            item, client = self.decide(state)
        self.assertEqual((item["decision"], client.requests), ("", []))


@unittest.skipIf(numpy is None, NEEDS)
class ModelTest(unittest.TestCase):
    def test_the_newest_opus_first(self) -> None:
        import validation_agent as agent

        def client(*ids: str) -> SimpleNamespace:
            return SimpleNamespace(models=SimpleNamespace(list=lambda **_: [SimpleNamespace(id=i) for i in ids]))

        known = list(agent.KNOWN)
        self.assertEqual(agent.models(client("claude-opus-6", "claude-opus-5-10", "claude-opus-5-6", "claude-fable-9",
                                             "claude-opus-4-5-20251101")), ["claude-opus-6", *known])
        self.assertEqual(agent.models(client("claude-opus-5-5")), known)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(agent.models(SimpleNamespace()), known)

    def test_a_model_that_is_refused_is_replaced(self) -> None:
        import validation_agent as agent

        class Refused(Exception):
            status_code = 400

        checker = agent.Checker(None, None, agent.base.Budget(5), ["claude-opus-9", *agent.KNOWN], errors=((), ()))
        checker.budget = agent.Spending(4, checker.run_budget, 2.0)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertTrue(checker.other_model(Refused()))
        self.assertEqual((checker.model, checker.budget.factor), (agent.KNOWN[0], 1.0))
        self.assertFalse(checker.other_model(Exception()))

    def test_spending_counts_for_the_run(self) -> None:
        import validation_agent as agent
        run = agent.base.Budget(5)
        usage = SimpleNamespace(input_tokens=1_000_000, output_tokens=0)
        agent.Spending(4, run, 2.0).add(usage)
        self.assertAlmostEqual(run.spent, 2 * agent.base.PRICES["input_tokens"])
        self.assertTrue(agent.Spending(4, run).exceeded)


class WorkflowsTest(unittest.TestCase):
    """What the permissions of the workflows rest on."""

    def load(self, name: str) -> dict:
        return yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8"))

    def test_jobs_that_run_projects_have_no_rights(self) -> None:
        compute = self.load("compute.yml")
        self.assertEqual(compute["permissions"], {"contents": "read"})
        self.assertFalse(any("permissions" in job for job in compute["jobs"].values()))
        for name in ("upkeep.yml", "validation.yml"):
            for job in self.load(name)["jobs"].values():
                if job.get("uses", "").endswith("compute.yml"):
                    self.assertEqual(job.get("permissions", {"contents": "read"}), {"contents": "read"})

    def test_the_job_that_asks_claude_cannot_write(self) -> None:
        jobs = self.load("upkeep.yml")["jobs"]
        for name in ("check", "check-again"):
            self.assertEqual({k for k, v in jobs[name]["permissions"].items() if v == "write"}, {"id-token"})
        self.assertNotIn("id-token", jobs["publish"]["permissions"])
        self.assertTrue(re.search(r"contains\(inputs\.runners, '@'\)", jobs["publish"]["if"]))


if __name__ == "__main__":
    unittest.main()
