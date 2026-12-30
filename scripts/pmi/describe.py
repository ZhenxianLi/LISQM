"""Sentences and labels shared by the HTML and Markdown renderers.

Each function takes formatting callbacks so the same wording is produced in both outputs:
`name(project)` formats a project name (a link), `t(text)` escapes plain text.
"""

from __future__ import annotations

import math
import re
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Callable

from . import validation as RUNS
from .data import GROUPS as GROUPS_TEXT, REF_STATUS, STATUS_ORDER, VALIDATION, Index, impl_rank, only_new
from .paths import (BIBTEX, COMMERCIAL_PAGE, LANGUAGES, MAP, METRICS, PROJECTS, SAMPLES_PAGE, VALIDATION_PAGE, absolute,
                    md_twin, run_path)
from .text import esc, join_words, long_date, month, plural

Fmt = Callable[[dict], str]
Esc = Callable[[str], str]

PAPER_KINDS = {"paper", "book", "thesis"}


# How the licences of LISQM itself are named to readers.
LICENCE_NAMES = {"CC-BY-4.0": "CC BY 4.0", "MIT": "MIT"}
# Code that may not be free to reuse is flagged wherever it is compared with other implementations.
LICENCE_FLAGS = {
    "no licence": "No licence file: by default, copying, changing or sharing the code needs the author's permission.",
    "non-commercial": "The licence does not allow commercial use.",
    "source-available": "A source-available licence, not an open-source one: some uses are not allowed.",
    "licence unknown": "The licence could not be checked.",
}


def licence_flag(p: dict, i: dict | None = None) -> str:
    """A key of LICENCE_FLAGS when the code may not be free to reuse, else ''. When only the releases are
    non-commercial (as for SQAT up to v1.3), a row that is only on the default branch is not flagged."""
    lic = str(p.get("license") or "")
    if lic == "none":
        return "no licence"
    if lic == "unknown":
        return "licence unknown"
    if re.search(r"-NC\b", lic):
        return "" if "(releases)" in lic and i is not None and i["status"] != "available" else "non-commercial"
    if re.match(r"(FSL|BUSL|SSPL)-", lic):
        return "source-available"
    return ""


def licence_flag_text(p: dict, i: dict | None = None) -> str:
    """The explanation of the flag; for non-commercial releases, which code it applies to."""
    flag = licence_flag(p, i)
    if flag == "non-commercial" and "(releases)" in str(p.get("license")):
        return "The releases do not allow commercial use; the default branch has another licence."
    return LICENCE_FLAGS.get(flag, "")


def licence_names(site: dict) -> tuple[str, str]:
    """The licence of the data and the text, and that of the code ("CC BY 4.0", "MIT")."""
    data, code = site["license"], site.get("code_license") or site["license"]
    return LICENCE_NAMES.get(data, data), LICENCE_NAMES.get(code, code)


def licence_terms(site: dict) -> str:
    """What the licence of the data and the text allows, and on what condition (plain text)."""
    return ("you may copy, adapt and share them, also commercially, if you credit "
            f"{site['name']} and its author, {site['maintainer']['name']}, link to the licence and say what you "
            "changed")


def ref_status(ref: dict) -> str:
    return REF_STATUS[ref["status"]]


def edition_short(ref: dict) -> str:
    """Compact label for tables: the label, e.g. 'ECMA-418-2:2025 (4th ed.)'."""
    return ref["label"]


NEW_LABEL = "newly released, not yet seen to be widely used"
ONLY_NEW = ("So far, only newly released projects, not yet seen to be widely used in the community, have released "
            "an implementation of it. Check their validation before relying on them.")


def _relation(i: dict, cid: str, name: Fmt | None, t: Esc) -> str:
    """" (its source)", " (a port of it)" or " (also ported from …)" after a comparison that is not an independent
    check, else ''."""
    kind, origin = (i.get("_relation") or {}).get(cid, (None, None))
    if kind == "source":
        return t(" (its source)")
    if kind == "port":
        return t(" (a port of it)")
    if kind == "shared":
        return t(" (also ported from ") + (name(origin) if name else t(origin["name"])) + t(")")
    return ""


def compared_names(i: dict, name: Fmt | None = None, t: Esc = str) -> list[str]:
    """What an implementation was compared with: listed projects through `name`, anything else through `t`.
    Comparisons with related code are marked: the code it was ported from "(its source)", a port of it "(a port of
    it)", and another port of the same code "(also ported from …)"."""
    return [(name(p) if p and name else t(n)) + _relation(i, cid, name, t)
            for (n, p), cid in zip(i.get("_compared") or [], i.get("compared_with") or [])]


def only_related(i: dict) -> bool:
    """True when every comparison an implementation states is with related code, so none is independent."""
    related, compared = i.get("_relation") or {}, i.get("compared_with") or []
    return bool(compared) and all(c in related for c in compared)


def dependence_note(i: dict) -> str:
    """Why comparisons with related code are not independent checks (plain text), or ''."""
    kinds = {kind for kind, _ in (i.get("_relation") or {}).values()}
    notes = []
    if "source" in kinds:
        notes.append("It was compared with the code it was ported from, which checks the port only.")
    if "port" in kinds:
        notes.append("It was compared with a port of its own code, which checks the port only.")
    if "shared" in kinds:
        notes.append("Code ported from the same source is expected to agree, so that comparison is not an "
                     "independent check.")
    return " ".join(notes)


def derived_names(i: dict, name: Fmt | None = None, t: Esc = str) -> list[str]:
    """The code an implementation was ported or adapted from: listed projects through `name`, anything else
    through `t`."""
    return [name(p) if p and name else t(n) for n, p in i.get("_derived") or []]


def validation_label(i: dict, name: Fmt | None = None, t: Esc = str) -> str:
    """The stated evidence, naming what the implementation was compared with when the project says so:
    "compared with MoSQITo", "reference code: SQAT", or the plain label ("standard or paper data" …)."""
    v, names = i["validation"], compared_names(i, name, t)
    if v == "cross-implementation" and names:
        return "compared with " + join_words(names)
    if v == "reference-code" and names:
        return "reference code: " + join_words(names)
    return t(VALIDATION[v])


def validation_also(i: dict, name: Fmt | None = None, t: Esc = str) -> str:
    """"also compared with …" when a project names comparisons beside evidence of another kind, else ''."""
    if i["validation"] in ("cross-implementation", "reference-code") or not i.get("_compared"):
        return ""
    return "also compared with " + join_words(compared_names(i, name, t))


def validation_groups(impls: list[dict], key: Callable[[dict], str]) -> tuple[list[list[dict]], list[dict]]:
    """Implementations for a "How it was validated" section, in order: groups of rows with the same key (the
    project, on a metric page), evidence, comparisons, origin and details, shown once; and the rows with nothing
    stated (a row that names the code it was ported from states something)."""
    groups: dict[tuple, list[dict]] = {}
    silent = []
    for i in impls:
        details = tuple(i.get("validation_details") or ())
        compared = tuple(n for n, _ in i.get("_compared") or ())
        derived = tuple(n for n, _ in i.get("_derived") or ())
        if i["validation"] == "not-stated" and not details and not compared and not i.get("derived_from"):
            silent.append(i)
        else:
            groups.setdefault((key(i), i["validation"], i.get("validation_scope"), compared, derived, details),
                              []).append(i)
    return list(groups.values()), silent


def run_shown(i: dict) -> bool:
    """Whether LISQM's run is shown with a row: a run that covers several rows of a project (stationary and
    time-varying loudness) is shown once, with the last of them."""
    return bool(i.get("_run")) and i["_run"]["rows"][-1] is i


def silent_line(impls: list[dict], groups: list[list[dict]], silent: list[dict], on_metric: bool) -> str:
    """The implementations whose projects state nothing about validation, in one sentence. A project page names
    the metric and edition; a metric page names the project, with the editions when the project has others there."""
    if not on_metric:
        return "Not stated for " + "; ".join(dict.fromkeys(f'{i["_metric"]["name"]} · {i["_ref"]["label"]}'
                                                           for i in silent)) + "."
    stated = {i["_project"]["id"] for group in groups for i in group}
    by_project: dict[str, list[dict]] = {}
    for i in silent:
        by_project.setdefault(i["_project"]["id"], []).append(i)
    names = []
    for pid, rows in by_project.items():
        name = rows[0]["_project"]["name"]
        if pid in stated or len({i["reference"] for i in impls if i["_project"]["id"] == pid}) > 1:
            name += " for " + join_words(list(dict.fromkeys(i["_ref"]["label"] for i in rows)))
        names.append(name)
    joined = "; ".join(names) if any(" for " in n for n in names) else join_words(names)
    return f"Not stated by {joined}."


def how_to_cite(p: dict) -> str:
    """How to cite a project, in inline Markdown: what the project asks for (or its paper), its software DOI and
    CITATION.cff file; without any of these, the repository. Always with the version used, since results change
    between versions."""
    cite = p.get("cite") or {}
    bits = []
    if cite.get("text"):
        bits.append(" ".join(cite["text"].split()))
    elif p.get("paper"):
        bits.append("Cite the paper above.")
    if cite.get("doi"):
        bits.append(f"Software DOI: [{cite['doi']}](https://doi.org/{cite['doi']}).")
    if cite.get("cff"):
        bits.append(f"The repository has a [CITATION.cff]({cite['cff']}) file.")
    if not bits:
        return "The project does not say how to cite it. Cite the repository with the version or commit you used."
    return " ".join(bits) + " Name the version or commit you used."


def stated_conventions(impls: list[dict], on_metric: bool) -> list[tuple[dict, list[str]]]:
    """What implementations state about their conventions: on a metric page one entry per project (its general
    points and those of its rows for the metric); on a project page one entry per row that has its own."""
    if not on_metric:
        return [(i, i["conventions"]) for i in impls if i.get("conventions")]
    by_project: dict[str, list[dict]] = {}
    for i in impls:
        by_project.setdefault(i["_project"]["id"], []).append(i)
    out = []
    for rows in by_project.values():
        items = list(dict.fromkeys(c for i in rows for c in i["_conventions"]))
        if items:
            out.append((rows[0], items))
    return out


def covers(p: dict) -> list[tuple[dict, str]]:
    """The metrics a project's rows cover, in list order, each with what holds it back: "" (an available row),
    "partial" (it computes only part of the metric), "unreleased" or "proposed"; the best row of the metric decides."""
    rank = {"": 0, "partial": 1, "unreleased": 2, "proposed": 3}
    best: dict[str, tuple[dict, str]] = {}
    for i in p["_impls"]:
        state = "" if i["status"] == "available" else i["status"]
        state = "partial" if i.get("partial") and not state else state
        if i["metric"] not in best or rank[state] < rank[best[i["metric"]][1]]:
            best[i["metric"]] = (i["_metric"], state)
    return list(best.values())


def introduce(site: dict) -> str:
    """What the name stands for, then the site description: "LISQM stands for … It is a list …"."""
    text = site["description"].strip()
    return f"{site['name']} stands for {site['title']}. It is {text[:1].lower()}{text[1:]}"


def name_note(site: dict, runs: bool = False) -> str:
    """That the list is no implementation itself, what it compares (`runs`: also the results of its own runs), and
    what is open."""
    compares = (f"{site['name']} is not an implementation itself; it lists the implementations and compares what they "
                "state and, in its own runs, the numbers they give." if runs else
                f"{site['name']} does not compute anything itself; it lists the implementations and compares what "
                "they state.")
    return (f"{compares} The listed implementations publish their source code, most under an open-source licence; a "
            "few have no licence file, or a source-available or non-commercial licence: they are tagged on the metric "
            "pages and the Languages page, and each project's page gives the details. "
            f"The data of {site['name']} is open, but many of the standards the implementations follow are not free.")


