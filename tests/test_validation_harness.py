"""Checks on the harness of LISQM's own runs (validation/run.py, validation/lisqm_validation, the adapters): the
commit that collect records, the day of a run, the metrics each sample is run for, the checksum of a set of inputs,
and the comparison of a run with the published results. Most of them need NumPy and SciPy, from
validation/requirements.txt, and are skipped without them; no project's code is run."""

from __future__ import annotations

import hashlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "validation"))

try:
    import numpy as np
    import scipy  # noqa: F401
except ImportError:  # the site's own requirements do not include the harness
    np = None

NEEDS = "the harness needs NumPy and SciPy (pip install -r validation/requirements.txt)"


class CommandLineTest(unittest.TestCase):
    """validation/run.py. Needs no NumPy."""

    def test_help_and_list_need_neither_numpy_nor_scipy(self) -> None:
        blocked = ("import runpy, sys; sys.modules['numpy'] = sys.modules['scipy'] = None; "
                   "sys.argv = ['run.py'] + sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')")
        for command in (["--help"], ["list"]):
            done = subprocess.run([sys.executable, "-c", blocked, *command], cwd=ROOT / "validation",
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("mosqito", done.stdout)

    def test_raw_output_is_a_folder_or_a_file(self) -> None:
        raw_output = runpy.run_path(str(ROOT / "validation" / "run.py"), run_name="lisqm_run")["raw_output"]
        self.assertEqual(raw_output(Path("raw"), "mosqito", ["mosqito"]), Path("raw/mosqito.json"))
        self.assertEqual(raw_output(Path("out/m.json"), "mosqito", ["mosqito"]), Path("out/m.json"))
        with self.assertRaises(SystemExit):
            raw_output(Path("out/m.json"), "mosqito", ["mosqito", "sqat"])


@unittest.skipIf(np is None, NEEDS)
class CollectTest(unittest.TestCase):
    def test_uncommitted_files_of_the_harness(self) -> None:
        from lisqm_validation import collect
        porcelain = "\0".join([
            " M data/validation/samples.yaml",
            " M data/validation/results/mosqito.json",  # written by collect itself
            "?? data/validation/results/new.json",
            " M data/validation/inputs.json",
            " M data/validation/results.yaml",  # not in results/
            " M scripts/build.py",  # not the harness
            " M data/validationx/a.yaml",
            "?? validation/runners/new/",
            "D  validation/sounds/x.wav",
            "R  scripts/moved.py", "validation/moved.py",  # a rename: the new path, then the old one
        ]) + "\0"
        self.assertEqual(collect.uncommitted(porcelain), [
            "data/validation/samples.yaml", "data/validation/results.yaml", "validation/runners/new/",
            "validation/sounds/x.wav", "validation/moved.py"])
        self.assertEqual(collect.uncommitted(""), [])
        self.assertEqual(collect.uncommitted(" M data/validation/inputs.json\0"), [])

    @unittest.skipIf(shutil.which("git") is None, "git is not installed")
    def test_the_commit_of_the_harness(self) -> None:
        from lisqm_validation import collect
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            (root / "validation").mkdir(parents=True)
            (root / "validation" / "run.py").write_text("x = 1\n")
            env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                   "GIT_CEILING_DIRECTORIES": tmp}
            git = ["git", "-c", "user.name=LISQM test", "-c", "user.email=test@example.invalid",
                   "-c", "commit.gpgsign=false"]
            with mock.patch.dict(os.environ, env), mock.patch.object(collect, "ROOT", root):
                self.assertEqual(collect.harness_commit(), "")  # not a git checkout
                for command in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "harness"]):
                    subprocess.run([*git, *command], cwd=root, check=True, capture_output=True)
                head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True,
                                      check=True).stdout.strip()
                self.assertEqual(collect.harness_commit(), head)
                (root / "data" / "validation" / "results").mkdir(parents=True)
                (root / "data" / "validation" / "results" / "mosqito.json").write_text("{}\n")
                (root / "data" / "validation" / "inputs.json").write_text("{}\n")
                self.assertEqual(collect.harness_commit(), head)  # what collect writes itself
                (root / "validation" / "run.py").write_text("x = 2\n")
                with self.assertRaises(SystemExit) as refused:
                    collect.harness_commit()
                self.assertIn("validation/run.py", str(refused.exception.code))

    def test_the_day_of_the_run(self) -> None:
        from lisqm_validation import collect
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw.json"
            raw.write_text("{}\n")
            written = datetime(2026, 12, 9, 23, 30, tzinfo=timezone.utc).timestamp()
            os.utime(raw, (written, written))
            self.assertEqual(collect.run_date({}, raw), "2026-12-09")
            self.assertEqual(collect.run_date({"date": "2026-12-01"}, raw), "2026-12-01")
            for bad in ("2026-13-01", "yesterday", "2026-12-01T10:00:00Z", 20261201, None):
                with self.assertRaises(SystemExit, msg=repr(bad)):
                    collect.run_date({"date": bad}, raw)

    def test_values_of_metrics_that_a_sample_is_not_run_for_are_left_out(self) -> None:
        from lisqm_validation import collect
        manifest = {"samples": [{"id": s, "duration": 1.0, "skip": [0, 0]}
                                for s in ("sine-1k-40", "iso-532-1-ts03")]}
        raw = {"values": {"loudness-zwicker": {s: {"N": 1.0, "N_t": [1.0, 2.0, 3.0]} for s in ("sine-1k-40",
                                                                                            "iso-532-1-ts03")},
                          "sharpness": {"sine-1k-40": {"S": 1.5}, "iso-532-1-ts03": {"S": 2.0}}},
               "errors": {"sharpness": {"iso-532-1-ts03": {"S": "an error"}}}}
        # From samples.yaml: the test signals of ISO 532-1 are run for loudness only.
        out = collect.results("mosqito", raw, manifest)
        self.assertEqual(set(out["loudness-zwicker"]["values"]), {"sine-1k-40", "iso-532-1-ts03"})
        self.assertEqual(out["loudness-zwicker"]["values"]["sine-1k-40"], {"N": 1.0, "N5": 2.9, "N50": 2.0,
                                                                           "Nmax": 3.0})
        self.assertEqual(out["sharpness"]["values"], {"sine-1k-40": {"S": 1.5}})
        self.assertEqual(out["sharpness"]["errors"], {})
        # As given: a sample's own list, or every metric.
        out = collect.results("mosqito", raw, manifest, {"sine-1k-40": ["sharpness"], "iso-532-1-ts03": None})
        self.assertEqual(set(out["loudness-zwicker"]["values"]), {"iso-532-1-ts03"})
        self.assertEqual(set(out["sharpness"]["values"]), {"sine-1k-40", "iso-532-1-ts03"})
        self.assertEqual(out["sharpness"]["errors"], {"iso-532-1-ts03": "S: an error"})
        # A sample that is not in the inputs (removed since the run) is left out, with its errors.
        out = collect.results("mosqito", {"values": {"sharpness": {"other": {"S": 1.0}, "sine-1k-40": {"S": 1.5}}},
                                          "errors": {"sharpness": {"other": "an error"}}}, manifest)
        self.assertEqual(out["sharpness"]["values"], {"sine-1k-40": {"S": 1.5}})
        self.assertEqual(out["sharpness"]["errors"], {})
        # A metric that the raw output names without a value or an error was not run (--blocks): it is left out.
        out = collect.results("mosqito", {"values": {"sharpness": {"sine-1k-40": {"S": 1.5}}, "loudness-zwicker": {}},
                                          "errors": {"loudness-zwicker": {}}}, manifest)
        self.assertEqual(set(out), {"sharpness"})


