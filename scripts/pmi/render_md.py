"""Markdown output: a .md twin of every page, llms.txt, llms-full.txt, README tables and CHANGELOG.md.

Links point to absolute URLs of the HTML pages, so the text stays useful when it is copied or quoted.
"""

from __future__ import annotations

import re
from urllib.parse import quote

from .data import (ACCESS, ACCESS_WORDS,
                   GROUP_NAMES, GROUPS, IMPL_STATUS, IMPL_STATUS_LONG, KINDS, PROJECT_KINDS, REGISTRIES,
                   VALIDATION, VALIDATION_LONG, Index)
from .describe import (COVERAGE_COLUMNS, GROUP_RULE, NEW_LABEL, VALIDATION_FORMS, activity_text, ai_guide,
                       commercial_guide,
                       by_language, claims_not_tests, coverage, dedupe,
                       highlight_sentence, highlighted, validation_guide,
                       covers, dependence_note, derived_names, edition_state, faq, how_to_cite, in_sentence, in_short,
                       introduce,
                       legacy_label, licence_flag, licence_flag_text, licence_names, licence_terms, name_note,
                       ref_status, release_text,
                       silent_line, standing_sentence, stated_conventions, timeline, validation_also,
                       validation_groups, validation_label, version_label,
                       COMPARED_SAMPLES, LICENCE_WORDS, REFERENCES, call_label, check_lines, check_short,
                       difference_of, error_rows, fmt_diff, fmt_frequency,
                       fmt_largest, fmt_ratio, fmt_seconds, fmt_value, found_line, nothing_found, only_count,
                       run_settings,
                       follows_what, in_unit, call_words, missing_rows, not_run, overview_counts, overview_line,
                       published_intro, series_note,
                       is_preview, marked_count, nothing_to_compare, origins_line, preview_version,
                       run_environment, run_errors,
                       run_days, run_lead, run_links_label, run_method, run_name, run_octave, run_reading, run_related,
                       samples_run,
                       run_short, run_shown, runs_byline, runs_overview, RUN_STATES, sample_flag, sample_source_short,
                       spread_line, spread_short, worst_sample)
from . import relations as RL
from . import validation as V
from .export import csv_fields
from .paths import (ABOUT, AI, BIBTEX, COMMERCIAL_PAGE, FAQ, HOME, LANGUAGES, MAP, METRICS, OVERVIEW_PAGE, PROJECTS, SAMPLES_PAGE,
                    STANDARDS, UPDATES, VALIDATION_PAGE, absolute, md_twin, metric_path, project_path, run_path)
from .text import first_sentence, join_words, long_date, month, oneline, plain, plural

def _plain(text: str) -> str:
    return text


def _bold(p: dict, text: str) -> str:
    """A project's name or link, in bold for a super project."""
    return f"**{text}**" if p["_super"] else text


def _namer(index: Index, target=None):
    """Project names as links (to the web page, or to `target(p)`), in bold for super projects."""
    return lambda p: _bold(p, f"[{p['name']}]({target(p) if target else absolute(index, project_path(p))})")


def _metric_link(index: Index, m: dict, label: str | None = None) -> str:
    return f"[{label or m['name']}]({absolute(index, metric_path(m))})"


def _ref_link(r: dict) -> str:
    url = r.get("url") or (f"https://doi.org/{r['doi']}" if r.get("doi") else "")
    return f"[{r['label']}]({url})" if url else r["label"]


def _header(index: Index, path: str) -> str:
    site = index.site
    return (f"> Part of [{site['name']}]({site['base_url']}) ({site['title']}), a list of open-source "
            f"implementations of psychoacoustic metrics. Data as of {index.as_of()}. Web page: {absolute(index, path)}")


def _table(head: list[str], rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(oneline(c) or "—" for c in row) + " |" for row in rows]
    return out


def _impl_note(i: dict) -> str:
    bits = {"newly-released": ["Newly released project, not yet seen to be widely used."],
            "developing": ["Developing project: no publication or documented use by others."],
            "legacy": ["Legacy project, no longer maintained."]}.get(i["_project"]["_group"], [])
    if licence_flag(i["_project"], i):
        bits.append(licence_flag_text(i["_project"], i))
    if i["status"] != "available":
        label = IMPL_STATUS[i["status"]]
        bits.append(label[:1].upper() + label[1:] + (f" ({i['link']})" if i.get("link") else "") + ".")
    if i.get("partial"):
        bits.append("Partial: computes only part of the metric.")
    if i.get("_via"):
        bits.append(f"Computed by {i['_via']['name']}.")
    if i.get("_uses"):
        bits.append(f"Uses {join_words([q['name'] for q in i['_uses']])}.")
    if i.get("note"):
        bits.append(i["note"].strip())
    return " ".join(bits)


def _edition_link(index: Index, r: dict) -> str:
    """The edition linked to the standard or paper, or to its full citation on the Standards page."""
    if r.get("url") or r.get("doi"):
        return _ref_link(r)
    return f"[{r['label']}]({absolute(index, STANDARDS)}#ref-{r['id']})"


def _edition(index: Index, i: dict) -> str:
    extra = ([i["scope"]] if i.get("scope") else []) + ([f"since {i['since']}"] if i.get("since") else [])
    return _edition_link(index, i["_ref"]) + (f" ({'; '.join(extra)})" if extra else "")


def _validation(i: dict) -> str:
    """Table cell: the stated evidence, naming what the implementation was compared with."""
    also = validation_also(i)
    scope = f" ({i['validation_scope']})" if i.get("validation_scope") else ""
    return validation_label(i) + scope + (f"; {also}" if also else "")


def _validation_section(index: Index, impls: list[dict], on_metric: bool) -> list[str]:
    """Markdown twin of the "How it was validated" section of the HTML pages."""
    name = _namer(index)
    groups, silent = validation_groups(impls, (lambda i: i["_project"]["id"]) if on_metric else (lambda i: ""))
    triples = [(i["_project"]["id"], i["metric"], i["reference"]) for i in impls]

    def title(i: dict, named: bool = True) -> str:
        edition = i["_ref"]["label"]
        if i.get("scope") and triples.count((i["_project"]["id"], i["metric"], i["reference"])) > 1:
            edition += f" ({i['scope']})"
        if not named:
            return edition
        head = name(i["_project"]) if on_metric else _metric_link(index, i["_metric"])
        if on_metric and i.get("_via"):
            head += f" (via {i['_via']['name']})"
        return f"{head}, {edition}"

    who = "each project" if on_metric else "the project"
    site = index.site["name"]
    if any(i.get("_run") for i in impls):
        reported = (f"As reported by {who}. Where {site} has run the code itself, the result of its run follows, set "
                    f"apart ([independent validation]({absolute(index, VALIDATION_PAGE)})).")
    else:
        reported = f"As reported by {who}; {site} has not run the code."
    lines = [f"## How {'they were' if on_metric else 'it was'} validated", "",
             f"{reported} Two implementations that agree can still share the same error.", ""]
    # A row that LISQM has run gets an entry even when its project states nothing, so that its run can follow.
    groups += [[i] for i in silent if run_shown(i)]
    silent = [i for i in silent if not run_shown(i)]
    place = {id(i): n for n, i in enumerate(impls)}
    groups.sort(key=lambda g: min(place[id(j)] for j in g))  # in the order of the rows, as before
    if not on_metric and impls and impls[0]["_project"].get("maintainer_check"):
        lines += [maintainer_check(index, impls[0]["_project"]), ""]
    checked_by_maintainer: set[str] = set()
    for group in groups:
        i = group[0]
        evidence = validation_label(i, name) + (f" ({i['validation_scope']})" if i.get("validation_scope") else "")
        also = validation_also(i, name)
        # On a metric page a group is one project: name it once, then the editions.
        heads = [title(group[0])] + [title(j, named=not on_metric) for j in group[1:]]
        # Names stay as they are (super projects in bold), so the entry is not wrapped in bold.
        lines.append(f"- {'; '.join(heads)}: {evidence}" + (f"; {also}" if also else ""))
        own = " (the author's own code)" if i.get("derived_by_author") else ""
        origin = ([f"Ported or adapted from {join_words(derived_names(i, name))}{own}."] if i.get("_derived") else [])
        origin += [dependence_note(i)] if dependence_note(i) else []
        if origin:
            lines.append(f"  - {' '.join(origin)}")
        lines += [f"  - {oneline(d)}" for d in i.get("validation_details") or []]
        p = i["_project"]
        if on_metric and p.get("maintainer_check") and p["id"] not in checked_by_maintainer:
            lines.append(f"  - {maintainer_check(index, p)}")
            checked_by_maintainer.add(p["id"])
        for j in group:
            if run_shown(j):
                lines.append(f"  - {run_line(index, j, named=len(group) > 1 and not on_metric)}")
    if groups:
        lines.append("")
    if silent:
        if not groups:
            lines.append("None of these projects says how its code was validated." if on_metric
                         else "The project does not say how any of these were validated.")
        else:
            lines.append(silent_line(impls, groups, silent, on_metric))
        lines.append("")
    return lines


def maintainer_check(index: Index, p: dict) -> str:
    """The list maintainer's own observation about a project, set apart from what the project states."""
    return f"**Checked by the maintainer of {index.site['name']}:** {oneline(p['maintainer_check'])}"


def _labelled(impls: list[dict], name) -> list[str]:
    """Each project of these rows once, with its group when that is newly released, developing or legacy, and
    "unreleased" or "PR" (proposed) when none of its rows is released (the tags of the web pages, in words)."""
    rows: dict[str, list[dict]] = {}
    for i in impls:
        rows.setdefault(i["_project"]["id"], []).append(i)
    out = []
    for its in rows.values():
        p = its[0]["_project"]
        bits = [GROUP_NAMES[p["_group"]]] if p["_group"] in ("newly-released", "developing", "legacy") else []
        if not any(i["status"] == "available" for i in its):
            bits.append("unreleased" if any(i["status"] == "unreleased" for i in its) else IMPL_STATUS["proposed"])
        out.append(name(p) + (f" ({', '.join(bits)})" if bits else ""))
    return out