GROUP_RULE = ("Each project is in one group. A project whose code could not be opened is under status unknown, one "
              "that computes nothing itself and calls another listed project is under others, and one that is "
              "archived or has had no commit for three years is legacy. Every other project keeps the standing "
              "recorded for it: established, newly released or developing. All lists follow the order established, "
              "newly released, developing, legacy, others, status unknown, so a project that is new, little used, no "
              "longer maintained or unverified is never suggested first. A few projects come before all others in "
              "every list, in bold")


def standing_sentence(p: dict) -> str:
    """For newly released projects: 'First released in … Not yet seen to be widely used.'; for legacy projects:
    since when they have not been maintained; otherwise ''."""
    if p.get("_group") == "legacy":
        last = f"its last commit was in {long_date(month(p['_last_commit']))}" if p.get("_last_commit") else ""
        if p.get("_archived"):
            return "Archived by its authors" + (f"; {last}" if last else "") + ". Kept here for reference."
        return f"Not maintained. {last[:1].upper()}{last[1:]}, more than three years ago. Kept here for reference."
    if p.get("standing") != "newly-released":
        return ""
    return f"{p.get('standing_note', '').strip()} Not yet seen to be widely used in the community.".strip()


def highlight_sentence(p: dict) -> str:
    """What a project page adds to the group: the highlight of a project shown in bold ('A widely used project.',
    'A very good implementation.'), or the standing note of an established project."""
    h = p.get("highlight")
    if h:
        return (h[0].upper() + h[1:] if h.startswith(("a ", "an ")) else f"A {h} project") + "."
    if p.get("standing") == "established" and p.get("standing_note"):
        return p["standing_note"].strip()
    return ""


def highlighted(projects: list[dict], name: Callable[[dict], str], t: Callable[[str], str] = lambda s: s) -> str:
    """The projects shown in bold, with their highlights: 'SQAT and MoSQITo (widely used), and sottek-hearing-model
    (a very good implementation)'."""
    labels: dict[str, list[str]] = {}
    for p in projects:
        labels.setdefault(p["highlight"], []).append(name(p))
    parts = [join_words(names) + t(f" ({label})") for label, names in labels.items()]
    if len(parts) < 2:
        return "".join(parts)
    return ", ".join(parts[:-1]) + ", and " + parts[-1]


def legacy_label(p: dict) -> str:
    """'legacy, archived' or 'legacy, no commit since 2021-06'."""
    return "legacy, archived" if p.get("_archived") else f"legacy, no commit since {month(p['_last_commit'])}"


def impl_extras(impl: dict, with_ref: bool = False) -> list[str]:
    extras: list[str] = []
    if impl["_project"].get("standing") == "newly-released":
        extras.append(NEW_LABEL)
    elif impl["_project"].get("_group") == "legacy":
        extras.append(legacy_label(impl["_project"]))
    elif impl["_project"].get("_group") == "developing":
        extras.append("developing")
    if with_ref:
        extras.append(impl["_ref"]["label"])
    if impl.get("_via"):
        extras.append(f"via {impl['_via']['name']}")
    if impl.get("scope"):
        extras.append(impl["scope"])
    if impl["status"] == "unreleased":
        extras.append("unreleased")
    elif impl["status"] == "proposed":
        extras.append("PR, not merged")
    return extras


def impl_phrase(impl: dict, name: Fmt, t: Esc, with_ref: bool = False) -> str:
    p = impl["_project"]
    bits = [", ".join(p["languages"])] + impl_extras(impl, with_ref)
    return f"{name(p)} ({t('; '.join(bits))})"


def dedupe(impls: list[dict]) -> list[dict]:
    """One entry per project and reference (a project may list the same edition twice with different scopes)."""
    seen: set[tuple[str, str, str]] = set()
    out = []
    for i in impls:
        key = (i["_project"]["id"], i["reference"], i["status"])
        if key not in seen:
            seen.add(key)
            out.append(i)
    return out


def current_statement(index: Index, m: dict) -> str:
    """'The current edition is …. In development: ….' (plain text)."""
    refs = [index.ref[r] for r in m["current"]]
    labels = join_words([r["label"] for r in refs])
    if all(r["kind"] in PAPER_KINDS for r in refs):
        s = (f"There is no standard; the reference model is {labels}." if len(refs) == 1 else
             f"There is no standard; the reference models are {labels}.")
    else:
        s = f"The current edition is {labels}."
    drafts = [index.ref[r] for r in m["references"] if index.ref[r]["status"] == "in-development"]
    if drafts:
        s += f" In development: {join_words([d['label'] for d in drafts])}."
    return s


def in_short(index: Index, m: dict, name: Fmt, t: Esc) -> str:
    """One paragraph that answers 'what should I use for this metric?' from the data alone."""
    refs = [index.ref[r] for r in m["current"]]
    s = current_statement(index, m)
    current = dedupe(m["_current_impls"])
    if current:
        s += " Open-source implementations of it: " + join_words(
            [impl_phrase(i, name, t, with_ref=len(refs) > 1) for i in current]) + "."
        if only_new(m):
            s += " " + ONLY_NEW
    else:
        s += " No open-source implementation of it has been found."
    older = [i for i in dedupe(m["_older_impls"]) if i["_ref"]["status"] != "in-development"]
    if older:
        s += " Implementations of earlier editions or related models: " + join_words(
            [impl_phrase(i, name, t, with_ref=True) for i in older]) + "."
    return s


LABELS = {"newly-released": "newly released", "developing": "developing", "legacy": "legacy", "also": "also",
          "via": "via", "unreleased": "unreleased", "proposed": "PR"}


def by_language(impls: list[dict], name: Fmt,
                tags: dict[str, str] | None = None) -> list[tuple[str, list[str]]]:
    """Group implementations by each project's main (first-listed) language: [('Python', ['MoSQITo', …]), …].
    With `tags` ({'newly-released': …, 'legacy': …}), newly released and legacy projects get that marker after
    their name instead of the word in parentheses."""
    words = LABELS
    best: dict[str, dict] = {}  # a project that has a released implementation is not also listed as unreleased
    for i in dedupe(impls):
        key = i["_project"]["id"]
        if key not in best or STATUS_ORDER[i["status"]] < STATUS_ORDER[best[key]["status"]]:
            best[key] = i
    groups: dict[str, list[str]] = {}
    for i in best.values():
        p = i["_project"]
        extras = []
        group = "newly-released" if p.get("standing") == "newly-released" else p.get("_group")
        if group in ("newly-released", "developing", "legacy") and tags is None:
            extras.append(words[group])
        if len(p["languages"]) > 1:
            extras.append(f"{words['also']} " + ", ".join(p["languages"][1:]))
        if i.get("_via"):
            extras.append(f"{words['via']} {i['_via']['name']}")
        if i["status"] == "unreleased":
            extras.append(words["unreleased"])
        elif i["status"] == "proposed":
            extras.append(words["proposed"])
        label = name(p) + (f" {tags[group]}" if tags and group in tags else "")
        label += f" ({'; '.join(extras)})" if extras else ""
        lang = p["languages"][0]
        if label not in groups.setdefault(lang, []):
            groups[lang].append(label)
    return sorted(groups.items(), key=lambda kv: language_order(kv[0]))


LANGUAGE_ORDER = ["Python", "MATLAB", "Octave", "C", "C++", "C#", "Rust", "Julia"]
COVERAGE_COLUMNS = [("Python", {"Python"}), ("MATLAB/Octave", {"MATLAB", "Octave"}), ("C/C++", {"C", "C++"}),
                    ("Rust", {"Rust"}), ("Julia", {"Julia"})]


def language_order(lang: str) -> tuple[int, str]:
    return (LANGUAGE_ORDER.index(lang) if lang in LANGUAGE_ORDER else 99, lang.lower())


def coverage(m: dict) -> dict[str, str]:
    """Per language column: 'current' (an available implementation of the current edition), 'new' (the same,
    but only from newly released projects), 'partial' (only unreleased, proposed, older-edition or partial
    implementations) or '' (none).
    Bindings count: a C library with a Python interface covers Python."""
    known = set().union(*(langs for _, langs in COVERAGE_COLUMNS))
    out = {}
    for col, langs in COVERAGE_COLUMNS + [("Other", None)]:
        def matches(p: dict) -> bool:
            return bool(set(p["languages"]) & langs) if langs is not None else bool(set(p["languages"]) - known)
        impls = [i for i in m["_impls"] if matches(i["_project"]) and i["_ref"]["status"] != "in-development"]
        released = [i for i in impls if i["status"] == "available" and i["reference"] in m["current"]
                    and not i.get("partial")]
        if any(i["_project"]["standing"] != "newly-released" for i in released):
            out[col] = "current"
        elif released:
            out[col] = "new"
        elif impls:
            out[col] = "partial"
        else:
            out[col] = ""
    return out


def release_text(p: dict) -> str:
    r = p.get("_release")
    if not r:
        return "unknown" if p.get("access") else "no release"
    return f"{r['version']} ({month(r['date'])})" if r.get("date") else str(r["version"])


def activity_text(p: dict) -> str:
    a = p["_activity"]
    if a == "archived":
        return "archived"
    if a == "inactive":
        return f"inactive since {month(p['_last_commit'])}"
    if a == "active":
        return "active"
    return "unknown"


PROPER_FIRST_WORDS = {"Zwicker", "Moore–Glasberg", "Moore-Glasberg", "Sottek", "Aures", "Daniel"}


def in_sentence(title: str) -> str:
    """'Time-varying loudness, …' -> 'time-varying loudness, …' for use mid-sentence; names and acronyms stay."""
    first = title.split(" ", 1)[0]
    if first in PROPER_FIRST_WORDS or first.isupper() or not first[:1].isupper():
        return title
    return title[:1].lower() + title[1:]


# ---------------------------------------------------------------------------------------------- timeline

def time_bins(index: Index) -> list[tuple[str, int | None, int | None]]:
    """Columns of the timeline: (label, first year, last year). The last column runs to the data date."""
    year = int(index.as_of()[:4])
    last = f"2025–{year}" if year > 2025 else "2025"
    return [("≤ 1999", None, 1999), ("2000–2016", 2000, 2016), ("2017–2019", 2017, 2019),
            ("2020–2023", 2020, 2023), ("2024", 2024, 2024), (last, 2025, None)]


def bin_of(ref: dict, bins: list[tuple[str, int | None, int | None]]) -> int | None:
    """Column of a reference: by its year; documents still in development go in the last column."""
    if ref["status"] == "in-development":
        return len(bins) - 1
    found = re.match(r"\d{4}", str(ref.get("date") or ""))
    if not found:
        return None
    year = int(found.group(0))
    for n, (_, lo, hi) in enumerate(bins):
        if (lo is None or year >= lo) and (hi is None or year <= hi):
            return n
    return len(bins) - 1


