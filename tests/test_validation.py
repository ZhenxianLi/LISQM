"""Checks on LISQM's own runs of the implementations (data/validation/, scripts/pmi/validation.py, the results pages)
and on the harness that makes them (validation/lisqm_validation; those tests need NumPy and SciPy, from
validation/requirements.txt, and are skipped without them)."""

from __future__ import annotations

import csv
import io
import json
import math
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "validation"))

import build  # noqa: E402
from pmi import describe  # noqa: E402
from pmi.data import Index, load  # noqa: E402

try:
    import numpy as np
    import scipy  # noqa: F401
except ImportError:  # the site's own requirements do not include the harness
    np = None


def copy_data() -> tuple[tempfile.TemporaryDirectory, Path]:
    """A copy of data/ in a temporary root, to change without touching the repository."""
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    shutil.copytree(ROOT / "data", root / "data")
    return tmp, root


class RunsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.index = load()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.site = Path(cls.tmp.name) / "site"
        build.build_site(cls.index, cls.site)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_every_result_is_compared(self) -> None:
        v = self.index.validation
        self.assertTrue(v["results"], "data/validation/results/ has results")
        self.assertFalse(v["stale"], "every result was computed from the current inputs")
        for mid, r in self.index.runs.items():
            ids = r["ids"]
            self.assertEqual(len(ids), len(set(ids)), mid)
            for run in r["runs"]:
                self.assertIs(run["row"]["_run"], run, f"{mid}: the project's row knows its run")
                self.assertIn(mid, [x["metric"]["id"] for x in run["project"]["_runs"]])
            for q in r["quantities"]:
                for (a, b), x in r["pairs"][q["id"]].items():
                    self.assertIn((b, a), r["pairs"][q["id"]], f"{mid} {q['id']}: both directions")
                    self.assertGreaterEqual(x["max"], 0)
                    self.assertLessEqual(x["n"], len(r["samples"]))
                for sid, values in r["table"][q["id"]].items():
                    med = r["median"][q["id"]][sid]
                    self.assertLessEqual(min(values.values()), med)
                    self.assertGreaterEqual(max(values.values()), med)

    def test_the_samples_are_no_standard_test_signals(self) -> None:
        """The test signals of ISO 532-1 Annex B, DIN 45692 and other standards are licensed with the standards."""
        samples = yaml.safe_load((ROOT / "data" / "validation" / "samples.yaml").read_text(encoding="utf-8"))
        for s in samples["samples"]:
            text = json.dumps(s).lower()
            for word in ("annex", "test signal", "test_signal", "iso532", "iso_532", "din45692", "din_45692",
                         "ecma-418", "ecma418"):
                self.assertNotIn(word, text, s["id"])
            if "file" in s:
                self.assertIn(s["licence"], ("CC0-1.0", "CC-BY-4.0", "Apache-2.0", "MIT", "BSD-3-Clause"), s["id"])
                self.assertTrue(s["calibration"]["pa_per_full_scale"] > 0, s["id"])

    def test_no_personal_email_in_validation_data(self) -> None:
        for path in (ROOT / "data" / "validation").rglob("*"):
            if path.is_file():
                self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", path.read_text(encoding="utf-8")),
                                  str(path))

    def test_check_finds_bad_results(self) -> None:
        tmp, root = copy_data()
        with tmp:
            path = root / "data" / "validation" / "results" / "mosqito.json"
            r = json.loads(path.read_text(encoding="utf-8"))
            values = r["metrics"]["loudness-zwicker"]["values"]
            values["no-such-sample"] = {"N": 1.0}
            values["sine-1k-40"]["N"] = float("nan")
            values["sine-1k-60"]["X"] = 1.0
            r["metrics"]["no-such-metric"] = {"reference": "x", "values": {}}
            path.write_text(json.dumps(r), encoding="utf-8")
            other = json.loads(path.read_text(encoding="utf-8"))
            other.update(runner="other", project="no-such-project")
            (path.parent / "other.json").write_text(json.dumps(other), encoding="utf-8")
            problems = "\n".join(Index(root).validate())
        for expected in ("unknown sample 'no-such-sample'", "sine-1k-40 N is not a number",
                         "quantity 'X' is not in settings.yaml", "metric 'no-such-metric' is not in settings.yaml",
                         "unknown project 'no-such-project'"):
            self.assertIn(expected, problems)

    def test_results_from_other_inputs_are_not_compared(self) -> None:
        tmp, root = copy_data()
        with tmp:
            path = root / "data" / "validation" / "inputs.json"
            inputs = json.loads(path.read_text(encoding="utf-8"))
            inputs["set_sha256"] = "0" * 64
            path.write_text(json.dumps(inputs), encoding="utf-8")
            index = load(root)
        self.assertEqual(index.runs, {})
        self.assertEqual(len(index.validation["stale"]), len(index.validation["results"]))

    def test_texts(self) -> None:
        self.assertEqual(describe.fmt_diff(-1.6449), "−1.64 %")
        self.assertEqual(describe.fmt_diff(0.004), "0.00 %")
        self.assertEqual(describe.fmt_value(0.99816), "0.9982")
        self.assertEqual(describe.fmt_value(16.2292), "16.23")
        self.assertEqual(describe.within(0.004), "less than 0.01 %")
        r = self.index.runs["loudness-zwicker"]
        for run in r["runs"]:
            text = describe.run_sentence(self.index, r, run)
            self.assertIn(f"Compared with the {len(r['runs']) - 1} other implementations run", text)
            self.assertNotIn("version v", text)
        self.assertNotIn("automated", json.dumps(self.index.validation["settings"]).lower())

    def test_results_pages(self) -> None:
        for mid, r in self.index.runs.items():
            page = (self.site / "validation" / f"{mid}.html").read_text(encoding="utf-8")
            self.assertTrue((self.site / "validation" / f"{mid}.md").exists())
            data = json.loads(re.search(r'<script type="application/json" id="run-data">(.*?)</script>', page,
                                        re.S).group(1))
            self.assertEqual([x["id"] for x in data["runners"]], r["ids"])
            self.assertEqual(data["values"], r["table"])
            self.assertIn("validation.js?v=", page)
            for run in r["runs"]:  # every implementation in every pairwise table
                self.assertGreaterEqual(page.count(f'data-x="{run["result"]["runner"]}"'), len(r["runs"]) - 1)
            exported = json.loads((self.site / "validation" / f"{mid}.json").read_text(encoding="utf-8"))
            self.assertEqual(exported["values"], r["table"])
            rows = list(csv.DictReader(io.StringIO((self.site / "validation" / f"{mid}.csv").read_text())))
            self.assertEqual(len(rows), sum(len(vals) for q in r["table"].values() for vals in q.values()))
            for row in rows:
                self.assertTrue(math.isfinite(float(row["value"])))
        sitemap = (self.site / "sitemap.xml").read_text(encoding="utf-8")
        for mid in self.index.runs:
            self.assertIn(f"validation/{mid}.html", sitemap)

    def test_runs_follow_what_the_projects_report(self) -> None:
        """On a metric page, each run comes after the project's own statement, set apart; a metric that LISQM has
        not run still says so."""
        for mid, r in self.index.runs.items():
            page = (self.site / "metrics" / f"{mid}.html").read_text(encoding="utf-8")
            self.assertNotIn("has not run the code", page)
            self.assertEqual(page.count('<p class="lisqm-run">'), len(r["runs"]), mid)
            self.assertIn('<h2 id="runs">', page)
            for run in r["runs"]:
                project = (self.site / "projects" / f"{run['project']['id']}.html").read_text(encoding="utf-8")
                self.assertIn('<p class="lisqm-run">', project)
                md = (self.site / "metrics" / f"{mid}.md").read_text(encoding="utf-8")
                self.assertIn(f"**Run by {self.index.site['name']}:**", md)
        others = [m for m in self.index.metrics if m["id"] not in self.index.runs and m["_all_impls"]]
        page = (self.site / "metrics" / f"{others[0]['id']}.html").read_text(encoding="utf-8")
        self.assertIn("has not run the code", page)
        self.assertNotIn('<p class="lisqm-run">', page)