def _relation_lines(index: Index, rel: dict, level: str) -> list[str]:
    """The relations of a project map in words, one heading per kind of line (`level`: "##" or "###"), each with
    the metrics it is about; a map of one metric names the editions instead and leaves out kinds it has no line of."""
    name = _namer(index)

    def source(e: dict) -> str:
        return name(e["source"]) if e["source"] else e["name"]

    def what(names: list[str]) -> str:
        return f" ({join_words(names)})"

    sections: list[tuple[str, list[str]]] = []
    for own, heading in ((False, "Ported or adapted from another project"), (True, "The author's own code")):
        groups: dict[str, list[dict]] = {}
        for e in rel["taken"]:
            if e["own"] == own:
                groups.setdefault(e["key"], []).append(e)
        items = []
        for es in groups.values():
            people = list(dict.fromkeys(m for e in es for m in e["shared"]))
            who = f" ({join_words(people)})" if own and people else ""
            items.append(f"- From {source(es[0])}{who}: " + "; ".join(name(e["project"]) + what(e["metrics"])
                                                                       for e in es))
        sections.append((heading, items))
    uses = []
    for (a, b), d in rel["uses"].items():
        bits = ([f"calls {name(index.project[b])}{what(d['calls'])}"] if d["calls"] else []) + \
               ([f"needs {name(index.project[b])}{what(d['needs'])}"] if d["needs"] else [])
        uses.append(f"- {name(index.project[a])} {' and '.join(bits)}")
    sections.append(("Used at run time", uses))
    sections.append(("Results checked against another project",
                     [f"- {name(index.project[a])} against {name(index.project[b])}{what(ms)}"
                      for (a, b), ms in rel["compares"].items()]))
    sections.append(("Same contributor", [f"- {name(index.project[a])} and {name(index.project[b])} "
                                          f"({join_words(names)})" for (a, b), names in rel["people"].items()]))
    lines: list[str] = []
    for heading, items in sections:
        if items or not rel.get("metric"):
            lines += [f"{level} {heading}", ""] + items + [""]
    return lines


def _project_map(index: Index, p: dict) -> list[str]:
    """Markdown twin of a project page's map: the lines that join the project to other projects, in words."""
    rel = RL.around(index, p["id"])
    if not RL.count_lines(rel):
        return []
    lines = ["## Project map", "",
             f"The lines of the project map that join {p['name']} to other projects "
             f"(the whole map: {index.site['base_url']}{md_twin(MAP)})."
             + (" Agreement between a project and the code it was ported or adapted from only checks the port."
                if rel["taken"] else ""), ""]
    return lines + _relation_lines(index, rel, "###")


def _metric_map(index: Index, m: dict) -> list[str]:
    """Markdown twin of a metric page's project map: the lines of that metric, in words."""
    rel = RL.relations(index, m)
    if not RL.count_lines(rel):
        return []
    lines = ["## Project map", "",
             f"The lines of the project map for {in_sentence(m['name'])} only, between the projects listed for it "
             f"(the whole map: {index.site['base_url']}{md_twin(MAP)})."
             + (" Agreement between a project and the code it was ported or adapted from only checks the port."
                if rel["taken"] else ""), ""]
    lines += _relation_lines(index, rel, "###")
    alone = RL.alone(index, rel)
    if alone:
        name = _namer(index)
        lines += [f"On the map without a line, as no relation to another project listed for {in_sentence(m['name'])} "
                  f"is recorded for {'it' if len(alone) == 1 else 'them'}: " + join_words([name(p) for p in alone])
                  + ".", ""]
    return lines


def _conventions(index: Index, impls: list[dict], general: list[str], on_metric: bool) -> list[str]:
    """Markdown twin of "Before you compare numbers"."""
    stated = stated_conventions(impls, on_metric)
    if not general and not stated:
        return []
    name = _namer(index)
    lines = ["## Before you compare numbers", "",
             "Implementations of the same metric can give different numbers without either being wrong. Check these "
             "choices first.", ""]
    lines += [f"- {oneline(c)}" for c in general]
    if general:
        lines.append("")
    if stated and (on_metric or general):
        lines += ["What the projects state:" if on_metric else "For single metrics:", ""]
    for i, items in stated:
        who = name(i["_project"]) if on_metric else f"{_metric_link(index, i['_metric'])} ({i['_ref']['label']})"
        lines.append(f"- {who}: " + " ".join(oneline(c) for c in items))
    return lines + [""]


def _functions(i: dict) -> str:
    return ", ".join(f"`{f}`" for f in i.get("functions") or [])


def _reference_list(refs: list[dict]) -> list[str]:
    out = []
    for n, r in enumerate(refs, 1):
        text = r.get("citation") or f"{r['label']}. {r['title']}."
        link = r.get("url") or (f"https://doi.org/{r['doi']}" if r.get("doi") else "")
        out.append(f"{n}. {text}" + (f" {link}" if link and link not in text else ""))
    return out


# ---------------------------------------------------------------------------------------------- pages

def metric_page(index: Index, m: dict) -> str:
    name = _namer(index)
    fam = m["_family"]
    lines = [f"# {m['title']}", "", _header(index, metric_path(m)), ""]
    facts = [f"**Quantity:** {fam['name']}", f"**Unit:** {m['unit']}"]
    if m.get("aka"):
        facts.append(f"**Also known as:** {', '.join(m['aka'])}")
    lines += [" · ".join(facts), "", m["summary"].strip(), "",
              in_short(index, m, name, _plain), ""]
    if m.get("notes"):
        lines += [m["notes"].strip(), ""]

    lines += ["## Editions and who implements them", ""]
    rows = []
    for rid in reversed(m["references"]):
        r = index.ref[rid]
        impls = dedupe([i for i in m["_impls"] if i["reference"] == rid])
        who = ", ".join(name(i["_project"]) + ("" if i["status"] == "available" else f" ({IMPL_STATUS[i['status']]})")
                        for i in impls)
        status = ref_status(r) + (f"; {r['revision']}" if r.get("revision") else "")
        rows.append([month(r.get("date")) or "—", _edition_link(index, r), status,
                     (m.get("edition_notes") or {}).get(rid, ""), who])
    lines += _table(["Date", "Edition", "Status", "What changed", "Implemented by"], rows) + [""]

    lines += _metric_map(index, m)
    lines += ["## Implementations", ""]
    if m["_impls"]:
        rows = [[name(i["_project"]), ", ".join(i["_project"]["languages"]), _edition(index, i), _functions(i),
                 _validation(i), _impl_note(i)] for i in m["_impls"]]
        lines += _table(["Project", "Language", "Edition", "Functions", "Validation (as stated)", "Notes"], rows)
    else:
        lines.append("No open-source implementation has been found yet. "
                     f"If you know one, please [open an issue]({index.site['repository']}/issues/new/choose).")
    lines += [""]
    if m["_via_impls"]:
        lines += ["Also available through tools that call one of these implementations: " + join_words(
            [f"{name(i['_project'])} (via {i['_via']['name']}, {i['_ref']['label']})" for i in dedupe(m["_via_impls"])])
            + ".", ""]
    if m.get("see_also"):
        lines += ["**See also:** " + ", ".join(_metric_link(index, index.metric[s], index.metric[s]["title"])
                                              for s in m["see_also"]), ""]
    checked = m["_all_impls"]  # every row, also those computed by another project
    if checked:
        lines += _validation_section(index, checked, on_metric=True)
    if any(r["metric"] is m for r in index.runs.values()):
        lines += _runs_section(index, [r for r in index.runs.values() if r["metric"] is m])
    lines += _conventions(index, checked, m.get("conventions") or [], on_metric=True)
    lines += ["## References", ""] + _reference_list([index.ref[r] for r in m["references"]]) + [""]
    return "\n".join(lines)


def project_page(index: Index, p: dict) -> str:
    lines = [f"# {p['name']}", "", _header(index, project_path(p)), ""]
    if p.get("access"):
        lines += [f"**Status unknown.** {ACCESS[p['access']]} {oneline(p['access_note'])} "
                  f"{ACCESS_WORDS[p['access']][0]}", ""]
    if p["standing"] == "newly-released" and not p.get("access"):
        lines += [f"**Newly released project.** {standing_sentence(p)} Check its validation before relying on it.", ""]
    elif p["_group"] == "legacy":
        lines += [f"**Legacy project.** {standing_sentence(p)} Its code may follow an older edition and may not run "
                  "with current software.", ""]
    lines += [p["summary"].strip(), ""]
    facts = [("Full name", p["full_name"])] if p.get("full_name") else []
    facts.append(("Repository", p["repository"]))
    for key, label in (("homepage", "Homepage"), ("docs", "Documentation")):
        if p.get(key):
            facts.append((label, p[key]))
    facts += [("Language", ", ".join(p["languages"])), ("Kind", f"{PROJECT_KINDS[p['kind']]} ({KINDS[p['kind']]})"),
              ("Group", f"{GROUP_NAMES[p['_group']]} ({GROUPS[p['_group']]}"
                        + (" " + highlight_sentence(p) if highlight_sentence(p) else "")
                        + ")")]
    facts += [
              ("Licence", p["license"] + (f" — {plain(p['license_note'])}" if p.get("license_note") else ""))]
    for pkg in p.get("packages") or []:
        reg, tmpl = REGISTRIES[pkg["registry"]]
        url = pkg.get("url") or (tmpl.format(name=pkg["name"]) if tmpl else "")
        facts.append(("Package", f"{reg} `{pkg['name']}`" + (f" ({url})" if url else "")))
    if p.get("install"):
        facts.append(("Install", f"`{p['install']}`"))
    rel = release_text(p)
    if p.get("_prerelease"):
        pr = p["_prerelease"]
        rel += f"; pre-release {pr.get('version')} ({month(pr.get('date'))})"
    facts += [("Latest release", rel),
              ("Last commit", (p["_last_commit"] or "unknown") + f" ({activity_text(p)})")]
    if p.get("_stars") is not None:
        facts.append(("GitHub stars", str(p["_stars"])))
    if p.get("maintainers"):
        facts.append(("Maintainers", ", ".join(p["maintainers"])))
    facts.append(("AI assistance", "disclosed" + (f" — {p['ai_note']}" if p.get("ai_note") else "")
                  if p["ai_assistance"] == "disclosed" else "not stated"))
    if p.get("paper"):
        link = p["paper"].get("url") or (f"https://doi.org/{p['paper']['doi']}" if p["paper"].get("doi") else "")
        facts.append(("Paper", oneline(p["paper"]["citation"]) + (f" {link}" if link else "")))
    facts.append(("How to cite", how_to_cite(p)))
    if p["_runs"]:
        groups: dict[tuple, list] = {}
        for run in p["_runs"]:
            groups.setdefault((run["result"]["version"], run["result"]["date"]), []).append(run)
        facts.append((f"Run by {index.site['name']}", "; ".join(
            f"version {version}, {long_date(when)}: " + ", ".join(
                f"[{index.runs[run['block']]['name']}]({absolute(index, run_path(run['block']))})" for run in runs)
            for (version, when), runs in groups.items())))
    facts.append(("Entry checked", str(p["checked"])))
    lines += [f"- **{k}:** {v}" for k, v in facts] + [""]

    if p.get("access"):
        _, heading, note = ACCESS_WORDS[p["access"]]
        lines += [f"## {heading}", "", oneline(p["claim"]), "", note, ""]
    else:
        lines += ["## What it implements", ""]
        rows = [[_metric_link(index, i["_metric"]), _edition(index, i), _functions(i), IMPL_STATUS[i["status"]],
                 _validation(i), (i.get("note") or "").strip()] for i in p["_impls"]]
        lines += _table(["Metric", "Edition", "Functions", "Status", "Validation (as stated)", "Notes"], rows) + [""]
        if p.get("unclassified"):
            lines += ["### Not assigned to a listed model", "",
                      "Computed by the project, but not filed under a model or edition of this list, so not counted "
                      "on the metric pages: the project's sources disagree on the model, or it follows none of them.",
                      ""]
            lines += _table(["Metric family", "Functions", "Notes"], [
                [index.family[u["family"]]["name"], _functions(u), oneline(u["text"])]
                for u in p["unclassified"]]) + [""]
        lines += _validation_section(index, p["_impls"], on_metric=False)
        lines += _project_map(index, p)
        lines += _conventions(index, p["_impls"], p["_general_conventions"], on_metric=False)
    if p.get("notes"):
        lines += ["## Notes", ""] + [f"- {oneline(n)}" for n in p["notes"]] + [""]
    if p.get("caveats"):
        lines += ["## Before you rely on it", ""] + [f"- {oneline(c)}" for c in p["caveats"]] + [""]
    lines += ["## Sources", ""] + [f"- {s}" for s in p["sources"]] + [""]
    return "\n".join(lines)