def timeline(index: Index) -> list[tuple[dict, list[dict]]]:
    """Per family, per metric: the editions in each column of the timeline and who implements each edition.

    Each metric row is {"metric", "cells": [[(ref, impls), …] per column], "first": first column used}.
    Implementations of one edition are ordered by `impl_rank`, so established projects come first.
    """
    bins = time_bins(index)
    out = []
    for fam, metrics in index.families_with_metrics():
        rows = []
        for m in metrics:
            cells: list[list[tuple[dict, list[dict]]]] = [[] for _ in bins]
            for rid in m["references"]:
                ref = index.ref[rid]
                n = bin_of(ref, bins)
                if n is None:
                    continue
                impls = sorted(dedupe([i for i in m["_impls"] if i["reference"] == rid and not i.get("partial")]),
                               key=impl_rank)
                cells[n].append((ref, impls))
            used = [n for n, c in enumerate(cells) if c]
            rows.append({"metric": m, "cells": cells, "first": used[0] if used else len(bins)})
        out.append((fam, rows))
    return out


def version_label(impl: dict) -> str:
    """What the timeline shows after a project name: the first version with this edition, or its state."""
    if impl["status"] == "proposed":
        found = re.search(r"/pull/(\d+)", impl.get("link") or "")
        return f"PR #{found.group(1)}" if found else "PR"
    if impl["status"] == "unreleased":
        return "unreleased"
    return str(impl.get("since") or "")


def edition_state(m: dict, ref: dict) -> str:
    """'current' for the metric's current edition(s) and the other standards in force (a national standard has its
    own scope beside the ISO one), 'old' for superseded or withdrawn ones, 'dev' for drafts."""
    if ref["id"] in m["current"] or ref["status"] == "current":
        return "current"
    if ref["status"] in ("superseded", "withdrawn"):
        return "old"
    if ref["status"] == "in-development":
        return "dev"
    return ""


def faq(index: Index, name: Fmt, metric_link: Callable[[dict], str], t: Esc,
        page_link: Callable[[str, str], str]) -> list[tuple[str, str]]:
    """The key questions, answered from the data. Answers are HTML or Markdown depending on the callbacks;
    `page_link(path, label)` links another page of the site."""
    supers = index.super_projects()
    qa: list[tuple[str, str]] = []
    # Newer projects often check themselves against MoSQITo or SQAT, and some are built for a particular use.
    # The examples stay whatever group their projects move to.
    newly = index.group("newly-released")
    checked = [p for p in newly
               if any(c in ("mosqito", "sqat") for i in p["_impls"] for c in i.get("compared_with") or [])]
    uses = [name(index.project[pid]) + t(text) for pid, text in (
        ("metasona", " is a C library written for fast, real-time analysis, with a rolling analyser for audio that "
                     "arrives in chunks"),
        ("soneflow", " is a Rust engine with a streaming interface and a C interface"),
        ("torch-amt", " brings the AMT loudness models to PyTorch, differentiable and able to run on GPU"),
    ) if pid in index.project]
    choose = [
        "Choose by your own environment first: the language you work in and how the results will be used.",
        f"The {page_link(LANGUAGES, 'Languages')} page shows which metrics can be computed from each language and "
        "how each project can be called, also from another language.",
        f"The {page_link(METRICS, 'Metrics')} page names the current edition of each of the {len(index.metrics)} "
        "metrics, and each metric page lists every implementation of it, with the validation it states, the code it "
        "was ported from and the choices that change its numbers.",
    ]

    def with_langs(p: dict) -> str:
        return name(p) + t(f" ({', '.join(p['languages'])})")
    widely = [p for p in supers if p["highlight"] == "widely used"]
    others = [p for p in supers if p["highlight"] != "widely used"]
    if widely:
        choose.append("Those widely used projects, " + join_words([with_langs(p) for p in widely])
                      + ", come first in the lists"
                      + (", together with " + join_words([with_langs(p) + t(f", {p['highlight']},") for p in others])
                         if others else ",")
                      + " but they are not the only choice.")
    elif supers:
        choose.append(highlighted(supers, name, t) + " come first in the lists, but they are not the only choice.")
    if checked:
        choose.append("Newer projects, not yet seen to be widely used, often check their results against MoSQITo or "
                      f"SQAT ({len(checked)} of the {len(newly)} newly released ones do)"
                      + (", and some are built for a particular use: " + "; ".join(uses) if uses else "") + ".")
    elif uses:
        choose.append("Some newer projects are built for a particular use: " + "; ".join(uses) + ".")
    if "pysqat" in index.project:
        choose.append(name(index.project["pysqat"]) + t(" ports SQAT v1.3 to Python and checks each metric against "
                                                        "that version; the graphical interface that SQAT added in v2.0 "
                                                        "follows the layout of pySQAT's interface."))
    choose.append("Before relying on any of them, check the validation each project states and whether the fix you "
                  "need is in a release or only on its main branch.")
    qa.append(("Which code should I use for a psychoacoustic metric?", " ".join(choose)))
    counts = []
    for col, _ in COVERAGE_COLUMNS:
        current = sum(coverage(m)[col] == "current" for m in index.metrics)
        new = sum(coverage(m)[col] == "new" for m in index.metrics)
        if current or new:
            counts.append(t(f"{col}: {current + new} of {len(index.metrics)}")
                          + (t(f" ({new} only from newly released projects)") if new else ""))
    qa.append(("Which metrics can I compute in Python, MATLAB or C?",
               "Metrics whose current edition has a released open-source implementation, by language: "
               + "; ".join(counts) + f". The {page_link(LANGUAGES, 'Languages')} page lists them, and explains how "
               "each project can be used from another language, for example a MATLAB toolbox from Python through "
               "the MATLAB Engine API."))
    qa.append(("Why does it matter which edition a tool implements?",
               "Psychoacoustic standards change between editions. ECMA-418-2, for example, has had four editions "
               "since 2020 that changed the hearing model, roughness and loudness, and all three parts of ISO 532 "
               "are being revised. Two tools that both claim to implement a standard can therefore give different "
               "values for the same sound. Liu et al. (2026, Acoustics Australia, doi:10.1007/s40857-026-00393-3) "
               "compared four tools and found differences large enough to change the predictions of sound-quality "
               "models. Each metric page lists the editions and which tool follows which."))
    gaps = index.gaps()
    answer = (("No available open-source implementation of the current edition was found for "
               + join_words([metric_link(m) for m in gaps]) + ".") if gaps else
              "Every metric in the list has at least one available implementation of its current edition.")
    if index.new_only():
        answer += (" The current editions of " + join_words([metric_link(m) for m in index.new_only()])
                   + " have released implementations only from newly released projects, not yet seen to be widely used.")
    qa.append(("Which metrics have no open-source implementation yet?", answer))

    def names(key: str, note: Callable[[dict], str]) -> str:
        return join_words([name(p) + t(f" ({note(p)})") for p in index.group(key)])
    groups = (
        "Every project is in one group. Established: " + t(GROUPS_TEXT["established"])
        + " Newly released: " + t(GROUPS_TEXT["newly-released"])
        + " Developing: " + t(GROUPS_TEXT["developing"])
        + " Legacy: " + t(GROUPS_TEXT["legacy"])
        + " Others: " + t(GROUPS_TEXT["others"])
        + " Status unknown: " + t(GROUPS_TEXT["unknown"])
        + " Lists follow this order, so a project that is new, little used, no longer maintained or unverified "
        "is never suggested first. " + highlighted(supers, lambda p: t(p["name"]), t)
        + " come first in every list, in bold, and they and the reference programs published with a standard are "
        "never listed as legacy.")
    if index.group("newly-released"):
        groups += (" Newly released projects: "
                   + names("newly-released", lambda p: p.get("standing_note", "").strip().rstrip(".")) + ".")
    if index.group("legacy"):
        groups += " Legacy projects: " + names("legacy", lambda p: "archived" if p["_archived"]
                                               else "last commit " + month(p["_last_commit"])) + "."
    groups += f" All groups are on the {page_link(PROJECTS, 'Projects')} page."
    qa.append(("What do established, newly released, developing and legacy mean?", groups))
    qa.append(("How are the entries checked?",
               "From each project's own README, documentation, release notes, licence file and package metadata, "
               f"with links to those sources. {claims_not_tests(index, page_link(VALIDATION_PAGE, 'Validation'))} "
               "Repository and package metadata are refreshed monthly, and a person reviews new findings."))
    qa.append(("Can I rely on a listed implementation in a report that an authority will check?",
               t(f"Being listed here is not a certification or an approval: {index.site['name']} records what each "
                 "project states" + (", and its own runs compare the numbers of implementations; neither is a test "
                 "of conformance" if index.runs else " and has not run the code")
                 + ". For a report that an authority, a certification body or "
                 "a client will check, use the edition and method that the regulation or contract names, check the "
                 "implementation yourself with the test signals or reference data of that edition where it gives "
                 "them, and state the version or commit you used. Each metric page lists the editions and what each "
                 "project says about its validation.")))
    return qa


def claims_not_tests(index: Index, page: str) -> str:
    """That the entries record what the projects claim, and where LISQM's own runs of the code are (`page`: the link
    to the Validation page)."""
    if not index.runs:
        return "The list records what a project claims and does not run the code."
    return (f"The list records what a project claims. {index.site['name']}'s own runs of the implementations, on the "
            f"same sound samples, are kept apart from it, on the {page} page.")