@unittest.skipIf(np is None, NEEDS)
class SamplesTest(unittest.TestCase):
    def test_allowed_metrics(self) -> None:
        from lisqm_validation import prepare
        spec = {"sources": [{"id": "standard", "metrics": ["loudness-zwicker"]}, {"id": "synthetic"}],
                "samples": [{"id": "a", "source": "standard"},
                            {"id": "b", "source": "synthetic"},
                            {"id": "c", "source": "standard", "metrics": ["loudness-zwicker", "sharpness"]},
                            {"id": "d", "source": "synthetic", "metrics": ["sharpness"]},
                            {"id": "e", "source": "standard", "metrics": None}]}
        self.assertEqual(prepare.allowed_metrics(spec), {"a": ["loudness-zwicker"], "b": None,
                                                         "c": ["loudness-zwicker", "sharpness"], "d": ["sharpness"],
                                                         "e": ["loudness-zwicker"]})
        for bad in ([], "loudness-zwicker", [1]):  # never read as every metric, nor as letters
            with self.assertRaises(SystemExit, msg=repr(bad)):
                prepare.allowed_metrics({"samples": [{"id": "x", "source": "synthetic", "metrics": bad}]})
        # ISO's licence allows its test signals for the purposes of ISO 532-1 only.
        allowed = prepare.allowed_metrics(prepare.load_samples())
        iso = [s["id"] for s in prepare.load_samples()["samples"] if s["source"] == "iso-532-1"]
        self.assertTrue(iso)
        for sample in iso:
            self.assertEqual(allowed[sample], ["loudness-zwicker"], sample)

    def test_the_checksum_of_a_set_ignores_metrics(self) -> None:
        from lisqm_validation import prepare
        entries = [{"sha256": "aa", "field": "free", "skip": [0, 0]},
                   {"sha256": "bb", "field": "diffuse", "skip": [0.1, 0.5]}]
        expected = hashlib.sha256(b"aabb:diffuse:[0.1, 0.5]").hexdigest()
        self.assertEqual(prepare.set_sha256(entries), expected)
        self.assertEqual(prepare.set_sha256([{**e, "metrics": ["loudness-zwicker"]} for e in entries]), expected)
        self.assertNotEqual(prepare.set_sha256([entries[0], {**entries[1], "field": "free"}]), expected)
        # The published inputs are named by the same checksum.
        inputs = json.loads((ROOT / "data" / "validation" / "inputs.json").read_text(encoding="utf-8"))
        self.assertEqual(prepare.set_sha256([{"sha256": s["sha256"], "field": s.get("field", "free"),
                                              "skip": s.get("skip", [0, 0])} for s in inputs["samples"]]),
                         inputs["set_sha256"])