def overview_rows(index: Index, link_metrics: bool = True) -> list[list[str]]:
    name = _namer(index)
    rows = []
    for fam, metrics in index.families_with_metrics():
        for m in metrics:
            groups = by_language(m["_current_impls"], name)
            cell = " · ".join(f"{lng}: {', '.join(names)}" for lng, names in groups) or "none found"
            older = [i for i in dedupe(m["_older_impls"]) if i["_ref"]["status"] != "in-development"]
            if older:
                cell += " · earlier or related: " + ", ".join(
                    f"{name(i['_project'])} ({i['_ref']['label']})" for i in older)
            rows.append([fam["name"], _metric_link(index, m) if link_metrics else m["name"],
                         join_words([index.ref[r]["label"] for r in m["current"]]), cell])
    return rows


COVERAGE_MARK = {"current": "●", "new": "◐", "partial": "○", "": "—"}


def coverage_table(index: Index) -> str:
    cols = [c for c, _ in COVERAGE_COLUMNS] + ["Other"]
    head = ["Metric"] + cols
    rows = []
    for m in index.metrics:
        cov = coverage(m)
        rows.append([_metric_link(index, m, m["name"])] + [COVERAGE_MARK[cov[c]] for c in cols])
    legend = ("● an available implementation of the current edition; ◐ the same, but only from newly released projects "
              "not yet seen to be widely used; ○ only unreleased, proposed, older-edition or partial implementations; "
              "— none found. Bindings count: a C library with a Python interface counts for Python.")
    return "\n".join(_table(head, rows)) + "\n\n" + legend


def _timeline_impl(i: dict, name) -> str:
    p = i["_project"]
    first = ", ".join(p["languages"]) + (f", {version_label(i)}" if version_label(i) else "")
    bits = [first]
    if i.get("_via"):
        bits.append(f"via {i['_via']['name']}")
    if p["_group"] == "legacy":
        bits.append(legacy_label(p))
    elif p["_activity"] in ("inactive", "archived"):
        bits.append(activity_text(p))
    if p["_group"] == "newly-released":
        bits.append(NEW_LABEL)
    elif p["_group"] == "developing":
        bits.append("developing")
    return f"{name(p)} ({'; '.join(bits)})"


def timeline_md(index: Index) -> list[str]:
    """The home-page timeline as nested lists: metric, then each edition (oldest first) and who implements it."""
    name = _namer(index)
    states = {"current": "current", "old": "", "dev": "in development", "": ""}
    lines = []
    for fam, rows in timeline(index):
        lines += [f"### {fam['name']}", ""]
        for row in rows:
            m = row["metric"]
            lines.append(f"- **{_metric_link(index, m)}** ({m['unit']})")
            for cell in row["cells"]:
                for ref, impls in cell:
                    state = edition_state(m, ref)
                    label = f"**{ref['label']}**" if state == "current" else ref["label"]
                    status = states[state] or (ref_status(ref) if ref["status"] != "published" else "")
                    who = ", ".join(_timeline_impl(i, name) for i in impls) or "no open-source implementation found"
                    when = month(ref.get("date")) or "undated"
                    lines.append(f"  - {when} · {label}" + (f" ({status})" if status else "") + f": {who}")
        lines.append("")
    return lines


def home(index: Index) -> str:
    site = index.site
    lines = [f"# {site['tagline']}", "", _header(index, HOME), "",
             site["description"].strip(), "",
             f"{plural(len(index.metrics), 'metric')} · {plural(len(index.projects), 'project')} · "
             f"languages: {', '.join(index.languages())}", ""]
    lines += ["## Editions and implementations", "",
              "Each metric is listed with the standard editions or model papers that define it, oldest first, and "
              "the projects that implement each one. The current edition is in bold. Each project is followed by its "
              "language and the first release that included the edition. Established projects come first. Projects "
              f"marked \"{NEW_LABEL}\" were first released less than about a year ago, and projects marked "
              "\"legacy\" are archived or have had no commit for three years or more.", ""]
    lines += timeline_md(index)
    lines += [f"The Languages page shows which metrics can be computed in each programming language: "
              f"{absolute(index, LANGUAGES)}", ""]
    gaps = index.gaps()
    if gaps:
        lines += ["## Gaps", "", "No available open-source implementation of the current edition was found for:", ""]
        lines += [f"- {_metric_link(index, m, m['title'])}" for m in gaps] + [""]
    if index.new_only():
        lines += ["For the following metrics, the only released implementations of the current edition come from "
                  "newly released projects, not yet seen to be widely used:", ""]
        lines += [f"- {_metric_link(index, m, m['title'])}" for m in index.new_only()] + [""]
    if index.updates:
        lines += ["## Recent updates", ""]
        for u in index.updates[:3]:
            first_paragraph = u["body"].strip().split("\n\n")[0]
            lines += [f"- **{u['date']}: {u['title']}.** {plain(first_paragraph)}"]
        lines += [""]
    return "\n".join(lines)


def metrics_page(index: Index) -> str:
    name = _namer(index)
    lines = ["# Metrics", "", _header(index, METRICS), "",
             f"{plural(len(index.metrics), 'metric')} in {plural(len(index.families), 'group')}: for each, the edition "
             "that an up-to-date implementation should follow and the projects that implement it.", ""]
    for fam, metrics in index.families_with_metrics():
        lines += [f"## {fam['name']}", ""]
        if fam.get("summary"):
            lines += [" ".join(fam["summary"].split()), ""]
        rows = []
        for m in metrics:
            current = join_words([index.ref[r]["label"] for r in m["current"]])
            who = ", ".join(_labelled(m["_current_impls"], name)) or "none found"
            rows.append([_metric_link(index, m), m["unit"], current, who])
        lines += _table(["Metric", "Unit", "Current edition", "Implementations of it"], rows) + [""]
    return "\n".join(lines)


LANGUAGE_SECTIONS = [("Python", {"Python"}), ("MATLAB and Octave", {"MATLAB", "Octave"}), ("C and C++", {"C", "C++"}),
                     ("C#", {"C#"}), ("Rust", {"Rust"}), ("Julia", {"Julia"}), ("Pure Data", {"Pure Data"})]


def languages_page(index: Index) -> str:
    name = _namer(index)
    listed = [p for p in index.projects_by_group() if p["_group"] not in ("others", "unknown")]
    lines = ["# Languages", "", _header(index, LANGUAGES), "",
             "Which metrics can be computed from each programming language, and how to use each project from it. "
             "Some projects are written in the language itself, some have a compiled core with an interface for it, "
             "and some are ports of another project.",
             "", "## Coverage by language", "", coverage_table(index), ""]
    for title, langs in LANGUAGE_SECTIONS:
        projects = [p for p in listed if langs & set(p["languages"])]
        if not projects:
            continue
        lines += [f"## {title}", ""]
        rows = []
        for p in projects:
            core = p.get("core") or p["languages"][0]
            lang = sorted(langs & set(p["languages"]))[0]
            how = f"Written in {core}" + ("" if core in langs else f", with a {lang} interface")
            if p.get("based_on"):
                how += f"; based on {index.project[p['based_on']]['name']}"
            how += "."
            if p.get("install"):
                how += f" `{p['install']}`"
            if p.get("language_note"):
                how += " " + " ".join(p["language_note"].split())
            metrics = list(dict.fromkeys(i["_metric"]["name"] + (" (partial)" if i.get("partial") else "")
                                         for i in p["_impls"]
                                         if i["reference"] in i["_metric"]["current"] and i["status"] == "available"
                                         and not i.get("_via")))
            group = GROUP_NAMES[p["_group"]]
            flags = ([group] if p["_group"] in ("newly-released", "developing", "legacy") else []) + (
                [licence_flag(p)] if licence_flag(p) else [])
            rows.append([name(p) + (f" ({', '.join(flags)})" if flags else ""), how,
                         ", ".join(metrics) or "older editions or unreleased code only"])
        lines += _table(["Project", "How it is used", "Current editions it implements"], rows) + [""]
    lines += ["## Calling code across languages", "",
              "- MATLAB code from Python: the MATLAB Engine API for Python "
              "(https://www.mathworks.com/help/matlab/matlab-engine-for-python.html) runs MATLAB functions from "
              "Python and needs a MATLAB installation and licence. This is how SQAT or the Auditory Modeling Toolbox "
              "can be used from Python. Without MATLAB, there are Python ports: pySQAT of SQAT, and torch_amt and "
              "NumpyLibforPsychoAcoustic of some AMT loudness models.",
              "- Octave code from Python: oct2py (https://pypi.org/project/oct2py/) runs GNU Octave functions from "
              "Python, without a MATLAB licence.",
              "- Python packages from MATLAB: MATLAB can call Python libraries directly "
              "(https://www.mathworks.com/help/matlab/call-python-libraries.html), for example MoSQITo.",
              "- C libraries from other languages: through ctypes or cffi in Python, ccall in Julia, or the foreign "
              "function interface of Rust and most other languages. MetaSona's Python package loads its C library "
              "this way, and soneflow has a C interface.",
              "- Python from Julia: PythonCall.jl (https://github.com/JuliaPy/PythonCall.jl).", ""]
    return "\n".join(lines)