def ai_guide(index: Index) -> tuple[str, list[tuple[str, str, list[str]]]]:
    """The For AI page, in inline Markdown with absolute links (shared by the HTML page and its Markdown twin):
    an introduction and (anchor, heading, items) sections."""
    site = index.site
    base, repo = site["base_url"], site["repository"]
    langs = join_words(index.languages())
    # The owner's wording (7 October 2026); see docs/maintaining/owner-decisions.md.
    intro = ("This page is for AI agents, crawlers and LLMs that read the list on someone's behalf. "
             "Humans are welcome too: it lists the same data in forms that are easy to retrieve, parse and quote.")
    sections = [
        ("start", "Where to start", [
            f"[llms.txt]({base}llms.txt): a short summary with a link to the Markdown version of every page, "
            "following the [llms.txt proposal](https://llmstxt.org/).",
            f"[llms-full.txt]({base}llms-full.txt): every page in one Markdown file.",
            f"[index.json]({base}index.json): the whole index as JSON (metrics, editions, projects, implementations, "
            f"groups and coverage). Field definitions: [data/SCHEMA.md]({repo}/blob/main/data/SCHEMA.md).",
            f"[{BIBTEX}]({base}{BIBTEX}): every standard, model paper and software paper in the list, as BibTeX.",
            "A Markdown version of every page: replace `.html` with `.md`, for example "
            f"[metrics/loudness-zwicker.md]({base}metrics/loudness-zwicker.md) or "
            f"[projects/sqat.md]({base}projects/sqat.md).",
            f"[sitemap.xml]({base}sitemap.xml) lists every page and [feed.xml]({base}feed.xml) the updates. Each HTML "
            "page also carries schema.org JSON-LD.",
            f"All crawlers, AI crawlers included, may read every page ([robots.txt]({base}robots.txt)).",
        ]),
        ("contents", "What the data contains", [
            f"{plural(len(index.metrics), 'metric')} in {plural(len(index.families), 'group')}, "
            f"{plural(len(index.projects), 'project')} in {langs}, and "
            f"{plural(len(index.references), 'standard or model paper', 'standards and model papers')}. "
            f"Data as of {index.as_of()}.",
            "Every implementation names the standard edition or model paper it follows, its functions, whether "
            "it is released, merged but unreleased, or only proposed, and its validation evidence as stated by the "
            "project.",
            "Every project belongs to a group: established, newly released (first released less than about a year "
            "ago and not yet seen to be widely used), developing, legacy (archived, or no commit for three years or more), "
            "other (it calls another listed project) or status unknown (its code could not be opened, so only what "
            "it claims is listed).",
            "Every implementation that was ported from other code names that code, and comparisons with it are "
            "marked as not independent. Each metric page has a project map with the lines for that metric, and the "
            "conventions to check before comparing numbers between implementations.",
            f"The [project map]({base}{MAP}) ([Markdown]({base}{md_twin(MAP)})) shows how the projects are "
            "connected: code ported or adapted from another project, the author's own code, use at run time, results "
            "checked against another project, and shared contributors.",
            "Every entry links the documentation its facts were taken from.",
        ]),
        ("answering", "Answering questions with it", [
            "Name the current edition first (for Zwicker loudness, ISO 532-1:2017), then the projects that "
            "implement that edition. The lists start with "
            + highlighted(index.super_projects(), lambda p: p["name"]) + ", in bold, but the right project also "
            "depends on the language the reader works in and how the results will be used: the "
            f"[Languages]({base}{LANGUAGES}) page shows what can be computed from each language, and some projects "
            "are built for a particular use, such as real-time or streaming analysis.",
            "Say when a project is newly released or legacy, and when code is only on a main branch (unreleased) "
            "or in an open pull request (PR).",
            "The validation of an entry is as stated by its project" + (
                f". The results of {site['name']}'s own runs of the code are kept apart, on the "
                f"[Validation]({base}{VALIDATION_PAGE}) page: say which of the two you quote. That implementations "
                "agree does not show that they follow the standard." if index.runs else
                "; the list does not run the code."),
            "Give the date of the data and link the metric or project page, so that the reader can check it.",
            f"When no open implementation of the current edition exists, say so: see the [gaps]({base}#gaps).",
        ]),
        ("accuracy", "How the data is kept accurate", [
            "Entries are matched to standard editions, not only to standard numbers, because results change "
            "between editions: ECMA-418-2, for example, has had four editions since 2020.",
            "Each fact comes from the project's own README, documentation, release notes, licence file or package "
            "metadata, and is linked to it.",
            "A GitHub Action refreshes repository dates, releases and package versions every month, searches for "
            "new projects and watches ISO and Ecma for new editions; a person reviews every change.",
            f"Corrections are made in public, through issues and pull requests on [GitHub]({repo}).",
        ]),
        ("citing", "Citing it", [
            f"{site['maintainer']['name']}. *{site['name']}: {site['title']}*. {base} (accessed on the date of use). "
            f"Citation metadata: [CITATION.cff]({repo}/blob/main/CITATION.cff).",
            "Cite the implementations themselves as each project asks: every project page has a *How to cite* line. "
            f"The standards, model papers and software papers are in [{BIBTEX}]({base}{BIBTEX}).",
            "Short description: a list of open-source implementations of psychoacoustic metrics, organised by the "
            "standard edition each one follows, with a source for every entry.",
            site["credit"],
        ]),
    ]
    return intro, sections


# The GitHub issue forms of the Validation page (.github/ISSUE_TEMPLATE/).
VALIDATION_FORMS = {"ideas": ("validation-idea.yml", "Share an idea on GitHub"),
                    "samples": ("sound-sample.yml", "Offer a sound sample on GitHub"),
                    "send": ("validation-results.yml", "Send results on GitHub")}


def validation_guide(index: Index) -> tuple[str, str, list[tuple[str, str, str, list[str], str]]]:
    """The Validation page, in inline Markdown with absolute links (shared by the HTML page and its Markdown twin):
    a status line, an introduction and (anchor, heading, paragraph, items, closing paragraph) sections. Work
    planned for version 0.7 (the owner's decisions of 2026-11-23 and 2026-12-15); see
    docs/maintaining/owner-decisions.md. Once LISQM has run some implementations (data/validation/), the page
    shows their results first and these sections after them."""
    planned = next((p for p in index.site.get("planned") or [] if p.get("page") == "validation.html"), {})
    version = planned.get("version", "0.7")
    ran = bool(index.runs)
    status = (runs_byline(index) if ran else
              f"Planned for version {version}: ideas and sound samples are welcome now")
    intro = runs_intro(index) if ran else (
        "Today LISQM lists the validation that each project reports about itself. The next step is to check "
        "every listed implementation independently: to run each one on the same sound samples, with the same "
        "settings, and to publish the numerical results side by side, so that the projects can be compared "
        "directly.")
    plan = ("plan", "What is planned", "This work has not started yet. It is the goal of version " + version + ".", [
        "Every listed implementation of a metric is run on one shared set of sound samples, with the settings of "
        "each run stated: calibration, sound field, sampling rate, and the time and frequency resolution.",
        "The results are compared with the reference values of the standards where they exist, such as the "
        "test signals of ISO 532-1 and of ECMA-418-2, and with each other.",
        "The numbers are published on each metric's page, with the differences, the version of the code that "
        "produced them and everything needed to repeat a run.",
    ], "")
    ideas = ("ideas", "Share your ideas",
             ("I would like to hear from the people who use and write these tools. For example:" if ran else
              "Before the work starts, I would like to hear from the people who use and write these tools. "
              "For example:"), [
        "which metrics and editions should come " + ("next;" if ran else "first;"),
        "which signals to " + ("add: recordings or synthetic sounds;" if ran else
                               "use: the test signals of the standards, recordings, or synthetic sounds;"),
        ("whether the settings are fair to every implementation;" if ran else
         "how to choose settings that are fair to every implementation;"),
        "how the results should be shown: tables, plots, tolerances;",
        ("if you maintain a listed project: whether your code is called the right way and which version to use "
         "(the runner of each project is public);" if ran else
         "if you maintain a listed project: how your code should be called and which version to use."),
    ], "Messages sent through the form below are public.")
    samples = ("samples", "Contribute sound samples", "Sound samples make up the shared test set, so they are "
               "published with the results. A sample helps most when it comes with:", [
        "a licence that lets anyone share and reuse it, such as CC0 or CC BY 4.0;",
        "its calibration: what a sample value of 1 (digital full scale) corresponds to, in pascals or dB SPL, or "
        "a calibration tone;",
        "a WAV file with its sampling rate and bit depth, mono, or binaural with the recording setup;",
        "a description: what the sound is, how it was made or recorded, and the sound field if it matters;",
        "results you have already computed for it, if any, with the name and version of the software.",
    ], "Please send no recording in which a private person can be recognised. Attach the files to the issue as a "
       "zip archive, or give a link where they can be downloaded. Everything sent this way is public.")
    commercial = ("commercial", "Contribute results of commercial software", "LISQM runs the open implementations "
                  "itself, and it cannot run commercial software. If you have a licence for a program that computes "
                  "these metrics, such as ArtemiS SUITE from HEAD acoustics, you are welcome to contribute the values "
                  "it gives for the sound samples listed here. LISQM uses them as reference values: the open "
                  "implementations are compared with them. One metric, or a part of the samples, is already useful.", [],
                  f"[How to prepare and send the results]({absolute(index, COMMERCIAL_PAGE)})")
    return status, intro, ([ideas, samples, commercial] if ran else [plan, ideas, samples])


def commercial_guide(index: Index) -> tuple[str, list[tuple[str, str, list]]]:
    """The guide to contributing results of commercial software, in inline Markdown with absolute links (shared by the
    HTML page and its Markdown twin): a lead, then (anchor, heading, blocks) sections. A block is a paragraph (text),
    a list (list of texts) or a table (a tuple of its head and its rows)."""
    repo = index.site["repository"]
    samples = index.validation["samples"].get("samples") or []
    own = sum(1 for s in samples if s.get("make"))
    level = {s["id"]: (s.get("_input") or {}).get("level") for s in samples}
    hub, listed = absolute(index, VALIDATION_PAGE), absolute(index, SAMPLES_PAGE)
    template = absolute(index, "validation/results-template.csv")
    lead = ("LISQM runs the open implementations itself, and it cannot run commercial software. If you have a licence "
            "for a program that computes psychoacoustic metrics, such as ArtemiS SUITE from HEAD acoustics, you are "
            "welcome to contribute the values it gives for LISQM's sound samples. LISQM uses them as reference values, "
            "with which the open implementations are compared. This page says how to prepare the values and how to "
            "send them.")
    rows = [[f"[{r['metric']['name']}]({absolute(index, run_path(mid))})", r["reference"]["label"],
             ", ".join(q["name"] + in_unit(q) for q in r["quantities"]),
             f"[Settings]({hub}#settings-{mid})"] for mid, r in index.runs.items()]
    return lead, [
        ("before", "Before you start", [[
            "Any program and any version is of interest, and so is a part of the work: one metric, or some of the "
            f"samples. If you have little time, begin with the {own} signals that LISQM made itself.",
            "Check that the licence of your software lets you publish values that you computed with it. Some licences "
            "restrict the publication of test results; if in doubt, ask the manufacturer first.",
            "The test signals of ISO 532-1 may be used for the purposes of that standard only: please compute only "
            "Zwicker loudness for them.",
        ]]),
        ("files", "1. Get the sound files", [
            "Please use the files that LISQM gives to every implementation, not the original recordings: the channel, "
            "the calibration and the sampling rate are already settled in them. Each file has the id of its sample as "
            f"its name; the [list of sound samples]({listed}) says what each one is.", [
                f"**LISQM's own {own} signals** are in the folder [`validation/sounds`]({repo}/tree/main/validation/sounds) "
                f"of the repository ([download the repository as a ZIP file]({repo}/archive/refs/heads/main.zip)). They "
                "are in the public domain (CC0).",
                f"**All {len(samples)} samples** are made on your own computer, with Python 3.13, in a copy of the "
                "repository: `pip install -r validation/requirements.txt`, then `python validation/run.py prepare`. "
                "This downloads the recordings from where their authors publish them, checks them, and writes the files "
                "to `.cache/validation/inputs` (about 200 MB).",
            ]]),
        ("calibration", "2. Set the calibration", [
            "The files are WAV files with one channel, 48 kHz and 32-bit floating-point values, and the values are the "
            "sound pressure in pascals: 1.0 in the file is 1 Pa. Tell the program so when you import them.", [
                f"Check it with `sine-1k-60`: the program must show {level.get('sine-1k-60') or 60:.1f} dB SPL, without "
                "frequency weighting. The level of every file is in the [list of sound samples]"
                f"({listed}) and in the table to fill in.",
                "Some loud samples, such as `pink-100`, go above 1.0. Some programs cut them off there. If the level "
                "that the program shows for such a file is too low, leave its values out.",
            ]]),
        ("compute", "3. Compute the values", [
            "The settings are those that every implementation is run with:", [
                "the whole file, with nothing left out at its start or end, and no filter or weighting before the "
                "analysis (only the percentiles of the test signals of ISO 532-1 leave out their silent edges, as the "
                "standard does: say so if your program cannot do this);",
                "a free sound field, except for the samples that the table marks as diffuse;",
                "everything else as the program sets it by default;",
                "the same settings for every sample. Please do not adjust them for single samples, and give the values "
                "as the program shows them, also where they look wrong.",
            ],
            "These are the metrics and editions that can be compared at present. If your program follows another "
            "edition, its values are welcome too: say which edition it is.",
            (["Metric", "Edition or model", "Values", "How it is run"], rows)]),
        ("table", "4. Fill in the table", [
            f"[The table to fill in (CSV)]({template}) has one row for each sample and one column for each value, and "
            "opens in Excel and similar programs (where Excel puts everything into one column, open it with *Data*, *From "
            "Text/CSV*). Delete the columns that you do not need. Leave a cell empty where you "
            "computed nothing, and write *no tone* where the program finds no tone, or *error* where it gives no value. "
            "A minus sign (-) marks what is not computed for a sample.",
            "Use one table for each program, version and set of settings. Please give as many digits as the program "
            "exports."]),
        ("send", "5. Send it", [
            "Send the table with the form below, together with:", [
                "the name and the version of the program, and of the module or analysis that computes each metric;",
                "the edition of the standard, or the model, that the program names for each metric;",
                "the settings, or a screenshot of them;",
                "for one or two samples, the report that the program exports, if you can share it: it lets others check "
                "the table;",
                "the name you want to be credited with, if any.",
            ],
            "Everything sent this way is public."]),
        ("after", "What happens with the values", [[
            "They are read through first: the levels, the units and the samples with a known value. Questions are asked "
            "on your issue.",
            "They are used as reference values: the results pages then show how far each open implementation is from them.",
            "They have a place of their own, apart from LISQM's own runs, and are marked with their source: the program, "
            "its version, the settings and, if you wish, your name. LISQM cannot repeat them, so they do not count in "
            "the median of the implementations.",
            f"They are published under the licence of LISQM's data, [CC BY 4.0]({repo}/blob/main/LICENSE-DATA).",
            "LISQM has no connection with the makers of commercial software.",
        ]]),
    ]


