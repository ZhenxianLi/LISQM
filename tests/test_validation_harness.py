"""Checks on the harness of LISQM's own runs (validation/run.py, validation/lisqm_validation, the adapters): the
commit that collect records, the day of a run, the metrics each sample is run for, the checksum of a set of inputs,
and the comparison of a run with the published results. Most of them need NumPy and SciPy, from
validation/requirements.txt, and are skipped without them; no project's code is run."""

from __future__ import annotations

import hashlib
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile
import types
import unittest
import zipfile
from collections.abc import Iterator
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

PINNED = "python:3.13-slim@sha256:" + "0" * 64  # an image that no test pulls
# The MATLAB runners' adapters are tried in GNU Octave, with its signal package.
OCTAVE = shutil.which("octave") is not None and subprocess.run(
    ["octave", "--no-gui", "--norc", "--quiet", "--eval", "pkg load signal"], capture_output=True).returncode == 0


def with_made(raw: dict, manifest: dict, runner_id: str = "mosqito", how: str = "local python") -> dict:
    """A raw output with the record that the harness adds when it runs the runner as it is now on these inputs."""
    from lisqm_validation import runners
    return {**raw, "made": runners.made_by(runners.load(runner_id), manifest["samples"], how)}


NEEDS = "the harness needs NumPy and SciPy (pip install -r validation/requirements.txt)"