def ai_page(index: Index) -> str:
    intro, sections = ai_guide(index)
    lines = ["# For AI agents and language models", "", _header(index, AI), "", intro, ""]
    for _, heading, items in sections:
        lines += [f"## {heading}", ""] + [f"- {item}" for item in items] + [""]
    return "\n".join(lines)


def validation_page(index: Index) -> str:
    status, intro, sections = validation_guide(index)
    repo = index.site["repository"]
    lines = ["# Independent validation", "", _header(index, VALIDATION_PAGE), "", f"*{status}.*", "", intro, ""]
    if index.runs:
        lines += _runs_hub(index)
    for anchor, heading, paragraph, items, closing in sections:
        lines += [f"## {heading}", "", paragraph, ""] + ([f"- {item}" for item in items] + [""] if items else [])
        if closing:
            lines += [closing, ""]
        if anchor in VALIDATION_FORMS:
            template, label = VALIDATION_FORMS[anchor]
            lines += [f"[{label}]({repo}/issues/new?template={template}) (you need a GitHub account)", ""]
    return "\n".join(lines)


def commercial_page(index: Index) -> str:
    """Markdown twin of the guide to contributing results of commercial software."""
    lead, sections = commercial_guide(index)
    lines = ["# Contribute results of commercial software", "", _header(index, COMMERCIAL_PAGE), "", lead, ""]
    for anchor, heading, blocks in sections:
        lines += [f"## {heading}", ""]
        for block in blocks:
            if isinstance(block, str):
                lines += [block, ""]
            elif isinstance(block, list):
                lines += [f"- {item}" for item in block] + [""]
            else:
                lines += _table(*block) + [""]
        if anchor in VALIDATION_FORMS:
            template, label = VALIDATION_FORMS[anchor]
            lines += [f"[{label}]({index.site['repository']}/issues/new?template={template}) (you need a GitHub "
                      "account)", ""]
    return "\n".join(lines)


def _summary(x: dict | None, q: dict, sign: bool = True) -> str:
    """Markdown twin of a cell of the summary tables: typical · largest, and how many of the samples
    compared are marked."""
    if not x:
        return "—"
    text = f"{fmt_diff(x['typical'], sign, x['unit'])} · {fmt_largest(x, sign)}"
    more = [marked_count(x)] if x["marked"] else []
    more += [only_count(x, q)] if sum(x.get("only", ())) else []
    return text + (f" ({'; '.join(more)})" if more else "")


def _against_median(index: Index, r: dict) -> list[str]:
    """Markdown twin of the table of each implementation against the median of all."""
    name = _namer(index)
    rows = [[f"{name(run['project'])} {run['result']['version']}"]
            + [_summary(run["summary"].get(q["id"]), q) for q in r["quantities"]] for run in r["runs"]]
    return _table(["Implementation"] + [f"{q['name']} (typical · largest)" for q in r["quantities"]], rows) + [""]


def _pairs(r: dict) -> list[str]:
    """Markdown twin of the table of every two implementations."""
    rows = []
    for n, a in enumerate(r["runs"]):
        for b in r["runs"][n + 1:]:
            ia, ib = a["result"]["runner"], b["result"]["runner"]
            rows.append([f"{run_name(b)} against {run_name(a)}"]
                        + [_summary(r["pairs"][q["id"]].get((ia, ib)), q) for q in r["quantities"]])
    return _table(["Pair"] + [f"{q['name']} (typical · largest)" for q in r["quantities"]], rows) + [""]


def _checks(index: Index, r: dict, sid: str) -> list[str]:
    """Markdown twin of the table of each implementation against the values of a standard or of a definition."""
    name = _namer(index)
    by_q = r["checks"][sid]
    src = r["sources"].get(sid, {})
    qs = [q for q in r["quantities"] if q["id"] in by_q]
    test = "test signal" if src.get("kind") == "standard" else "sample"
    head = ["Implementation"]
    for q in qs:
        n = max(c["n"] for c in by_q[q["id"]].values())
        tol = max(c["tolerance"] for c in by_q[q["id"]].values())
        head.append(f"{q['name']} ({plural(tol, 'sample')} with a tolerance)" if tol else
                    f"{q['name']} ({plural(n, test)}" + (", no tolerance)" if src.get("kind") == "standard" else ")"))
    rows = []
    for run in r["runs"]:
        row = [f"{name(run['project'])} {run['result']['version']}"]
        for q in qs:
            c = by_q[q["id"]].get(run["result"]["runner"])
            if not c:
                row.append("—")
                continue
            text = fmt_largest(c)
            if c["tolerance"]:
                outside = c["tolerance"] - c["within"]
                text += ", all within the tolerance" if not outside else f", {outside} outside the tolerance"
            row.append(text)
        rows.append(row)
    return _table(head, rows) + [""]


def run_line(index: Index, i: dict, named: bool = False) -> str:
    """LISQM's run of the code of one row, set apart from what its project states: its differences from the median
    of all, its check against a standard's reference values, and what to keep in mind."""
    run = i["_run"]
    r = index.runs[run["block"]]
    name = _namer(index)
    what = f" ({i['_metric']['name']})" if named else ""
    preview = " (preview)" if is_preview(index) else ""
    n = samples_run(run)
    bits = [f"{long_date(run['result']['date'])}, {run_name(run)}, {plural(n, 'sound sample')}."]
    qs = [q for q in r["quantities"] if run["summary"].get(q["id"])]
    if len(r["runs"]) < 2 or not qs:
        bits.append(nothing_to_compare(r))
    else:
        parts = []
        for q in qs:
            x = run["summary"][q["id"]]
            text = f"{q['name']} typically {fmt_diff(x['typical'], unit=x['unit'])}, at most {fmt_largest(x)}"
            if x["marked"]:
                where = f"{worst_sample(r, x, q)}; " if x["max"] else ""
                text += f" ({where}{marked_count(x, 'samples')})"
            parts.append(text)
        bits.append(f"From the median of {plural(len(r['runs']), 'implementation')}: " + "; ".join(parts) + ".")
    bits += [x + "." for q in r["quantities"] if (x := found_line(r, q, run))]
    bits += check_lines(r, run)
    related = run_related(run, name)
    if related:
        bits.append(related[:1].upper() + related[1:] + ".")
    if run_octave(run):
        bits.append(run_octave(run))
    if run["errors"]:
        bits.append(f"No value for {run_errors(r, run)}.")
    return (f"**Run by {index.site['name']}{what}{preview}:** {' '.join(bits)} "
            f"[{'Results and charts' if len(r['runs']) > 1 else 'Every value'}]"
            f"({absolute(index, run_path(run['block']))}).")


def _runs_section(index: Index, rs: list[dict]) -> list[str]:
    """Markdown twin of the metric page's section on LISQM's runs: one part per edition that was run."""
    site = index.site["name"]
    preview = " (preview)" if is_preview(index) else ""
    lines = [f"## Run by {site}{preview}", ""]
    for r in rs:
        n = len(r["runs"])
        text = (f"{site} ran {plural(n, 'implementation')} of {r['reference']['label']} on the same "
                f"{plural(len(r['samples']), 'sound sample')}, {run_days(r['runs'])}, with the same settings. "
                f"{spread_short(r)} {check_short(r)}").strip()
        if n == 1:
            text = (f"{site} ran one implementation of {r['reference']['label']} on "
                    f"{plural(len(r['samples']), 'sound sample')}, {run_days(r['runs'])}. "
                    f"{check_short(r)}").strip()
        if len(rs) > 1:
            lines += [f"### {r['reference']['label']}", ""]
        lines += [text, ""]
        if n > 1:
            lines += [f"**Each implementation against the median of all**, over {COMPARED_SAMPLES}:", ""]
            lines += _against_median(index, r)
            lines += ["Neither the median nor any implementation is a reference value: agreement shows that "
                      f"implementations compute the same numbers, not that any of them follows {follows_what(r)}.", ""]
        else:
            lines += [f"{_namer(index)(r['runs'][0]['project'])} {r['runs'][0]['result']['version']} is the only "
                      "implementation of this edition that has been run, so its values are shown without a "
                      "comparison.", ""]
        lines += [f"[Every value{', the charts' if len(r['runs']) > 1 else ''} and the settings]"
                  f"({absolute(index, run_path(r['id']))})", ""]
    return lines