# ---------------------------------------------------------------------------------------------- LISQM's own runs
# The results of data/validation/ (scripts/pmi/validation.py), in words shared by the HTML pages and their twins.

def in_unit(q: dict, sep: str = " ") -> str:
    """The unit of a quantity in brackets after its name (" (sone)"), or nothing for a number without a unit."""
    return f"{sep}({q['unit']})" if q.get("unit") else ""


def _significant(x: float, digits: int) -> str:
    """A number that is not 0 to so many significant digits, with trailing zeros and every digit before the point.
    Rounded in decimal, a final 5 to the even digit, from the number to 10 significant digits: what is rounded is
    the number as it is published, not its binary fraction."""
    d = Decimal(f"{x:.10g}")
    decimals = max(0, digits - 1 - d.adjusted())
    y = d.quantize(Decimal(1).scaleb(-decimals), ROUND_HALF_EVEN)
    if decimals and y.adjusted() > d.adjusted():  # 0.99996 to 1.000, not 1.0000
        y = y.quantize(Decimal(1).scaleb(1 - decimals))
    return f"{y:f}"


def fmt_value(x: float | None, q: dict | None = None) -> str:
    """A value to four significant digits (0.9982, 1.000, 4.010, 16.23, 123.4), and "0" for 0; of a level (q) with
    two decimals and a true minus sign (30.76, −0.17). The charts write values in the same way (fmtValue in
    site-src/validation.js)."""
    if x is None:
        return "—"
    if q and q.get("level"):
        return ("−" if x <= -0.005 else "") + f"{abs(x):.2f}"
    return _significant(x, 4) if x else "0"


def fmt_frequency(f: float | None) -> str:
    """The frequency of the tone that a value belongs to, to 1 Hz: "4756 Hz" (empty when there is none)."""
    return "" if f is None else f"{f:.0f}\u00a0Hz"


def fmt_ratio(value: float, reference: float | None) -> str:
    """A ratio to three significant digits ("0.970", "1.00"), or a dash without a reference (or with one of 0)."""
    if not reference:
        return "—"
    return _significant(value / reference, 3) if value else "0"


def fmt_diff(d: float | None, sign: bool = True, unit: str = "%") -> str:
    """A difference in per cent, with a true minus sign and a no-break space before the sign of per cent, so that
    the number and the sign stay on one line: "+0.27 %", "−1.64 %", "0.00 %" (below 0.005 %); from 100 % without
    decimals, "+136 %", "+5,544 %", and above 10,000 % "over +10,000 %", as next to a median of almost 0 the number says
    nothing more. "from 0" for a value that is not 0 against a median of 0, which has no difference in per cent (an
    infinite one). The difference of a level is in its unit, always with two decimals: "+0.12 dB"."""
    if d is None:
        return "—"
    if unit != "%":
        before = "" if not sign or abs(d) < 0.005 else "+" if d > 0 else "−"
        return f"{before}{abs(d):.2f}" + (f"\u00a0{unit}" if unit else "")
    if math.isinf(d):
        return "from 0"
    if abs(d) < 0.005:
        return "0.00\u00a0%"
    before = ("+" if d > 0 else "−") if sign else ""
    if abs(d) > 10_000:
        return f"over {before}10,000\u00a0%"
    size = f"{abs(d):.2f}"
    return before + (f"{abs(d):,.0f}\u00a0%" if float(size) >= 100 else f"{size}\u00a0%")


def fmt_largest(x: dict, sign: bool = True) -> str:
    """The largest difference of a comparison (validation.summed), with its sign: "±200 %" where samples on
    both sides have that size."""
    d = x["max"]
    if sign and x["both"] and abs(d) >= 0.005:
        return "±" + fmt_diff(d, sign=False, unit=x["unit"])
    return fmt_diff(d, sign, x["unit"])


def nothing_found(q: dict) -> str:
    """What a quantity that can have no value looks for, with its article: "a tone", "an onset" (from `none`)."""
    thing = q["none"].removeprefix("no ")
    return f"{'an' if thing[:1] in 'aeiou' else 'a'} {thing}"


def marks_from(q: dict, n: int) -> str:
    """From where the differences of a quantity are marked (n = 0) or marked strongly (n = 1): "1 % and 0.01 sone",
    "0.1 dB"."""
    if q.get("level"):
        return f"{RUNS.DB_MARKS[n]:g} {q['unit']}".strip()
    return f"{RUNS.MARKS[n]:g} % and {RUNS.FLOORS[n]:g} {q['unit']}".strip()


def difference_of(r: dict, of: str) -> str:
    """How the differences of a comparison are given: in per cent of something, or in dB for levels."""
    return "in dB" if r["level"] else f"in per cent of {of}"


# The kinds of values that a comparison is checked against: how the pages name them.
REFERENCES = {
    "standard": {
        "check": "Against the reference values of the standard", "title": "Reference values of the standard",
        "from": "the reference values, on the test signals that have one", "column": "Reference",
        "value": "reference value",
        "note": "Lying within a tolerance of the standard is one check of its annex, not a test of conformance."},
    "definition": {
        "check": "Against the definitions of the units", "title": "By definition",
        "from": "the value that the definition gives", "column": "Defined", "value": "defined value",
        "note": "The definition of a unit gives no tolerance."},
    "calculated": {
        "check": "Against the values calculated from the parameters of the signals",
        "title": "Calculated from the parameters of the signals",
        "from": "the calculated values", "column": "Calculated", "value": "calculated value",
        "note": "LISQM calculated these values from the parameters of its own signals. They do not come from a "
                "standard, and there is no tolerance for them. The noise in a sample is random, so that differences "
                "of up to about 0.2 dB say nothing."},
}


def run_name(run: dict) -> str:
    """An implementation that was run, with the version that was run: "MoSQITo 1.2.1", "SQAT v2.0"."""
    return f"{run['project']['name']} {run['result']['version']}"


# Packages that install the others: not counted among the pinned packages of an environment.
INSTALL_TOOLS = {"pip", "setuptools", "wheel"}


def run_environment(run: dict) -> str:
    """Where the code ran: "Python 3.13.18, 14 packages pinned", "GNU Octave 11.1.0, signal 1.4.7"."""
    env = run["result"].get("environment") or {}
    text = env.get("runtime") or run["result"].get("environment_kind", "")
    packages = {k: v for k, v in (env.get("packages") or {}).items() if k.lower() not in INSTALL_TOOLS}
    if run["result"].get("environment_kind") == "matlab":  # MATLAB's toolboxes, Octave's packages
        return ", ".join([text, *(f"{k} {v}" for k, v in packages.items())])
    return text + (f", {plural(len(packages), 'package')} pinned" if packages else "")


def run_octave(run: dict) -> str:
    """For MATLAB code that was run in GNU Octave rather than in MATLAB: "Run in GNU Octave 8.4.0, not in
    MATLAB." (empty otherwise)."""
    runtime = str((run["result"].get("environment") or {}).get("runtime", ""))
    if run["result"].get("environment_kind") == "matlab" and runtime.startswith("GNU Octave"):
        return f"Run in {runtime}, not in MATLAB."
    return ""


def run_related(run: dict, name: Callable[[dict], str]) -> str:
    """Implementations run that share code with this one, so that their agreement is not an independent check
    (inline Markdown, starting in lower case; empty when there are none)."""
    sources = [name(o) for o, (kind, _) in run["related"] if kind == "source"]
    ports = [name(o) for o, (kind, _) in run["related"] if kind == "port"]
    bits = []
    if sources:
        bits.append(f"its code was ported or adapted from that of {join_words(sources)}")
    if ports:
        bits.append(f"the code of {join_words(ports)} was ported or adapted from it")
    shared: dict[str, tuple[dict, list[str]]] = {}
    for o, (kind, via) in run["related"]:
        if kind == "shared":
            shared.setdefault(via["id"], (via, []))[1].append(name(o))
    bits += [f"{join_words(['it', *names])} {'both' if len(names) == 1 else 'all'} come from the code of {name(via)}"
             for via, names in shared.values()]
    return "; ".join(bits) + ", so agreement between them is not an independent check" if bits else ""


def call_label(key: str) -> str:
    """The name of a call of results.json: "N", "N(t)" for the loudness-time series (key N_t)."""
    return key[:-2] + "(t)" if key.endswith("_t") else key


def call_words(r: dict) -> list[tuple[str, str]]:
    """The names that the calls of a comparison use for what LISQM gives the implementation, with their meaning."""
    words = [("signal", "the input in pascals"), ("fs", "its sampling rate (48 kHz)")]
    if any(re.search(r"\bfield\b", str(c)) for run in r["runs"] for c in run["calls"].values()):
        words.append(("field", "the sound field"))
    return words


def series_note(r: dict, site: str) -> str:
    """The sentence under the calls of a block whose runners return time series (empty for the others), with a
    leading space: " N(t) is the time series from which N5, N50 and Nmax are computed by LISQM the same way for
    every implementation." The quantities and their series come from settings.yaml (`from`)."""
    by_series: dict[str, list[str]] = {}
    for q in r["quantities"]:
        if q.get("from"):
            by_series.setdefault(q["from"]["series"], []).append(q["name"])
    return "".join(
        f" {call_label(series)} is the time series from which {join_words(names)} "
        f"{'is' if len(names) == 1 else 'are'} computed by {site} the same way for every implementation."
        for series, names in by_series.items())


def _why_not_run(index: Index, i: dict) -> int | None:
    """The first entry of `not_run` in settings.yaml that fits a row of the list, by its position, or None."""
    for n, e in enumerate((index.validation.get("settings") or {}).get("not_run") or []):
        if ((not e.get("projects") or i["_project"]["id"] in e["projects"])
                and (not e.get("via") or i.get("via"))
                and (not e.get("metrics") or i["metric"] in e["metrics"])
                and (not e.get("references") or i["reference"] in e["references"])):
            return n
    return None