@unittest.skipIf(np is None, NEEDS)
class CompareTest(unittest.TestCase):
    def test_differences(self) -> None:
        from lisqm_validation import collect
        self.assertEqual(collect.relative(0.0, 0.0), 0.0)
        self.assertEqual(collect.relative(2.0, 1.0), 0.5)
        self.assertEqual(collect.relative(1.0, 2.0), 0.5)
        new = {"loudness-zwicker": {"values": {"a": {"N": 1.0, "N5": 2.0}, "b": {"N": 0.0}}},
               "sharpness": {"values": {"b": {"S": 1.0}}}}
        old = {"loudness-zwicker": {"values": {"a": {"N": 1.0000005, "N5": 2.1}, "b": {"N": 0.0}, "c": {"N": 3.0}}},
               "sharpness": {"values": {"a": {"S": 1.2}, "b": {"S": 1.0}}}}
        rows = {(r["metric"], r["quantity"]): r for r in collect.differences(new, old)}
        self.assertEqual(set(rows), {("loudness-zwicker", "N"), ("loudness-zwicker", "N5"), ("sharpness", "S")})
        n = rows["loudness-zwicker", "N"]
        self.assertEqual((n["compared"], n["sample"], n["only_new"], n["only_old"]), (2, "a", [], ["c"]))
        self.assertAlmostEqual(n["largest"], 5e-7, delta=1e-12)
        n5 = rows["loudness-zwicker", "N5"]
        self.assertEqual((n5["compared"], n5["sample"]), (1, "a"))
        self.assertAlmostEqual(n5["largest"], 0.1 / 2.1)
        s = rows["sharpness", "S"]
        self.assertEqual((s["compared"], s["largest"], s["sample"], s["only_new"], s["only_old"]),
                         (1, 0.0, "", [], ["a"]))
        self.assertFalse(collect.agree(list(rows.values()), 1e-6))
        self.assertTrue(collect.agree([{**n, "only_old": []}], 1e-6))
        self.assertFalse(collect.agree([{**n, "only_old": []}], 1e-7))
        self.assertFalse(collect.agree([{**s, "only_old": []}, {**s, "only_new": ["x"]}], 1.0))
        self.assertTrue(collect.agree([], 0.0))
        # A metric on one side only: all its samples are on one side.
        rows = collect.differences({}, {"sharpness": {"values": {"a": {"S": 1.0}}}})
        self.assertEqual([(r["compared"], r["only_old"]) for r in rows], [(0, ["a"])])

    def test_compare_derives_as_collect_does_and_writes_nothing(self) -> None:
        from lisqm_validation import collect
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            (data / "results").mkdir(parents=True)
            shutil.copy(ROOT / "data" / "validation" / "settings.yaml", data / "settings.yaml")
            ids = ("sine-1k-40", "iso-532-1-ts03")
            manifest = {"set_sha256": "set", "samples": [{"id": s, "duration": 1.0, "skip": [0, 0]} for s in ids]}
            (Path(tmp) / "manifest.json").write_text(json.dumps(manifest))
            raw = {"values": {"loudness-zwicker": {s: {"N": 1.00001} for s in ids},
                              "sharpness": {s: {"S": 1.5} for s in ids}}}
            (Path(tmp) / "raw.json").write_text(json.dumps(raw))
            published = {"inputs": "set", "metrics": {
                "loudness-zwicker": {"values": {s: {"N": 1.0} for s in ids}},
                "sharpness": {"values": {s: {"S": 1.5} for s in ids}}}}
            (data / "results" / "mosqito.json").write_text(json.dumps(published))
            before = sorted(p.name for p in Path(tmp).rglob("*"))

            def compare(tolerance: float) -> tuple[str, bool]:
                return collect.compare("mosqito", Path(tmp) / "raw.json", Path(tmp) / "manifest.json", tolerance)

            with mock.patch.object(collect, "DATA", data):
                report, same = compare(1e-4)
                self.assertFalse(same)  # the sharpness of the ISO test signal is published, but not derived
                self.assertIn("1 only in the published results: iso-532-1-ts03", report)
                self.assertIn("some samples have values on one side only", report)
                del published["metrics"]["sharpness"]["values"]["iso-532-1-ts03"]
                (data / "results" / "mosqito.json").write_text(json.dumps(published))
                report, same = compare(1e-4)
                self.assertTrue(same, report)
                self.assertIn("N  2 samples compared, largest relative difference 1e-05 (iso-532-1-ts03)", report)
                report, same = compare(1e-6)
                self.assertFalse(same)
                self.assertIn("some values differ by more than 1e-06 (relative)", report)
            self.assertEqual(sorted(p.name for p in Path(tmp).rglob("*")), before)