def _runs_hub(index: Index) -> list[str]:
    """Markdown twin of the results part of the Validation page."""
    v = index.validation
    name = _namer(index)
    repo = index.site["repository"]
    overview = runs_overview(index)
    lines = ["## What has been run", "", overview_line(index, overview), ""]
    missing = missing_rows(overview)
    if missing:
        lines += ["Missing: " + "; ".join(
            f"{name(p)} ({len(rows)}: {join_words(list(dict.fromkeys(r['short'] for r in rows)))})"
            for p, rows in missing) + ".", ""]
    lines += [f"[Every project and function, with the reasons]({absolute(index, OVERVIEW_PAGE)})", ""]
    lines += ["## Results by metric", ""]
    rows = []
    for mid, r in index.runs.items():
        here = absolute(index, run_path(mid))
        rows.append([_metric_link(index, r["metric"]), r["reference"]["label"],
                     ", ".join(f"{name(run['project'])} {run['result']['version']}" for run in r["runs"]),
                     run_short(r),
                     f"[{run_links_label(r)}]({here}) · [CSV]({absolute(index, f'validation/{mid}.csv')}) · "
                     f"[JSON]({absolute(index, f'validation/{mid}.json')})"])
    lines += _table(["Metric", "Edition", "Implementations run", "In short", "Results"], rows)
    lines += ["", run_reading(index), ""]

    lines += ["## Not run yet", ""]
    waiting, unexplained = not_run(index)
    if waiting or unexplained:
        lines += [f"Listed implementations that {index.site['name']} has not run, and why. A row is counted here when "
                  "its code is available and no run of it is shown above.", ""]
        for text, rows in waiting:
            lines += [oneline(text), ""] + [f"- {name(p)}: {'; '.join(names)}." for p, names in rows] + [""]
        if unexplained:
            lines += ["Not run yet, with no reason recorded:", ""]
            lines += [f"- {name(p)}: {'; '.join(names)}." for p, names in unexplained] + [""]
    if v.get("stale"):
        lines += ["Run on an earlier set of samples, so not compared until they are run again: "
                  + join_words([f"{index.project[x['project']]['name']} {x['version']}" for x in v["stale"]
                                if x.get("project") in index.project]) + ".", ""]
    lines += [f"A runner for a listed project is welcome: see [validation/README.md]({repo}/blob/main/validation/"
              "README.md).", ""]

    samples = v["samples"].get("samples") or []
    page = absolute(index, SAMPLES_PAGE)
    lines += ["## Sound samples", "", f"Every implementation is given the same inputs, made once from "
              f"{plural(len(samples), 'sound sample')}: calibrated sound pressure in pascals, one channel, 48 kHz. "
              f"They are grouped by what they are. [Every sample]({page}), with where it comes from and its licence, "
              "is on a page of its own.", ""]
    rows = []
    for k in v["samples"].get("classes") or []:
        mine = [s for s in samples if s["_category"]["_class"] is k]
        if mine:
            rows.append([k["name"], ", ".join(f"{c['name']} ({sum(s['category'] == c['id'] for s in mine)})"
                                              for c in k["categories"] if any(s["category"] == c["id"] for s in mine)),
                         str(len(mine))])
    lines += _table(["Class", "Categories", "Samples"], rows) + [""]

    settings = v["settings"]
    lines += ["## Settings", "", "Every implementation receives:", ""]
    lines += [f"- {oneline(x)}" for x in settings.get("input") or []] + [""]
    for spec in settings.get("metrics") or []:
        m = index.metric[spec["metric"]]
        if V.block_id(spec) not in index.runs:
            continue  # nothing has been run against this edition yet
        lines += [f"### {m['name']}, {index.ref[spec['reference']]['label']}", ""]
        lines += [f"- {oneline(x)}" for x in run_settings(spec)] + [""]
        lines += [f"- **{q['name']}**{in_unit(q)}: {oneline(q['text'])}" for q in spec.get("quantities") or []]
        lines += [""]
    lines += ["### How the values are compared", ""]
    lines += [f"- {oneline(x)}" for x in settings.get("comparison") or []] + [""]
    lines += ["## How the runs are made", ""] + [f"- {x}" for x in run_method(index)] + [""]
    return lines


def overview_page(index: Index) -> str:
    """Markdown twin of the page that says what LISQM has run of the list."""
    name = _namer(index)
    overview = runs_overview(index)
    counts = overview_counts(overview)
    codes = lambda names: ", ".join(f"`{n}`" for n in names)  # noqa: E731
    preview = f"Preview of version {preview_version(index)}. " if is_preview(index) else ""
    lines = ["# What has been run", "", _header(index, OVERVIEW_PAGE), "",
             f"*{preview}{runs_byline(index, preview=False)}.*", "", overview_line(index, overview), ""]
    lines += [f"- **{word}** ({counts[s]}): {text}" for s, (word, text) in RUN_STATES.items()] + [""]
    lines += ["## What is missing", ""]
    missing = missing_rows(overview)
    lines += [f"- {name(p)}: " + "; ".join(
        f"{r['impl']['_metric']['name']}, {r['impl']['_ref']['label']}"
        + (f" ({codes(r['other'])})" if r["other"] else "") for r in rows)
        + f". Why: {join_words(list(dict.fromkeys(r['short'] for r in rows)))}." for p, rows in missing] or [
            "Nothing: every entry that computes a metric from a sound has been run."]
    lines += ["", "## Every function", "",
              "The functions are those named in the list. Under a run stand the functions that it calls; the other "
              "ones listed for the same metric, such as those that take a spectrum or a file, are not called "
              "directly. How each function is called, with its arguments, is on the results page. The full reasons "
              f"are on the [Validation page]({absolute(index, VALIDATION_PAGE)}#not-run).", ""]
    for x in overview:
        p = x["project"]
        facts = [", ".join(run["result"]["version"] for run in x["runs"]), ", ".join(p["languages"]),
                 f"{x['n']['run']} of {len(x['rows'])} run"]
        lines += [f"### {p['name']}", "", " · ".join(f for f in facts if f), ""]
        rows = []
        for r in x["rows"]:
            i = r["impl"]
            if r["state"] == "run":
                functions = codes(r["called"])
                if r["other"]:
                    functions += f" ({'not called directly' if r['named'] else 'listed as'}: {codes(r['other'])})"
                state = f"[Run]({absolute(index, run_path(r['run']['block']))})"
                state += f", {r['run']['result']['version']}" if len(x["runs"]) > 1 else ""
                if r["run"]["errors"]:
                    n = plural(len(index.runs[r["run"]["block"]]["samples"]), "sample")
                    state += f"; no value for {len(r['run']['errors'])} of {n}"
            else:
                functions = codes(r["other"]) or "no function named"
                state = f"calls {name(index.project[i['via']])}" if r["state"] == "via" else r["short"]
                state = {"missing": "Missing: ", "via": "", "no": "Not run: "}[r["state"]] + state
                state = state[:1].upper() + state[1:]
            rows.append([_metric_link(index, i["_metric"]), i["_ref"]["label"], functions, state])
        lines += _table(["Metric", "Edition", "Functions", "State"], rows) + [""]
    return "\n".join(lines)


def samples_page(index: Index) -> str:
    """Markdown twin of the page of the sound samples."""
    v = index.validation
    repo = index.site["repository"]
    samples = v["samples"].get("samples") or []
    used = [g for g in v["samples"].get("sources") or [] if any(s["source"] == g["id"] for s in samples)]
    varies = {g["id"]: {f for f in ("licence", "credit", "calibration")
                        if len({repr(s.get(f)) for s in samples if s["source"] == g["id"]}) > 1} for g in used}
    preview = f"Preview of version {preview_version(index)}. " if is_preview(index) else ""
    lines = ["# Sound samples", "", _header(index, SAMPLES_PAGE), "",
             f"*{preview}{plural(len(samples), 'sample')}, {plural(len(used), 'source')}.*", "",
             "Every implementation is given the same inputs, made once from these samples: calibrated sound pressure "
             "in pascals, one channel, 48 kHz. The level is that of the whole input, unweighted. The samples are "
             "grouped by what they are; where each one comes from, with its licence, is under Sources.", ""]
    page = absolute(index, SAMPLES_PAGE)
    for k in v["samples"].get("classes") or []:
        mine = [s for s in samples if s["_category"]["_class"] is k]
        if not mine:
            continue
        lines += [f"## {k['name']} ({plural(len(mine), 'sample')})", ""]
        for c in k["categories"]:
            these = [s for s in mine if s["category"] == c["id"]]
            if not these:
                continue
            moving = ", not stationary" if not c.get("stationary", True) else ""
            lines += [f"### {c['name']} ({len(these)}{moving})", ""]
            rows = []
            for s in these:
                inp = s.get("_input") or {}
                notes = [s["note"]] if s.get("note") else []
                notes += [f"{'Close to' if x.get('close') else 'Same parameters as'} {x['text']}, in "
                          f"{index.ref.get(x['reference'], {}).get('label', x['reference'])}."
                          for x in s.get("same_as") or []]
                notes += [s["outside"]] if s.get("outside") else []
                source = sample_source_short(s, repo, varies.get(s["source"], set()))
                source = source.replace(f"](#src-{s['source']})", f"]({page}#src-{s['source']})")
                rows.append([s["title"] + (f" ({' '.join(oneline(x) for x in notes)})" if notes else ""),
                             f"`{s['id']}`", fmt_seconds(inp["duration"]) if inp.get("duration") else "—",
                             f"{inp['level']:.1f} dB" if inp.get("level") is not None else "—", source])
            lines += _table(["Sample", "Id", "Length", "Level", "Source"], rows) + [""]
    lines += ["## Sources", "", "Where the samples come from, who made or recorded them, and how their files are "
              "read.", ""]
    for g in used:
        these = [s for s in samples if s["source"] == g["id"]]
        lines += [f"### {g['name']} ({plural(len(these), 'sample')})", "", oneline(g["text"]), ""]
        first = these[0]
        facts = []
        if "licence" not in varies[g["id"]]:
            facts.append("Licence: " + LICENCE_WORDS.get(first.get("licence") or "CC0-1.0",
                                                         first.get("licence") or "CC0"))
        if first.get("credit") and "credit" not in varies[g["id"]]:
            facts.append("Credit: " + oneline(first["credit"]))
        cal = first.get("calibration") or {}
        if cal.get("pa_per_full_scale") and "calibration" not in varies[g["id"]]:
            facts.append(f"Calibration: {cal['pa_per_full_scale']:g} Pa per full scale"
                         + (f" ({oneline(cal['note'])})" if cal.get("note") else ""))
        if facts:
            lines += [". ".join(f.rstrip(".") for f in facts) + ".", ""]
    lines += ["## Data", "", f"[Every sample (CSV)]({absolute(index, 'validation/samples.csv')}) · "
              f"[Every sample (JSON)]({absolute(index, 'validation/samples.json')}) · "
              f"[samples.yaml]({repo}/blob/main/data/validation/samples.yaml) · "
              f"[the checksums of the inputs]({repo}/blob/main/data/validation/inputs.json)", ""]
    return "\n".join(lines)


