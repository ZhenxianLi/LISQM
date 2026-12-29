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
import subprocess
import sys
import tempfile
import tomllib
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
                    for key in ("n", "marked", "strong", "worst", "zero", "ties", "both"):
                        self.assertEqual(y[key], x[key])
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
                    gap = y - x["value"]  # in dB for a level, else in per cent of the published value
                    self.assertAlmostEqual(x["_diff"][rid], gap if r["level"] else 100 * gap / x["value"])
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

    def test_the_pages_of_levels(self) -> None:
        """The pages and files of the quantities in dB: differences in dB, "no tone" where none was found (a result,
        unlike a missing value) with the counts, the frequency of each tone, and one mark for a class on every page."""
        levels = {mid: r for mid, r in self.index.runs.items() if r["level"]}
        self.assertTrue(levels)
        classes = [k["id"] for k in self.index.validation["samples"]["classes"]]
        for mid, r in levels.items():
            folder = self.site / "validation"
            page, md, text, table = ((folder / f"{mid}.{kind}").read_text(encoding="utf-8")
                                     for kind in ("html", "md", "json", "csv"))
            data = json.loads(text)
            self.assertIn("difference", data)
            self.assertNotIn("difference_percent", text)
            rows = {(x["sample"], x["quantity"], x["implementation"]): x for x in csv.DictReader(io.StringIO(table))}
            for q in r["quantities"]:
                for s in r["samples"]:
                    row = page.split(f'<tr id="v-{q["id"]}-{s["id"]}"', 1)[1].split("</tr>", 1)[0]
                    absent, tones = (r[k][q["id"]].get(s["id"], {}) for k in ("absent", "frequency"))
                    self.assertNotIn("%", re.sub(r"<th.*?</th>", "", row, flags=re.S), (mid, s["id"]))
                    self.assertEqual(row.count(f'{q["none"]}<') if q.get("none") else 0, len(absent), (mid, s["id"]))
                    self.assertEqual(row.count('class="small muted tone"'), len(tones), (mid, s["id"]))
                    for runner in absent:
                        self.assertIsNone(data["values"][q["id"]][s["id"]][runner])
                        self.assertEqual((rows[s["id"], q["id"], runner]["value"], rows[s["id"], q["id"], runner]["found"]),
                                         ("", q["none"]))
                if q.get("none"):
                    found = "a tone" if q["none"] == "no tone" else "an onset"
                    self.assertRegex(md, rf"- {re.escape(q['name'])}: .* finds {found} in \d+ of {len(r['samples'])}")
            for k in {s["_category"]["_class"]["id"] for s in r["samples"]}:
                name = next(x["name"] for x in self.index.validation["samples"]["classes"] if x["id"] == k)
                self.assertRegex(page, rf'class-mark g{classes.index(k) + 1}"[^>]*>(?:<[^>]*>)*{re.escape(name)}</th>')

    def test_samples_outside_a_method_are_flagged(self) -> None:
        """Samples outside the range of a method, and sounds that are not stationary, are compared all the same and
        flagged; the test signals of ISO 532-1 are run for the loudness of that standard only, as their licence
        allows."""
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

    def test_overview_of_what_has_been_run(self) -> None:
        """Every row of the list has one state in the overview, which agrees with the runs and with the reasons."""
        overview = describe.runs_overview(self.index)
        rows = [r for x in overview for r in x["rows"]]
        self.assertEqual(len(rows), sum(len(p["_impls"]) for p in self.index.projects))
        counts = describe.overview_counts(overview)
        self.assertEqual(sum(counts.values()), len(rows))
        self.assertEqual(counts["run"], sum(bool(i.get("_run")) for p in self.index.projects for i in p["_impls"]))
        by_state = {s: {(r["impl"]["_project"]["id"], r["impl"]["metric"]) for r in rows if r["state"] == s}
                    for s in describe.RUN_STATES}
        self.assertIn(("mosqito", "loudness-zwicker"), by_state["run"])
        self.assertIn(("soundscapy", "loudness-zwicker"), by_state["via"])
        self.assertIn(("suave", "epnl"), by_state["no"])
        for r in rows:
            self.assertEqual(r["state"] == "run", bool(r["called"]), r["impl"]["_project"]["id"])
            self.assertEqual(r["state"] == "run", not r["short"])
            self.assertFalse(set(r["called"]) & set(r["other"]))
            if r["state"] == "via":
                self.assertIn(r["impl"]["via"], self.index.project)
        page = (self.site / "validation" / "overview.html").read_text(encoding="utf-8")
        hub = (self.site / "validation.html").read_text(encoding="utf-8")
        twin = (self.site / "validation" / "overview.md").read_text(encoding="utf-8")
        line = describe.overview_line(self.index, overview)
        for text in (page, hub, twin):
            self.assertIn(line.replace("'", "&#x27;") if text is not twin and "&#x27;" in text else line, text)
        self.assertEqual(page.count('<tr class="state-'), len(rows))
        for why in set(re.findall(r'validation\.html#(why-\d+)"', page)):
            self.assertIn(f'id="{why}"', hub)
        for x in overview:
            self.assertIn(f'id="p-{x["project"]["id"]}"', page)
            self.assertIn(f"\n### {x['project']['name']}\n", twin)
        self.assertIn("validation/overview.html", (self.site / "sitemap.xml").read_text(encoding="utf-8"))
        self.assertIn("validation/overview.md", (self.site / "llms.txt").read_text(encoding="utf-8"))

    def test_functions_that_a_run_calls(self) -> None:
        """The names of the list are looked for in the calls, without the texts in quotes and by their last part."""
        def called(functions, **calls):
            return describe.called_functions({"functions": functions}, {"calls": calls})
        self.assertEqual(called(["a.steady", "steady_freq"], N="steady(x, fs)"), (["a.steady"], ["steady_freq"], True))
        self.assertEqual(called(["sp::run", "load"], N="sp::run(x, 'load')"), (["sp::run"], ["load"], True))
        self.assertEqual(called(["new.f", "old.f"], N="f(x)"), (["new.f"], ["old.f"], True))
        self.assertEqual(called(["window"], N="inner(x)", S="inner(x)"), (["inner"], ["window"], False))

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
        self.assertIn("not_run, entry 2: an entry needs the reason in short (short)", problems)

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
        for expected in ("source iso-532-1: metrics must be a list of ids of entries",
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

    def test_levels_are_compared_in_db(self) -> None:
        """The difference of two levels is in dB, marked from 0.1 and from 1 dB, whatever the levels are."""
        self.assertEqual(V.diff_unit({"unit": "dB", "level": True}), "dB")
        self.assertEqual(V.diff_unit({"unit": "dB"}), "%")
        self.assertEqual((V.difference(30.5, 30.0, "dB"), V.difference(0.5, 0.0, "dB")), (0.5, 0.5))
        self.assertEqual((V.pair_difference(-1.0, 1.0, "dB"), V.pair_difference(1.0, -1.0, "dB")), (2.0, -2.0))
        self.assertEqual([V.level(d, d, "dB") for d in (0.0, 0.0999, 32.6 - 32.5, 0.1, -0.5, 1.0, 9.1 - 8.1, -20.0)],
                         [0, 0, 1, 1, 1, 2, 2, 2])
        x = V.summed([(0.0, 0.0, "a"), (0.2, 0.2, "b"), (-3.0, -3.0, "c")], "dB")
        self.assertEqual((x["unit"], x["typical"], x["max"], x["worst"], x["marked"], x["strong"]),
                         ("dB", 0.0, -3.0, "c", 2, 1))
        self.assertEqual(describe.fmt_largest(x), "−3.00\u00a0dB")
        self.assertEqual(V.turned({**x, "only": (4, 1)})["only"], (1, 4))
        self.assertEqual([describe.fmt_diff(d, unit="dB") for d in (0.004, -0.004, 0.126, -5.0, 120.0)],
                         ["0.00\u00a0dB", "0.00\u00a0dB", "+0.13\u00a0dB", "−5.00\u00a0dB", "+120.00\u00a0dB"])
        q = {"unit": "dB", "level": True}
        self.assertEqual([describe.fmt_value(v, q) for v in (30.7614, 0.0, -0.171, -0.001, 100.145, None)],
                         ["30.76", "0.00", "−0.17", "0.00", "100.14", "—"])
        self.assertEqual((describe.marks_from(q, 0), describe.marks_from({"unit": "sone"}, 1)),
                         ("0.1 dB", "5 % and 0.1 sone"))

    def test_the_samples_of_an_entry(self) -> None:
        tone = {"id": "a", "category": "pure-tones", "_source": {}}
        spec = {"metric": "sharpness"}
        self.assertTrue(V.allowed(tone, spec))
        self.assertFalse(V.allowed(tone, {**spec, "samples": {"leave_out": ["pure-tones"]}}))
        self.assertTrue(V.allowed(tone, {**spec, "samples": {"only": ["a"]}}))
        self.assertFalse(V.allowed({**tone, "metrics": ["loudness-zwicker"]}, spec))
        # What a licence allows for one edition holds for that entry only, not for the metric in another edition.
        only = {**tone, "_source": {"metrics": ["loudness-zwicker"]}}
        self.assertTrue(V.allowed(only, {"metric": "loudness-zwicker"}))
        self.assertFalse(V.allowed(only, {"metric": "loudness-zwicker", "id": "loudness-zwicker--x"}))

    def test_summed_with_differences_from_zero(self) -> None:
        """Infinite differences are counted and marked, take part in the median, and are not the largest."""
        inf = math.inf
        x = V.summed([(0.0, 0.0, "a"), (2.0, 0.05, "b"), (inf, 0.5, "c"), (inf, 0.001, "d"), (0.5, 0.1, "e")])
        self.assertEqual(x, {"unit": "%", "n": 5, "typical": 2.0, "max": 2.0, "gap": 0.05, "worst": "b", "ties": 1,
                             "both": False, "marked": 2, "strong": 1, "zero": 2})
        only = V.summed([(inf, 0.5, "a"), (-inf, -0.02, "b")])
        self.assertEqual(only, {"unit": "%", "n": 2, "typical": None, "max": None, "gap": None, "worst": None, "ties": 0,
                                "both": False, "marked": 2, "strong": 1, "zero": 2})
        self.assertEqual(V.turned(only), only)
        self.assertIsNone(V.summed([(0.0, 0.0, "a"), (inf, 0.5, "b")])["typical"])
        self.assertIsNone(V.summed([]))
        for cell in (render_html._summary_cell(only, {}), render_md._summary(only, {})):
            self.assertIn("—", cell)
            self.assertIn("2 of 2 marked, 1 strongly", cell)
            self.assertNotIn("inf", cell)

    def test_the_largest_difference_under_ties(self) -> None:
        """Of several samples with the largest size (to 9 decimals) the one farthest apart in the unit is taken, else
        the first of the page, whatever its id and the noise of binary fractions; they are counted, and "±" says that
        they lie on both sides."""
        found = [(1.0, 0.1, "x"), (200.0, 0.5, "m"), (-200.00000000000003, -0.5, "z"), (200.0, 0.4, "a")]
        x = V.summed(found)
        self.assertEqual((x["max"], x["gap"], x["worst"], x["ties"], x["both"]), (200.0, 0.5, "m", 3, True))
        self.assertEqual(describe.fmt_largest(x), "±200\u00a0%")
        self.assertEqual(describe.fmt_largest(x, sign=False), "200\u00a0%")
        back = V.turned(x)
        self.assertEqual((back["max"], back["worst"], back["ties"], back["both"]), (-200.0, "m", 3, True))
        self.assertEqual(describe.fmt_largest(back), "±200\u00a0%")
        one_side = V.summed([found[1], found[3]])
        self.assertEqual((one_side["ties"], one_side["both"]), (2, False))
        self.assertEqual(describe.fmt_largest(V.turned(one_side)), "−200\u00a0%")
        self.assertEqual(V.summed([found[1], (-200.0, -0.6, "far")])["worst"], "far")
        alone = V.summed([(1.0, 0.1, "x"), (1.00000001, 0.1, "y")])
        self.assertEqual((alone["worst"], alone["ties"], alone["both"]), ("y", 1, False))
        for cell in (render_html._summary_cell(x, {}), render_md._summary(x, {})):
            self.assertIn("±200\u00a0%", cell)
            self.assertIn("4 of 4 marked, 3 strongly", cell)
        # The name of the sample, with why it needs care and how many more there are.
        r = {"metric": {"id": "m"}, "samples": [
            {"id": "m", "title": "Sine", "_outside": "", "_stationary": False},
            {"id": "a", "title": "Tone", "_outside": "beyond the bands", "_outside_of": set()}]}
        self.assertEqual(describe.worst_sample(r, x, {}), "Sine and 2 more samples")
        self.assertEqual(describe.worst_sample(r, {"worst": "m", "ties": 2}, {"stationary": True}),
                         "Sine: not a stationary sound, and 1 more sample")
        self.assertEqual(describe.worst_sample(r, {"worst": "a", "ties": 1}, {}),
                         "Tone: outside the range of the method")
        # On every page: of the samples of the largest size, the one farthest apart in the unit, else the first.
        for mid, r in self.index.runs.items():
            for q in r["quantities"]:
                spread = r["spread"][q["id"]]
                if not spread:
                    continue
                sizes, gaps = {}, {}
                for s in r["samples"]:
                    values = r["table"][q["id"]].get(s["id"], {}).values()
                    if len(values) > 1:
                        gap = max(values) - min(values)
                        size = gap if r["level"] else V.pair_percent(min(values), max(values))
                        if r["level"] or size < 1 or gap >= 0.01:
                            sizes[s["id"]], gaps[s["id"]] = round(size, 9), gap
                top = [sid for sid, size in sizes.items() if size == max(sizes.values())]
                first = next(sid for sid in top if gaps[sid] == max(gaps[x] for x in top))
                self.assertEqual((spread["worst"], spread["ties"]), (first, len(top)), mid)
                # Where every value agrees, no sample is named.
                line = describe.spread_line(r, q)
                self.assertEqual(f"({describe.worst_sample(r, spread, q)})" in line, bool(spread["max"]), line)

    def test_the_largest_difference_leaves_out_values_too_close_to_be_marked(self) -> None:
        """0 and 0.0005 sone are 200 % apart, but not marked: they do not hide the largest difference that counts."""
        close, small, marked = (200.0, 0.0005, "silence"), (0.9, 0.0001, "s"), (3.0, 0.02, "m")
        x = V.summed([close, small, marked])
        self.assertEqual((x["max"], x["worst"], x["ties"], x["marked"], x["n"]), (3.0, "m", 1, 1, 3))
        self.assertEqual(V.summed([close, small])["max"], 0.9)
        self.assertEqual(V.summed([close, (math.inf, 1.0, "z")])["max"], 200.0)  # there is no other
        for r in self.index.runs.values():
            for q in r["quantities"]:
                x = r["spread"][q["id"]]
                if x and x["marked"]:
                    self.assertGreater(V.level(x["max"], x["gap"]), 0, (r["id"], q["id"]))

    def test_samples_without_a_value_are_listed_in_the_order_of_the_page(self) -> None:
        run = {"errors": {"a": "MemoryError", "b": "TypeError"}}
        r = {"runs": [run], "samples": [{"id": "b", "title": "First"}, {"id": "c", "title": "Second"},
                                        {"id": "a", "title": "Third"}]}
        self.assertEqual(describe.error_rows(r), [(run, "First", "TypeError"), (run, "Third", "MemoryError")])

    def test_counts_are_those_of_the_samples_compared(self) -> None:
        """The marks are given of the samples compared, not of all the samples of the page; the captions name no
        number, as it differs between implementations."""
        seen = 0
        for mid, r in self.index.runs.items():
            if len(r["runs"]) < 2:
                continue
            pages = [(self.site / "validation" / f"{mid}{end}").read_text(encoding="utf-8")
                     for end in (".html", ".md")]
            metric = [(self.site / "metrics" / f"{r['metric']['id']}{end}").read_text(encoding="utf-8")
                      for end in (".html", ".md")]
            for page in pages + metric:
                self.assertIn("over the samples for which it and at least one other implementation returned a "
                              "value", page)
            for run in r["runs"]:
                rid = run["result"]["runner"]
                for q in r["quantities"]:
                    x = run["summary"].get(q["id"])
                    rows = r["table"][q["id"]].values()
                    compared = sum(rid in row and len(row) > 1 for row in rows)
                    if x is None:  # an implementation that does not give this quantity
                        self.assertEqual(compared, 0, f"{mid} {rid} {q['id']}")
                        continue
                    self.assertEqual(x["n"], compared)
                    if x["marked"]:
                        seen += x["n"] < len(r["samples"])
                        for page in pages + metric:
                            self.assertIn(f"{x['marked']} of {x['n']} marked", page)
        self.assertTrue(seen, "an implementation with fewer samples than the page has marks")

    def test_samples_without_a_value_are_named_in_the_order_of_the_page(self) -> None:
        r = {"samples": [{"id": i, "title": i.upper()} for i in ("c", "a", "b", "d")]}
        self.assertEqual(describe.run_errors(r, {"errors": {"a": "x", "b": "x", "c": "x"}}), "C, A, and B")
        self.assertEqual(describe.run_errors(r, {"errors": dict.fromkeys("abcd", "x")}), "4 samples")

    def test_the_markdown_values_carry_the_flags(self) -> None:
        """The twin says of the same samples as the web page that they are outside the range of the method or, for a
        stationary quantity, not stationary."""
        seen = set()
        for mid, r in self.index.runs.items():
            md = (self.site / "validation" / f"{mid}.md").read_text(encoding="utf-8")
            tables = md.split("\n## Values\n", 1)[1].split("\n## ", 1)[0].split("\n### ")[1:]
            self.assertEqual(len(tables), len(r["quantities"]))
            for q, table in zip(r["quantities"], tables):
                rows = [line for line in table.split("\n") if line.startswith("|")][2:]
                self.assertEqual(len(rows), len(r["samples"]))
                for s, row in zip(r["samples"], rows):
                    flags = [text for text, on in (
                        ("outside the range of the method", V.outside(s, r)),
                        ("not a stationary sound", q.get("stationary") and not s["_stationary"])) if on]
                    self.assertLess(len(flags), 2, "a sample with both flags would show only the first")
                    self.assertTrue(row.startswith(f"| {s['title']}{f' ({flags[0]})' if flags else ''} | "), row)
                    seen.update(flags)
        self.assertEqual(len(seen), 2)

    def test_the_short_sentence_gives_both_differences(self) -> None:
        """How far apart the values lie: the typical and the largest difference of every quantity, also where no
        sample is marked."""
        def spread(typical, largest):
            return {"typical": typical, "max": largest, "marked": 0, "unit": "%"}
        r = {"quantities": [{"id": x, "name": x} for x in "ABCD"],
             "spread": {"A": spread(0.012, 1.71), "B": spread(0.0, 0.4), "C": None, "D": spread(None, 3.0)}}
        self.assertEqual(describe.spread_short(r).replace("\u00a0", " "),
                         "The values of A lie typically 0.01 % apart, at most 1.71 %; those of B typically 0.00 % "
                         "apart, at most 0.40 %; those of D at most 3.00 % apart.")
        self.assertEqual(describe.spread_short({"quantities": [], "spread": {}}), "")
        for r in self.index.runs.values():
            if len(r["runs"]) > 1:
                self.assertEqual(describe.spread_short(r).count("typically"), len(r["quantities"]))

    # Values, and how they are written: ties of the decimal number go to the even digit, and there are always four
    # significant digits.
    WRITTEN = {11.555: "11.56", 10.555: "10.56", 11.585: "11.58", 15.445: "15.44", 6.0295: "6.030",
               0.99996: "1.000", 0.0999996: "0.1000", 123.45: "123.4", 1234.5: "1234", 0.00012345: "0.0001234",
               0: "0", 1: "1.000", 9.9995: "10.00", 9999.6: "10000", 12345.6: "12346", 12.3450000000000006: "12.34",
               -11.555: "-11.56", 1e-9: "0.000000001000", 1235.5: "1236"}

    def test_values_are_rounded_in_decimal(self) -> None:
        for x, text in self.WRITTEN.items():
            self.assertEqual(describe.fmt_value(x), text, x)
        self.assertEqual(describe.fmt_value(statistics.median([11.55, 11.56])), "11.56")  # 11.555, a median
        self.assertEqual(describe.fmt_value(None), "—")
        ratios = ((0.97, 1.0), (0.9716, 1.0), (1.0, 1.0), (1, 0), (1, None))
        self.assertEqual([describe.fmt_ratio(*x) for x in ratios], ["0.970", "0.972", "1.00", "—", "—"])

    @unittest.skipIf(shutil.which("node") is None, "needs Node.js")
    def test_the_charts_write_values_as_the_tables_do(self) -> None:
        script = (ROOT / "site-src" / "validation.js").read_text(encoding="utf-8")

        def run(name: str, more: tuple[str, ...], call: str, data: object) -> list:
            code = "".join(re.search(rf"^  function {n}\(.*?^  }}$", script, re.S | re.M).group(0) + "\n"
                           for n in (name, *more))
            marks = (f"const MARKS = {json.dumps(V.MARKS)}, FLOORS = {json.dumps(V.FLOORS)}, "
                     f"DB_MARKS = {json.dumps(V.DB_MARKS)};\n")
            out = subprocess.run(["node", "-e", f"{marks}{code}\nconst data = JSON.parse(require('fs')"
                                  f".readFileSync(0)); console.log(JSON.stringify(data.map(x => {call})));"],
                                 input=json.dumps(data), capture_output=True, text=True, check=True)
            return json.loads(out.stdout)

        values, levels = list(self.WRITTEN), [30.7614, 0.0, -0.171, -0.001, 100.145, 12.345]
        for r in self.index.runs.values():
            for q in r["quantities"]:
                into = levels if q.get("level") else values
                into += [x for row in r["table"][q["id"]].values() for x in row.values()]
                into += r["median"][q["id"]].values()
        self.assertEqual(run("fmtValue", (), "fmtValue(x)", values), [describe.fmt_value(x) for x in values])
        self.assertEqual(run("fmtValue", (), "fmtValue(x, 1)", levels),
                         [describe.fmt_value(x, {"level": True}) for x in levels])
        self.assertEqual(run("fmtDiff", (), "fmtDiff(x, true, 'dB')", levels),
                         [describe.fmt_diff(x, unit="dB") for x in levels])
        self.assertEqual(run("level", (), "level(x, x, 'dB')", levels), [V.level(x, x, "dB") for x in levels])
        # Ticks with as many decimals as their step has.
        self.assertEqual(run("fmtTick", (), "fmtTick(x[0], x[1])", [(5, 5), (2.5, 2.5), (-0.05, 0.05), (0.5, 0.25)]),
                         ["+5", "+2.5", "−0.05", "+0.50"])
        gaps = [-1.6449, 0.004, 99.994, 99.996, 135.54, -200, 999.6, 5544.4, 9999.9, 255096.4]
        for sign, call in ((True, "fmtDiff(x)"), (False, "fmtDiff(x, false)")):
            self.assertEqual(run("fmtDiff", (), call, gaps), [describe.fmt_diff(d, sign) for d in gaps])
        # The largest difference, as validation.summed takes it, from (per cent, in the unit): under ties, and
        # without those from 1 % that are not marked.
        lists = [[(200.0, 0.5), (1.0, 0.1), (-200.00000000000003, -0.5)],
                 [(-3.0, -3.0), (200.00000000000003, 0.2), (200.0, 0.3)], [(0.0, 0.0), (0.0, 0.0)],
                 [(1.0, 0.1), (-2.0, -0.2)], [(200.0, 0.0005), (0.9, 0.0001), (-3.0, -0.02)],
                 [(200.0, 0.0005), (0.9, 0.0001)], [(200.0, 0.0005), (-50.0, -0.001)]]
        found = run("largest", ("level", "fmtDiff", "fmtLargest"),
                    "(w => [w.p.s, w.ties, w.both, fmtLargest(w, '%')])"
                    "(largest(x.map(([d, gap], s) => ({s, d, a: 0, b: gap})), '%'))", lists)
        for rows, got in zip(lists, found):
            x = V.summed([(d, gap, n) for n, (d, gap) in enumerate(rows)])
            self.assertEqual(got, [x["worst"], x["ties"], x["both"], describe.fmt_largest(x)])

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
            # The first table of values with these rows: the quantity K. One column per implementation, in any order.
            cells = {s: next(line for line in md.split("\n") if line.startswith(f"| {title[s]} |")).strip("| ").split(" | ")[1:]
                     for s in ("sine-8k-60", "sine-1k-60")}
            others = len(r["runs"]) - 1
            self.assertEqual(cells["sine-8k-60"][0], "0")
            self.assertEqual(sorted(cells["sine-8k-60"][1:]), ["0 (0.00 %)"] * others + ["0.6777 (from 0)"])
            self.assertEqual(cells["sine-1k-60"][0], "—")
            self.assertEqual(sorted(cells["sine-1k-60"][1:]), ["0.5000"] + ["—"] * others)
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
            difference = "difference" if r["level"] else "difference_percent"
            tones = [k for k, field in (("frequency", "frequency"), ("found", "none"))
                     if any(q.get(field) for q in r["quantities"])]
            self.assertEqual(text.split("\n", 1)[0].split(","),
                             ["sample", "class", "category", "sample_source", "quantity", "unit", "implementation",
                              "version", "value", "error", "median", difference, *tones], mid)
            pages = [(folder / f"{mid}{end}").read_text(encoding="utf-8") for end in (".html", ".md")]
            if mid not in single:
                self.assertTrue(data["comparison"], mid)
                continue
            self.assertEqual(data["comparison"], [], mid)
            for q in r["quantities"]:
                self.assertEqual((data["median"][q["id"]], data[difference][q["id"]]), ({}, {}), mid)
            for row in csv.DictReader(io.StringIO(text)):
                self.assertEqual((row["median"], row[difference]), ("", ""), mid)
            for page in pages:
                self.assertIn("Empty here: the values of a single implementation are not compared.", page)
                self.assertNotIn("in per cent of the median", page)

    def test_the_byline_counts_metrics(self) -> None:
        """A metric that is run in several editions counts once."""
        metrics = {r["metric"]["id"] for r in self.index.runs.values()}
        self.assertLess(len(metrics), len(self.index.runs))
        self.assertIn(f" of {len(metrics)} metrics on ", describe.runs_byline(self.index))

    def test_the_days_of_the_runs(self) -> None:
        """Runs made on several days are not given the last day alone."""
        for days, text, iso in (
                (["2026-12-28"], "on 28 December 2026", "on 2026-12-28"),
                (["2026-12-28", "2026-12-22"], "from 22 to 28 December 2026", "from 2026-12-22 to 2026-12-28"),
                (["2026-11-30", "2026-12-02"], "from 30 November to 2 December 2026", "from 2026-11-30 to 2026-12-02"),
                (["2027-01-02", "2026-12-30"], "from 30 December 2026 to 2 January 2027",
                 "from 2026-12-30 to 2027-01-02")):
            runs = [{"result": {"date": d}} for d in days]
            self.assertEqual(describe.run_days(runs), text)
            self.assertEqual(describe.run_days(runs, iso=True), iso)

    def test_a_run_that_covers_several_rows(self) -> None:
        """ZwickerLoudnessAudio.jl has a row for stationary and one for time-varying loudness, and its run calls the
        functions of both: it is shown once, neither row counts as not run, and the origin of the code is given with
        the function that it holds for."""
        rows = [{"functions": ["a.steady", "levels"]}, {"functions": ["varying"]}, {}]
        self.assertEqual(V.called_rows(rows, {"N": "steady(x, fs)", "N_t": "x.varying(fs)"}), rows[:2])
        self.assertEqual(V.called_rows(rows, {"N": "unsteady(x)"}), rows[:1])
        self.assertEqual(V.called_rows(rows[1:2], {}), rows[1:2])
        r = self.index.runs["loudness-zwicker"]
        run = r["by_id"]["zwickerloudnessaudio-jl"]
        self.assertEqual([i["functions"][0] for i in run["rows"]], ["loudness_zwst", "loudness_zwtv"])
        self.assertEqual([describe.run_shown(i) for i in run["rows"]], [False, True])
        waiting, rest = describe.not_run(self.index)
        self.assertNotIn("zwickerloudnessaudio-jl", {p["id"] for x in (*(rows for _, rows in waiting), rest) for p, _ in x})
        for page, box in (("projects/zwickerloudnessaudio-jl.html", 'class="run-head"'),
                          ("projects/zwickerloudnessaudio-jl.md", "\n  - **Run by LISQM")):
            self.assertEqual((self.site / page).read_text(encoding="utf-8").count(box), 1, page)
        self.assertIn("; ZwickerLoudnessAudio.jl (`loudness_zwtv`) from MoSQITo",
                      describe.origins_line(r, lambda p: p["name"]))

    def test_a_run_with_nothing_to_compare_with(self) -> None:
        """The box of a single implementation says whether it is the only one, or the only one of its edition."""
        self.assertEqual([describe.nothing_to_compare({"several": s}) for s in (True, False)],
                         ["No other implementation of this edition has been run yet, so there is nothing to compare with.",
                          "No other implementation has been run yet, so there is nothing to compare with."])
        for r in self.index.runs.values():
            if len(r["runs"]) == 1:
                text, row = describe.nothing_to_compare(r), r["runs"][0]["row"]
                self.assertIn(text, render_html._run_box(self.index, "projects/x.html", row))
                self.assertIn(text, render_md.run_line(self.index, row))

    def test_texts(self) -> None:
        self.assertEqual([describe.fmt_diff(d) for d in (5544.4, 9999.9, 255096.4)],
                         ["+5,544\u00a0%", "+10,000\u00a0%", "over +10,000\u00a0%"])
        self.assertEqual(describe.fmt_diff(255096.4, sign=False), "over 10,000\u00a0%")
        self.assertEqual(describe.fmt_diff(-1.6449), "−1.64\u00a0%")
        self.assertEqual(describe.fmt_diff(0.004), "0.00\u00a0%")
        self.assertEqual([describe.fmt_diff(d) for d in (99.994, 99.996, 135.54, -200)],
                         ["+99.99\u00a0%", "+100\u00a0%", "+136\u00a0%", "−200\u00a0%"])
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
            for rid in r["ids"]:  # in the table of pairs once with every other, for each quantity that both have
                pairs = sum(any(rid in row and other in row for row in r["table"][q["id"]].values())
                            for q in r["quantities"] for other in r["ids"] if other != rid)
                self.assertEqual(pairs > 0, len(r["runs"]) > 1, f"{mid} {rid}")
                cells = page.count(f'data-x="{rid}"') + page.count(f'data-y="{rid}"')
                self.assertEqual(cells, pairs, f"{mid} {rid}")
            n = len(r["ids"]) * (len(r["ids"]) - 1) // 2
            fold = f'<details class="fold"><summary><span class="q">All {n} pairs</span></summary>'
            self.assertEqual(fold in page, n > render_html.MANY_PAIRS, mid)  # a long table of pairs is folded away
            exported = json.loads((self.site / "validation" / f"{mid}.json").read_text(encoding="utf-8"))
            # Every value, and null where an implementation found nothing ("no tone").
            values = {q: {s: {k: x for k, x in by.items() if x is not None} for s, by in samples.items()}
                      for q, samples in exported["values"].items()}
            self.assertEqual({q: {s: by for s, by in samples.items() if by} for q, samples in values.items()}, r["table"])
            nothing = {(q, s, k) for q, samples in exported["values"].items() for s, by in samples.items()
                       for k, x in by.items() if x is None}
            self.assertEqual(nothing, {(q, s, k) for q, samples in r["absent"].items() for s, by in samples.items()
                                       for k in by})
            self.assertEqual(exported.get("status", "").startswith("preview"), describe.is_preview(self.index))
            rows = list(csv.DictReader(io.StringIO((self.site / "validation" / f"{mid}.csv").read_text())))
            errors = sum(1 for q in r["quantities"] for s in r["samples"] for run in r["runs"]
                         if run["result"]["runner"] not in r["table"][q["id"]].get(s["id"], {})
                         and s["id"] in run["errors"])
            errors -= sum(s["id"] in run["errors"] and run["result"]["runner"] in r["absent"][q["id"]].get(s["id"], [])
                          for q in r["quantities"] for s in r["samples"] for run in r["runs"])
            self.assertEqual(len(rows), sum(len(vals) for q in r["table"].values() for vals in q.values()) + errors
                             + len(nothing))
            for row in rows:  # a value, the error that the implementation gave instead, or that it found nothing
                if row["error"] or row.get("found"):
                    self.assertEqual(row["value"], "")
                    self.assertFalse(row["error"] and row.get("found"))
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

    def test_wide_tables_on_phones(self) -> None:
        """A phone shows the first quantity of a summary table: a line above it names the others, and long names
        break between their words, in the text only."""
        for mid, r in self.index.runs.items():
            page = (self.site / "validation" / f"{mid}.html").read_text(encoding="utf-8")
            names = [q["name"] for q in r["quantities"]]
            if len(names) == 1:
                self.assertEqual(page.count("Scroll the table sideways"), 0, mid)
            elif len(r["runs"]) > 1:
                hint = f'phone-only">Scroll the table sideways for {describe.join_words(names[1:])}.</p>'
                self.assertGreaterEqual(page.count(hint), 2, mid)
        self.assertEqual(render_html._breakable_names('<a href="NumpyLibforPsychoAcoustic">NumpyLibforPsychoAcoustic</a> x'),
                         '<a href="NumpyLibforPsychoAcoustic">Numpy<wbr>Libfor<wbr>Psycho<wbr>Acoustic</a> x')
        self.assertEqual(render_html._breakable_names("<b>SoundPalette</b>"), "<b>SoundPalette</b>")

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
        # A series of one value, as MATLAB and GNU Octave write it.
        self.assertEqual(collect.derive("fluctuation-strength-osses", {"FS_t": 0.25}), {"FS": 0.25})
        for bad in (True, "0.25", None, float("nan"), {"0": 0.25}):
            with self.assertRaises(ValueError, msg=repr(bad)):
                collect.derive("fluctuation-strength-osses", {"FS_t": bad})
        self.assertEqual(collect.derive("fluctuation-strength-osses", {"FS": 9.0, "FS_t": [1.0, 2.0]}), {"FS": 1.5})
        out = collect.derive("loudness-moore-glasberg-time-varying", {"LTL_t": [1.0, 3.0, 2.0], "STL_t": [4.0, 1.0]})
        self.assertEqual(out, {"LTLmax": 3.0, "STLmax": 4.0})
        # An entry of the settings is one metric in one edition; the others of a metric have ids of their own.
        from lisqm_validation import settings
        entries = settings.blocks()
        self.assertEqual(entries["loudness-ecma-418-2--ecma-418-2-ed2"]["metric"], "loudness-ecma-418-2")
        self.assertEqual(entries["loudness-ecma-418-2"]["reference"], "ecma-418-2-ed4")
        self.assertIn("roughness-ecma-418-2--ecma-418-2-ed2", entries)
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
            elif env["kind"] == "julia":
                self.assertRegex(env["image"], pinned, rid)
                self.assertRegex(env["registry"], r"^[0-9a-f]{40}$", rid)
                locked = tomllib.loads((runners.RUNNERS / rid / "Manifest.toml").read_text(encoding="utf-8"))["deps"]
                package = next(x["name"] for x in index.project[spec["project"]]["packages"] if x["registry"] == "julia")
                self.assertEqual(locked[package][0]["version"], spec["version"], rid)
                self.assertRegex(locked[package][0]["git-tree-sha1"], r"^[0-9a-f]{40}$", rid)
                adapter = (runners.RUNNERS / rid / "run.jl").read_text(encoding="utf-8")
                for bid, m in spec["metrics"].items():
                    self.assertIn(f'"{bid}" => Dict(', adapter, rid)
                    for quantity in m["calls"]:
                        self.assertIn(f'"{quantity}" => (x, fs, field) ->', adapter, f"{rid}: {bid}")
            else:
                self.assertEqual(env["kind"], "matlab", rid)
                for field in ("{inputs}", "{output}", "{source}"):
                    self.assertIn(field, spec["call"], rid)
                adapter = (runners.RUNNERS / rid / "lisqm_run.m").read_text(encoding="utf-8")
                self.assertEqual(bool(env.get("shared")), "lisqm_samples(" in adapter, rid)
                for bid, m in spec["metrics"].items():
                    for quantity in m["calls"]:
                        self.assertRegex(adapter, rf"'{bid}',\s*'{quantity}'", f"{rid}: {bid}")
            if "build" in env:
                self.assertRegex(env["build"]["image"], pinned, rid)
                for tool in env["build"].get("binaries", []):
                    self.assertRegex(tool["sha256"], r"^[0-9a-f]{64}$", rid)
            if "git" in spec["source"]:
                self.assertRegex(str(spec["source"].get("commit", "")), r"^[0-9a-f]{40}$", rid)
            if "archive" in spec["source"]:
                for item in [spec["source"], *spec["source"].get("files", [])]:
                    self.assertRegex(str(item.get("sha256", "")), r"^[0-9a-f]{64}$", rid)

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
