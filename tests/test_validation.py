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
import statistics
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "validation"))

import build  # noqa: E402
from pmi import describe, export, render_html, render_md  # noqa: E402
from pmi import validation as V  # noqa: E402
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
                self.assertIn(mid, [x["block"] for x in run["project"]["_runs"]])
            for q in r["quantities"]:
                for (a, b), x in r["pairs"][q["id"]].items():
                    # Both directions: the same differences with the other sign, the same counts.
                    y = r["pairs"][q["id"]][(b, a)]
                    for key in ("typical", "max", "gap"):
                        self.assertEqual(y[key], None if x[key] is None else -x[key])
                    self.assertEqual((y["n"], y["marked"], y["strong"], y["worst"], y["zero"]),
                                     (x["n"], x["marked"], x["strong"], x["worst"], x["zero"]))
                    if not x["zero"]:
                        self.assertGreaterEqual(abs(x["max"]), abs(x["typical"]))
                    both = [v for v in r["table"][q["id"]].values() if a in v and b in v]
                    self.assertEqual(x["n"], len(both))  # also the samples on which both give 0
                    self.assertLessEqual(x["strong"], x["marked"])
                    self.assertLessEqual(x["marked"], x["n"])
                    self.assertLessEqual(x["n"], len(r["samples"]))
                for sid, values in r["table"][q["id"]].items():
                    if len(values) < 2:  # a single value is not compared with itself
                        for found in (r["median"], r["diff"], r["gap"]):
                            self.assertNotIn(sid, found[q["id"]])
                        continue
                    med = r["median"][q["id"]][sid]
                    self.assertLessEqual(min(values.values()), med)
                    self.assertGreaterEqual(max(values.values()), med)

    def test_samples_are_only_downloaded_or_made(self) -> None:
        """Every file is downloaded from its publisher and checked (LISQM does not host it), with a licence and a
        calibration; the test signals of a standard come only from the standard's own site; LISQM's own signals are
        kept as WAV files."""
        samples = yaml.safe_load((ROOT / "data" / "validation" / "samples.yaml").read_text(encoding="utf-8"))
        kinds = {g["id"]: g["kind"] for g in samples["sources"]}
        for s in samples["samples"]:
            if "file" in s:
                self.assertIn(s["licence"], ("CC0-1.0", "CC-BY-4.0", "Apache-2.0", "MIT", "BSD-3-Clause",
                                             "LicenseRef-ISO-electronic-insert"), s["id"])
                self.assertTrue(s["calibration"]["pa_per_full_scale"] > 0, s["id"])
                self.assertRegex(s["file"]["sha256"], r"^[0-9a-f]{64}$", s["id"])
                where = s["file"].get("archive") or s["file"]["url"]
                self.assertTrue(where.startswith("https://"), s["id"])
                if kinds[s["source"]] == "standard":
                    self.assertTrue(where.startswith("https://standards.iso.org/"), s["id"])
                    self.assertEqual(s["licence"], "LicenseRef-ISO-electronic-insert", s["id"])
            else:
                self.assertEqual(kinds[s["source"]], "synthetic", s["id"])
                self.assertTrue((ROOT / "validation" / "sounds" / f"{s['id']}.wav").exists(), s["id"])
        self.assertFalse([p for p in (ROOT / "validation").rglob("*") if p.suffix.lower() in (".zip", ".xlsx")])

    def test_published_values(self) -> None:
        """Each published value is shown on the results page with its source, and compared apart."""
        for mid, r in self.index.runs.items():
            page = (self.site / "validation" / f"{mid}.html").read_text(encoding="utf-8")
            exported = json.loads((self.site / "validation" / f"{mid}.json").read_text(encoding="utf-8"))
            entries = [x for q in r["published"].values() for x in q]
            self.assertEqual(len(exported["published"]), len(entries), mid)
            if entries:
                self.assertIn('<h2 id="published">Reference and published values</h2>', page)
            for x in entries:
                self.assertIn(f'id="published-{x["source"]}"', page)
                if r["sources"][x["source"]].get("kind") == "dataset":  # against the median only
                    self.assertIn("Published ÷ median", page)
                for rid, y in r["table"][x["quantity"]][x["sample"]].items():
                    self.assertAlmostEqual(x["_diff"][rid], 100 * (y - x["value"]) / x["value"])
                    if "low" in x:
                        self.assertEqual(x["_within"][rid], x["low"] <= y <= x["high"])
                # not part of the median
                values = r["table"][x["quantity"]][x["sample"]].values()
                self.assertEqual(r["median"][x["quantity"]].get(x["sample"]),
                                 statistics.median(values) if len(values) > 1 else None)

    def test_check_finds_bad_published_values(self) -> None:
        tmp, root = copy_data()
        with tmp:
            path = root / "data" / "validation" / "published.yaml"
            pub = yaml.safe_load(path.read_text(encoding="utf-8"))
            pub["values"] += [{"sample": "no-such-sample", "metric": "loudness-zwicker", "quantity": "N", "value": 1,
                               "source": "sone"},
                              {"sample": "sine-1k-40", "metric": "loudness-zwicker", "quantity": "N", "value": 1,
                               "low": 1.1, "high": 1.2, "source": "nowhere"}]
            path.write_text(yaml.safe_dump(pub), encoding="utf-8")
            problems = "\n".join(Index(root).validate())
        for expected in ("no-such-sample N: unknown sample", "unknown source 'nowhere'", "given twice",
                         "give low and high together, around the value"):
            self.assertIn(expected, problems)

    def test_samples_are_listed_by_what_they_are(self) -> None:
        """The samples page lists every sample once, under its class and category; the sources are described apart;
        the hub links to the classes and categories; the charts mark the samples by class."""
        page = (self.site / "validation" / "samples.html").read_text(encoding="utf-8")
        hub = (self.site / "validation.html").read_text(encoding="utf-8")
        samples = self.index.validation["samples"]
        for k in samples["classes"]:
            self.assertIn(f'<tr class="class-row" id="c-{k["id"]}">', page)
            self.assertIn(f'href="validation/samples.html#c-{k["id"]}"', hub)
            for c in k["categories"]:
                self.assertIn(f'<tr class="group-row" id="k-{c["id"]}">', page)
                self.assertIn(f'href="validation/samples.html#k-{c["id"]}"', hub)
        for g in samples["sources"]:
            self.assertIn(f'<h3 id="src-{g["id"]}">', page)
        self.assertNotIn("..</p>", page)  # a credit that ends with a full stop is not given a second one
        for s in samples["samples"]:
            self.assertEqual(page.count(f'<tr id="s-{s["id"]}">'), 1, s["id"])
            row = page.split(f'<tr id="s-{s["id"]}">', 1)[1].split("</tr>", 1)[0]
            self.assertIn(f'href="#src-{s["source"]}"', row)
        # The rows of a category come together, in the order of the categories.
        order = [c["id"] for k in samples["classes"] for c in k["categories"]]
        ids = re.findall(r'<tr id="s-([^"]+)">', page)
        category = {s["id"]: s["category"] for s in samples["samples"]}
        seen = [category[i] for n, i in enumerate(ids) if n == 0 or category[ids[n - 1]] != category[i]]
        self.assertEqual(seen, [c for c in order if c in seen])
        # The same samples as data.
        listed = json.loads((self.site / "validation" / "samples.json").read_text(encoding="utf-8"))
        self.assertEqual([x["id"] for x in listed["samples"]], ids)
        rows = list(csv.DictReader(io.StringIO((self.site / "validation" / "samples.csv").read_text(encoding="utf-8"))))
        self.assertEqual([x["id"] for x in rows], ids)
        self.assertIn("validation/samples.html", (self.site / "sitemap.xml").read_text(encoding="utf-8"))
        data = json.loads(re.search(r'<script type="application/json" id="run-data">(.*?)</script>',
                                    (self.site / "validation" / "loudness-zwicker.html").read_text(encoding="utf-8"),
                                    re.S).group(1))
        self.assertEqual({g["id"] for g in data["groups"]}, {k["id"] for k in samples["classes"]})
        self.assertTrue(all(s["category"] for s in data["samples"]))

    def test_samples_outside_a_method_are_flagged(self) -> None:
        """Samples outside the range of a method, and sounds that are not stationary, are compared all the same and
        flagged; the test signals of ISO 532-1 are run for loudness only, as their licence allows."""
        r = self.index.runs["loudness-zwicker"]
        outside = [s for s in r["samples"] if s["_outside"]]
        moving = [s for s in r["samples"] if not s["_stationary"]]
        self.assertTrue(outside and moving)
        for s in outside + moving:
            self.assertIn(s["id"], r["table"]["N"])
        page = (self.site / "validation" / "loudness-zwicker.html").read_text(encoding="utf-8")
        row = page.split(f'id="v-N-{outside[0]["id"]}"', 1)[1].split("</tr>", 1)[0]
        self.assertIn("outside the range of the method", row)
        # A sample says which metrics its range holds for: in the results of another metric it is not marked.
        other = self.index.runs["tonality-aures"]
        self.assertNotIn("tonality-aures", outside[0]["_outside_of"])
        self.assertTrue(V.outside(outside[0], r))
        self.assertFalse(V.outside(outside[0], other))
        page = (self.site / "validation" / "tonality-aures.html").read_text(encoding="utf-8")
        row = page.split(f'id="v-K-{outside[0]["id"]}"', 1)[1].split("</tr>", 1)[0]
        self.assertNotIn("outside the range of the method", row)
        # In the charts only sounds that are not stationary are drawn hollow (for a stationary quantity).
        self.assertIn("</svg>not a stationary sound</span>", page)
        iso = [s["id"] for s in self.index.validation["samples"]["samples"] if s["source"] == "iso-532-1"]
        self.assertTrue(iso)
        for mid, other in self.index.runs.items():
            listed = {s["id"] for s in other["samples"]}
            self.assertEqual(bool(listed & set(iso)), mid == "loudness-zwicker", mid)

    def test_check_finds_bad_categories(self) -> None:
        tmp, root = copy_data()
        with tmp:
            path = root / "data" / "validation" / "samples.yaml"
            text = path.read_text(encoding="utf-8")
            text = text.replace("    category: pure-tones\n", "    category: no-such-category\n", 1)
            text = text.replace("    source: synthetic\n", "    source: nowhere\n", 1)
            path.write_text(text, encoding="utf-8")
            problems = "\n".join(Index(root).validate())
        self.assertIn("unknown category 'no-such-category'", problems)
        self.assertIn("unknown source 'nowhere'", problems)

    def test_rows_that_are_not_run(self) -> None:
        """Every row with the status available that was not run is listed once: under the first reason of the
        settings that fits it, or among the rows without a reason."""
        waiting, rest = describe.not_run(self.index)
        texts = [e["text"] for e in self.index.validation["settings"]["not_run"]]
        self.assertEqual([text for text, _ in waiting], [t for t in texts if t in {text for text, _ in waiting}])
        listed = [(p["id"], name) for _, group in waiting for p, names in group for name in names]
        listed += [(p["id"], name) for p, names in rest for name in names]
        self.assertEqual(len(listed), len(set(listed)))
        self.assertTrue(listed)
        by_project = {p["id"]: p for p in self.index.projects}
        for project, _ in listed:
            rows = [i for i in by_project[project]["_impls"] if i.get("status") == "available" and not i.get("_run")]
            self.assertTrue(rows, project)
        # The rows that call another listed implementation come under the reason for those.
        via = next(group for text, group in waiting if "call another listed implementation" in text)
        self.assertIn("soundscapy", {p["id"] for p, _ in via})

    def test_check_finds_bad_reasons_for_rows_not_run(self) -> None:
        tmp, root = copy_data()
        with tmp:
            path = root / "data" / "validation" / "settings.yaml"
            text = path.read_text(encoding="utf-8")
            self.assertEqual(text.count("\nnot_run:\n"), 1)
            text = text.replace("\nnot_run:\n", "\nnot_run:\n  - projects: [mosqito]\n  - text: A reason.\n"
                                "    metrics: [no-such-metric]\n    why: x\n", 1)
            path.write_text(text, encoding="utf-8")
            problems = "\n".join(Index(root).validate())
        self.assertIn("not_run, entry 1: an entry needs a text", problems)
        self.assertIn("not_run, entry 2: metrics names 'no-such-metric'", problems)
        self.assertIn("not_run, entry 2: unknown field why", problems)

    def test_check_finds_bad_limits(self) -> None:
        tmp, root = copy_data()
        with tmp:
            path = root / "data" / "validation" / "samples.yaml"
            text = path.read_text(encoding="utf-8")
            self.assertIn("    metrics: [loudness-zwicker]\n", text)
            text = text.replace("    metrics: [loudness-zwicker]\n", "    metrics: []\n", 1)
            text = text.replace("    category: pure-tones\n", "    category: pure-tones\n    metrics: [no-such-metric]\n"
                                "    outside: ''\n", 1)
            self.assertIn("    outside_of: [loudness-zwicker, sharpness, psychoacoustic-annoyance]\n", text)
            text = text.replace("    outside_of: [loudness-zwicker, sharpness, psychoacoustic-annoyance]\n",
                                "    outside_of: [no-such-metric]\n", 1)
            text = text.replace("stationary: false}", "stationary: no-thanks}", 1)
            path.write_text(text, encoding="utf-8")
            problems = "\n".join(Index(root).validate())
        for expected in ("source iso-532-1: metrics must be a list of metric ids",
                         "metrics names 'no-such-metric', which settings.yaml does not run",
                         "outside must say which range", "outside_of names 'no-such-metric'",
                         "stationary must be true or false"):
            self.assertIn(expected, problems)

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

    def test_differences_and_marks(self) -> None:
        """A difference between two implementations is in per cent of their mean, the same size either way round;
        it is marked from 1 % (and 0.01 in the unit) and strongly from 5 % (and 0.1 in the unit)."""
        self.assertAlmostEqual(V.pair_percent(1.0, 1.1), -V.pair_percent(1.1, 1.0))
        self.assertAlmostEqual(V.pair_percent(1.0, 1.1), 100 * 0.1 / 1.05)
        self.assertEqual(V.percent(1.5, 1.0), 50.0)
        # Two zeros agree; another value against 0 has no difference in per cent, but is one all the same.
        self.assertEqual((V.percent(0.0, 0.0), V.pair_percent(0.0, 0.0), V.percent(0, 0.0)), (0.0, 0.0, 0.0))
        self.assertEqual((V.percent(0.5, 0.0), V.percent(-0.5, 0.0)), (math.inf, -math.inf))
        self.assertEqual((V.pair_percent(-1.0, 1.0), V.pair_percent(1.0, -1.0)), (math.inf, -math.inf))
        self.assertEqual([V.level(math.inf, g) for g in (0.009, 0.01, -0.09, 0.1)], [0, 1, 1, 2])
        self.assertEqual(V.level(0.9), 0)
        self.assertEqual(V.level(-1.2), 1)
        self.assertEqual(V.level(6.0), 2)
        self.assertEqual(V.level(6.0, 0.05), 1)    # 6 % of a small value: marked, not strongly
        self.assertEqual(V.level(6.4, 0.0094), 0)  # below 0.01 in the unit: not marked
        self.assertEqual(V.level(None), 0)
        x = V.summed([(0.5, 0.01, "a"), (-2.0, -0.05, "b"), (1.5, 0.2, "c")])
        self.assertEqual((x["n"], x["typical"], x["max"], x["worst"], x["marked"], x["strong"]),
                         (3, 0.5, -2.0, "b", 2, 0))
        self.assertEqual(x["zero"], 0)

    def test_summed_with_differences_from_zero(self) -> None:
        """Infinite differences are counted and marked, take part in the median, and are not the largest."""
        inf = math.inf
        x = V.summed([(0.0, 0.0, "a"), (2.0, 0.05, "b"), (inf, 0.5, "c"), (inf, 0.001, "d"), (0.5, 0.1, "e")])
        self.assertEqual(x, {"n": 5, "typical": 2.0, "max": 2.0, "gap": 0.05, "worst": "b", "marked": 2,
                             "strong": 1, "zero": 2})
        only = V.summed([(inf, 0.5, "a"), (-inf, -0.02, "b")])
        self.assertEqual(only, {"n": 2, "typical": None, "max": None, "gap": None, "worst": None, "marked": 2,
                                "strong": 1, "zero": 2})
        self.assertEqual(V.turned(only), only)
        self.assertIsNone(V.summed([(0.0, 0.0, "a"), (inf, 0.5, "b")])["typical"])
        self.assertIsNone(V.summed([]))
        for cell in (render_html._summary_cell(only), render_md._summary(only)):
            self.assertIn("—", cell)
            self.assertIn("2, 1 strongly", cell)
            self.assertNotIn("inf", cell)

    def test_a_median_of_zero_and_a_single_value(self) -> None:
        """On the pages and in the files: a value against a median of 0 is "from 0" and marked; a sample with one
        value has no median and no difference; a sample with a value and an error counts once."""
        tmp, root = copy_data()
        with tmp:
            mid = "tonality-aures"
            for path in (root / "data" / "validation" / "results").glob("*.json"):
                result = json.loads(path.read_text(encoding="utf-8"))
                if mid not in result["metrics"]:
                    continue
                values = result["metrics"][mid]["values"]
                first = result["runner"] == "mosqito-pr97"
                values["sine-8k-60"] = {"K": 0.67774 if first else 0.0, "K5": 0.0}
                if first:
                    values["sine-1k-60"] = {"K": 0.5}
                    result["metrics"][mid].setdefault("errors", {})["sine-1k-60"] = "K5: not a number"
                else:
                    values.pop("sine-1k-60", None)
                path.write_text(json.dumps(result), encoding="utf-8")
            index = load(root)
            r = index.runs[mid]
            run = r["by_id"]["mosqito-pr97"]
            self.assertEqual(r["diff"]["K"]["sine-8k-60"]["mosqito-pr97"], math.inf)
            self.assertGreaterEqual(run["summary"]["K"]["zero"], 1)
            self.assertEqual(describe.samples_run(run), len(run["values"]))
            self.assertIn("sine-1k-60", run["errors"])
            for box in (render_html._run_box(index, "projects/mosqito.html", run["row"]),
                        render_md.run_line(index, run["row"])):
                self.assertIn(f"{len(run['values'])} sound samples", box)

            page = render_html.run_page(index, mid)
            row = page.split('id="v-K-sine-8k-60"', 1)[1].split("</tr>", 1)[0]
            self.assertTrue(row.startswith(' data-marked="1">'))
            self.assertIn('<span class="diff d5">from 0</span>', row)
            row = page.split('id="v-K-sine-1k-60"', 1)[1].split("</tr>", 1)[0]
            self.assertTrue(row.startswith(">"))
            self.assertIn('<td class="med">—</td>', row)
            self.assertNotIn("%", row)
            title = {s["id"]: s["title"] for s in r["samples"]}
            md = render_md.run_page(index, mid)
            self.assertIn(f"| {title['sine-8k-60']} | 0 | 0.6777 (from 0) | 0 (0.00 %) |", md)
            self.assertIn(f"| {title['sine-1k-60']} | — | 0.5000 | — | — |", md)
            for text in (page, md):
                self.assertIn("Where the median of a sample is 0,", text)
                self.assertIn("empty (null in the JSON file) where the median is 0", text)

            data = json.loads(export.run_json(index, mid), parse_constant=self.fail)
            self.assertIsNone(data["difference_percent"]["K"]["sine-8k-60"]["mosqito-pr97"])
            self.assertEqual(data["difference_percent"]["K"]["sine-8k-60"]["metasona"], 0)
            self.assertNotIn("sine-1k-60", data["median"]["K"])
            rows = {(x["sample"], x["quantity"], x["implementation"]): x
                    for x in csv.DictReader(io.StringIO(export.run_csv(index, mid)))}
            x = rows[("sine-8k-60", "K", "mosqito-pr97")]
            self.assertEqual((x["value"], x["median"], x["difference_percent"]), ("0.67774", "0.0", ""))
            x = rows[("sine-1k-60", "K", "mosqito-pr97")]
            self.assertEqual((x["value"], x["median"], x["difference_percent"]), ("0.5", "", ""))

    def test_one_implementation_is_not_compared_in_the_files(self) -> None:
        single = [mid for mid, r in self.index.runs.items() if len(r["runs"]) == 1]
        self.assertTrue(single)
        for mid, r in self.index.runs.items():
            folder = self.site / "validation"
            data = json.loads((folder / f"{mid}.json").read_text(encoding="utf-8"), parse_constant=self.fail)
            text = (folder / f"{mid}.csv").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("sample,class,category,sample_source,quantity,unit,implementation,"
                                            "version,value,error,median,difference_percent\n"), mid)
            pages = [(folder / f"{mid}{end}").read_text(encoding="utf-8") for end in (".html", ".md")]
            if mid not in single:
                self.assertTrue(data["comparison"], mid)
                continue
            self.assertEqual(data["comparison"], [], mid)
            for q in r["quantities"]:
                self.assertEqual((data["median"][q["id"]], data["difference_percent"][q["id"]]), ({}, {}), mid)
            for row in csv.DictReader(io.StringIO(text)):
                self.assertEqual((row["median"], row["difference_percent"]), ("", ""), mid)
            for page in pages:
                self.assertIn("Empty here: the values of a single implementation are not compared.", page)
                self.assertNotIn("in per cent of the median", page)

    def test_the_byline_counts_metrics(self) -> None:
        """A metric that is run in several editions counts once."""
        metrics = {r["metric"]["id"] for r in self.index.runs.values()}
        self.assertLess(len(metrics), len(self.index.runs))
        self.assertIn(f" of {len(metrics)} metrics on ", describe.runs_byline(self.index))

    def test_a_run_with_nothing_to_compare_with(self) -> None:
        """The box of a single implementation says whether it is the only one, or the only one of its edition."""
        seen = set()
        for r in self.index.runs.values():
            if len(r["runs"]) > 1:
                continue
            seen.add(r["several"])
            text = ("No other implementation of this edition has been run yet, so there is nothing to compare with."
                    if r["several"] else
                    "No other implementation has been run yet, so there is nothing to compare with.")
            row = r["runs"][0]["row"]
            self.assertIn(text, render_html._run_box(self.index, "projects/x.html", row))
            self.assertIn(text, render_md.run_line(self.index, row))
        self.assertEqual(seen, {True, False})

    def test_texts(self) -> None:
        self.assertEqual(describe.fmt_diff(-1.6449), "−1.64\u00a0%")
        self.assertEqual(describe.fmt_diff(0.004), "0.00\u00a0%")
        self.assertEqual([describe.fmt_diff(d) for d in (math.inf, -math.inf, None)], ["from 0", "from 0", "—"])
        self.assertEqual(describe.fmt_value(0.99816), "0.9982")
        self.assertEqual(describe.fmt_value(16.2292), "16.23")
        self.assertEqual(describe.fmt_seconds(0.25), "0.25 s")
        self.assertEqual(describe.fmt_seconds(1.94), "1.9 s")
        self.assertEqual(describe.fmt_seconds(30), "30 s")
        self.assertEqual(describe.call_label("N_t"), "N(t)")
        r = self.index.runs["loudness-zwicker"]
        self.assertRegex(describe.spread_short(r), r"^The values of N lie typically [0-9.]+\s% apart, at most ")
        self.assertIn("one check of the standard, not a test of conformance", describe.check_short(r))
        for run in r["runs"]:
            self.assertNotIn("version v", describe.run_name(run))
        self.assertNotIn("automated", json.dumps(self.index.validation["settings"]).lower())
        for page in ["validation.html", "validation/samples.html"] + [f"validation/{mid}.html" for mid in self.index.runs]:
            text = (self.site / page).read_text(encoding="utf-8").lower()
            self.assertNotIn("automated", text, page)

    def test_results_pages(self) -> None:
        for mid, r in self.index.runs.items():
            page = (self.site / "validation" / f"{mid}.html").read_text(encoding="utf-8")
            self.assertTrue((self.site / "validation" / f"{mid}.md").exists())
            found = re.search(r'<script type="application/json" id="run-data">(.*?)</script>', page, re.S)
            if len(r["runs"]) == 1:
                # One implementation: its values are listed, with no charts, no median and no differences.
                self.assertIsNone(found, mid)
                self.assertNotIn('<h2 id="compare">', page)
                self.assertNotIn('class="med">Median</th>', page)
                self.assertNotIn("Median of the implementations", page)
                self.assertIn("No other implementation of this edition was run", page)
            else:
                data = json.loads(found.group(1))
                self.assertEqual([x["id"] for x in data["runners"]], r["ids"])
                self.assertEqual(data["values"], r["table"])
                self.assertIn('<h2 id="compare">', page)
            self.assertIn("validation.js?v=", page)
            for run in r["runs"]:  # every implementation in the table of pairs, once against each other
                rid = run["result"]["runner"]
                self.assertEqual(page.count(f'data-x="{rid}"') + page.count(f'data-y="{rid}"'),
                                 (len(r["runs"]) - 1) * len(r["quantities"]), f"{mid} {rid}")
            exported = json.loads((self.site / "validation" / f"{mid}.json").read_text(encoding="utf-8"))
            self.assertEqual(exported["values"], r["table"])
            self.assertEqual(exported["status"].startswith("preview"), describe.is_preview(self.index))
            rows = list(csv.DictReader(io.StringIO((self.site / "validation" / f"{mid}.csv").read_text())))
            errors = sum(1 for q in r["quantities"] for s in r["samples"] for run in r["runs"]
                         if run["result"]["runner"] not in r["table"][q["id"]].get(s["id"], {})
                         and s["id"] in run["errors"])
            self.assertEqual(len(rows), sum(len(vals) for q in r["table"].values() for vals in q.values()) + errors)
            for row in rows:  # a value, or the error that the implementation gave instead
                if row["error"]:
                    self.assertEqual(row["value"], "")
                else:
                    self.assertTrue(math.isfinite(float(row["value"])))
            # Corrections go through an issue form that knows the page.
            self.assertIn("issues/new?template=validation-correction.yml", page)
            self.assertIn(f"page=https%3A%2F%2F", page)
        form = yaml.safe_load((ROOT / ".github" / "ISSUE_TEMPLATE" / "validation-correction.yml").read_text(
            encoding="utf-8"))
        self.assertEqual(form["labels"], ["validation"])
        self.assertIn("page", [x.get("id") for x in form["body"]])
        sitemap = (self.site / "sitemap.xml").read_text(encoding="utf-8")
        for mid in self.index.runs:
            self.assertIn(f"validation/{mid}.html", sitemap)

    def test_runs_follow_what_the_projects_report(self) -> None:
        """On a metric page, each run comes after the project's own statement, set apart; a metric that LISQM has
        not run still says so."""
        by_metric: dict[str, list[dict]] = {}  # a metric that is run in several editions has one entry for each
        for r in self.index.runs.values():
            by_metric.setdefault(r["metric"]["id"], []).append(r)
        for mid, entries in by_metric.items():
            page = (self.site / "metrics" / f"{mid}.html").read_text(encoding="utf-8")
            self.assertNotIn("has not run the code", page)
            self.assertEqual(page.count('<div class="lisqm-run">'), sum(len(r["runs"]) for r in entries), mid)
            self.assertIn('<h2 id="runs">', page)
            preview = " (preview)" if describe.is_preview(self.index) else ""
            for run in (run for r in entries for run in r["runs"]):
                project = (self.site / "projects" / f"{run['project']['id']}.html").read_text(encoding="utf-8")
                self.assertIn('<div class="lisqm-run">', project)
                md = (self.site / "metrics" / f"{mid}.md").read_text(encoding="utf-8")
                self.assertIn(f"**Run by {self.index.site['name']}{preview}:**", md)
        others = [m for m in self.index.metrics if m["id"] not in by_metric and m["_all_impls"]]
        page = (self.site / "metrics" / f"{others[0]['id']}.html").read_text(encoding="utf-8")
        self.assertIn("has not run the code", page)
        self.assertNotIn('<div class="lisqm-run">', page)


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
        for params in ({"signal": "fm", "frequency": 1600, "deviation": 800, "modulation": 70, "level": 60,
                        "duration": 2},
                       {"signal": "mix", "duration": 2, "parts": [{"signal": "sine", "frequency": 1000, "level": 57},
                                                                  {"signal": "sine", "frequency": 1060, "level": 57}]},
                       {"signal": "am", "shape": "white", "low": 20, "high": 20000, "modulation": 4, "depth": 1,
                        "level": 60, "duration": 2, "seed": 14}):
            x = signals.make(params, fs)[fs // 10: -fs // 10]
            level = 20 * math.log10(math.sqrt(float(np.mean(x ** 2))) / signals.P_REF)
            self.assertAlmostEqual(level, 60, delta=0.3, msg=params["signal"])
        self.assertFalse(signals.make({"signal": "silence", "duration": 1}, fs).any())
        # The same seed gives the same numbers on every platform (PCG64, 53-bit floats).
        self.assertEqual(round(float(signals.uniform(1, 3)[0]), 12), round(float(signals.uniform(1, 3)[0]), 12))

    def test_derived_statistics(self) -> None:
        from lisqm_validation import collect
        out = collect.derive("loudness-zwicker", {"N": 1.5, "N_t": list(range(101))})
        self.assertEqual(out, {"N": 1.5, "N5": 95.0, "N50": 50.0, "Nmax": 100.0})
        # Skipped edges (seconds at the start and the end) are left out of N5 and N50, not of Nmax.
        series = [100.0] + [float(x) for x in range(1, 100)] + [500.0]  # 101 values over 1.01 s
        out = collect.derive("loudness-zwicker", {"N_t": series}, {"duration": 1.01, "skip": [0.01, 0.01]})
        self.assertEqual((out["N5"], out["N50"], out["Nmax"]), (np.percentile(range(1, 100), 95), 50.0, 500.0))
        for bad in ("1.0", float("nan"), float("inf"), True, None):
            with self.assertRaises((ValueError, TypeError)):
                collect.derive("sharpness", {"S": bad})
        self.assertEqual(collect._round(16.229213), 16.2292)
        with self.assertRaises(ValueError):
            collect.derive("loudness-zwicker", {"N_t": [1.0, 2.0]}, {"duration": 1, "skip": [0.5, 0.5]})
        # Aures tonality: the mean of the frame-wise values (K) and the value exceeded 5 % of the time (K5).
        out = collect.derive("tonality-aures", {"K_t": [float(x) for x in range(101)]})
        self.assertEqual(out, {"K": 50.0, "K5": 95.0})
        with self.assertRaises(ValueError):
            collect.derive("tonality-aures", {"K_t": []})
        # A quantity that an implementation returns is taken as it is; where it returns the series that the
        # settings derive the quantity from, the series counts.
        self.assertEqual(collect.derive("fluctuation-strength-osses", {"FS": 0.5}), {"FS": 0.5})
        self.assertEqual(collect.derive("fluctuation-strength-osses", {"FS_t": [1.0, 2.0]}), {"FS": 1.5})
        self.assertEqual(collect.derive("fluctuation-strength-osses", {"FS": 9.0, "FS_t": [1.0, 2.0]}), {"FS": 1.5})
        out = collect.derive("loudness-moore-glasberg-time-varying", {"LTL_t": [1.0, 3.0, 2.0], "STL_t": [4.0, 1.0]})
        self.assertEqual(out, {"LTLmax": 3.0, "STLmax": 4.0})
        # An entry of the settings is one metric in one edition; the others of a metric have ids of their own.
        from lisqm_validation import settings
        entries = settings.blocks()
        self.assertEqual(entries["loudness-ecma-418-2--ecma-418-2-ed2"]["metric"], "loudness-ecma-418-2")
        self.assertEqual(entries["loudness-ecma-418-2"]["reference"], "ecma-418-2-ed4")
        self.assertEqual(settings.of_metrics(["roughness-ecma-418-2"]),
                         ["roughness-ecma-418-2", "roughness-ecma-418-2--ecma-418-2-ed2"])
        self.assertNotIn("\x00", collect._text("a\x00b\nc"))
        self.assertLessEqual(len(collect._text("x" * 1000)), collect.MAX_TEXT)



    def test_kept_sounds_are_what_their_parameters_make(self) -> None:
        from lisqm_validation import prepare
        self.assertEqual(prepare.check_sounds(), [])


class RunnersTest(unittest.TestCase):
    """The runners (validation/runners/): what is run, at which version, in which environment. Needs no NumPy."""

    def test_runners_name_their_versions(self) -> None:
        from lisqm_validation import runners
        settings = yaml.safe_load((ROOT / "data" / "validation" / "settings.yaml").read_text(encoding="utf-8"))
        # A runner names what it runs by the entries of settings.yaml: a metric in one edition each.
        blocks = {m.get("id") or m["metric"]: m for m in settings["metrics"]}
        index = load()
        pinned = r"^[a-z0-9./-]+:[\w.-]+@sha256:[0-9a-f]{64}$"
        for rid in runners.ids():
            spec = runners.load(rid)
            self.assertIn(spec["project"], index.project, rid)
            self.assertTrue(str(spec["version"]), rid)
            for bid, m in spec["metrics"].items():
                self.assertIn(bid, blocks, f"{rid}: {bid} is not in settings.yaml")
                self.assertEqual(m["reference"], blocks[bid]["reference"], f"{rid}: {bid}")
                rows = [i for i in index.project[spec["project"]]["implements"]
                        if i["metric"] == blocks[bid]["metric"] and i["reference"] == m["reference"]]
                self.assertTrue(rows, f"{rid}: the project has no row for {bid}")
                self.assertTrue(m.get("calls"), f"{rid}: {bid} names no call")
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
        # A runner of a pull request is not compared with the project's releases, but named for a check.
        self.assertIn("runs the pull request [PR #97](https://github.com/Eomys/MoSQITo/pull/97)", status.report())
        report = status.report()
        self.assertTrue(report.endswith("\n"))
        self.assertTrue(report.count("\n") == 1 or report.startswith("Runners and results to update:"))


if __name__ == "__main__":
    unittest.main()