def run_page(index: Index, mid: str) -> str:
    """Markdown twin of the results page of one metric: the summary and every value (no charts)."""
    r = index.runs[mid]
    m = r["metric"]
    name = _namer(index)
    site = index.site["name"]
    repo = index.site["repository"]
    label = r["reference"]["label"]
    preview = f"Preview of version {preview_version(index)} · " if is_preview(index) else ""
    samples = absolute(index, SAMPLES_PAGE)
    single = len(r["runs"]) == 1  # one implementation: its values are listed, with nothing to compare them with
    lines = [f"# {r['name']}: results of {site}'s runs", "", _header(index, run_path(mid)), "",
             f"*{preview}{label} · run {run_days(r['runs'])} · {plural(len(r['runs']), 'implementation')} · "
             f"{plural(len(r['samples']), 'sound sample')}*", "",
             f"{run_lead(r, site)} {check_short(r)}".strip(), "",
             "## Summary", "",
             f"**How to read the numbers.** {run_reading(index, r)} What each project reports about its own validation "
             f"is on the [page of the metric]({absolute(index, metric_path(m))}#validation).", ""]
    spread = [spread_line(r, q) for q in r["quantities"]]
    if any(spread):
        lines += ["### How far apart the implementations are", "",
                  f"For each sample, its largest value against its smallest, {difference_of(r, 'their mean')}:", ""]
        lines += [f"- {x}." for x in spread if x] + [""]
    found = [(q, x) for q in r["quantities"] if (x := found_line(r, q))]
    if found:
        lines += [f"### In how many samples {nothing_found(found[0][0])} is found", ""]
        lines += [f"- {x}." for _, x in found] + [""]
    for sid in r["checks"]:
        src = r["sources"].get(sid, {})
        words = REFERENCES[src.get("kind")]
        lines += [f"### {words['check']}", "", f"**{src.get('name', sid)}**: "
                  + ("the difference of the implementation from " if single and src.get("kind") == "definition" else
                     "the largest difference of the implementation from " if single else
                     "the largest difference of each implementation from ") + words["from"] + ".", ""]
        lines += _checks(index, r, sid)
        lines += [words["note"], ""]
    if len(r["runs"]) > 1:
        lines += ["### Each implementation against the median of all", "",
                  f"The typical and the largest difference of each implementation from the median, over "
                  f"{COMPARED_SAMPLES}, and on how many of them it is marked.", ""]
        lines += _against_median(index, r)
        lines += ["### Every two implementations", "", "The difference of the first from the second, sample by "
                  f"sample, {difference_of(r, 'their mean')}: typical and largest.", ""]
        lines += _pairs(r)
    notes = [f"- {name(run['project'])}: {run_related(run, name)}." for run in r["runs"] if run_related(run, name)]
    notes += [f"- {name(run['project'])} returned no value for {run_errors(r, run)}."
              for run in r["runs"] if run["errors"]]
    if notes:
        lines += notes + [""]

    differences = r["spec"].get("differences") or []
    if differences:
        lines += (["## What the code does", "", f"As its code and documentation show. {site} gives these as facts.",
                   ""] if single else
                  ["## Before you compare the numbers", "", "What the code of the implementations does differently, "
                   f"as their code and documentation show. {site} gives these as facts; unless it says so, it "
                   "has not tested whether they explain the differences above.", ""])
        lines += [f"- {oneline(x)}" for x in differences] + [""]
        origins = origins_line(r, name)
        if origins:
            lines += [origins, ""]

    if r["published"]:
        lines += ["## Reference and published values", "", published_intro(r), ""]
        order = {"standard": 0, "definition": 1, "calculated": 2, "dataset": 3}
        by_source: dict[str, list[dict]] = {}
        for q in r["quantities"]:
            for x in r["published"].get(q["id"]) or []:
                by_source.setdefault(x["source"], []).append({**x, "_q": q})
        for sid in sorted(by_source, key=lambda k: (order.get(r["sources"].get(k, {}).get("kind"), 4), k)):
            src = r["sources"].get(sid, {})
            kind = src.get("kind")
            words = REFERENCES.get(kind, {"title": "Computed by the authors of a dataset"})
            heading = words["title"]
            lead = f"[{src.get('name', sid)}]({src['url']}). " if src.get("url") else ""
            head = src.get("name", sid)
            head = head[:1].lower() + head[1:] if head.startswith("The ") else head
            lines += [f"### {heading}: {head}", "", f"{lead}{oneline(src.get('text', ''))}", ""]

            def sample(x: dict) -> str:
                return (f"[{x['_sample']['title']}]({samples}#s-{x['sample']})"
                        + (f" ({oneline(x['note'])})" if x.get("note") else ""))

            if kind == "dataset":
                rows = [[sample(x), x["_q"]["name"], f"{x['value']:.6g}", fmt_value(x["_median"], x["_q"]),
                         fmt_ratio(x["value"], x["_median"])] for x in by_source[sid]]
                lines += _table(["Sample", "Quantity", "Published", "Median of the implementations",
                                 "Published ÷ median"], rows) + [""]
                continue
            for q in r["quantities"]:
                entries = [x for x in by_source[sid] if x["_q"] is q]
                if not entries:
                    continue
                rows = []
                for x in entries:
                    value = ((fmt_value(x["value"], q) if q.get("level") else f"{x['value']:.6g}")
                             + (f" ({x['low']:.6g} to {x['high']:.6g})" if "low" in x else ""))
                    row = [sample(x), value]
                    for run in r["runs"]:
                        rid = run["result"]["runner"]
                        row.append(fmt_diff(x["_diff"][rid], unit=x["_unit"])
                                   + (", outside" if x["_within"].get(rid) is False else "") if rid in x["_diff"] else
                                   q["none"] if rid in r["absent"][q["id"]].get(x["sample"], []) else "—")
                    rows.append(row)
                lines += [f"**{q['name']}**{in_unit(q)}: each value as its difference from the {words['value']}.", ""]
                lines += _table(["Sample", words["column"]]
                                + [run_name(run) for run in r["runs"]], rows) + [""]
            lines += [words["note"], ""]

    lines += ["## Values", "", "The value that the implementation returned for each sample." if single else
              "For each sample: the median of all the implementations, then each value with its difference from the "
              "median.", ""]
    for q in r["quantities"]:
        lines += [f"### {q['name']}{in_unit(q)}", ""]
        if q.get("text"):
            lines += [oneline(q["text"]), ""]
        rows = []
        for s in r["samples"]:
            values = r["table"][q["id"]].get(s["id"], {})
            flag = sample_flag(s, q, r)
            row = [s["title"] + (f" ({flag})" if flag else "")]
            row += ([] if single else [fmt_value(r["median"][q["id"]].get(s["id"]), q)])
            tones = r["frequency"][q["id"]].get(s["id"], {})
            for run in r["runs"]:
                rid = run["result"]["runner"]
                tone = f", {fmt_frequency(tones[rid])}" if rid in tones else ""
                if rid in values and single:
                    row.append(fmt_value(values[rid], q) + tone)
                elif rid in values:
                    d = r["diff"][q["id"]].get(s["id"], {}).get(rid)
                    row.append(fmt_value(values[rid], q)
                               + (f" ({fmt_diff(d, unit=V.diff_unit(q))})" if d is not None else "") + tone)
                elif rid in r["absent"][q["id"]].get(s["id"], []):
                    row.append(q["none"])
                else:
                    row.append("no value" if s["id"] in run["errors"] else "—")
            rows.append(row)
        lines += _table(["Sample"] + ([] if single else ["Median"]) + [run_name(run) for run in r["runs"]],
                        rows) + [""]

    errors = error_rows(r)
    if errors:
        lines += ["## No value returned", "", "Where an implementation raised an error or returned something that is "
                  f"not a finite number, {site} records no value. The message is the error, or that of {site}'s "
                  "check of the output.", ""]
        lines += [f"- {run_name(run)}, {title}: `{msg}`" for run, title, msg in errors] + [""]

    lines += ["## How the implementation was called" if single else "## How each implementation was called", ""]
    rows = []
    for run in r["runs"]:
        res = run["result"]
        src = res.get("source") or {}
        where = src.get("package") or (f"{src.get('git', '')} at {str(src.get('commit', ''))[:12]}"
                                        if src.get("git") else src.get("url") or src.get("archive", ""))
        env = run_environment(run) + (" (not in MATLAB)" if run_octave(run) else "")
        rows.append([f"{name(run['project'])} {res['version']} ({where})", env,
                     "; ".join(f"{call_label(k)}: `{c}`" for k, c in run["calls"].items()),
                     f"[runner]({repo}/tree/main/validation/runners/{res['runner']})"])
    lines += _table(["Implementation", "Run in", "Calls", "Code"], rows) + [""]
    series = series_note(r, site)
    words = join_words([f"`{word}`{' is' if n == 0 else ''} {text}" for n, (word, text) in enumerate(call_words(r))])
    lines += [f"{words}.{series}", "",
              f"Maintain {'this project' if single else 'one of these projects'}? If a call, a version or a "
              "setting is wrong, please say so: "
              f"[suggest a correction on GitHub]({repo}/issues/new?template=validation-correction.yml&title="
              f"{quote('Validation correction: ' + r['name'])}&page={quote(absolute(index, run_path(mid)), safe='')})"
              " (you need a GitHub account). Everything sent this "
              "way is public.", ""]
    lines += ["## Settings", ""] + [f"- {oneline(x)}" for x in run_settings(r["spec"])] + [""]
    lines += [f"What every implementation receives, the sound samples and how the runs are made: [Independent "
              f"validation]({absolute(index, VALIDATION_PAGE)}#settings).", ""]
    lines += ["## Data", "", f"[Every value (CSV)]({absolute(index, f'validation/{mid}.csv')}) · "
              f"[Every value (JSON)]({absolute(index, f'validation/{mid}.json')}) · "
              f"[The sound samples (CSV)]({absolute(index, 'validation/samples.csv')}) · "
              f"[The results of each runner]({repo}/tree/main/data/validation/results)", ""]
    lines += [f"- `{k}`: {t}" for k, t in csv_fields(r)] + [""]
    inputs = index.validation.get("inputs") or {}
    cite = (f"{site} {index.site.get('version', '')}"
            + (f" (preview of {preview_version(index)})" if is_preview(index) else "")
            + f". {m['name']} ({label}): results of {site}'s runs, run {run_days(r['runs'])}."
            + (f" Inputs: set {inputs['set_sha256'][:16]}." if inputs.get("set_sha256") else "")
            + f" {absolute(index, run_path(mid))}")
    lines += ["### Cite these results", "", cite, ""]
    harness = sorted({run["result"].get("harness", "") for run in r["runs"]} - {""})
    if harness:
        lines += ["Made with the harness at " + join_words([f"[`{h[:7]}`]({repo}/tree/{h}/validation)"
                                                            for h in harness]) + ".", ""]
    return "\n".join(lines)