class PartsTest(unittest.TestCase):
    """Runs in parts: how the inputs are dealt into parts, what names a part, and how the outputs of the parts
    become one raw output. The adapter is replaced by a function: no project's code is run."""

    def test_parts_hold_at_most_so_much_sound(self) -> None:
        from lisqm_validation import runners
        samples = [{"id": "a", "duration": 30}, {"id": "b", "duration": 70}, {"id": "c", "duration": 30},
                   {"id": "d", "duration": 20}, {"id": "e", "duration": 10}]
        parts = runners.chunks(samples, 60.0)
        # The longest first; a sample longer than a part is a part of its own.
        self.assertEqual([[s["id"] for s in part] for part in parts], [["b"], ["a", "c"], ["d", "e"]])
        self.assertEqual(parts, runners.chunks(list(reversed(samples)), 60.0))

    def test_a_part_is_named_after_the_runner_and_its_inputs(self) -> None:
        from lisqm_validation import runners
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "runner.yaml").write_text("project: x\n", encoding="utf-8")
            spec = {"dir": folder}
            a = {"id": "a", "sha256": "1", "field": "free", "skip": [0, 0]}
            name = runners._fingerprint(spec, [a])
            self.assertEqual(name, runners._fingerprint(spec, [dict(a)]))
            self.assertNotEqual(name, runners._fingerprint(spec, [{**a, "sha256": "2"}]))
            self.assertNotEqual(name, runners._fingerprint(spec, [{**a, "metrics": ["sharpness"]}]))
            (folder / "runner.yaml").write_text("project: y\n", encoding="utf-8")
            self.assertNotEqual(name, runners._fingerprint(spec, [a]))

    def test_only_some_metrics_of_a_runner(self) -> None:
        from lisqm_validation import runners
        members = [{"id": "a"}, {"id": "b", "metrics": ["loudness-zwicker"]}]
        self.assertEqual(runners.only_blocks(members, ["loudness-zwicker", "sharpness"], ["sharpness"]),
                         [{"id": "a", "metrics": ["sharpness"]}, {"id": "b", "metrics": []}])

    def test_the_parts_become_one_raw_output(self) -> None:
        from lisqm_validation import runners
        env = {"runtime": "Python 3.13.1", "platform": "Linux", "packages": {"x": "1"}}
        one = {**env, "values": {"sharpness": {"a": {"S": 1.0}}}, "errors": {"sharpness": {}}}
        two = {**env, "date": "2026-12-22", "values": {"sharpness": {"b": {"S": 2.0}}},
               "errors": {"sharpness": {"c": {"S": "ValueError: x"}}}}
        merged = runners.merge([one, two])
        self.assertEqual(merged["values"], {"sharpness": {"a": {"S": 1.0}, "b": {"S": 2.0}}})
        self.assertEqual(merged["errors"], {"sharpness": {"c": {"S": "ValueError: x"}}})
        self.assertEqual((merged["runtime"], merged["date"]), ("Python 3.13.1", "2026-12-22"))
        with self.assertRaises(SystemExit):
            runners.merge([one, {**two, "packages": {"x": "2"}}])

    def test_a_run_in_parts(self) -> None:
        """A failed part writes no raw output and keeps the others, which are not run again; with blocks, only
        those metrics are replaced in the raw output that is there, if it comes from the same environment."""
        from lisqm_validation import runners
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "runner").mkdir()
            (root / "runner" / "runner.yaml").write_text("project: x\n", encoding="utf-8")
            inputs = root / "inputs"
            inputs.mkdir()
            samples = [{"id": i, "file": f"{i}.wav", "duration": 40, "sha256": i} for i in ("a", "b", "c")]
            for s in samples:
                (inputs / s["file"]).write_bytes(b"")
            (inputs / "manifest.json").write_text(json.dumps({"samples": samples}), encoding="utf-8")
            every = ["loudness-zwicker", "sharpness"]
            spec = {"id": "x", "dir": root / "runner", "environment": {"kind": "python"},
                    "command": ["{interpreter}"], "metrics": {m: {} for m in every}}
            calls, fail, state = [], set(), {"stamp": 1, "runtime": "r"}

            def adapter(runner_id, folder, output, interpreter=None, **_) -> None:
                manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
                ids = [s["id"] for s in manifest["samples"]]
                calls.append(ids)
                if fail & set(ids):
                    raise subprocess.CalledProcessError(1, "adapter")
                values = {m: {s["id"]: {"v": state["stamp"]} for s in manifest["samples"]
                              if m in s.get("metrics", every)} for m in every}
                output.write_text(json.dumps({"runtime": state["runtime"], "platform": "p", "packages": {},
                                              "values": values, "errors": {}}), encoding="utf-8")

            raw = root / "raw" / "x.json"
            with mock.patch.object(runners, "load", return_value=spec), mock.patch.object(runners, "run", adapter), \
                    mock.patch("builtins.print"):
                fail.add("b")
                with self.assertRaises(SystemExit):
                    runners.run_in_parts("x", inputs, raw, "python", jobs=2)
                self.assertFalse(raw.exists())
                self.assertEqual(sorted(calls), [["a"], ["b"], ["c"]])
                fail.clear()
                runners.run_in_parts("x", inputs, raw, "python", jobs=2)
                self.assertEqual(sorted(calls), [["a"], ["b"], ["b"], ["c"]])  # only the part that failed
                values = json.loads(raw.read_text(encoding="utf-8"))["values"]
                self.assertEqual(values, {m: {i: {"v": 1} for i in "abc"} for m in every})
                state["stamp"] = 2
                runners.run_in_parts("x", inputs, raw, "python", jobs=2, blocks=["sharpness"])
                values = json.loads(raw.read_text(encoding="utf-8"))["values"]
                self.assertEqual(values, {"loudness-zwicker": {i: {"v": 1} for i in "abc"},
                                          "sharpness": {i: {"v": 2} for i in "abc"}})
                with self.assertRaises(SystemExit):
                    runners.run_in_parts("x", inputs, raw, "python", blocks=["no-such-metric"])
                state["runtime"] = "another"
                (root / "runner" / "runner.yaml").write_text("project: x\nversion: 2\n", encoding="utf-8")
                with self.assertRaises(SystemExit):
                    runners.run_in_parts("x", inputs, raw, "python", jobs=2, blocks=["sharpness"])
                self.assertEqual(json.loads(raw.read_text(encoding="utf-8"))["values"], values)

    def test_one_job_runs_in_parts_when_asked(self) -> None:
        """Several jobs, some metrics only, or `parts` (a runner that names its jobs): the run is made in parts."""
        from lisqm_validation import runners
        for options, in_parts in (({"jobs": 2}, True), ({"blocks": ["sharpness"]}, True),
                                  ({"jobs": 1, "parts": True}, True), ({"jobs": 1}, False)):
            with mock.patch.object(runners, "run_in_parts") as parts, \
                    mock.patch.object(runners, "load", side_effect=SystemExit("in one piece")):
                if in_parts:
                    runners.run("x", Path("inputs"), Path("raw.json"), **options)
                    self.assertEqual(parts.call_args.kwargs["jobs"], options.get("jobs", 1), options)
                else:
                    with self.assertRaisesRegex(SystemExit, "in one piece"):
                        runners.run("x", Path("inputs"), Path("raw.json"), **options)
                    parts.assert_not_called()