@unittest.skipIf(np is None, NEEDS)
class AdapterTest(unittest.TestCase):
    """The adapters, without the projects they call."""

    def test_mosqito_makes_every_call_in_a_process_of_its_own(self) -> None:
        """A call that fails, or that the system ends, is an error of its own and leaves nothing behind."""
        script = """if True:
            import json, os, runpy, signal, sys, types
            import numpy as np
            sys.modules["mosqito"] = types.ModuleType("mosqito")
            for name in ("loudness_ecma", "loudness_zwst", "loudness_zwtv", "pr_ecma_st", "roughness_dw",
                         "roughness_ecma", "sharpness_din_st", "tnr_ecma_st"):
                setattr(sys.modules["mosqito"], name, None)
            alone = runpy.run_path(sys.argv[1], run_name="adapter")["alone"]

            def fails(x, fs, field):
                raise MemoryError("Unable to allocate 3 GiB")

            def changes(x, fs, field):
                x[:] = 0
                return x

            x = np.ones(3)
            calls = [lambda x, fs, field: x * fs, fails, lambda *_: os.kill(os.getpid(), signal.SIGKILL),
                     lambda *_: os._exit(0), changes, lambda x, fs, field: x.sum()]
            print(json.dumps([alone(call, x, 2, "free") for call in calls]))
            """
        done = subprocess.run([sys.executable, "-c", script, str(ROOT / "validation/runners/mosqito/run.py")],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), [
            ["value", [2.0, 2.0, 2.0]], ["error", "MemoryError: Unable to allocate 3 GiB"],
            ["error", "the call ended without a result (ended by signal 9)"],
            ["error", "the call ended without a result"], ["value", [0.0, 0.0, 0.0]], ["value", 3.0]])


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
        # As given: a sample's own list, or every metric for a sample that is not named.
        out = collect.results("mosqito", raw, manifest, {"sine-1k-40": ["sharpness"]})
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

    def test_no_tone_is_a_result_and_a_tone_has_its_frequency(self) -> None:
        from lisqm_validation import collect
        block = "tone-to-noise-prominence-ratio--ecma-74-ed17"
        manifest = {"samples": [{"id": s, "duration": 1.0, "skip": [0, 0]} for s in ("a", "b", "c")]}
        raw = {"values": {block: {"a": {"TNR": 1.23456789, "TNR_f": 1000.2, "PR": None}, "b": {"TNR": None, "PR": None},
                                  "c": {"TNR": float("nan"), "PR": -0.5, "PR_f": 99.0}}}, "errors": {}}
        out = collect.results("mosqito", raw, manifest, {})[block]
        self.assertEqual(out["values"], {"a": {"TNR": 1.23457, "TNR_f": 1000.2, "PR": None},
                                         "b": {"TNR": None, "PR": None}, "c": {"PR": -0.5, "PR_f": 99.0}})
        self.assertEqual(list(out["errors"]), ["c"])
        # Nothing found is no value of the other quantities, nor a frequency.
        with self.assertRaises(ValueError):
            collect.derive("sharpness", {"S": None})
        with self.assertRaises(ValueError):
            collect.derive(block, {"TNR": 1.0, "TNR_f": None})
        # The comparison of two runs: levels close to 0 dB in proportion to 1 dB, and no value where nothing is found.
        self.assertEqual(collect.relative(0.001, 0.002), 0.5)
        self.assertAlmostEqual(collect.relative(0.001, 0.002, 1.0), 0.001)
        self.assertEqual(collect.relative(10.0, 20.0, 1.0), 0.5)

    def test_errors_and_good_quantities_are_kept(self) -> None:
        from lisqm_validation import collect, runners
        manifest = {"samples": [{"id": "a", "duration": 1.0, "skip": [0, 0]}]}

        def results(values: dict, errors: dict) -> dict:
            return collect.results("mosqito", {"values": values, "errors": errors}, manifest, {})

        # A metric that has only errors, whether or not `values` names it.
        for values in ({}, {"sharpness": {}}):
            out = results(values, {"sharpness": {"a": {"S": "ValueError: x"}}})
            self.assertEqual(out["sharpness"]["values"], {})
            self.assertEqual(out["sharpness"]["errors"], {"a": "S: ValueError: x"})
        with self.assertRaises(SystemExit):
            results({}, {"no-such-metric": {"a": "an error"}})
        # The calls are LISQM's own text: in full, with braces, on one line.
        spec = runners.load("mosqito")
        spec["metrics"]["sharpness"]["calls"] = {"S": "f({'a': 1},\n  " + "x" * 400 + ")"}
        with mock.patch.object(runners, "load", return_value=spec):
            out = results({"sharpness": {"a": {"S": 1.0}}}, {})
        self.assertEqual(out["sharpness"]["calls"], {"S": "f({'a': 1}, " + "x" * 400 + ")"})
        # One bad quantity leaves the others, and stands after the adapter's own error.
        nan = "N: not a finite number: 'nan'"
        given = {"loudness-zwicker": {"a": {"N": float("nan"), "N_t": [1.0, 2.0, 3.0]}}}
        out = results(given, {})["loudness-zwicker"]
        self.assertEqual((out["values"], out["errors"]), ({"a": {"N5": 2.9, "N50": 2.0, "Nmax": 3.0}}, {"a": nan}))
        out = results(given, {"loudness-zwicker": {"a": {"X": "own"}}})["loudness-zwicker"]
        self.assertEqual(out["errors"], {"a": f"X: own; {nan}"})
        out = results(given, {"loudness-zwicker": {"a": "long " * 100}})["loudness-zwicker"]
        self.assertTrue(out["errors"]["a"].endswith(nan))
        self.assertLessEqual(len(out["errors"]["a"]), collect.MAX_TEXT)
        # A series that is too long is refused, not cut.
        with mock.patch.object(collect, "MAX_SERIES", 3):
            out = results({"loudness-zwicker": {"a": {"N_t": [1, 2, 3]}}}, {})["loudness-zwicker"]
            self.assertEqual(out["errors"], {})
            out = results({"loudness-zwicker": {"a": {"N": 1.0, "N_t": [1, 2, 3, 4]}}}, {})["loudness-zwicker"]
        self.assertEqual(out["values"], {"a": {"N": 1.0}})
        self.assertIn("N5: a time series of more than 3 values", out["errors"]["a"])
        with self.assertRaisesRegex(ValueError, "a time series of more than 200,000 values"):
            collect.derive("loudness-zwicker", {"N_t": [0] * (collect.MAX_SERIES + 1)})
        # Without a good quantity, the sample has no values; an unknown quantity stops collect, good or bad.
        out = results({"sharpness": {"a": {"S": float("inf")}}}, {})["sharpness"]
        self.assertEqual((out["values"], list(out["errors"])), ({}, ["a"]))
        for value in (1.0, float("nan")):
            with self.assertRaisesRegex(SystemExit, "not in settings.yaml"):
                results({"sharpness": {"a": {"other": value}}}, {})
        # The series counts where both are given, whichever is bad.
        for direct, series, expected in ((float("nan"), [1.0, 2.0], {"FS": 1.5}), (9.0, [], {})):
            problems: dict[str, str] = {}
            out = collect.derive("fluctuation-strength-osses", {"FS": direct, "FS_t": series}, None, problems)
            self.assertEqual((out, list(problems)), (expected, [] if expected else ["FS"]))

    def test_only_what_the_runner_made_from_these_inputs_is_collected(self) -> None:
        from lisqm_validation import collect, runners
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / "validation" / "runners" / "mosqito", root / "runners" / "mosqito",
                            ignore=shutil.ignore_patterns("__pycache__"))
            data = root / "data"
            data.mkdir()
            manifest = {"set_sha256": "set", "fs": 48000, "format": "f", "samples": [
                {"id": s, "sha256": f"sha of {s}", "duration": 1.0, "level": 40.0, "skip": [0, 0]}
                for s in ("sine-1k-40", "white-60")]}
            good = with_made({"values": {"sharpness": {"sine-1k-40": {"S": 1.0}}}}, manifest)
            (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            out = data / "results" / "mosqito.json"

            def check(raw: dict, message: str) -> None:
                """collect refuses the raw output and writes nothing; compare says the same."""
                (root / "raw.json").write_text(json.dumps(raw), encoding="utf-8")
                before = out.read_bytes(), (data / "inputs.json").read_bytes()
                with self.assertRaisesRegex(SystemExit, message):
                    collect.collect("mosqito", root / "raw.json", root / "manifest.json")
                self.assertEqual((out.read_bytes(), (data / "inputs.json").read_bytes()), before)
                report, same = collect.compare("mosqito", root / "raw.json", root / "manifest.json", 1.0)
                self.assertFalse(same)
                self.assertRegex(report, message)

            entries = collect.blocks()
            with mock.patch.object(collect, "DATA", data), mock.patch.object(runners, "RUNNERS", root / "runners"), \
                    mock.patch.object(collect, "blocks", return_value=entries), \
                    mock.patch.object(collect, "harness_commit", return_value="commit"):
                (root / "raw.json").write_text(json.dumps(good), encoding="utf-8")
                self.assertEqual(collect.collect("mosqito", root / "raw.json", root / "manifest.json"), out)
                result = json.loads(out.read_text(encoding="utf-8"))
                version = str(runners.load("mosqito")["version"])
                self.assertEqual((result["version"], result["inputs"]), (version, "set"))
                self.assertNotIn("made", result)
                self.assertTrue(collect.compare("mosqito", root / "raw.json", root / "manifest.json", 0.0)[1])

                made = good["made"]
                check({"values": good["values"]}, "does not say what made it")
                check({**good, "made": {**made, "runner": {**made["runner"], "version": "1.2.0"}}},
                      rf"another version of the runner \(1.2.0, now {re.escape(version)}\)")
                for key in ("source", "environment", "command"):
                    check({**good, "made": {**made, "runner": {**made["runner"], key: "x"}}}, f"another {key} of")
                check({**good, "made": {**made, "samples": {**made["samples"], "sine-1k-40": "other"}}},
                      "computed from other input files: sine-1k-40")
                check({**good, "made": {**made, "samples": {}},
                       "errors": {"sharpness": {"white-60": "an error"}}}, "other input files: sine-1k-40, white-60")
                check({**good, "values": []} | {"errors": {"sharpness": [1]}}, "its errors are not listed per metric")
                with (root / "runners" / "mosqito" / "run.py").open("a", encoding="utf-8") as f:
                    f.write("# changed\n")
                check(good, "other files in the runner's folder")
                # Samples without a value or an error, and those no longer in the inputs, are not checked.
                raw = with_made(good, manifest)
                raw["made"]["samples"] = {"sine-1k-40": "sha of sine-1k-40", "white-60": "other", "gone": "x"}
                raw["values"]["sharpness"]["gone"] = {"S": 2.0}
                (root / "raw.json").write_text(json.dumps(raw), encoding="utf-8")
                with mock.patch("sys.stderr"):
                    collect.collect("mosqito", root / "raw.json", root / "manifest.json")
                # A manifest that cannot be recorded stops collect before it writes anything.
                (root / "manifest.json").write_text(json.dumps({**manifest, "fs": None, "samples": [
                    {k: v for k, v in s.items() if k != "level"} for s in manifest["samples"]]}), encoding="utf-8")
                out.unlink()
                with mock.patch("sys.stderr"), self.assertRaises(KeyError):
                    collect.collect("mosqito", root / "raw.json", root / "manifest.json")
                self.assertFalse(out.exists())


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

    def test_the_entries_that_a_sample_is_run_for(self) -> None:
        from lisqm_validation import prepare, settings
        tone = {"id": "a", "category": "pure-tones"}
        for samples, expected in ((None, True), ({"leave_out": ["pure-tones"]}, False), ({"leave_out": ["a"]}, False),
                                  ({"leave_out": ["noises"]}, True), ({"only": ["pure-tones"]}, True),
                                  ({"only": ["a"]}, True), ({"only": ["noises"]}, False)):
            self.assertIs(settings.covers({"samples": samples} if samples else {}, tone), expected, samples)
        spec = {"sources": [{"id": "iso", "metrics": ["loudness-zwicker"]}, {"id": "own"}],
                "samples": [{"id": "a", "source": "iso", "category": "noises"},
                            {"id": "b", "source": "own", "category": "noises"},
                            {"id": "c", "source": "own", "category": "pure-tones"}]}
        run = {"metrics": [{"metric": "loudness-zwicker"},
                           {"metric": "loudness-zwicker", "id": "loudness-zwicker--x", "samples": {"only": ["noises"]}},
                           {"metric": "sharpness"},
                           {"metric": "sharpness", "id": "sharpness--x", "samples": {"leave_out": ["pure-tones"]}}]}
        self.assertEqual(prepare.allowed_blocks(spec, run),
                         {"a": ["loudness-zwicker"],
                          "b": ["loudness-zwicker", "loudness-zwicker--x", "sharpness", "sharpness--x"],
                          "c": ["loudness-zwicker", "sharpness"]})
        # Tones are assessed in noise only, and the effective perceived noise level of what passes by.
        allowed = prepare.allowed_blocks(prepare.load_samples())
        by = {s["id"]: s["category"] for s in prepare.load_samples()["samples"]}
        self.assertEqual({by[s] for s, blocks in allowed.items() if "epnl" in blocks},
                         {"aircraft-trains", "vehicle-pass-bys"})
        self.assertNotIn("tone-to-noise-prominence-ratio", allowed["sine-1k-40"])
        self.assertIn("tone-to-noise-prominence-ratio", allowed["tone-1k-40-in-white-60"])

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
            manifest = {"set_sha256": "set", "samples": [{"id": s, "sha256": f"sha of {s}", "duration": 1.0,
                                                          "skip": [0, 0]} for s in ids]}
            (Path(tmp) / "manifest.json").write_text(json.dumps(manifest))
            raw = {"values": {"loudness-zwicker": {s: {"N": 1.00001} for s in ids},
                              "sharpness": {s: {"S": 1.5} for s in ids}}}
            (Path(tmp) / "raw.json").write_text(json.dumps(with_made(raw, manifest)))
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
                (Path(tmp) / "raw.json").write_text(json.dumps(raw))
                report, same = compare(1e-4)
                self.assertFalse(same)  # the same values, but nothing says what made them
                self.assertIn("does not say what made it", report)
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
            spec = {"dir": folder, "environment": {"kind": "python", "image": PINNED}}
            here = runners.how_run(spec)
            a = {"id": "a", "sha256": "1", "field": "free", "skip": [0, 0]}
            name = runners._fingerprint(spec, [a], here)
            self.assertEqual(name, runners._fingerprint(spec, [dict(a)], here))
            self.assertNotEqual(name, runners._fingerprint(spec, [{**a, "sha256": "2"}], here))
            self.assertNotEqual(name, runners._fingerprint(spec, [{**a, "metrics": ["sharpness"]}], here))
            # How it is run: in a container or not, with which interpreter.
            matlab = {"environment": {"kind": "matlab"}}
            how = [here, runners.how_run(spec, container=True), runners.how_run(spec, "/opt/python"),
                   runners.how_run(matlab), runners.how_run(matlab, "/opt/bin/matlab")]
            self.assertEqual(how, ["local python", f"container {PINNED}", "local /opt/python", "local octave",
                                   "local matlab"])
            self.assertEqual(runners.how_run(matlab, "/usr/bin/octave"), "local octave")
            self.assertEqual(len({runners._fingerprint(spec, [a], h) for h in how}), len(how))
            (folder / "runner.yaml").write_text("project: y\n", encoding="utf-8")
            self.assertNotEqual(name, runners._fingerprint(spec, [a], here))

    def test_only_some_metrics_of_a_runner(self) -> None:
        from lisqm_validation import runners
        members = [{"id": "a"}, {"id": "b", "metrics": ["loudness-zwicker"]}]
        self.assertEqual(runners.only_blocks(members, ["loudness-zwicker", "sharpness"], ["sharpness"]),
                         [{"id": "a", "metrics": ["sharpness"]}, {"id": "b", "metrics": []}])

    def test_the_parts_become_one_raw_output(self) -> None:
        from lisqm_validation import runners
        env = {"runtime": "Python 3.13.1", "platform": "Linux", "packages": {"x": "1"}}
        def made(sample: str) -> dict:
            return {"runner": {"version": "1"}, "how": "local python", "samples": {sample: f"sha of {sample}"}}

        one = {**env, "made": made("a"), "values": {"sharpness": {"a": {"S": 1.0}}}, "errors": {"sharpness": {}}}
        two = {**env, "made": made("b"), "date": "2026-12-22", "values": {"sharpness": {"b": {"S": 2.0}}},
               "errors": {"sharpness": {"c": {"S": "ValueError: x"}}}}
        merged = runners.merge([one, two])
        self.assertEqual(merged["values"], {"sharpness": {"a": {"S": 1.0}, "b": {"S": 2.0}}})
        self.assertEqual(merged["errors"], {"sharpness": {"c": {"S": "ValueError: x"}}})
        self.assertEqual((merged["runtime"], merged["date"]), ("Python 3.13.1", "2026-12-22"))
        with self.assertRaises(SystemExit):
            runners.merge([one, {**two, "packages": {"x": "2"}}])
        # A part for whose samples the adapter started no program does not know the runtime.
        for parts in ([one, {**two, "runtime": ""}], [{**one, "runtime": ""}, two]):
            self.assertEqual(runners.merge(parts)["runtime"], "Python 3.13.1")
        # Only the version of Linux may differ (a machine that was updated between two parts), and is left out.
        on = lambda text: {**two, "platform": text}  # noqa: E731
        linux = "Linux-{}-{}-with-glibc2.36"
        updated = [on(linux.format(v, "x86_64")) for v in ("6.18.44-fc-v4990", "6.18.44-fc-v5796", "6.18.44-fc-v4990")]
        self.assertEqual(runners.merge(updated)["platform"], "Linux-x86_64-with-glibc2.36")
        self.assertEqual(runners.merge(updated[:1])["platform"], updated[0]["platform"])
        for other in (linux.format("6.18.44-fc-v4990", "aarch64"), "Linux-6.18.44-fc-v4990-x86_64-with-glibc2.39",
                      "macOS-26.1-arm64-arm-64bit"):
            with self.assertRaises(SystemExit, msg=other):
                runners.merge([updated[0], on(other)])
        self.assertEqual(merged["made"], {**made("a"), "samples": {"a": "sha of a", "b": "sha of b"}})
        self.assertEqual(one["made"], made("a"))  # the parts stay as they are
        for bad in ({**made("b"), "runner": {"version": "2"}}, {**made("b"), "how": "local octave"}, None, "x"):
            with self.assertRaises(SystemExit, msg=repr(bad)):
                runners.merge([one, {**two, "made": bad}])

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
            spec = {"id": "x", "dir": root / "runner", "environment": {"kind": "python", "image": PINNED},
                    "version": "1", "command": ["{interpreter}"], "metrics": {m: {} for m in every}}
            calls, fail, state = [], set(), {"stamp": 1, "runtime": "r", "platform": "p"}

            def adapter(_spec, folder, _beside, _interpreter=None) -> dict:
                manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
                ids = [s["id"] for s in manifest["samples"]]
                calls.append(ids)
                if fail & set(ids):
                    raise subprocess.CalledProcessError(1, "adapter")
                values = {m: {s["id"]: {"v": state["stamp"]} for s in manifest["samples"]
                              if m in s.get("metrics", every)} for m in every}
                return {"runtime": state["runtime"], "platform": state["platform"], "packages": {},
                        "values": values, "errors": {}}

            raw = root / "raw" / "x.json"
            with mock.patch.object(runners, "load", return_value=spec), \
                    mock.patch.object(runners, "run_locally", adapter), \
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
                before = raw.read_text(encoding="utf-8")
                self.assertEqual(json.loads(before)["made"],
                                 {"runner": runners.runner_record(spec), "how": "local python",
                                  "samples": {i: i for i in "abc"}})

                def refused(message: str, blocks: tuple[str, ...] = ("loudness-zwicker",), **options) -> None:
                    """Adding a metric is refused, and the raw output stays as it was."""
                    was = raw.read_text(encoding="utf-8")
                    with self.assertRaisesRegex(SystemExit, message):
                        runners.run_in_parts("x", inputs, raw, options.pop("interpreter", "python"), jobs=2,
                                             blocks=list(blocks), **options)
                    self.assertEqual(raw.read_text(encoding="utf-8"), was)

                done = len(calls)
                refused("run as 'local python', not as 'local other'", interpreter="other")
                with mock.patch.dict(spec, version="2"):
                    refused("the runner's version is another one.*Run every metric again")
                (root / "runner" / "run.py").write_text("x = 1\n", encoding="utf-8")
                refused("the runner's files is another one")
                (root / "runner" / "run.py").unlink()
                record = json.loads(before)
                raw.write_text(json.dumps({k: v for k, v in record.items() if k != "made"}), encoding="utf-8")
                refused("does not say what made it")
                record["made"]["samples"]["b"] = "another file"
                raw.write_text(json.dumps(record), encoding="utf-8")
                refused("input files of these samples are other ones: b")
                self.assertEqual(len(calls), done)  # each was refused before anything ran
                record["made"]["samples"] = {"a": "a", "removed": "since"}
                raw.write_text(json.dumps(record), encoding="utf-8")
                state["runtime"] = "another"
                refused("made with another runtime")
                state["runtime"] = "r"
                shutil.rmtree(raw.parent / "x.parts")
                state["platform"] = "q"
                refused("made with another platform")
                state["platform"] = "p"
                shutil.rmtree(raw.parent / "x.parts")
                runners.run_in_parts("x", inputs, raw, "python", jobs=2, blocks=["loudness-zwicker"])
                self.assertEqual(json.loads(raw.read_text(encoding="utf-8"))["made"]["samples"],
                                 {"a": "a", "b": "b", "c": "c", "removed": "since"})
                # A kept part that does not say what made it is run again.
                part = next((raw.parent / "x.parts").glob("*.json"))
                part.write_text("{}", encoding="utf-8")
                done = len(calls)
                runners.run_in_parts("x", inputs, raw, "python", jobs=2, blocks=["loudness-zwicker"])
                self.assertEqual(len(calls), done + 1)

    def test_a_matlab_runner_has_no_container(self) -> None:
        from lisqm_validation import runners
        with tempfile.TemporaryDirectory() as tmp:
            for options in ({}, {"jobs": 2}, {"parts": True}, {"blocks": ["sharpness"]}):
                with self.assertRaisesRegex(SystemExit, "sqat: a matlab runner is run in the Validation workflow"):
                    runners.run("sqat", Path(tmp) / "inputs", Path(tmp) / "raw" / "sqat.json", container=True,
                                **options)
            self.assertEqual(list(Path(tmp).iterdir()), [])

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


class RawOutputTest(unittest.TestCase):
    """What an adapter writes is not trusted: how the harness reads it, and what it records of the run. Docker and the
    interpreters are replaced by functions. Needs no NumPy."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.inputs = self.root / "inputs"
        self.inputs.mkdir()
        (self.inputs / "manifest.json").write_text(json.dumps({"samples": [{"id": "a", "sha256": "sha of a"}]}),
                                                   encoding="utf-8")
        self.raw = self.root / "raw" / "x.json"

    def spec(self, **environment: str) -> dict:
        folder = self.root / "runner"
        folder.mkdir(exist_ok=True)
        (folder / "runner.yaml").write_text("project: x\n", encoding="utf-8")
        (folder / "run.py").write_text("x = 1\n", encoding="utf-8")
        (folder / "requirements.txt").write_text("x==1\n", encoding="utf-8")
        return {"id": "x", "dir": folder, "version": "1.0", "source": {"package": "pypi:x==1.0"},
                "environment": {"kind": "python", "python": "3.13", "image": PINNED,
                                "requirements": "requirements.txt", **environment},
                "command": ["{interpreter}", "-I", "run.py"], "metrics": {"sharpness": {}}}

    def test_a_source_that_is_an_archive(self) -> None:
        """Unpacked once, with the files that the project would download; what does not have its checksum, or would be
        written outside the folder, stops the run and leaves nothing."""
        from lisqm_validation import runners
        served = self.root / "served"
        served.mkdir()

        def archive(name: str, *items: tuple[str, str]) -> dict:
            with zipfile.ZipFile(served / name, "w") as z:
                for item, text in items:
                    z.writestr(item, text)
            return {"archive": (served / name).as_uri(),
                    "sha256": hashlib.sha256((served / name).read_bytes()).hexdigest()}

        (served / "filter.mat").write_bytes(b"filter")
        extra = {"path": "code/aux/filter.mat", "url": (served / "filter.mat").as_uri(),
                 "sha256": hashlib.sha256(b"filter").hexdigest()}
        spec = {"id": "x", "source": {**archive("good.zip", ("code/run.m", "x = 1;")), "files": [extra]}}
        folder = runners.checkout(spec, self.root)
        self.assertEqual(((folder / "code" / "run.m").read_text(), (folder / "code/aux/filter.mat").read_bytes()),
                         ("x = 1;", b"filter"))
        shutil.rmtree(served / "good.zip", ignore_errors=True)
        self.assertEqual(runners.checkout(spec, self.root), folder)
        with tarfile.open(served / "good.tar.gz", "w:gz") as t:
            t.add(served / "filter.mat", "code/filter.mat")
        with tarfile.open(served / "link.tar", "w") as t:
            link = tarfile.TarInfo("code/link")
            link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
            t.addfile(link)
        tar = [{"archive": (served / n).as_uri(), "sha256": hashlib.sha256((served / n).read_bytes()).hexdigest()}
               for n in ("good.tar.gz", "link.tar")]
        unpacked = runners.checkout({"id": "t", "source": tar[0]}, self.root)
        self.assertEqual((unpacked / "code" / "filter.mat").read_bytes(), b"filter")
        shutil.rmtree(unpacked)
        for source, message in ((tar[1], "leads out of it"),
                                ({**archive("bad.zip", ("a", "b")), "sha256": "0" * 64}, "SHA-256 differs"),
                                (archive("out.zip", ("../../out.txt", "b")), "leads out of it")):
            with self.assertRaisesRegex(SystemExit, message):
                runners.checkout({"id": "x", "source": source}, self.root)
        self.assertEqual([p.name for p in (self.root / "src").iterdir()], [folder.name])
        self.assertEqual(list(self.root.rglob("out.txt")), [])

    def test_the_shared_functions_count_for_the_runners_that_use_them(self) -> None:
        from lisqm_validation import runners
        shared = self.root / "matlab"
        shared.mkdir()
        (shared / "lisqm_samples.m").write_text("% 1", encoding="utf-8")
        with mock.patch.object(runners, "SHARED", shared):
            before = [runners.runner_record(self.spec(**env))["files"] for env in ({}, {"shared": True})]
            (shared / "lisqm_samples.m").write_text("% 2", encoding="utf-8")
            after = [runners.runner_record(self.spec(**env))["files"] for env in ({}, {"shared": True})]
        self.assertEqual(before[0], after[0])
        self.assertNotEqual(before[1], after[1])

    def test_show(self) -> None:
        from lisqm_validation import runners
        text = runners.shown({"runtime": "MATLAB", "values": {"m": {"a": {"N": 1.5, "N_t": [3.0, 1.0, float("nan")]}}},
                              "errors": {"m": {"b": {"N": "no value"}}}})
        self.assertIn("  a: N 1.5; N_t 3 values (2 numbers), median 3, largest 3\n", text)
        self.assertIn("m: errors\n  b: N no value\n", text)

    def test_only_a_regular_file_of_a_reasonable_size_is_read(self) -> None:
        from lisqm_validation import runners
        good = self.root / "good.json"
        good.write_text('{"values": {}}', encoding="utf-8")
        self.assertEqual(runners.read_raw(good), {"values": {}})
        self.assertEqual(runners.read_raw(good, limit=14), {"values": {}})
        with self.assertRaisesRegex(runners.OutputError, "larger than 13 bytes"):
            runners.read_raw(good, limit=13)
        (self.root / "link.json").symlink_to(good)
        os.mkfifo(self.root / "pipe.json")
        (self.root / "folder.json").mkdir()
        (self.root / "list.json").write_text("[]", encoding="utf-8")
        (self.root / "half.json").write_text('{"values": ', encoding="utf-8")
        (self.root / "deep.json").write_text("[" * 200_000, encoding="utf-8")
        for name, message in (("link", "symbolic link"), ("pipe", "not a regular file"),
                              ("folder", "not a regular file"), ("list", "not a JSON object"),
                              ("half", "not valid JSON"), ("deep", "not valid JSON"), ("none", "cannot be read")):
            with self.assertRaisesRegex(runners.OutputError, message, msg=name):
                runners.read_raw(self.root / f"{name}.json")

    def test_a_file_is_written_in_one_step(self) -> None:
        from lisqm_validation import runners
        other = self.root / "other"
        other.write_text("kept", encoding="utf-8")
        self.raw.parent.mkdir()
        self.raw.symlink_to(other)
        runners.write_file(self.raw, "new")
        self.assertFalse(self.raw.is_symlink())
        self.assertEqual((self.raw.read_text(encoding="utf-8"), other.read_text(encoding="utf-8")), ("new", "kept"))
        with self.assertRaises(UnicodeEncodeError):
            runners.write_file(self.raw, "\ud800")
        self.assertEqual([(p.name, p.read_text(encoding="utf-8")) for p in self.raw.parent.iterdir()],
                         [("x.json", "new")])

    def in_container(self, write) -> dict:
        """A run in a container, where `write` stands for the adapter: it is given the output file on the host."""
        from lisqm_validation import runners

        def docker(*args: str, **_) -> None:
            self.assertEqual(args[-2:], ("/inputs", "/out/raw.json"))
            out = next(a for a in args if a.endswith(":/out"))
            write(Path(out.removesuffix(":/out")) / "raw.json")

        with mock.patch.object(runners, "load", return_value=self.spec()), \
                mock.patch.object(runners, "container_environment", return_value=("ref", self.root / "venv")), \
                mock.patch.object(runners, "_docker", docker):
            runners.run("x", self.inputs, self.raw, container=True)
        return json.loads(self.raw.read_text(encoding="utf-8"))

    def test_the_memory_of_a_container(self) -> None:
        """8 GB, or what runner.yaml gives (`memory`, up to 14); it is not part of what an output records."""
        from lisqm_validation import runners
        seen = []

        def docker(*args: str, **_) -> None:
            seen.append(args[args.index("--memory") + 1])
            out = next(a for a in args if a.endswith(":/out"))
            (Path(out.removesuffix(":/out")) / "raw.json").write_text('{"values": {}}', encoding="utf-8")

        made = []
        for given in ({}, {"memory": 14}):
            with mock.patch.object(runners, "load", return_value={**self.spec(), **given}), \
                    mock.patch.object(runners, "container_environment", return_value=("ref", self.root / "venv")), \
                    mock.patch.object(runners, "_docker", docker):
                runners.run("x", self.inputs, self.raw, container=True)
            made.append(json.loads(self.raw.read_text(encoding="utf-8"))["made"])
        self.assertEqual(seen, ["8g", "14g"])
        self.assertEqual(made[0], made[1])
        for wrong in (0, 15, "14g", True, 9.5):
            with self.assertRaisesRegex(SystemExit, "x: `memory` is a whole number of GB from 1 to 14", msg=wrong):
                runners.memory({"id": "x", "memory": wrong})
        for rid in runners.ids():
            runners.memory(runners.load(rid))

    def test_the_harness_records_what_made_an_output(self) -> None:
        from lisqm_validation import runners
        text = json.dumps({"runtime": "r", "values": {}, "made": {"runner": {}, "how": "a lie", "samples": {}}})
        raw = self.in_container(lambda out: out.write_text(text, encoding="utf-8"))
        spec = self.spec()
        digest = hashlib.sha256(b"requirements.txt\0x==1\n\0run.py\0x = 1\n\0").hexdigest()
        self.assertEqual(raw, {"runtime": "r", "values": {}, "made": {
            "runner": {"version": "1.0", "source": spec["source"], "environment": spec["environment"],
                       "command": spec["command"], "files": digest},
            "how": f"container {PINNED}", "samples": {"a": "sha of a"}}})

        def interpreter(command: list[str], **_) -> None:
            self.assertEqual(command[:4], ["/opt/python", "-I", "run.py", str(self.inputs.resolve())])
            Path(command[-1]).write_text(text, encoding="utf-8")

        with mock.patch.object(runners, "load", return_value=spec), \
                mock.patch.object(runners.subprocess, "run", interpreter):
            runners.run("x", self.inputs, self.raw, "/opt/python")
        local = json.loads(self.raw.read_text(encoding="utf-8"))
        self.assertEqual(local["made"], {**raw["made"], "how": "local /opt/python"})
        self.assertEqual([p.name for p in self.raw.parent.iterdir()], ["x.json"])  # nothing temporary is left

    def test_a_link_written_by_a_container_is_not_followed(self) -> None:
        secret = self.root / "secret.json"
        secret.write_text('{"secret": 1}', encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "x: .*symbolic link"):
            self.in_container(lambda out: out.symlink_to(secret))
        with self.assertRaisesRegex(SystemExit, "x: .*cannot be read"):
            self.in_container(lambda out: None)
        self.assertFalse(self.raw.exists())

    def test_a_part_with_a_bad_output_fails(self) -> None:
        from lisqm_validation import runners
        manifest = {"samples": [{"id": "a", "file": "a.wav", "sha256": "sha of a", "duration": 1}]}
        (self.inputs / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (self.inputs / "a.wav").write_bytes(b"")
        with mock.patch.object(runners, "load", return_value=self.spec()), \
                mock.patch.object(runners.subprocess, "run", lambda command, **_: Path(command[-1]).mkdir()), \
                self.assertRaisesRegex(SystemExit, "1 of 1 parts failed(.|\n)*a: .*not a regular file"):
            runners.run_in_parts("x", self.inputs, self.raw, "/opt/python")
        self.assertFalse(self.raw.exists())

    def test_stamp_records_what_made_an_output_of_matlab(self) -> None:
        from lisqm_validation import runners
        self.raw.parent.mkdir()
        self.raw.write_text(json.dumps({"runtime": "MATLAB", "made": "a lie"}), encoding="utf-8")
        run_py = runpy.run_path(str(ROOT / "validation" / "run.py"), run_name="lisqm_run")

        def stamp(*more: str) -> None:
            with mock.patch.object(sys, "argv", ["run.py", "stamp", *more, "--inputs", str(self.inputs), "--raw",
                                                 str(self.raw)]), mock.patch("builtins.print"):
                run_py["main"]()

        stamp("sqat", "--interpreter", "matlab")
        self.assertEqual(json.loads(self.raw.read_text(encoding="utf-8")), {
            "runtime": "MATLAB", "made": {"runner": runners.runner_record(runners.load("sqat")), "how": "local matlab",
                                          "samples": {"a": "sha of a"}}})
        with self.assertRaisesRegex(SystemExit, "for MATLAB runners only"):
            stamp("mosqito", "--interpreter", "matlab")
        with self.assertRaisesRegex(SystemExit, "--interpreter"):
            stamp("sqat")
        good = self.raw.rename(self.root / "good.json")
        self.raw.symlink_to(good)
        with self.assertRaisesRegex(SystemExit, "symbolic link"):
            stamp("sqat", "--interpreter", "matlab")

    def test_one_run_of_a_runner_at_a_time(self) -> None:
        from lisqm_validation import runners
        with runners.locked("x", self.root):
            with self.assertRaisesRegex(SystemExit, "x: another run of this runner is in progress .*x.lock"):
                with runners.locked("x", self.root):
                    self.fail("the lock was given twice")
            with runners.locked("y", self.root):
                pass  # another runner may run
        with self.assertRaises(ValueError), runners.locked("x", self.root):
            raise ValueError
        with runners.locked("x", self.root):
            pass  # released, also after a failure

    def test_the_commands_hold_the_lock_around_a_run(self) -> None:
        from lisqm_validation import runners
        run_py = runpy.run_path(str(ROOT / "validation" / "run.py"), run_name="lisqm_run")
        seen = []

        def run(runner_id: str, *_, **__) -> None:
            with self.assertRaisesRegex(SystemExit, "another run"), locked(runner_id):
                self.fail("the lock was not held")
            seen.append(runner_id)

        def locked(runner_id: str):
            return original(runner_id, self.root)

        original = runners.locked
        with mock.patch.object(runners, "locked", locked), mock.patch.object(runners, "run", run), \
                mock.patch("builtins.print"), \
                mock.patch.object(sys, "argv", ["run.py", "run", "mosqito", "sqat", "--raw", str(self.root)]):
            run_py["main"]()
        self.assertEqual(seen, ["mosqito", "sqat"])

    def test_an_environment_without_its_marker_is_made_again(self) -> None:
        from lisqm_validation import runners
        commands: list[list[str]] = []
        fail = {"pip"}

        def run(command: list[str], **_) -> None:
            commands.append(command)
            if command[1:3] == ["-m", "venv"]:
                (Path(command[3]) / "bin").mkdir(parents=True)
                (Path(command[3]) / "bin" / "python").write_text("", encoding="utf-8")
            elif fail:
                raise subprocess.CalledProcessError(1, "pip")

        with mock.patch.object(runners, "load", return_value=self.spec()), \
                mock.patch.object(runners, "_python", return_value="python"), \
                mock.patch.object(runners.subprocess, "run", run):
            with self.assertRaises(subprocess.CalledProcessError):
                runners.environment("x", self.root)
            fail.clear()
            where = next((self.root / "envs").iterdir())
            (where / "left over").write_text("", encoding="utf-8")
            python = runners.environment("x", self.root)
            self.assertEqual(python, where / "bin" / "python")
            self.assertEqual(sorted(p.name for p in where.iterdir()), ["bin", "installed"])
            self.assertEqual(len(commands), 4)
            runners.environment("x", self.root)
            self.assertEqual(len(commands), 4)  # complete: used as it is

    def julia(self) -> dict:
        spec = self.spec()
        for name in ("Project.toml", "Manifest.toml"):
            (spec["dir"] / name).write_text(f"# {name}\n", encoding="utf-8")
        return {**spec, "environment": {"kind": "julia", "image": PINNED, "registry": "1" * 40},
                "command": ["{interpreter}", "run.jl"]}

    def test_julia_packages_are_compiled_without_a_network(self) -> None:
        """Fetched in one container, compiled in another one that has no network; an installation that was cut off is
        made again, a complete one is used as it is."""
        from lisqm_validation import runners
        spec, calls = self.julia(), []

        def docker(*args: str, **_) -> None:
            calls.append(" ".join(args))
            if len(calls) == 1:
                raise subprocess.CalledProcessError(1, "docker")

        with mock.patch.object(runners, "_at_commit", return_value=self.root) as registry, \
                mock.patch.object(runners, "image", return_value="ref"), mock.patch.object(runners, "_docker", docker):
            with self.assertRaises(subprocess.CalledProcessError):
                runners.container_environment(spec, self.root)
            ref, venv = runners.container_environment(spec, self.root)
            self.assertEqual(registry.call_args.args[1:3], (runners.REGISTRY, "1" * 40))
            self.assertEqual({p.name for p in (venv / "project").iterdir()}, {"Project.toml", "Manifest.toml"})
            _, fetch, compile_ = calls
            self.assertRegex(fetch, r"ref julia --startup-file=no -e import Pkg; Pkg\.instantiate\(.*allow_build=false")
            self.assertNotIn("--network none", fetch)
            self.assertRegex(compile_, r"^run --rm --network none --cap-drop ALL .* import Pkg; Pkg\.precompile\(\)$")
            for call in (fetch, compile_):
                self.assertIn(f"{venv}:/venv -v {self.root}:/venv/depot/registries/General:ro", call)
            self.assertEqual(runners.container_environment(spec, self.root), (ref, venv))
            self.assertEqual(len(calls), 3)
            (spec["dir"] / "Manifest.toml").write_text("# other versions\n", encoding="utf-8")
            self.assertNotEqual(runners.container_environment(spec, self.root)[1], venv)

    def test_a_julia_runner_runs_in_a_container_only(self) -> None:
        from lisqm_validation import runners
        spec, calls = self.julia(), []

        def docker(*args: str, **_) -> None:
            calls.append(" ".join(args))
            out = next(a for a in args if a.endswith(":/out"))
            (Path(out.removesuffix(":/out")) / "raw.json").write_text('{"values": {}}', encoding="utf-8")

        with mock.patch.object(runners, "load", return_value=spec), \
                mock.patch.object(runners, "container_environment", return_value=("ref", self.root / "venv")), \
                mock.patch.object(runners, "_docker", docker):
            for options in ({}, {"jobs": 2}):
                with self.assertRaisesRegex(SystemExit, "x: its Julia packages are installed in a container only"):
                    runners.run("x", self.inputs, self.raw, **options)
            self.assertEqual(calls, [])
            runners.run("x", self.inputs, self.raw, container=True)
        for text in (*runners.LOCKED[:2], "-e JULIA_DEPOT_PATH=/tmp/depot:/venv/depot:", "-e JULIA_PROJECT=/venv/project"):
            self.assertIn(text, calls[0])
        self.assertTrue(calls[0].endswith(" ref julia run.jl /inputs /out/raw.json"), calls[0])
        self.assertEqual(json.loads(self.raw.read_text(encoding="utf-8"))["made"]["how"], f"container {PINNED}")

    def test_the_lock_file_of_a_julia_runner(self) -> None:
        """Made from Project.toml and the registry at the pinned commit."""
        from lisqm_validation import runners
        spec, calls = self.julia(), []

        def docker(*args: str, **_) -> None:
            calls.append(" ".join(args))
            project = Path(next(a for a in args if a.endswith(":/venv")).removesuffix(":/venv")) / "project"
            self.assertEqual([p.name for p in project.iterdir()], ["Project.toml"])
            (project / "Manifest.toml").write_text("# locked\n", encoding="utf-8")

        with mock.patch.object(runners, "load", return_value=spec), \
                mock.patch.object(runners, "_at_commit", return_value=self.root), \
                mock.patch.object(runners, "image", return_value="ref"), mock.patch.object(runners, "_docker", docker):
            path = runners.lock("x")
        self.assertEqual((path, path.read_text(encoding="utf-8")), (spec["dir"] / "Manifest.toml", "# locked\n"))
        self.assertTrue(calls[0].endswith("import Pkg; Pkg.resolve()"), calls[0])

    def test_a_build_without_its_marker_is_made_again(self) -> None:
        from lisqm_validation import runners
        spec = self.spec(build={"image": PINNED, "tools": [], "command": ["build", "{out}"]})
        spec["source"] = {"git": "https://example.invalid/x", "commit": "1" * 40}
        builds = []

        def docker(*args: str, **_) -> None:
            builds.append(args)
            out = Path(next(a for a in args if a.endswith(":/out")).removesuffix(":/out"))
            self.assertEqual(list(out.iterdir()), [])
            (out / "x-1.0-py3-none-any.whl").write_bytes(b"half" if len(builds) == 1 else b"whole")
            if len(builds) == 1:
                raise subprocess.CalledProcessError(1, "docker")

        with mock.patch.object(runners, "checkout", return_value=self.root), \
                mock.patch.object(runners, "image", return_value="ref"), mock.patch.object(runners, "_docker", docker):
            with self.assertRaises(subprocess.CalledProcessError):
                runners.container_build(spec, self.root)
            wheel = runners.container_build(spec, self.root)
            self.assertEqual(wheel.read_bytes(), b"whole")
            self.assertEqual(runners.container_build(spec, self.root), wheel)
            self.assertEqual(len(builds), 2)
            # Another commit is another build, and another environment, even with the same lock file.
            key = runners._build_key(spec)
            spec["source"]["commit"] = "2" * 40
            self.assertNotEqual(runners._build_key(spec), key)
            self.assertNotEqual(runners.container_build(spec, self.root).parent, wheel.parent)

    def test_a_build_can_leave_a_program(self) -> None:
        """A project in another language: LISQM's own source file calls it, and the adapter starts the program."""
        from lisqm_validation import runners
        spec = self.spec(build={"image": PINNED, "files": ["main.cpp"], "command": ["sh", "/runner/build.sh"],
                                "program": "lisqm"})
        spec["source"] = {"git": "https://example.invalid/x", "commit": "1" * 40}
        (spec["dir"] / "main.cpp").write_text("int main() {}\n", encoding="utf-8")
        calls = []

        def docker(*args: str, **_) -> None:
            calls.append(args)
            for a in args:
                if a.endswith(":/out"):
                    (Path(a.removesuffix(":/out")) / "lisqm").write_bytes(b"program")

        with mock.patch.object(runners, "checkout", return_value=self.root), \
                mock.patch.object(runners, "image", return_value="ref"), mock.patch.object(runners, "_docker", docker):
            program = runners.container_build(spec, self.root)
            self.assertEqual((program.name, program.read_bytes()), ("lisqm", b"program"))
            self.assertIn(f"{spec['dir'].resolve()}:/runner:ro", calls[0])
            runners.container_environment(spec, self.root)
            self.assertIn("install -m 755 /built/lisqm /venv/bin/", calls[-1][-1])
            # Another source file of LISQM is another program.
            (spec["dir"] / "main.cpp").write_text("int main() { return 1; }\n", encoding="utf-8")
            self.assertNotEqual(runners.container_build(spec, self.root).parent, program.parent)
            with self.assertRaisesRegex(SystemExit, "in a container only"):
                runners.build(spec, self.root)
            program.unlink()
            with self.assertRaisesRegex(SystemExit, "left no program"):
                runners._built(spec, program.parent)


class Anything(float):
    """Stands for whatever a project's function returns: a number that has every attribute and item, and four of them
    when it is taken apart (the total, the ratios, the prominences and the frequencies of tones)."""

    def __iter__(self) -> Iterator[Anything]:
        return iter([Anything(1.0)] * 4)

    def __len__(self) -> int:
        return 4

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
                    "phonometry": ["phonometry", "phonometry.environment", "phonometry.psychoacoustics"],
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
            tones = [v["every"] for m, v in raw["values"].items() if m.startswith("tone-to-noise-")]
            self.assertEqual(tones, [{"TNR": 1.0, "TNR_f": 1.0, "PR": 1.0, "PR_f": 1.0}]
                             if runner in ("mosqito", "phonometry") else [], runner)
            self.assertEqual({m: e for m, e in raw["errors"].items() if e}, {}, runner)

    def test_adapters_that_start_a_program(self) -> None:
        """The program beside the interpreter is replaced by a script, which prints the size of its input and fails for
        the sharpness. The program and the quantities are the ones that runner.yaml names."""
        from lisqm_validation import runners
        recipes = {r: runners.load(r) for r in runners.ids()}
        with_program = {r: s for r, s in recipes.items() if s["environment"].get("build", {}).get("program")}
        del with_program["zwickerloudness-sourceforge"]  # it has two tools, which read files: the next test
        self.assertEqual(set(with_program), {"deeuu-loudness", "kirin-hypha", "mosqito-net", "soundpalette"})
        for runner, spec in with_program.items():
            calls = {m: set(b["calls"]) for m, b in spec["metrics"].items()}
            value = '{\\"LTL_t\\": [$n], \\"STL_t\\": [$n]}' if runner == "deeuu-loudness" else "$n"
            with tempfile.TemporaryDirectory() as tmp:
                program = Path(tmp) / spec["environment"]["build"]["program"]
                program.write_text('#!/bin/sh\nn=$(wc -c | tr -d " ")\n'
                                   'if [ "$2" = sharpness/S ]; then echo "no  value" >&2; exit 3; fi\n'
                                   f'echo "{{\\"runtime\\": \\"Script $1\\", \\"value\\": {value}}}"\n', encoding="utf-8")
                program.chmod(0o755)
                self.manifest(Path(tmp))
                with mock.patch.object(sys, "executable", str(Path(tmp) / "python")):
                    adapter = runpy.run_path(str(spec["dir"] / "run.py"), run_name="lisqm_adapter")
                adapter["main"](tmp, str(Path(tmp) / "raw.json"))
                raw = json.loads((Path(tmp) / "raw.json").read_text(encoding="utf-8"))
            size = [3840] if runner == "deeuu-loudness" else 3840  # 480 samples of 8 bytes
            expected = {m: {q: size for q in quantities} for m, quantities in calls.items() if m != "sharpness"}
            self.assertEqual({m: v["every"] for m, v in raw["values"].items() if v}, expected, runner)
            self.assertEqual(set(raw["values"].get("loudness-zwicker", {})),
                             {"limited", "every"} if "loudness-zwicker" in calls else set(), runner)
            self.assertEqual({m: e for m, e in raw["errors"].items() if e},
                             {"sharpness": {"every": {"S": "RuntimeError: no value"}}} if "sharpness" in calls else {})
            self.assertEqual(raw["runtime"], "Script diffuse" if runner == "deeuu-loudness" else
                             "Script diffuse, Script free")
            self.assertEqual(raw["packages"], {})

    def test_zwickerloudness_gets_a_sound_and_the_levels_of_a_loudspeaker(self) -> None:
        """Its first tool is given a 16-bit stereo file at 44.1 kHz at full scale, with the level of a tone at full
        scale for every band; its second tool the file of the first one, and the sound field."""
        from scipy.io import wavfile
        script = """import json, sys
from array import array
tool, answers = sys.argv[1], sys.stdin.read().split()
if tool == "bandsplitter":
    data = open(sys.argv[2], "rb").read()
    x = array("h", data[44:])
    levels = [float(line.split(";")[1]) for line in open(sys.argv[3]).read().split()[1:]]
    assert answers == ["1", "1"] and data[:4] == b"RIFF" and data[36:40] == b"data"
    assert int.from_bytes(data[40:44], "little") == len(data) - 44 and len(x) == 882 and x[::2] == x[1::2]
    assert (data[22], int.from_bytes(data[24:28], "little"), data[34]) == (2, 44100, 16), data[:44]
    assert len(set(levels)) == 1 and max(map(abs, x)) in (0, 32767)
    with open("sound.csv", "w") as f:
        f.write("FREQ;SPL\\n" + f"25;{levels[0]}\\n" * 28)
else:
    level = float(open(sys.argv[2]).read().split(";")[2].split()[0]) + (1000 if answers == ["D"] else 0)
    print(f"Loudness  N : {level:.2f} Sones GF")
    print(json.dumps({"runtime": "Script", "N": level + SHIFT}))
"""
        for shift, silent in ((0, False), (0, True), (1, False)):
            with self.subTest(shift=shift, silent=silent), tempfile.TemporaryDirectory() as tmp:
                program = Path(tmp) / "lisqm-zwickerloudness"
                program.write_text(f"#!{sys.executable}\n" + script.replace("SHIFT", str(shift)), encoding="utf-8")
                program.chmod(0o755)
                self.manifest(Path(tmp))
                with mock.patch.object(sys, "executable", str(Path(tmp) / "python")):
                    adapter = runpy.run_path(str(ROOT / "validation" / "runners" / "zwickerloudness-sourceforge" / "run.py"),
                                             run_name="lisqm_adapter")
                x = 0.0 if silent else 0.2 * np.sin(2 * np.pi * 1000 * np.arange(480) / 48000)
                wavfile.write(Path(tmp) / "every.wav", 48000, (x + np.zeros(480)).astype(np.float32))
                adapter["main"](tmp, str(Path(tmp) / "raw.json"))
                raw = json.loads((Path(tmp) / "raw.json").read_text(encoding="utf-8"))
            entry = "loudness-zwicker--din-45631-1991"
            if shift:  # the variable is not what the tool printed
                self.assertEqual(raw["values"][entry], {})
                self.assertIn("is not that of its variable N", raw["errors"][entry]["every"]["N"])
                continue
            self.assertEqual((raw["errors"][entry], raw["runtime"], raw["packages"]), ({}, "Script", {}))
            value = raw["values"][entry]["every"]["N"] - 1000  # the sample is for a diffuse field
            self.assertAlmostEqual(value, 0 if silent else 76.99, delta=0.3)  # 0.2 Pa: 77 dB

    def test_numpylib_runs_in_a_folder_of_its_own(self) -> None:
        """Its code reads data/ from the folder that it is run in and writes to it: neither the checkout nor the folder
        of the adapter changes. A call that fails is recorded for all of its quantities."""
        code = ("import json, numpy\n\nclass model:\n    def __init__(self, free):\n"
                "        with open('data/values.json') as f:\n"
                "            self.loudness = json.load(f)['free' if free else 'diffuse']\n"
                "        open('gfg.txt', 'w').close()\n\n    def moore1997(self, x, fs):\n"
                "        class returned:\n            class Loudness:\n                monauralLoudness = self.loudness\n"
                "        return returned\n\n    def glasberg2002(self, x, fs):\n        raise MemoryError('too long')\n")
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in {"source/Models/model.py": code, "source/data/values.json": '{"free": 1, "diffuse": 3}',
                               "source/Models/__init__.py": "", "inputs/README": ""}.items():
                path = Path(tmp) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            self.manifest(Path(tmp) / "inputs")
            before = os.getcwd()
            adapter = runpy.run_path(str(ROOT / "validation" / "runners" / "numpylib-psychoacoustic" / "run.py"),
                                     run_name="lisqm_adapter")
            with mock.patch.dict(sys.modules), mock.patch.dict(os.environ), mock.patch.object(sys, "path", sys.path[:]):
                adapter["main"](f"{tmp}/source", f"{tmp}/inputs", f"{tmp}/raw.json")
            self.assertEqual(os.getcwd(), before)
            self.assertFalse((Path(tmp) / "source" / "gfg.txt").exists())
            raw = json.loads((Path(tmp) / "raw.json").read_text(encoding="utf-8"))
        time_varying = "loudness-moore-glasberg-time-varying--glasberg-moore-2002"
        self.assertEqual(raw["values"], {"loudness-moore-glasberg--moore-1997": {"every": {"N": 6.0}}, time_varying: {}})
        why = "MemoryError: too long"
        self.assertEqual(raw["errors"][time_varying], {"every": {"LTL_t": why, "STL_t": why}})

    def octave(self, runner: str, code: str) -> str:
        """What GNU Octave prints for a statement run in the folder of a MATLAB runner, as the harness calls it."""
        run = subprocess.run(["octave", "--no-gui", "--norc", "--quiet", "--eval", code], capture_output=True,
                             cwd=ROOT / "validation" / "runners" / runner, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout

    def in_octave(self, runner: str, stubs: dict[str, str]) -> dict:
        """The raw output of a MATLAB runner's adapter in GNU Octave, for a project that consists of stubs."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name, code in {**stubs, "private/empty.m": ""}.items():
                path = folder / "source" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(code, encoding="utf-8")
            (folder / "inputs").mkdir()
            self.manifest(folder / "inputs")
            self.octave(runner, f"lisqm_run('{folder / 'inputs'}', '{folder / 'raw.json'}', '{folder / 'source'}')")
            return json.loads((folder / "raw.json").read_text(encoding="utf-8"))

    @unittest.skipUnless(OCTAVE, "GNU Octave is not installed, or without its signal package")
    def test_matlab_adapters_in_octave(self) -> None:
        def stub(name: str, arguments: str, *fields: str) -> dict[str, str]:
            return {f"{name}.m": f"function OUT = {name}({arguments})\n" + "\n".join(fields) + "\nend\n"}

        raw = self.in_octave("sqat", {
            **stub("startup_SQAT", "varargin", "OUT = 1;"),
            **stub("Loudness_ISO532_1", "x, fs, field, method, skip, show", "OUT.Loudness = 1 + field;",
                   "OUT.InstantaneousLoudness = [1; 2; 3];", "OUT.InstantaneousSpecificLoudness = 7;",
                   "OUT.time = 0;", "OUT.N5 = 2;", "if method == 2, printf('loudness over time\\n'); end"),
            **stub("Sharpness_DIN45692", "x, fs, weighting, field, method, skip, a, b", "OUT.Sharpness = 1.5;"),
            **stub("Sharpness_DIN45692_from_loudness", "N, weighting, time, skip, show", "OUT.S5 = N;"),
            **stub("Roughness_Daniel1997", "x, fs, skip, show", "OUT.InstantaneousRoughness = [4 5]';", "OUT.R5 = 5;"),
            **stub("FluctuationStrength_Osses2016", "x, fs, method, skip, show",
                   "OUT.InstantaneousFluctuationStrength = method;", "OUT.FS5 = 11;"),
            **stub("Tonality_Aures1985", "x, fs, field, skip, show", "OUT.InstantaneousTonality = zeros(0, 1);",
                   "OUT.K5 = 13;"),
            **stub("PsychoacousticAnnoyance_Zwicker1999_from_percentile", "N, S, R, FS",
                   "OUT = N + 100 * S + 1e4 * R + 1e6 * FS;"),
            **stub("PsychoacousticAnnoyance_More2010_from_percentile", "N, S, R, FS, K", "OUT = K;"),
            **stub("PsychoacousticAnnoyance_Di2016_from_percentile", "N, S, R, FS, K", "error('not this one');"),
            **stub("EPNL_FAR_Part36", "x, fs", "OUT.EPNL = 95.5;"),
        })
        self.assertEqual(raw["values"], {
            "loudness-zwicker": {"limited": {"N": 1, "N_t": [1, 2, 3]}, "every": {"N": 2, "N_t": [1, 2, 3]}},
            "sharpness": {"every": {"S": 1.5}}, "roughness-daniel-weber": {"every": {"R_t": [4, 5]}},
            "fluctuation-strength-osses": {"every": {"FS_t": 1}}, "tonality-aures": {},
            "psychoacoustic-annoyance": {"every": {"PA": 11050702}},
            "psychoacoustic-annoyance--more-2010": {"every": {"PA": 13}}, "psychoacoustic-annoyance--di-2016": {},
            "epnl": {"every": {"EPNL": 95.5}}})
        self.assertEqual({m: e for m, e in raw["errors"].items() if e}, {
            "tonality-aures": {"every": {"K_t": "no value was returned"}},
            "psychoacoustic-annoyance--di-2016": {"every": {"PA": "not this one"}}})
        self.assertTrue(raw["runtime"].startswith("GNU Octave "))
        self.assertEqual(list(raw["packages"]), ["signal"])

        raw = self.in_octave("fluctuation-strength-tue", {
            **stub("FS_TUe_start", "", "OUT = 1;"),
            **stub("FluctuationStrength_TUe", "x, fs, N", "OUT = [fs N numel(x)];")})
        self.assertEqual(raw["values"], {"fluctuation-strength-osses": {"every": {"FS_t": [44100, 440, 440]}}})

    @unittest.skipUnless(OCTAVE, "GNU Octave is not installed, or without its signal package")
    def test_matlab_functions_for_octave(self) -> None:
        """What MATLAB documents for buffer, ifft (x, 'symmetric') and interp1 (…, 'spline' or 'pchip'). The buffer of
        SQAT also makes frames without overlap, which FluctuationStrength_TUe does not use."""
        folders = {r: ROOT / "validation" / "runners" / r / "octave" for r in ("sqat", "fluctuation-strength-tue")}
        self.assertEqual(len({(f / "interp1.m").read_text(encoding="utf-8") for f in folders.values()}), 1)
        checks = {
            "buffer (1:9, 5, 3, 'nodelay')": "[1 3 5; 2 4 6; 3 5 7; 4 6 8; 5 7 9]",
            "buffer ((1:8)', 5, 3, 'nodelay')": "[1 3 5; 2 4 6; 3 5 7; 4 6 8; 5 7 0]",
            "size (buffer (zeros (480000, 1), 96000, 86400, 'nodelay'))": "[96000 41]",
            "buffer (1:9, 5)": "[1 6; 2 7; 3 8; 4 9; 5 0]",
            "buffer ((1:10)', 5)": "[1 6; 2 7; 3 8; 4 9; 5 10]",
            "ifft ([4 1+2i 3 99], 'symmetric')": "real (ifft ([4 1+2i 3 1-2i]))",
            "ifft ([4; 1+2i; 99], 'symmetric')": "real (ifft ([4; 1+2i; 1-2i]))",
            "ifft ([4 1+2i 3 99], 8, 2)": "builtin ('ifft', [4 1+2i 3 99], 8, 2)",
            "interp1 ([0 0.5], [3 4], 1, 'spline')": "5",
            "interp1 (1:4, (1:4).^2, 5, 'pchip')": "own (1:4, (1:4).^2, 5, 'pchip', 'extrap')",
            "interp1 (1:4, (1:4).^2, 5, 'spline', 7)": "7",
            "isna (interp1 ([0 0.5], [3 4], [0.25 1]))": "logical ([0 1])",
        }
        code = ("pkg load signal; own = @interp1; warning ('off', 'Octave:shadowed-function'); "
                "addpath (fullfile (pwd, 'octave')); interp1 (own); ")
        for runner, some in (("sqat", checks),
                             ("fluctuation-strength-tue", {a: b for a, b in checks.items() if "nodelay" in a})):
            tests = " ".join(f"printf ('%d', isequal (size ({a}), size ({b})) && max (abs (({a}) - ({b}))(:)) < 1e-12);"
                             for a, b in some.items())
            self.assertEqual(dict(zip(some, self.octave(runner, code + tests))), dict.fromkeys(some, "1"), runner)


if __name__ == "__main__":
    unittest.main()