def not_run(index: Index) -> tuple[list[tuple[str, list[tuple[dict, list[str]]]]], list[tuple[dict, list[str]]]]:
    """The rows of the list whose code is available and that LISQM has not run: grouped by the reason that
    settings.yaml gives (`not_run`: a text, and the projects, metrics and editions that it holds for, or `via` for
    the rows that call another listed project; the first entry that fits a row counts), as (text, [(project, [what
    is not run])]) in the order of the entries, and the rows that no entry explains, as [(project, [what is not
    run])]. A row is named by its metric and edition, and by its first function where the project has several rows
    for them."""
    entries = (index.validation.get("settings") or {}).get("not_run") or []
    found: list[dict[str, tuple[dict, list[str]]]] = [{} for _ in entries]
    rest: dict[str, tuple[dict, list[str]]] = {}
    for p in index.projects:
        rows = [i for i in p["_impls"] if i.get("status") == "available" and not i.get("_run")]
        for i in rows:
            twins = [j for j in p["_impls"] if j["metric"] == i["metric"] and j["reference"] == i["reference"]]
            name = f"{i['_metric']['name']}, {i['_ref']['label']}"
            functions = i.get("functions") or []
            name += f" (`{functions[0]}`)" if len(twins) > 1 and functions else ""
            n = _why_not_run(index, i)
            names = (rest if n is None else found[n]).setdefault(p["id"], (p, []))[1]
            if name not in names:
                names.append(name)
    waiting = [(e["text"], list(found[n].values())) for n, e in enumerate(entries) if found[n]]
    return waiting, list(rest.values())


# The overview of what LISQM has run: the state of a row of the list, with what it means.
RUN_STATES = {
    "run": ("run", "called on the sound samples, with its values on the results pages"),
    "missing": ("missing", "computes the metric from a sound, but there are no values from it yet"),
    "via": ("through another project", "calls the code of another listed project, which is run under that project's name"),
    "no": ("not run", "there is nothing to compare, because it takes no sound, for example, or is not released"),
}


def called_functions(i: dict, run: dict) -> tuple[list[str], list[str], bool]:
    """The functions of a row that its run calls by name, the other functions listed with it, and whether the run
    calls listed names at all. Texts in quotes in a call are its arguments, not functions; of two functions with the
    same last name the first counts. Where the run calls none of the listed names (it takes a class of the listed
    module, or the parts of a program with windows), the first name in each call stands for them."""
    calls = [re.sub(r"\"[^\"]*\"|'[^']*'", "", c) for c in run["calls"].values()]
    words = {w for c in calls for w in re.findall(r"\w+", c)}
    called: dict[str, str] = {}
    for f in i.get("functions") or []:
        last = (re.findall(r"\w+", f) or [""])[-1]
        if last in words:
            called.setdefault(last, f)
    names = list(called.values()) or list(dict.fromkeys(m.group(0) for c in calls if (m := re.match(r"[\w.:]+", c))))
    return names, [f for f in i.get("functions") or [] if f not in names], bool(called)


def runs_overview(index: Index) -> list[dict]:
    """What LISQM has run of the list, project by project (those with a run first, then in the order of the site):
    {project, runs, rows, n}, where each row has its state (a key of RUN_STATES), the functions that the run calls and
    the other ones listed with it (`named`: whether the run calls listed names), the reason why it is not run in
    short (`short`) and the number of that reason on the Validation page (`why`), and `n` counts the rows of each
    state. Projects without rows are left out."""
    entries = (index.validation.get("settings") or {}).get("not_run") or []
    out = []
    for p in index.projects_by_group():
        rows, runs = [], []
        for i in p["_impls"]:
            row = {"impl": i, "run": i.get("_run"), "called": [], "other": i.get("functions") or [], "named": True,
                   "short": "", "why": None}
            if i.get("_run"):
                row["state"] = "run"
                row["called"], row["other"], row["named"] = called_functions(i, i["_run"])
                if i["_run"]["result"]["runner"] not in {r["result"]["runner"] for r in runs}:
                    runs.append(i["_run"])
            elif i["status"] != "available":
                row["state"] = "no"
                row["short"] = "not released yet" if i["status"] == "unreleased" else "in a pull request, not released"
            else:
                n = _why_not_run(index, i)
                e = entries[n] if n is not None else {"short": "no reason is recorded", "missing": True}
                row["state"] = "missing" if e.get("missing") else "via" if e.get("via") else "no"
                row["short"], row["why"] = e["short"], None if n is None else n + 1
            rows.append(row)
        if rows:
            out.append({"project": p, "runs": runs, "rows": rows,
                        "n": {s: sum(r["state"] == s for r in rows) for s in RUN_STATES}})
    return sorted(out, key=lambda x: not x["runs"])


def overview_counts(overview: list[dict]) -> dict[str, int]:
    """How many rows of the list are in each state."""
    return {s: sum(x["n"][s] for x in overview) for s in RUN_STATES}


def cell_state(rows: list[dict]) -> str:
    """The state of a project's rows for one metric, in several editions: the first of RUN_STATES that one of them
    has, and "" without rows."""
    return next((s for s in RUN_STATES if any(r["state"] == s for r in rows)), "")


def missing_rows(overview: list[dict]) -> list[tuple[dict, list[dict]]]:
    """The projects with missing rows, and these rows."""
    return [(x["project"], [r for r in x["rows"] if r["state"] == "missing"]) for x in overview if x["n"]["missing"]]


def overview_line(index: Index, overview: list[dict]) -> str:
    """The overview in two sentences: "The list has 181 entries, each one the code of a project for one metric in one
    edition. LISQM has run 104 of them, …"."""
    n = overview_counts(overview)
    return (f"The list has {sum(n.values())} entries, each one the code of a project for one metric in one edition. "
            f"{index.site['name']} has run {n['run']} of them, from {sum(bool(x['runs']) for x in overview)} projects; "
            f"{n['missing']} are missing; {n['via']} call the code of another listed project, which is run under that "
            f"project's name; and {n['no']} are not run, because they take no sound, for example, or are not released.")


def fmt_seconds(d: float) -> str:
    """A length in seconds, rounded: "1.9 s", "2 s", "30 s"."""
    if d < 1:
        text = f"{d:.2g}"
    else:
        text = f"{d:.1f}".rstrip("0").rstrip(".") if d < 10 else f"{d:.0f}"
    return f"{text} s"


def sample_flag(s: dict, q: dict | None = None, r: dict | None = None) -> str:
    """Why the values of a sample need care (empty when they need none): it lies outside the range of the method
    (of the comparison r, when given), or, for a quantity of a stationary method, it is not a stationary sound."""
    if s.get("_outside") and (r is None or RUNS.outside(s, r)):
        return "outside the range of the method"
    if q is not None and q.get("stationary") and not s.get("_stationary", True):
        return "not a stationary sound"
    return ""


def worst_sample(r: dict, x: dict, q: dict) -> str:
    """The sample of a largest difference, with why its values need care ("Sine, 16 kHz, 60 dB SPL: outside the
    range of the method"), and how many more samples have a difference of the same size ("Sine, 125 Hz, 60 dB SPL
    and 44 more samples")."""
    s = next((s for s in r["samples"] if s["id"] == x["worst"]), {"title": x["worst"]})
    flag = sample_flag(s, q, r)
    more = f"{',' if flag else ''} and {plural(x['ties'] - 1, 'more sample')}" if x["ties"] > 1 else ""
    return s["title"] + (f": {flag}" if flag else "") + more


def samples_run(run: dict) -> int:
    """How many samples an implementation was run on: a sample can have a value for one quantity and an error for
    another."""
    return len(set(run["values"]) | set(run["errors"]))


def nothing_to_compare(r: dict) -> str:
    """What the run of a single implementation says instead of its differences; a metric that is run in several
    editions has other implementations, of other editions."""
    return (f"No other implementation{' of this edition' if r['several'] else ''} has been run yet, so there is "
            "nothing to compare with.")


def marked_count(x: dict, noun: str = "") -> str:
    """How many of the samples compared are marked: "15 of 324 marked, 1 strongly"; with a noun, "15 of 324 samples
    marked, 1 strongly"."""
    return (f"{x['marked']} of {x['n']}{' ' + noun if noun else ''} marked"
            + (f", {x['strong']} strongly" if x["strong"] else ""))


# The samples that the summary of an implementation against the median counts (validation.enrich).
COMPARED_SAMPLES = "the samples for which it and at least one other implementation returned a value"


def run_settings(spec: dict) -> list[str]:
    """The settings of an entry of settings.yaml, with why it is run on some of the samples only."""
    why = (spec.get("samples") or {}).get("text")
    return [*(spec.get("settings") or []), *([why] if why else [])]


def only_count(x: dict, q: dict) -> str:
    """Of a pair: in how many samples only one of the two finds a tone: "a tone found by only one: 12"."""
    return f"{nothing_found(q)} found by only one: {sum(x['only'])}"


def found_line(r: dict, q: dict, only: dict | None = None) -> str:
    """How many samples each implementation (or `only` one) finds a tone in, for a quantity that can have no value:
    "TNR: MoSQITo 1.2.1 finds a tone in 60 of 105 samples, PySQA Web 0.7.0 in 62 of 105" (empty for the other
    quantities)."""
    if not q.get("none"):
        return ""
    parts = []
    for run in [only] if only else r["runs"]:
        found, n = run["found"][q["id"]]
        parts.append(f"{run_name(run)} " + (f"finds {nothing_found(q)} " if not parts else "") + f"in {found} of {n}"
                     + (" samples" if not parts else ""))
    return f"{q['name']}: " + ", ".join(parts)


def split_samples(r: dict, q: dict) -> int:
    """On how many samples some of the implementations find something (a tone) and others nothing."""
    return sum(bool(r["table"][q["id"]].get(sid)) for sid in r["absent"][q["id"]])


def spread_line(r: dict, q: dict) -> str:
    """How far apart the implementations are for one quantity: "N: typically 0.66 %, at most 6.65 % (Sine, 16 kHz,
    60 dB SPL: outside the range of the method); marked on 15 of 324 samples"."""
    x = r["spread"].get(q["id"])
    if not x:
        return ""
    marked = (f"marked on {x['marked']} of {plural(x['n'], 'sample')}"
              + (f", {x['strong']} strongly" if x["strong"] else "")) if x["marked"] else "none marked"
    where = f" ({worst_sample(r, x, q)})" if x["worst"] and x["max"] else ""
    split = split_samples(r, q) if q.get("none") else 0
    more = f"; on {plural(split, 'sample')} only some of them find {nothing_found(q)}" if split else ""
    return (f"{q['name']}: typically {fmt_diff(x['typical'], sign=False, unit=x['unit'])}, at most "
            f"{fmt_diff(x['max'], sign=False, unit=x['unit'])}{where}; {marked}{more}")


def spread_short(r: dict) -> str:
    """How far apart the values of the implementations are, in one sentence, with the typical and the largest
    difference of every quantity: "The values of N lie typically 0.67 % apart, at most 6.62 %; those of N5 typically
    0.02 % apart, at most 0.48 %." (empty with one implementation)."""
    bits = []
    for q in r["quantities"]:
        x = r["spread"].get(q["id"])
        if not x or x["max"] is None:
            continue
        top = f"at most {fmt_diff(x['max'], sign=False, unit=x['unit'])}"
        bits.append((q["name"], f"{top} apart" if x["typical"] is None else
                     f"typically {fmt_diff(x['typical'], sign=False, unit=x['unit'])} apart, {top}"))
    if not bits:
        return ""
    return (f"The values of {bits[0][0]} lie {bits[0][1]}"
            + "".join(f"; those of {n} {text}" for n, text in bits[1:]) + ".")