class Anything(float):
    """Stands for whatever a project's function returns: a number that has every attribute and item."""

    def __getattr__(self, name: str) -> Anything:
        if name.startswith("_"):
            raise AttributeError(name)
        return Anything(1.0)

    def __getitem__(self, index: object) -> Anything:
        return Anything(1.0)


def stub(name: str) -> types.ModuleType:
    """A module in place of a project's package: each of its functions returns Anything."""
    module = types.ModuleType(name)

    def function(attr: str):
        if attr.startswith("_"):
            raise AttributeError(attr)
        return lambda *args, **kwargs: Anything(1.0)

    module.__getattr__ = function
    return module


@unittest.skipIf(np is None, NEEDS)
class AdaptersTest(unittest.TestCase):
    """The adapters run only the metrics that the manifest names for a sample. The projects are replaced by stubs:
    no project's code is run."""

    def manifest(self, folder: Path) -> None:
        from scipy.io import wavfile
        samples = [{"id": "limited", "file": "limited.wav", "field": "free", "skip": [0, 0],
                    "metrics": ["loudness-zwicker"]},
                   {"id": "every", "file": "every.wav", "field": "diffuse", "skip": [0, 0]},
                   {"id": "none", "file": "none.wav", "field": "free", "skip": [0, 0], "metrics": []}]
        for s in samples:
            wavfile.write(folder / s["file"], 48000, np.zeros(480, dtype=np.float32))
        (folder / "manifest.json").write_text(json.dumps({"samples": samples}), encoding="utf-8")

    def test_python_adapters(self) -> None:
        packages = {"metasona": ["metasona"], "mosqito": ["mosqito"], "soneflow": ["soneflow"],
                    "phonometry": ["phonometry", "phonometry.psychoacoustics"],
                    "mosqito-pr97": ["mosqito", "mosqito.sq_metrics"]}
        for runner, modules in packages.items():
            with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(sys.modules, {m: stub(m) for m in modules}):
                self.manifest(Path(tmp))
                adapter = runpy.run_path(str(ROOT / "validation" / "runners" / runner / "run.py"),
                                         run_name="lisqm_adapter")
                adapter["main"](tmp, str(Path(tmp) / "raw.json"))
                raw = json.loads((Path(tmp) / "raw.json").read_text(encoding="utf-8"))
            if "loudness-zwicker" in raw["values"]:
                self.assertEqual(set(raw["values"]["loudness-zwicker"]), {"limited", "every"}, runner)
                self.assertEqual(raw["values"]["loudness-zwicker"]["every"], {"N": 1.0, "N_t": 1.0}, runner)
            else:
                self.assertEqual(set(raw["values"]), {"tonality-aures"}, runner)
            if "tonality-aures" in raw["values"]:
                self.assertEqual(raw["values"]["tonality-aures"]["every"], {"K_t": 1.0}, runner)
            if "sharpness" in raw["values"]:
                self.assertEqual(set(raw["values"]["sharpness"]), {"every"}, runner)
            self.assertEqual({m: e for m, e in raw["errors"].items() if e}, {}, runner)

    @unittest.skipIf(shutil.which("octave") is None, "GNU Octave is not installed")
    def test_matlab_adapter_in_octave(self) -> None:
        stubs = {
            "startup_SQAT.m": "function startup_SQAT(varargin)\nend\n",
            "Loudness_ISO532_1.m": "function OUT = Loudness_ISO532_1(x, fs, field, method, skip, show)\n"
                                   "OUT.Loudness = 1 + field; OUT.InstantaneousLoudness = [1; 2; 3];\nend\n",
            "Sharpness_DIN45692.m": "function OUT = Sharpness_DIN45692(x, fs, w, field, method, skip, a, b)\n"
                                    "OUT.Sharpness = 1.5;\nend\n",
        }
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "sqat").mkdir()
            for name, code in stubs.items():
                (folder / "sqat" / name).write_text(code, encoding="utf-8")
            (folder / "inputs").mkdir()
            self.manifest(folder / "inputs")
            call = f"lisqm_run('{folder / 'inputs'}', '{folder / 'raw.json'}', '{folder / 'sqat'}')"
            subprocess.run(["octave", "--no-gui", "--norc", "--quiet", "--eval", call],
                           cwd=ROOT / "validation" / "runners" / "sqat", check=True, capture_output=True)
            raw = json.loads((folder / "raw.json").read_text(encoding="utf-8"))
        self.assertEqual(raw["values"]["loudness-zwicker"], {"limited": {"N": 1, "N_t": [1, 2, 3]},
                                                             "every": {"N": 2, "N_t": [1, 2, 3]}})
        self.assertEqual(raw["values"]["sharpness"], {"every": {"S": 1.5}})


if __name__ == "__main__":
    unittest.main()