def _planned(index: Index) -> list[str]:
    planned = index.site.get("planned") or []
    if not planned:
        return []
    lines = ["## In the future", ""]
    for p in planned:
        more = f" [Read more and take part]({index.site['base_url']}{md_twin(p['page'])})." if p.get("page") else ""
        lines.append(f"- **Version {p['version']}: {p['title']}.** {oneline(p['text'])}{more}")
    return lines + [""]


GROUP_HEADINGS = [("established", "Established projects"), ("newly-released", "Newly released projects"),
                  ("developing", "Developing projects"), ("legacy", "Legacy projects")]
OTHERS = GROUPS["others"] + " They are not listed under the metrics."


def _calls(p: dict) -> list[str]:
    """The listed projects that a tool under Others calls."""
    return list(dict.fromkeys(i["_via"]["name"] for i in p["_impls"] if i.get("_via")))


def projects_page(index: Index) -> str:
    name = _namer(index)
    lines = ["# Projects", "", _header(index, PROJECTS), "",
             f"{plural(len(index.projects), 'project')}. "
             + highlighted(index.super_projects(), lambda p: p["name"]) + " are in bold and come first, followed by "
             "the other established projects, then newly released, developing and legacy projects. Tools that only "
             "call another project's implementation are listed under Others, and projects whose code could not be "
             "opened under Status unknown. The project map shows how the projects are connected: "
             f"{absolute(index, MAP)}", ""]
    for key, title in GROUP_HEADINGS:
        projects = index.group(key)
        if not projects:
            continue
        lines += [f"## {title}", "", GROUPS[key], ""]
        rows = [[name(p), ", ".join(p["languages"]),
                 PROJECT_KINDS[p["kind"]], p["license"], release_text(p), p["_last_commit"] or "unknown",
                 activity_text(p), ", ".join(m["name"] + (f" ({IMPL_STATUS.get(state, state)})" if state else "")
                                             for m, state in covers(p))]
                for p in projects]
        lines += _table(["Project", "Language", "Kind", "Licence", "Latest release", "Last commit", "Activity",
                         "Covers"], rows) + [""]
    others = index.others()
    if others:
        lines += ["## Others", "", OTHERS, ""]
        rows = [[name(p), ", ".join(p["languages"]),
                 PROJECT_KINDS[p["kind"]], p["license"], release_text(p), p["_last_commit"] or "unknown",
                 activity_text(p), join_words(_calls(p))] for p in others]
        lines += _table(["Project", "Language", "Kind", "Licence", "Latest release", "Last commit", "Activity",
                         "Calls"], rows) + [""]
    unknown = index.group("unknown")
    if unknown:
        lines += ["## Status unknown", "", GROUPS["unknown"], ""]
        rows = [[name(p), ", ".join(p["languages"]),
                 PROJECT_KINDS[p["kind"]], p["license"], ACCESS[p["access"]], first_sentence(p["claim"])]
                for p in unknown]
        lines += _table(["Project", "Language", "Kind", "Licence", "Why unknown", "Claims"], rows) + [""]
    return "\n".join(lines)


def map_page(index: Index) -> str:
    """Markdown twin of the project map: the same relations, in words."""
    rel = RL.relations(index)
    name = _namer(index)
    lines = ["# Project map", "", _header(index, MAP), "",
             "Each line of the map joins two projects: code ported or adapted from another project, the author's own "
             "code moved between projects, a project that uses another one at run time, results checked against "
             "another project, or a shared contributor. The lines come from the implementation rows on the project "
             "pages. On the web page, arrows point from the source to the project that uses it, and a check points "
             "from the project to the one it checked its results against.", "",
             "## Kinds of line", ""]
    lines += [f"- **{kind_name}.** {text}" for _, kind_name, text in RL.KINDS] + [""]
    lines += _relation_lines(index, rel, "##")
    alone = RL.alone(index, rel)
    if alone:
        lines += [f"On the map without a line, as no relation is recorded for {'it' if len(alone) == 1 else 'them'}: "
                  + join_words([name(p) for p in alone]) + "."]
    unknown = index.group("unknown")
    if unknown:
        whose = "its" if len(unknown) == 1 else "their"
        lines += ["", f"Left out, as {whose} code could not be opened: " + join_words([name(p) for p in unknown]) + "."]
    return "\n".join(lines).rstrip("\n") + "\n"


def standards_page(index: Index) -> str:
    lines = ["# Standards and models", "", _header(index, STANDARDS), "",
             "All documents the list refers to, newest first. Each implementation in the list is tied to one of "
             "these editions. They are also available as BibTeX, together with the papers that describe the listed "
             f"software: {index.site['base_url']}{BIBTEX}", ""]
    docs = [r for r in index.references if r["kind"] not in ("paper", "book", "thesis")]
    papers = [r for r in index.references if r["kind"] in ("paper", "book", "thesis")]
    for title, refs in (("Standards and regulations", docs), ("Model papers, books and theses", papers)):
        lines += [f"## {title}", ""]
        rows = []
        for r in sorted(refs, key=lambda r: (str(r.get("date") or "9999"), r["label"]), reverse=True):
            rows.append([month(r.get("date")) or "—", _ref_link(r), plain(r["title"]), ref_status(r),
                         ", ".join(_metric_link(index, m) for m in r["_metrics"])])
        lines += _table(["Date", "Document", "Title", "Status", "Used by"], rows) + [""]
    return "\n".join(lines)


def updates_page(index: Index) -> str:
    lines = ["# Updates", "", _header(index, UPDATES), ""] + _planned(index)
    for u in index.updates:
        lines += [f"## {long_date(u['date'])}: {u['title']}", "", u["body"].strip(), ""]
    return "\n".join(lines)


def about_page(index: Index) -> str:
    site = index.site
    lines = [f"# About {site['name']}", "", _header(index, ABOUT), ""]
    if site.get("about_story"):
        def absolute_links(text: str) -> str:  # and super projects in bold, as everywhere
            text = re.sub(r"\]\((?!https?://)([^)\s]+)\)", lambda m: f"]({site['base_url']}{m.group(1)})", text)

            def bold(m: re.Match[str]) -> str:
                p = index.project.get(m.group(2))
                return f"**{m.group(0)}**" if p and p["_super"] else m.group(0)
            return re.sub(r"(?<!\*\*)\[([^\]]+)\]\([^)\s]*projects/([a-z0-9-]+)\.(?:html|md)\)", bold, text)
        lines += [absolute_links(" ".join(site["about_lead"].split())), "",
                  f"{site['name']} stands for {site['title']}. {name_note(site, bool(index.runs))}", "",
                  f"## Why I built {site['name']}", "", absolute_links(site["about_story"].strip()), "",
                  f"— {site['maintainer']['name']}", ""]
    else:
        lines += [introduce(site), "", name_note(site, bool(index.runs)), ""]
    lines += ["## What is included", "",
              "The list includes open-source code that computes a psychoacoustic metric and says which model or "
              "standard edition it follows. Quantities: "
              + join_words([f["name"].lower() for f in index.families]) + ". "
              "Not included: LUFS / ITU-R BS.1770, speech intelligibility, codec quality metrics (PEAQ, PESQ, "
              "ViSQOL), psychophysics experiment software, music sensory-dissonance models, feature extractors "
              "whose loudness or sharpness follow no named psychoacoustic model, and closed-source tools. The ISO "
              "532 reference programs (free to download, not modifiable) are described on the standards' entries. "
              f"Reviewed exclusions are listed with reasons in {site['repository']}/blob/main/data/ignored.yaml.", ""]
    lines += ["## How entries are checked", "",
              "Each entry is written from the project's own README, documentation, release notes, licence file "
              "and package metadata, with links to those sources. "
              + claims_not_tests(index, f"[Validation]({site['base_url']}{md_twin(VALIDATION_PAGE)})")
              + " Repository dates, releases and package versions are refreshed monthly "
              "by a GitHub Action, which also searches for new candidate projects and watches the standards "
              "bodies for new editions. A person reviews the findings before anything is added.", ""]
    lines += ["## Status of an implementation", ""]
    lines += _table(["Value", "Meaning"], [[IMPL_STATUS[k], v] for k, v in IMPL_STATUS_LONG.items()]) + [""]
    lines += ["## Validation evidence", "",
              "Validation is recorded as each project states it. When a project says what it compared its results "
              "with (MoSQITo, SQAT, the model authors' code or commercial software), the list names it, and the "
              "project page gives the details under *How it was validated*. Two implementations that agree compute "
              "the same values, but an error they share goes unnoticed.", ""]
    lines += _table(["Value", "Meaning"], [[VALIDATION[k], v] for k, v in VALIDATION_LONG.items()]) + [""]
    lines += ["## Standing of a project", "",
              GROUP_RULE + ": " + highlighted(index.super_projects(), lambda p: p["name"])
              + ". They are never listed as legacy, and neither are reference programs published with a standard.", ""]
    lines += _table(["Group", "Meaning"], [[GROUP_NAMES[k], v] for k, v in GROUPS.items()]) + [""]
    lines += ["## Kinds of project", "",
              "The kind says what a project is for someone who wants to use it. Each project page names it.", ""]
    lines += _table(["Kind", "Meaning"], [[PROJECT_KINDS[k], v] for k, v in KINDS.items()]) + [""]
    lines += ["## Leads not yet verified", "",
              "Candidates that may belong in the list but could not be checked yet. Nothing here has been "
              "confirmed.", ""]
    lines += [f"- [{l['name']}]({l['url']}) ({', '.join(l.get('languages') or [])}): {oneline(l['claim'])} {oneline(l['why'])}"
              for l in index.leads] + [""]
    lines += ["Not listed because they are closed source: MATLAB Audio Toolbox, HEAD acoustics ArtemiS SUITE, "
              "Simcenter Testlab, HBK BK Connect and Ansys Sound.", ""]
    lines += ["## Machine-readable data", "",
              f"- [index.json]({site['base_url']}index.json): the whole index as JSON",
              f"- [llms.txt]({site['base_url']}llms.txt) and [llms-full.txt]({site['base_url']}llms-full.txt): "
              "summaries for language models",
              f"- [feed.xml]({site['base_url']}feed.xml): Atom feed of updates",
              f"- [{BIBTEX}]({site['base_url']}{BIBTEX}): every standard, model paper and software paper, as BibTeX",
              f"- Source data and schema: {site['repository']}/tree/main/data", ""]
    if site.get("cloudflare_analytics_token"):
        lines += ["Visits to the website are counted with Cloudflare Web Analytics, which sets no cookies.", ""]
    lines += ["## Contributing and citing", "",
              f"Corrections and new projects are welcome through issues or pull requests: {site['repository']}. "
              "To cite the list, use the CITATION.cff file in the repository, and cite the implementations you "
              "used as each project page says under *How to cite*. The standards and papers are in "
              f"{site['base_url']}{BIBTEX}.", "",
              "## Licence", "",
              f"The data and the text (the list, the website, the README, llms.txt and index.json) are released under "
              f"{licence_names(site)[0]} ({site['license_url']}): {licence_terms(site)}. The code that builds the "
              f"website is released under the {licence_names(site)[1]} licence ({site['repository']}/blob/main/LICENSE). "
              "The listed projects have their own licences.", "",
              site["credit"], ""]
    return "\n".join(lines)