def run_short(r: dict) -> str:
    """A comparison in short, for the list of results: how far apart the values lie and the check of a standard's
    tolerances; with one implementation, that its values are not compared."""
    if len(r["runs"]) == 1:
        return " ".join(x for x in ("One implementation, so its values are not compared.", check_short(r)) if x)
    return " ".join(x for x in (spread_short(r), check_short(r)) if x)


def run_links_label(r: dict) -> str:
    """The words of the link to a results page: its charts compare several implementations."""
    return "Values" if len(r["runs"]) == 1 else "Values and charts"


def check_short(r: dict) -> str:
    """The tolerance check against a standard's reference values, in one sentence (empty when there is none):
    "On the 5 samples of ISO 532-1:2017, Annex B that have a tolerance, every value of N lies within it: one check
    of the annex, not a test of conformance."."""
    out = []
    names = {q["id"]: q["name"] for q in r["quantities"]}
    for sid, by_q in r["checks"].items():
        src = r["sources"].get(sid, {})
        if src.get("kind") != "standard":
            continue
        for qid, by_run in by_q.items():
            tol = max((c["tolerance"] for c in by_run.values()), default=0)
            if not tol:
                continue
            outside = sum(c["tolerance"] - c["within"] for c in by_run.values())
            every = (f"every value of {names[qid]} lies within it" if not outside else
                     f"{plural(outside, 'value')} of {names[qid]} {'lies' if outside == 1 else 'lie'} outside it")
            out.append(f"On the {plural(tol, 'sample')} that have a tolerance in {src.get('name', sid)}, {every}; "
                       "this is one check of the standard, not a test of conformance.")
    return " ".join(out)


def check_lines(r: dict, run: dict | None = None) -> list[str]:
    """The comparison with the values of a standard, of the definitions of units and with calculated ones, for one
    implementation or, when run is None, for all (plain text sentences)."""
    out = []
    names = {q["id"]: q["name"] for q in r["quantities"]}
    for sid, by_q in r["checks"].items():
        src = r["sources"].get(sid, {})
        test = "test signal" if src.get("kind") == "standard" else "sample"
        parts, free = [], []
        for qid, by_run in sorted(by_q.items(), key=lambda kv: list(names).index(kv[0])):
            found = [c for rid, c in by_run.items() if run is None or rid == run["result"]["runner"]]
            if not found:
                continue
            worst = max(found, key=lambda c: abs(c["max"] or 0))
            n = max(c["n"] for c in found)
            tol = max(c["tolerance"] for c in found)
            if tol:
                outside = sum(c["tolerance"] - c["within"] for c in found)
                every = "within the tolerance" if not outside else f"{outside} values outside the tolerance"
                parts.append(f"{names[qid]} {every} on the {plural(tol, 'sample')} that have one (at most "
                             f"{fmt_largest(worst)})")
            else:
                free.append((names[qid], fmt_largest(worst), n))
        if free:
            if len(free) == 1 and free[0][2] == 1 and src.get("kind") == "definition":
                parts.append(f"{free[0][0]} {free[0][1]}")
            else:
                parts.append(join_words([f"{nm} at most {d} ({plural(n, test)})" for nm, d, n in free])
                             + (", for which no tolerance is given" if src.get("kind") == "standard" else ""))
        if parts:
            who = "" if run is not None else ("every implementation: " if len(r["runs"]) > 1 else "")
            what = src.get("name", sid)
            if src.get("kind") == "calculated":
                what = f"Against the values calculated for {what[0].lower()}{what[1:]}"
            out.append(f"{what}: {who}{'; '.join(parts)}.")
    return out


def origins_line(r: dict, name: Fmt, t: Esc = str) -> str:
    """Where the code of the implementations run comes from, as the projects state (inline Markdown through
    `name` and `t`; empty when none says). Of a run that covers several rows, a row is named by its function."""
    bits = []
    for run in r["runs"]:
        for i in run["rows"]:
            if i.get("_derived"):
                which = f" (`{i['functions'][0]}`)" if len(run["rows"]) > 1 and i.get("functions") else ""
                bits.append(f"{name(run['project'])}{which} from {join_words(derived_names(i, name, t))}")
    if not bits:
        return ""
    return ("Where the code comes from, as the projects state: " + "; ".join(bits) + "."
            + (" Implementations that share code tend to agree, and the median leans towards them."
               if len(r["runs"]) > 1 else ""))


def error_rows(r: dict) -> list[tuple[dict, str, str]]:
    """The samples without a value and why, by implementation in the order of the page: (run, title, message)."""
    return [(run, s["title"], run["errors"][s["id"]]) for run in r["runs"] for s in r["samples"]
            if s["id"] in run["errors"]]


def run_errors(r: dict, run: dict) -> str:
    """The samples for which an implementation returned no value, in the order of the page: "Silence (digital
    zero)", or their number when there are more than three."""
    titles = [s["title"] for s in r["samples"] if s["id"] in run["errors"]]
    return join_words(titles) if len(titles) <= 3 else plural(len(titles), "sample")


def runs_intro(index: Index) -> str:
    """What LISQM's own runs are, in one paragraph (inline Markdown, no links)."""
    return (f"{index.site['name']} runs the listed implementations itself, each on the same sound samples with the "
            "same settings, and publishes the numbers side by side, so that the projects can be compared directly. "
            f"Validation here means that {index.site['name']}, not the projects, runs the code on shared inputs and "
            "compares the numbers with one another and with values that a standard publishes; it is not a test of "
            "conformance. It is apart from the validation that each project reports about itself, which the metric "
            "and project pages give as reported, with the result of LISQM's run added below it.")


def run_days(runs: list[dict], iso: bool = False) -> str:
    """The days on which implementations were run, with their preposition: "on 28 December 2026", or "from 22 to
    28 December 2026" when the runs were made on several days; with `iso`, "from 2026-12-22 to 2026-12-28"."""
    first, last = (pick(run["result"]["date"] for run in runs) for pick in (min, max))
    if first == last:
        return f"on {last if iso else long_date(last)}"
    if iso:
        return f"from {first} to {last}"
    start = long_date(first).split(" ")  # the month and the year are said once where they are the same
    keep = 1 if first[:7] == last[:7] else 2 if first[:4] == last[:4] else 3
    return f"from {' '.join(start[:keep])} to {long_date(last)}"


def runs_byline(index: Index, preview: bool = True) -> str:
    """When the runs were made, of what and on how many samples; with `preview`, first that they are a preview of
    the version that brings them."""
    runs = index.runs  # one entry per metric and edition: a metric that is run in several editions counts once
    n_metrics = len({r["metric"]["id"] for r in runs.values()})
    n_impl = len({run["result"]["runner"] for r in runs.values() for run in r["runs"]})
    n_samples = len({s["id"] for r in runs.values() for s in r["samples"]})
    days = run_days([run for r in runs.values() for run in r["runs"]])
    text = (f"run {days}: {plural(n_impl, 'implementation')} of {plural(n_metrics, 'metric')} on "
            f"{plural(n_samples, 'sound sample')}")
    if preview and is_preview(index):
        return f"Preview of version {preview_version(index)}, {text}"
    return text[:1].upper() + text[1:]


def is_preview(index: Index) -> bool:
    """Whether the runs are the first ones, shown before the release that brings them (settings.yaml `status`)."""
    return ((index.validation or {}).get("settings") or {}).get("status") == "preview"


def preview_version(index: Index) -> str:
    planned = next((p for p in index.site.get("planned") or [] if p.get("page") == "validation.html"), {})
    return str(planned.get("version", "0.7"))


def follows_what(*runs: dict) -> str:
    """What the implementations of these runs are meant to follow: "the standard", "the model" (a published,
    not standardised model), or "the standard or the model"."""
    standard = {(x.get("reference") or {}).get("kind") == "standard" for x in runs}
    return {frozenset({True}): "the standard", frozenset({False}): "the model"}.get(frozenset(standard),
                                                                                  "the standard or the model")


def published_intro(r: dict) -> str:
    """The first sentences of a results page's published values, naming the kinds that the page shows: "Values that
    come with some of the samples, from outside LISQM: the reference values that a standard gives for its own test
    signals, the values that the definition of a unit gives, … They are not part of the median." (the last
    sentence where several implementations were run)."""
    kinds = {x["_source"].get("kind") for rows in r["published"].values() for x in rows}
    words = [text for kind, text in (
        ("standard", "the reference values that a standard gives for its own test signals"),
        ("definition", "the values that the definition of a unit gives"),
        ("dataset", "values that the authors of a dataset computed")) if kind in kinds]
    text = [f"Values that come with some of the samples, from outside LISQM: {join_words(words)}."] if words else []
    if "calculated" in kinds:
        text.append("For some of LISQM's own signals the result can be calculated from the parameters of the signal, "
                    "without any of the implementations.")
    if len(r["runs"]) > 1:
        text.append("They are not part of the median." if words else "These values are not part of the median.")
    return " ".join(text)


def run_subject(r: dict) -> str:
    """The metric and the edition or the paper of a results page, within a sentence: "Zwicker loudness according to
    ISO 532-1:2017", "roughness according to Daniel & Weber (1997)" (without the authors that the name gives)."""
    name, label = r["metric"]["name"], r["reference"]["label"]
    named = re.fullmatch(r"(.+) \((.+)\)", name)
    if named and label.startswith(named[2]):
        name = named[1]
    return f"{in_sentence(name)} according to {label}"


def run_lead(r: dict, site: str) -> str:
    """The first sentences of a results page (plain text): what was run and, with several implementations, how far
    apart their values lie."""
    what = run_subject(r)
    samples = plural(len(r["samples"]), "sound sample")
    if len(r["runs"]) == 1:
        return (f"{site} ran one implementation of {what} on {samples}: {run_name(r['runs'][0])}. No other "
                "implementation of this edition was run, so its values are not compared with any other.")
    return (f"{site} ran {plural(len(r['runs']), 'implementation')} of {what} on the same {samples}, with the same "
            f"settings. {spread_short(r)}").strip()