@unittest.skipIf(np is None, "the harness needs NumPy and SciPy (pip install -r validation/requirements.txt)")
class HarnessTest(unittest.TestCase):
    def test_signals_are_the_same_every_time_and_calibrated(self) -> None:
        from lisqm_validation import signals
        fs = 48000
        for params in ({"signal": "noise", "shape": "pink", "low": 20, "high": 20000, "level": 60, "duration": 2,
                        "seed": 1},
                       {"signal": "sine", "frequency": 1000, "level": 40, "duration": 2},
                       {"signal": "am", "frequency": 1000, "modulation": 70, "depth": 1, "level": 60, "duration": 2}):
            x = signals.make(params, fs)
            self.assertTrue(np.array_equal(x, signals.make(params, fs)), params["signal"])
            self.assertEqual(len(x), params["duration"] * fs)
            steady = x[fs // 10: -fs // 10]  # without the ramps
            level = 20 * math.log10(math.sqrt(float(np.mean(steady ** 2))) / signals.P_REF)
            self.assertAlmostEqual(level, params["level"], delta=0.05, msg=params["signal"])
        # The same seed gives the same numbers on every platform (PCG64, 53-bit floats).
        self.assertEqual(round(float(signals.uniform(1, 3)[0]), 12), round(float(signals.uniform(1, 3)[0]), 12))

    def test_derived_statistics(self) -> None:
        from lisqm_validation import collect
        out = collect.derive("loudness-zwicker", {"N": 1.5, "N_t": list(range(101))})
        self.assertEqual(out, {"N": 1.5, "N5": 95.0, "Nmax": 100.0})
        for bad in ("1.0", float("nan"), float("inf"), True, None):
            with self.assertRaises((ValueError, TypeError)):
                collect.derive("sharpness", {"S": bad})
        self.assertEqual(collect._round(16.229213), 16.2292)
        self.assertNotIn("\x00", collect._text("a\x00b\nc"))
        self.assertLessEqual(len(collect._text("x" * 1000)), collect.MAX_TEXT)



class RunnersTest(unittest.TestCase):
    """The runners (validation/runners/): what is run, at which version, in which environment. Needs no NumPy."""

    def test_runners_name_their_versions(self) -> None:
        from lisqm_validation import runners
        settings = yaml.safe_load((ROOT / "data" / "validation" / "settings.yaml").read_text(encoding="utf-8"))
        metrics = {m["metric"]: m["reference"] for m in settings["metrics"]}
        index = load()
        pinned = r"^[a-z0-9./-]+:[\w.-]+@sha256:[0-9a-f]{64}$"
        for rid in runners.ids():
            spec = runners.load(rid)
            self.assertIn(spec["project"], index.project, rid)
            self.assertTrue(str(spec["version"]), rid)
            for mid, m in spec["metrics"].items():
                self.assertEqual(m["reference"], metrics[mid], f"{rid}: {mid}")
                rows = [i for i in index.project[spec["project"]]["implements"]
                        if i["metric"] == mid and i["reference"] == m["reference"]]
                self.assertTrue(rows, f"{rid}: the project has no row for {mid}")
            env = spec["environment"]
            if env["kind"] == "python":
                self.assertRegex(env["image"], pinned, rid)
                req = (runners.RUNNERS / rid / env["requirements"]).read_text(encoding="utf-8")
                pins = [line for line in req.splitlines() if line and not line.startswith(("#", " "))]
                self.assertTrue(pins, rid)
                for line in pins:  # every package pinned, with its checksum
                    self.assertRegex(line, r"^[A-Za-z0-9_.-]+==[^ ]+ \\$", f"{rid}: {line}")
                self.assertIn("--hash=sha256:", req, rid)
                self.assertTrue((runners.RUNNERS / rid / "run.py").exists(), rid)
                self.assertIn("-I", spec["command"], f"{rid}: the adapter runs isolated (python -I)")
            else:
                self.assertEqual(env["kind"], "matlab", rid)
                for field in ("{inputs}", "{output}", "{source}"):
                    self.assertIn(field, spec["call"], rid)
            if "build" in env:
                self.assertRegex(env["build"]["image"], pinned, rid)
                for tool in env["build"].get("binaries", []):
                    self.assertRegex(tool["sha256"], r"^[0-9a-f]{64}$", rid)
            if "git" in spec["source"]:
                self.assertRegex(str(spec["source"].get("commit", "")), r"^[0-9a-f]{40}$", rid)

    def test_the_adapters_run_locked(self) -> None:
        """No network, a read-only file system, no capabilities, an unprivileged user."""
        from lisqm_validation import runners
        locked = " ".join(runners.LOCKED)
        for option in ("--network none", "--read-only", "--cap-drop ALL", "--security-opt no-new-privileges",
                       "--user 65534:65534"):
            self.assertIn(option, locked)

    def test_status(self) -> None:
        from lisqm_validation import runners, status
        spec = runners.load("mosqito")
        snapshot = {"projects": {"mosqito": {"packages": {"pypi:mosqito": {"version": "9.9"}},
                                             "github": {"latest_release": {"tag": "v1.2.1", "url": "u"}}}}}
        self.assertEqual(status.latest(spec, snapshot), ("9.9", "https://pypi.org/project/mosqito/9.9/"))
        sqat = runners.load("sqat")
        self.assertEqual(status.latest(sqat, {"projects": {"sqat": {"github": {"latest_release": {
            "tag": "v2.1", "url": "u"}}}}}), ("v2.1", "u"))
        self.assertIsNone(status.latest(spec, {}))
        report = status.report()
        self.assertTrue(report.endswith("\n"))
        self.assertTrue(report.count("\n") == 1 or report.startswith("Runners and results to update:"))


if __name__ == "__main__":
    unittest.main()