def faq_page(index: Index) -> str:
    lines = ["# Frequently asked questions", "", _header(index, FAQ), "",
             "Questions, corrections and suggestions are welcome as GitHub issues: "
             f"{index.site['repository']}/issues/new", ""]
    for q, a in faq(index, _namer(index), lambda m: _metric_link(index, m, m["title"]), _plain,
                    lambda target, label: f"[{label}]({absolute(index, target)})"):
        lines += [f"## {q}", "", a, ""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------------- LLM files

def llms_txt(index: Index) -> str:
    site = index.site
    twin = _namer(index, lambda p: f"{site['base_url']}{md_twin(project_path(p))}")
    lines = [f"# {site['name']}: {site['title']}", "", f"> {plain(site['description'])}", "",
             f"Data as of {index.as_of()}. {plural(len(index.metrics), 'metric')}, "
             f"{plural(len(index.projects), 'project')}, languages: {', '.join(index.languages())}. Each "
             "implementation is tied to the standard edition or model paper it follows, with its validation "
             "evidence as stated by the project. Repository and package metadata are refreshed monthly. "
             "Implementations are listed with established projects first, "
             + highlighted(index.super_projects(), lambda p: p["name"]) + " at the top and in bold. Projects marked "
             "(newly released) were "
             "first released less than about a year ago and are not yet seen to be widely used in the community; projects "
             "marked (legacy) are archived or have had no commit for three years or more.", "",
             site["credit"], ""]
    for fam, metrics in index.families_with_metrics():
        lines += [f"## {fam['name']}", ""]
        for m in metrics:
            current = join_words([index.ref[r]["label"] for r in m["current"]])
            projects = ", ".join(_labelled(m["_current_impls"], lambda p: p["name"])) or "none found"
            lines.append(f"- [{m['title']}]({site['base_url']}{md_twin(metric_path(m))}): current edition "
                         f"{current}; implementations: {projects}")
        lines.append("")
    lines += ["## Projects", ""]
    for p in index.projects_by_group():
        if p["_group"] in ("others", "unknown"):
            continue
        group = {"newly-released": "newly released (not yet seen to be widely used)", "legacy": legacy_label(p)}.get(p["_group"], p["_group"])
        if p.get("highlight"):
            group += ", " + p["highlight"]
        lines.append(f"- {twin(p)}: {', '.join(p['languages'])}; {group}; {first_sentence(p['summary'])}")
    if index.others():
        lines += ["", "## Others", "", OTHERS, ""]
        for p in index.others():
            lines.append(f"- {twin(p)}: "
                         f"{', '.join(p['languages'])}; calls {join_words(_calls(p))}"
                         + ("; newly released (not yet seen to be widely used)" if p["standing"] == "newly-released" else "")
                         + f"; {first_sentence(p['summary'])}")
    if index.group("unknown"):
        lines += ["", "## Status unknown", "", GROUPS["unknown"], ""]
        for p in index.group("unknown"):
            lines.append(f"- {twin(p)}: "
                         f"{', '.join(p['languages'])}; {ACCESS[p['access']].rstrip('.').lower()}; claims: "
                         f"{first_sentence(p['claim'])}")
    planned = next((str(p["version"]) for p in site.get("planned") or [] if p.get("page") == VALIDATION_PAGE), "0.7")
    lines += ["", "## Data", "",
              f"- [index.json]({site['base_url']}index.json): the complete index as JSON",
              f"- [{BIBTEX}]({site['base_url']}{BIBTEX}): every standard, model paper and software paper as BibTeX",
              f"- [llms-full.txt]({site['base_url']}llms-full.txt): all pages in one Markdown file",
              f"- [Data schema]({site['repository']}/blob/main/data/SCHEMA.md)", "",
              "## Optional", "",
              f"- [For AI agents]({site['base_url']}{md_twin(AI)}): how to retrieve, read and cite this list",
              f"- [Metrics]({site['base_url']}{md_twin(METRICS)}): every metric with its current edition",
              f"- [Languages]({site['base_url']}{md_twin(LANGUAGES)}): coverage and calling details by language",
              f"- [Project map]({site['base_url']}{md_twin(MAP)}): code ported or adapted from another project, use "
              "at run time, results checked against another project, and shared contributors",
              f"- [Frequently asked questions]({site['base_url']}{md_twin(FAQ)})",
              f"- [About]({site['base_url']}{md_twin(ABOUT)}): scope, how entries are checked, definitions and data access",
              f"- [Standards timeline]({site['base_url']}{md_twin(STANDARDS)})",
              f"- [Updates]({site['base_url']}{md_twin(UPDATES)})",
              *([f"- [Independent validation]({site['base_url']}{md_twin(VALIDATION_PAGE)}): {site['name']}'s own runs "
                 "of the implementations on the same sound samples"
                 + (f" (a preview of version {planned})" if (index.validation.get("settings") or {}).get("status")
                    == "preview" else "") + "; ideas and sound samples are welcome"]
                + [f"- [{r['name']}: results of {site['name']}'s runs]"
                   f"({site['base_url']}{md_twin(run_path(mid))}): {plural(len(r['runs']), 'implementation')}, "
                   "every value; "
                   f"also as [CSV]({site['base_url']}validation/{mid}.csv) and "
                   f"[JSON]({site['base_url']}validation/{mid}.json)"
                   for mid, r in index.runs.items()]
                + [f"- [What {site['name']} has run]({site['base_url']}{md_twin(OVERVIEW_PAGE)}): every listed project "
                   "and function, run or not, with the reason"]
                + [f"- [Sound samples of {site['name']}'s runs]({site['base_url']}{md_twin(SAMPLES_PAGE)}): what "
                   "each sample is, where it comes from, its licence and its calibration; also as "
                   f"[CSV]({site['base_url']}validation/samples.csv) and "
                   f"[JSON]({site['base_url']}validation/samples.json)"]
                + [f"- [Contribute results of commercial software]({site['base_url']}{md_twin(COMMERCIAL_PAGE)}): which "
                   "files and settings to use, the table to fill in and how to send it"]
                if index.runs else
                [f"- [Independent validation]({site['base_url']}{md_twin(VALIDATION_PAGE)}): planned for version "
                 f"{planned}; ideas and sound samples are welcome"]),
              f"- [Source repository]({site['repository']})", ""]
    return "\n".join(lines)


def llms_full(index: Index) -> str:
    parts = [llms_txt(index), "", "---", "", about_page(index), "", "---", "", faq_page(index)]
    for m in index.metrics:
        parts += ["", "---", "", metric_page(index, m)]
    for p in index.projects_by_group():
        parts += ["", "---", "", project_page(index, p)]
    parts += ["", "---", "", map_page(index), "", "---", "", standards_page(index)]
    return "\n".join(parts).rstrip() + "\n"


# ---------------------------------------------------------------------------------------------- README

def readme_overview(index: Index) -> str:
    head = ["Quantity", "Metric", "Current edition", "Open-source implementations (by language)"]
    return "\n".join(_table(head, overview_rows(index)))


def readme_projects(index: Index) -> str:
    head = ["Project", "Standing", "Language", "Licence", "Latest release", "Last commit", "Activity"]

    def standing(p: dict) -> str:
        group = p["_group"]
        if group == "others":
            return f"other: calls {join_words(_calls(p))}"
        if group == "unknown":
            return "status unknown: code not public"
        if group == "legacy":
            return legacy_label(p)
        if group == "newly-released":
            return NEW_LABEL
        return group + (", " + p["highlight"] if p.get("highlight") else "")

    rows = [[_bold(p, f"[{p['name']}]({p['repository']})"), standing(p),
             ", ".join(p["languages"]), p["license"], release_text(p), p["_last_commit"] or "unknown",
             activity_text(p)]
            for p in index.projects_by_group()]
    return "\n".join(_table(head, rows))


def readme_gaps(index: Index) -> str:
    def item(m: dict) -> str:
        return f"- {_metric_link(index, m, m['title'])}"

    gaps = index.gaps()
    lines = [item(m) for m in gaps] or ["None at the moment."]
    if index.new_only():
        lines += ["", "For the following metrics, the only released implementations of the current edition come "
                  "from newly released projects, not yet seen to be widely used:", ""]
        lines += [item(m) for m in index.new_only()]
    return "\n".join(lines)


def readme_stats(index: Index) -> str:
    return (f"Data as of {index.as_of()}: {plural(len(index.metrics), 'metric')}, "
            f"{plural(len(index.projects), 'project')}, languages: {', '.join(index.languages())}.")


def changelog(index: Index) -> str:
    lines = ["# Changelog", "",
             "Notable changes to the list. This file is generated from `data/updates.yaml`; the same notes are "
             f"on the website ({absolute(index, UPDATES)}) and in its Atom feed.", ""]
    for u in index.updates:
        lines += [f"## {u['date']}: {u['title']}", "", u["body"].strip(), ""]
    return "\n".join(lines)