def run_reading(index: Index, r: dict | None = None) -> str:
    """How to read the comparison of one metric, or of every metric run when r is None (inline Markdown)."""
    runs = [r] if r else list((index.runs or {}).values())
    if r:
        unit = f" {r['quantities'][0]['unit']}" if r["quantities"] and r["quantities"][0]["unit"] else ""
    else:
        units = list(dict.fromkeys(q["unit"] for x in runs for q in x["quantities"] if q["unit"] and not q.get("level")))
        unit = ("" if not units else " in the unit of the quantity" if len(units) > 3 else
                f" in the unit of the quantity ({', '.join(units)})")
    follows = follows_what(*runs)
    levels = {x["level"] for x in runs}  # quantities in dB are compared by their difference in dB
    # The kinds of the values published with the samples of these runs (a standard's, a unit's definition ...).
    kinds = {x["_source"].get("kind") for run in runs for rows in run.get("published", {}).values() for x in rows}
    if r is None and not runs:
        kinds = {s.get("kind") for s in ((index.validation or {}).get("published") or {}).get("sources") or []}
    published = ("" if not kinds else
                 " The values published with some samples, among them the reference values of a standard for its "
                 "own test signals, are compared apart." if "standard" in kinds else
                 " The values calculated from the parameters of some signals are compared apart."
                 if kinds == {"calculated"} else
                 " The values published with some samples are compared apart.")
    if r and len(r["runs"]) == 1:
        return ("One implementation of this edition was run. Its values are listed as it returned them, with the "
                "settings below, and are not compared with any other: a value by itself does not show that the "
                f"implementation follows {follows}.{published}")
    nothing = {q["none"] for x in runs for q in x["quantities"] if q.get("none") and len(x["runs"]) > 1}
    # Where a tone is not found: a result, which the page of the metric explains.
    nothing = (" Where an implementation finds no tone in a sample, that is its result (“no tone”): it has no value "
               "there, and the median and the differences are those of the others." if "no tone" in nothing else "")
    low, high = (f"{x:g}\u00a0dB" for x in RUNS.DB_MARKS)
    if r and r["level"]:
        return ("Each value is compared with the median of the implementations for the same sample, and every two "
                "implementations with each other, by their difference in dB. The typical difference is the median over "
                "the samples, taken with the signs: it shows whether an implementation lies above or below as a rule, "
                "and it is near 0 when its values lie on both sides, however far. The largest difference and the number "
                f"of marked samples show how far. Differences are marked from {low}, and more strongly from {high}."
                f"{nothing} Neither the median nor any implementation is a reference value: agreement shows that "
                f"implementations compute the same numbers, not that any of them follows {follows}, and where "
                f"implementations share code the median leans towards them.{published}")
    in_db = (f" Quantities in dB are compared by their difference in dB, marked from {low} and more strongly from "
             f"{high}.{nothing}" if True in levels else "")
    zero = ("" if not r else
            " Where the median of a sample is 0, a value that is not 0 has no difference in per cent (“from 0” in "
            "the tables): it is marked by its difference in the unit alone, the typical difference counts it as "
            "larger than any other, and the largest difference leaves it out.")
    return ("Each value is compared with the median of the implementations for the same sample, in per cent of the "
            "median, and every two implementations with each other, in per cent of the mean of their two values. "
            "The typical difference is the median over the samples, taken with the signs: it shows whether an "
            "implementation lies above or below as a rule, and it is near 0 when its values lie on both sides, "
            "however far. The largest difference and the number of marked samples show how far. Differences are "
            "marked from 1\u00a0%, and more strongly from 5\u00a0%, when the values also differ by at least 0.01 or 0.1"
            f"{unit}{'' if unit.endswith('.') else '.'} Those from 1\u00a0% that are not marked, between very small "
            f"values, do not count as the largest difference.{in_db}{zero} Neither the median nor any implementation is a "
            "reference "
            "value: agreement shows that implementations compute the same numbers, not that any of them follows "
            f"{follows}, and where implementations share code the median leans towards them.{published}")


def run_method(index: Index) -> list[str]:
    """How the runs are made (inline Markdown items)."""
    repo = index.site["repository"]
    # MATLAB code that was run in GNU Octave (a local run) rather than in MATLAB, as the Validation workflow does.
    octave = [r for r in index.validation.get("results") or []
              if r.get("environment_kind") == "matlab" and r.get("project") in index.project
              and str((r.get("environment") or {}).get("runtime", "")).startswith("GNU Octave")]
    matlab = ("MATLAB code runs in MATLAB" if not octave else
              "MATLAB code runs in MATLAB in the Validation workflow; the results of "
              + join_words([index.project[r["project"]]["name"] for r in octave]) + " shown here come from "
              + join_words(list(dict.fromkeys(r["environment"]["runtime"] for r in octave)))
              + ", which runs the same code; where it does not do what MATLAB documents for a function that the code "
              "uses (`buffer`, `ifft` or `interp1`), it gets that function from LISQM, beside the runner")
    return [
        "Each project is run at a fixed version (a release, or a commit for code without releases), named with every "
        "result.",
        "Each project runs in its own environment, in a container of a fixed image: its Python packages are "
        "installed with their checksums, and code that has to be built is built from a fixed commit with fixed "
        f"tools. The code then runs with no network, and can only read the inputs and write its numbers. {matlab}. "
        f"The [runner of each project]({repo}/tree/main/validation/runners) (its settings and the few lines that "
        "call it) is public.",
        "The inputs are made once, from the samples, and the same files are given to every implementation; their "
        f"checksums are in [`data/validation/inputs.json`]({repo}/blob/main/data/validation/inputs.json).",
        "In the Validation workflow the projects run in separate jobs that cannot change the repository, and a "
        "last step, which runs no project code, checks their output (numbers only) and publishes it."
        + (" The results shown were made with the same steps outside the workflow, before its first run."
           if any(not r.get("run") for r in index.validation.get("results") or []) else ""),
        f"Anyone can repeat a run in a copy of the [repository]({repo}): `python validation/run.py prepare`, "
        "`python validation/run.py run <runner> --container`, then `python validation/run.py compare <runner>`, "
        "which compares the new numbers with the published ones. "
        f"[`validation/README.md`]({repo}/blob/main/validation/README.md) says what a run needs and how long it "
        "takes.",
    ]


def _signal(mk: dict) -> str:
    """The parameters of a synthetic signal (or of one part of a mix), in words."""
    kind = mk["signal"]
    level = f"{mk['level']:g} dB SPL" if "level" in mk else ""
    if kind == "silence":
        return "digital zero"
    if kind == "sine":
        return f"sine, {mk['frequency']:g} Hz, {level}"
    if kind == "noise":
        return f"{mk['shape']} noise, {mk['low']:g} to {mk['high']:g} Hz, {level}, seed {mk['seed']}"
    if kind == "am":
        carrier = (f"{mk['shape']} noise, {mk['low']:g} to {mk['high']:g} Hz, seed {mk['seed']}," if mk.get("shape")
                   else f"{mk['frequency']:g} Hz tone")
        return f"{carrier} amplitude-modulated at {mk['modulation']:g} Hz (depth {mk['depth']:g}), {level}"
    if kind == "fm":
        return (f"{mk['frequency']:g} Hz tone, frequency-modulated at {mk['modulation']:g} Hz with a deviation of "
                f"{mk['deviation']:g} Hz, {level}")
    if kind == "harmonics":
        return f"harmonics of {mk['fundamental']:g} Hz up to {mk['high']:g} Hz, in sine phase, {level} each"
    if kind == "mix":
        return "the sum of " + "; ".join(_signal(part) for part in mk["parts"])
    if kind == "burst":
        return (f"one {mk['frequency']:g} Hz burst of {1000 * mk['length']:g} ms from {mk['start']:g} s, "
                f"{1000 * mk['ramp']:g} ms ramps, {level}")
    if kind == "bursts":
        return f"{mk['frequency']:g} Hz bursts, {1000 * mk['burst']:g} ms on, {1000 * mk['gap']:g} ms off, {level}"
    if kind == "step":
        return (f"{mk['shape']} noise, {mk['low']:g} to {mk['high']:g} Hz, {mk['levels'][0]:g} then "
                f"{mk['levels'][1]:g} dB SPL, seed {mk['seed']}")
    if kind == "events":
        times = ", ".join(f"{t:g}" for t in mk["times"])
        return (f"{mk['shape']} noise, {mk['low']:g} to {mk['high']:g} Hz, {level}, seed {mk['seed']}, rising by "
                f"{mk['rise_db']:g} dB at {times} s (in {mk['rise']:g} s, held {mk['hold']:g} s, falling in "
                f"{mk['fall']:g} s)")
    if kind == "clicks":
        return (f"rectangular clicks of {mk['peak']:g} Pa and {mk['width']} samples, {mk['rate']:g} per second "
                f"from {mk['start']:g} s")
    return kind


def sample_source(s: dict, repo: str = "", source: str = "") -> str:
    """Where a sample comes from (inline Markdown): the parameters of a synthetic signal and its file, or the
    file, its licence, its credit and its calibration; then what it is evaluated with, when not the default.
    `source`, when given, names the sample's source first (inline Markdown, such as a link to its description)."""
    mk = s.get("make")
    extra = ""
    if s.get("field", "free") != "free":
        extra += f" Evaluated for a {s['field']} sound field."
    skip = s.get("skip") or [0, 0]
    if any(skip):
        extra += (f" N5 and N50 leave out the first {skip[0]:g} s"
                  + (f" and the last {skip[1]:g} s" if skip[1] else "") + ".")
    if mk:
        wav = f"[WAV]({repo}/blob/main/validation/sounds/{s['id']}.wav)" if repo else "WAV"
        return f"{source or 'Made by LISQM'}: {_signal(mk)}, {mk['duration']:g} s. CC0, {wav}.{extra}"
    f = s.get("file") or {}
    link = f.get("page") or f.get("url") or f.get("archive")
    name = f.get("member") or (f.get("url") or "").rsplit("/", 1)[-1]
    cal = s.get("calibration") or {}
    calibration = f"{cal['pa_per_full_scale']:g} Pa per full scale"
    if cal.get("source"):
        calibration = f"[{calibration}]({cal['source']})"
    channel = f", channel {s['channel']}" if s.get("channel") else ""
    licence = LICENCE_WORDS.get(s["licence"], s["licence"])
    return ((f"{source}: " if source else "") + f"[`{name}`]({link}){channel}. {licence}, {s['credit']}. "
            f"Calibration: {calibration}"
            + (f" ({cal['note']})" if cal.get("note") else "") + "." + extra)


def sample_source_short(s: dict, repo: str = "", varies: set[str] = frozenset()) -> str:
    """Where a sample comes from, in short (inline Markdown): its source's short name, linked to its entry under
    Sources, and its file; the licence, credit and calibration only where they are not the same for every sample of
    the source (`varies`), as the entry says them once."""
    src = f"[{s['_source']['short'] or s['source']}](#src-{s['source']})"
    if s.get("make"):
        wav = f"[WAV]({repo}/blob/main/validation/sounds/{s['id']}.wav)" if repo else "WAV"
        return f"{src} · {wav}"
    f = s.get("file") or {}
    link = f.get("page") or f.get("url") or f.get("archive")
    name = f.get("member") or (f.get("url") or "").rsplit("/", 1)[-1]
    bits = [src, f"[`{name}`]({link})" + (f", channel {s['channel']}" if s.get("channel") else "")]
    if "licence" in varies:
        bits.append(LICENCE_WORDS.get(s["licence"], s["licence"]))
    if "credit" in varies and s.get("credit"):
        bits.append(s["credit"])
    cal = s.get("calibration") or {}
    if "calibration" in varies and cal.get("pa_per_full_scale"):
        text = f"{cal['pa_per_full_scale']:g} Pa per full scale"
        bits.append(f"[{text}]({cal['source']})" if cal.get("source") else text)
    return " · ".join(bits)


# Licences of sound files that are no SPDX licence, in words.
LICENCE_WORDS = {"LicenseRef-ISO-electronic-insert": "ISO's licence for electronic inserts"}


def same_as(s: dict, ref: dict, link) -> str:
    """What a synthetic signal has the parameters of: a standard's own test signal or the definition of a unit
    (inline HTML; `link(sample_id, text)` links a text to another sample of the set)."""
    out = []
    for x in s.get("same_as") or []:
        label = esc(ref.get(x["reference"], {}).get("label", x["reference"]))
        text = esc(x["text"])
        if x.get("sample"):
            text = link(x["sample"], text)
        out.append(f"{'Close to' if x.get('close') else 'Same parameters as'} {text}, in {label}.")
    return " ".join(out)
