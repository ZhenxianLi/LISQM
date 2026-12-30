"""Machine-readable output: index.json, references.bib, the Atom feed, sitemap.xml, robots.txt, the values of
LISQM's own runs (validation/<metric>.json and .csv) and their sound samples (validation/samples.json and .csv)."""

from __future__ import annotations

import json
import math
import re
from xml.sax.saxutils import escape as xml_escape

from . import validation as V
from .data import ACCESS, GROUPS, IMPL_STATUS_LONG, KINDS, STANDING, VALIDATION_LONG, Index, update_anchor
from .describe import coverage, is_preview, preview_version, run_days, run_settings
from .paths import (ABOUT, AI, COMMERCIAL_PAGE, FAQ, HOME, LANGUAGES, MAP, METRICS, OVERVIEW_PAGE, PROJECTS, SAMPLES_PAGE, STANDARDS,
                    UPDATES, VALIDATION_PAGE,
                    absolute, metric_path, project_path, run_path)
from .text import blocks, date_str, plain


def _clean(d: dict) -> dict:
    """Drop derived ('_') keys and empty values, and turn dates into strings."""
    out = {}
    for k, v in d.items():
        if k.startswith("_") or v in (None, "", [], {}):
            continue
        if isinstance(v, dict):
            v = _clean(v)
        elif isinstance(v, list):
            v = [_clean(x) if isinstance(x, dict) else x for x in v]
        elif not isinstance(v, (str, int, float, bool)):
            v = date_str(v)
        out[k] = v
    return out


def _implementation(i: dict) -> dict:
    """An implementation row as exported: its fields, the code it was ported from (also when that comes from the
    project's `based_on`), and how each comparison with related code relates to it."""
    d = {"project": i["_project"]["id"], **_clean({k: v for k, v in i.items() if k != "metric"})}
    if i["_derived_ids"]:
        d["derived_from"] = list(i["_derived_ids"])
    relations = {cid: kind + (f":{origin['id']}" if origin else "") for cid, (kind, origin) in i["_relation"].items()}
    if relations:
        d["comparison_relations"] = relations
    return d


def index_json(index: Index) -> str:
    site = index.site
    metrics = []
    for m in index.metrics:
        d = _clean(m)
        d["url"] = absolute(index, metric_path(m))
        d["coverage"] = coverage(m)
        d["implementations"] = [_implementation(i) for i in m["_impls"]]
        if m["_via_impls"]:  # tools that call one of the implementations above
            d["also_through"] = [_implementation(i) for i in m["_via_impls"]]
        metrics.append(d)
    projects = []
    for p in index.projects_by_group():
        # super_project is the maintainer's display setting (bold and first); only its effect is published.
        d = _clean({k: v for k, v in p.items() if k not in ("manual", "super_project")})
        d["url"] = absolute(index, project_path(p))
        d["last_commit"] = p["_last_commit"]
        d["latest_release"] = p["_release"]
        d["prerelease"] = p["_prerelease"]
        d["activity"] = p["_activity"]
        d["archived"] = p["_archived"]
        d["stars"] = p["_stars"]
        d["group"] = p["_group"]
        if p["_others"]:
            d["calls"] = list(dict.fromkeys(i["_via"]["id"] for i in p["_impls"] if i.get("_via")))
        projects.append(d)
    doc = {
        "name": site["name"],
        "full_name": site["title"],
        "tagline": site["tagline"],
        "version": str(site.get("version", "")),
        "description": plain(site["description"]),
        "url": site["base_url"],
        "repository": site["repository"],
        "license": site["license"],
        "license_url": site["license_url"],
        "code_license": site.get("code_license") or site["license"],
        "maintainer": site["maintainer"],
        "credit": site["credit"],
        "as_of": index.as_of(),
        "schema": f"{site['repository']}/blob/main/data/SCHEMA.md",
        "counts": {"metrics": len(index.metrics), "projects": len(index.projects),
                   "references": len(index.references)},
        "ordering": ("Implementations and projects are listed by group: established, newly released, developing, legacy, "
                     "others, status unknown. Newly released projects were first released less than about a year ago "
                     "and are not yet seen to be widely used in the community. Legacy projects are archived or have had no "
                     "commit for three years or more; the projects with a highlight (shown in bold on the website) "
                     "and reference programs are never legacy. Within each group the projects with a highlight come "
                     "first, then ranked and active ones. Projects in the others group do "
                     "not compute the metrics "
                     "themselves; they call another listed project (listed in calls), and their rows appear under "
                     "also_through instead of implementations. Projects in the unknown group could not be opened "
                     "(access); they list a claim and no implementations."),
        "definitions": {"standing": STANDING, "group": GROUPS, "kind": KINDS, "status": IMPL_STATUS_LONG,
                        "validation": VALIDATION_LONG, "access": ACCESS,
                        "comparison_relations": {
                            "source": "the compared project is the code this implementation was ported from (or "
                                      "that code's own source)",
                            "port": "the compared project was ported from this implementation",
                            "shared:<id>": "both were ported from the same code, the project <id>"},
                        "coverage": {"current": "an available implementation of the current edition",
                                     "new": "an available implementation of the current edition, but only from "
                                            "newly released projects",
                                     "partial": "only unreleased, proposed, older-edition or partial "
                                                "implementations",
                                     "": "none found"}},
        "families": [_clean(f) for f in index.families],
        "metrics": metrics,
        "references": [_clean(r) for r in index.references],
        "projects": projects,
        "gaps": [m["id"] for m in index.gaps()],
        "newly_released_only": [m["id"] for m in index.new_only()],
        "leads": [_clean(l) for l in index.leads],
        "updates": [_clean(u) for u in index.updates],
    }
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"


# ---------------------------------------------------------------------------------------------- BibTeX

BODY_NAMES = {"ISO": "International Organization for Standardization", "DIN": "Deutsches Institut für Normung",
              "Ecma": "Ecma International", "ANSI/ASA": "Acoustical Society of America",
              "IEC": "International Electrotechnical Commission", "ICAO": "International Civil Aviation Organization",
              "FAA": "Federal Aviation Administration", "Nordtest": "Nordtest"}
DOCUMENT_TYPES = {"standard": "Standard", "amendment": "Amendment", "draft": "Draft standard",
                  "technical-specification": "Technical Specification",
                  "publicly-available-specification": "Publicly Available Specification",
                  "regulation": "Regulation", "method": "Method"}
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_BIB_SPECIAL = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
                "_": r"\_", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
# "Moore, B. C. J., Glasberg, B. R., & Baer, T. (1997). Rest" -> authors, year, rest
_CITATION = re.compile(r"^(?P<authors>.+?) \((?P<year>\d{4})[a-z]?\)\. (?P<rest>.+)$")
_INITIALS = re.compile(r"^(?:[A-ZÀ-Ý][a-z]?\.(?:-[A-ZÀ-Ý]\.)?\s?)+$")
_CONFERENCE = re.compile(r"Proceedings of (?!Meetings)|INTER-NOISE|Inter-Noise|Forum Acusticum|DAGA|Euronoise|"
                         r"Convention|Conference|Congress|Jahrestagung", re.IGNORECASE)


def _bib(text: str) -> str:
    """Plain text for a BibTeX field: Markdown emphasis removed, special characters escaped, dashes as TeX."""
    text = " ".join(str(text).replace("*", "").split())
    text = re.sub(r"[\\{}&%$#_~^]", lambda m: _BIB_SPECIAL[m.group(0)], text)
    return text.replace("—", "---").replace("–", "--")


def _bib_title(text: str) -> str:
    """A title with its capitalised words in braces, so that bibliography styles keep them (German nouns,
    acronyms, names); punctuation around a word stays outside. The first word is protected only when it has more
    than one capital."""
    def protect(word: str, first: bool) -> str:
        lead, core, trail = re.fullmatch(r"([(\[\"'“‘]*)(.*?)([)\]\"'”’.,;:!?]*)", word).groups()
        if not core or not re.search(r"[A-ZÀ-Ý]", core) or (first and len(re.findall(r"[A-ZÀ-Ý]", core)) < 2):
            return word
        return f"{lead}{{{core}}}{trail}"
    words = _bib(text).split(" ")
    return " ".join(protect(w, n == 0) for n, w in enumerate(words))


def _bib_authors(text: str) -> str | None:
    """'Moore, B. C. J., Glasberg, B. R., & Baer, T.' -> 'Moore, B. C. J. and Glasberg, B. R. and Baer, T.', or
    None when the text is not a list of 'Surname, Initials'."""
    parts = [x.strip() for x in text.replace(", &", ",").replace(" & ", ", ").split(", ")]
    if len(parts) % 2 or not all(_INITIALS.match(parts[n + 1]) for n in range(0, len(parts), 2)):
        return None
    return " and ".join(_bib(f"{parts[n]}, {parts[n + 1]}") for n in range(0, len(parts), 2))


def _entry(kind: str, key: str, fields: list[tuple[str, str | None]]) -> str:
    body = ",\n".join(f"  {name} = {{{value}}}" if name != "month" else f"  {name} = {value}"
                      for name, value in fields if value)
    return f"@{kind}{{{key},\n{body}\n}}"


def _date_fields(date: object) -> list[tuple[str, str | None]]:
    text = date_str(date) if date else ""
    year = text[:4] if re.match(r"\d{4}", text) else None
    month = MONTHS[int(text[5:7]) - 1] if re.match(r"\d{4}-\d{2}", text) else None
    return [("year", year), ("month", month)]


def _from_citation(key: str, citation: str, doi: str | None, url: str | None, fallback_title: str,
                   date: object = None) -> str:
    """A BibTeX entry parsed from an APA-style citation: article, conference paper, book or thesis. What cannot
    be parsed becomes @misc with the full citation as a note."""
    links = [("doi", doi), ("url", url if url and not doi else None)]  # verbatim fields: not escaped
    found = _CITATION.match(" ".join(citation.split()))
    authors = _bib_authors(found.group("authors")) if found else None
    if found and not authors:  # no author list: "Title (2008). Where it appeared."
        return _entry("misc", key, [("title", _bib_title(found.group("authors"))), ("year", found.group("year")),
                                    ("note", _bib(found.group("rest")).rstrip(".")), *links])
    if found and authors:
        year, rest = found.group("year"), found.group("rest")
        book = re.match(r"^\*(?P<title>[^*]+)\*(?: \((?P<edition>[^)]+?) ed\.\))?\. (?P<publisher>[^.]+)\.$", rest)
        thesis = re.match(r"^\*(?P<title>[^*]+)\* \[(?P<type>[^,\]]+), (?P<school>[^\]]+)\]\.?(?P<note>.*)$", rest)
        paper = re.match(r"^(?P<title>.+?[.?!]) \*(?P<container>[^*]+)\*(?P<tail>.*)$", rest)
        if thesis:
            doctoral = thesis.group("type").lower().startswith("doctoral")
            return _entry("phdthesis" if doctoral else "mastersthesis", key, [
                ("author", authors), ("title", _bib_title(thesis.group("title"))),
                ("school", _bib(thesis.group("school"))), ("type", None if doctoral else _bib(thesis.group("type"))),
                ("year", year), ("note", _bib(thesis.group("note").strip(" .")) or None), *links])
        if book:
            return _entry("book", key, [
                ("author", authors), ("title", _bib_title(book.group("title"))),
                ("edition", _bib(book.group("edition")) if book.group("edition") else None),
                ("publisher", _bib(book.group("publisher"))), ("year", year), *links])
        if paper:
            title = paper.group("title").rstrip(".")
            container, tail = paper.group("container").strip(), paper.group("tail").strip(" ,.")
            pieces = [x.strip() for x in re.split(r",\s+|\.\s+", tail)] if tail else []
            volume = number = pages = None
            if pieces and (vol := re.fullmatch(r"(\d+)(?:\(([^)]+)\))?", pieces[0])):
                volume, number = vol.group(1), _bib(vol.group(2)) if vol.group(2) else None
                pieces = pieces[1:]
                if pieces and re.fullmatch(r"[A-Z]*\d+(?:[–-][A-Z]*\d+)?", pieces[0]):
                    pages, pieces = pieces[0], pieces[1:]
            note = _bib(", ".join(pieces)) or None
            if _CONFERENCE.search(container) or not volume:
                return _entry("inproceedings", key, [
                    ("author", authors), ("title", _bib_title(title)), ("booktitle", _bib(container)),
                    ("volume", volume), ("number", number), ("pages", _bib(pages) if pages else None),
                    ("year", year), ("note", note), *links])
            return _entry("article", key, [
                ("author", authors), ("title", _bib_title(title)), ("journal", _bib(container)),
                ("volume", volume), ("number", number), ("pages", _bib(pages) if pages else None),
                ("year", year), ("note", note), *links])
    return _entry("misc", key, [("title", _bib_title(fallback_title)), *_date_fields(date)[:1],
                                ("note", _bib(citation)), *links])


def _standard(r: dict) -> str:
    """A standard, draft, specification, regulation or method as @techreport: the body as institution, the label
    as number."""
    fields = [("title", _bib_title(r["title"])), ("institution", _bib(BODY_NAMES.get(r["body"], r["body"]))),
              ("type", DOCUMENT_TYPES.get(r["kind"], "Standard")), ("number", _bib(r["label"])),
              *_date_fields(r.get("date")), ("edition", _bib(r["edition"]) if r.get("edition") else None),
              ("note", _bib(r["status"].replace("-", " ").capitalize()) if r["status"] != "current" else None),
              ("doi", r.get("doi")), ("url", r.get("url"))]
    return _entry("techreport", r["id"], fields)


def bibtex(index: Index) -> str:
    """Every standard and model reference of the list, then the papers that describe listed software (once each,
    and not when the paper is already a reference)."""
    site = index.site
    out = [f"% {site['name']}: {site['title']}. Standards, model papers and software papers, as BibTeX.",
           f"% Generated from {site['repository']}/tree/main/data on {index.as_of()}. Encoding: UTF-8.",
           "% Keys of references are their ids in the list; keys of software papers end in -paper.", ""]
    for r in index.references:
        if r["kind"] in ("paper", "book", "thesis") and r.get("citation"):
            out.append(_from_citation(r["id"], r["citation"], r.get("doi"), r.get("url"), r["title"], r.get("date")))
        else:
            out.append(_standard(r))
        out.append("")
    seen = {r["doi"].lower() for r in index.references if r.get("doi")}
    seen |= {" ".join(r["citation"].split()) for r in index.references if r.get("citation")}
    for p in index.projects_by_group():
        paper = p.get("paper")
        if not paper:
            continue
        marks = {" ".join(paper["citation"].split())} | ({paper["doi"].lower()} if paper.get("doi") else set())
        if marks & seen:
            continue
        seen |= marks
        out.append(f"% The paper describing {p['name']}")
        out.append(_from_citation(f"{p['id']}-paper", paper["citation"], paper.get("doi"), paper.get("url"),
                                  p["name"]))
        out.append("")
    return "\n".join(out)


def atom_feed(index: Index) -> str:
    site = index.site
    feed_url = site["base_url"] + "feed.xml"
    updated = date_str(index.updates[0]["date"]) if index.updates else index.as_of()
    entries = []
    for u in index.updates:
        day = date_str(u["date"])
        link = f"{absolute(index, UPDATES)}#{update_anchor(u)}"
        entries.append(f"""  <entry>
    <title>{xml_escape(u['title'])}</title>
    <link href="{xml_escape(link)}"/>
    <id>{xml_escape(link)}</id>
    <updated>{day}T00:00:00Z</updated>
    <content type="html">{xml_escape(blocks(u['body']))}</content>
  </entry>""")
    return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>{xml_escape(site['name'])}: {xml_escape(site['title'])}</title>
  <subtitle>{xml_escape(plain(site['description']))}</subtitle>
  <link href="{xml_escape(feed_url)}" rel="self"/>
  <link href="{xml_escape(site['base_url'])}"/>
  <id>{xml_escape(feed_url)}</id>
  <updated>{updated}T00:00:00Z</updated>
  <author><name>{xml_escape(site['maintainer']['name'])}</name></author>
{chr(10).join(entries)}
</feed>
"""


def sitemap(index: Index) -> str:
    as_of = index.as_of()
    urls = [(absolute(index, p), as_of) for p in (HOME, METRICS, PROJECTS, MAP, LANGUAGES, STANDARDS, UPDATES,
                                                 ABOUT, FAQ, AI, VALIDATION_PAGE)]
    urls += [(absolute(index, metric_path(m)), as_of) for m in index.metrics]
    urls += [(absolute(index, run_path(mid)), r["date"]) for mid, r in index.runs.items()]
    if index.runs:
        urls += [(absolute(index, p), as_of) for p in (OVERVIEW_PAGE, SAMPLES_PAGE, COMMERCIAL_PAGE)]
    urls += [(absolute(index, project_path(p)), max(date_str(p["checked"]), (p["_last_commit"] or "")[:10]))
             for p in index.projects]
    body = "\n".join(f"  <url><loc>{xml_escape(u)}</loc><lastmod>{d}</lastmod></url>" for u, d in urls)
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "\n</urlset>\n")


def robots(index: Index) -> str:
    return ("# Crawlers, including AI crawlers, are welcome. For AI agents: ai.html (or ai.md), llms.txt, llms-full.txt\n"
            "# and index.json.\n"
            "User-agent: *\nAllow: /\n\n"
            f"Sitemap: {index.site['base_url']}sitemap.xml\n")


# ---------------------------------------------------------------------------------------------- LISQM's own runs

# The columns of the CSV file of a metric's results (validation/<metric>.csv), as the results pages describe them.
CSV_FIELDS = [
    ("sample", "The sample's id; validation/samples.csv describes each sample."),
    ("class, category", "What the sample is."),
    ("sample_source", "Where the sample comes from: the id of its source in validation/samples.csv."),
    ("quantity, unit", "The quantity computed, and its unit."),
    ("implementation, version", "The implementation that was run (the id of its runner) and the version run."),
    ("value", "The value as LISQM publishes it, with six significant digits: the number the implementation "
              "returned, or the one LISQM computed from the series it returned (the settings say which); empty "
              "when there is none."),
    ("error", "Why there is no value: the error the code raised, or what LISQM's check of the output found."),
    ("median", "The median of the values of all the implementations for the sample (to 10 significant digits); "
               "empty for a sample with one value."),
    ("difference_percent", "The value's difference from the median, in per cent of the median (to 6 significant "
                           "digits); empty (null in the JSON file) where the median is 0 and the value is not, and "
                           "empty for a sample with one value."),
]


# The column of the differences for levels, which are not compared in per cent, and the columns that only the
# quantities have that belong to a tone or that can have no value.
LEVEL_FIELD = ("difference", "The value's difference from the median, in the unit of the quantity (to 6 significant "
                             "digits); empty for a sample with one value.")
FREQUENCY_FIELD = ("frequency", "The frequency of the tone that the value belongs to, in Hz.")
NONE_FIELD = ("found", "“{none}” where the implementation finds none in the sample: a result without a value, not "
                       "an error. Empty otherwise.")


def _difference_key(r: dict) -> str:
    """The name of the differences from the median in the files of a block."""
    return LEVEL_FIELD[0] if r["level"] else "difference_percent"


def _tones(r: dict) -> list[tuple[str, str]]:
    """The extra columns of a block (see FREQUENCY_FIELD and NONE_FIELD)."""
    none = next((q["none"] for q in r["quantities"] if q.get("none")), "")
    return ([FREQUENCY_FIELD] if any(q.get("frequency") for q in r["quantities"]) else []) + (
        [(NONE_FIELD[0], NONE_FIELD[1].format(none=none))] if none else [])


def csv_fields(r: dict) -> list[tuple[str, str]]:
    """The columns as the results page of a block describes them: with one implementation there is no median."""
    fields = [LEVEL_FIELD if k == "difference_percent" and r["level"] else (k, t) for k, t in CSV_FIELDS]
    if len(r["runs"]) < 2:
        key = _difference_key(r)
        fields = [(k, t) for k, t in fields if k not in ("median", key)]
        fields.append((f"median, {key}", "Empty here: the values of a single implementation are not compared."))
    return fields + _tones(r)


def _sig(x: float | None, digits: int) -> float | None:
    """A number to so many significant digits, without the noise of binary fractions; None for an infinite
    difference (from a median of 0), which JSON and the tables have no number for."""
    return None if x is None or not math.isfinite(x) else float(f"{x:.{digits}g}")


def _status(index: Index) -> dict:
    """The status of the runs (a preview before the release that brings them) and how to cite them."""
    settings = (index.validation or {}).get("settings") or {}
    planned = next((p for p in index.site.get("planned") or [] if p.get("page") == "validation.html"), {})
    return {"lisqm_version": str(index.site.get("version", "")),
            **({"status": f"preview of version {planned.get('version', '0.7')}"}
               if settings.get("status") == "preview" else {})}


def run_json(index: Index, mid: str) -> str:
    """Every value of LISQM's runs of one metric in one edition, with what is needed to read it: the
    implementations (version, source, environment, calls, date, harness), the samples, the quantities, the medians
    and the differences from them. `mid` is the id of the block: the metric's id for its main edition."""
    r = index.runs[mid]
    inputs = index.validation.get("inputs") or {}
    out = {
        "id": mid,
        "metric": r["metric"]["id"],
        "reference": r["spec"]["reference"],
        "date": r["date"],
        **_status(index),
        "page": absolute(index, run_path(mid)),
        "cite": (f"{index.site['name']} {index.site.get('version', '')}"
                 + (f" (preview of {preview_version(index)})" if is_preview(index) else "")
                 + f". {r['metric']['name']} ({r['reference']['label']}): results of {index.site['name']}'s runs, "
                 f"run {run_days(r['runs'], iso=True)}. "
                 + absolute(index, run_path(mid))),
        "inputs": inputs.get("set_sha256", ""),
        "settings": run_settings(r["spec"]),
        # How the values are compared: nothing to say with one implementation.
        "comparison": (index.validation["settings"].get("comparison") or []) if len(r["runs"]) > 1 else [],
        "quantities": [{k: q[k] for k in ("id", "name", "unit", "text", "stationary", "level", "none") if k in q}
                       for q in r["quantities"]],
        "implementations": [{
            "runner": run["result"]["runner"], "project": run["project"]["id"], "name": run["project"]["name"],
            "version": run["result"]["version"], "source": run["result"].get("source") or {},
            "runtime": (run["result"].get("environment") or {}).get("runtime", ""),
            "calls": run["calls"], "date": run["result"].get("date", ""),
            "harness": run["result"].get("harness", ""), "run": run["result"].get("run", ""),
        } for run in r["runs"]],
        "samples": [{"id": s["id"], "title": s["title"], "class": s["_category"]["_class"]["id"],
                     "category": s["category"], "sample_source": s["source"],
                     **({"outside": V.outside(s, r)} if V.outside(s, r) else {}),
                     **({} if s["_stationary"] else {"stationary": False})} for s in r["samples"]],
        # null: the implementation found nothing (`none` of the quantity: no tone), which is a result.
        "values": {q: {s["id"]: {**by.get(s["id"], {}), **dict.fromkeys(r["absent"][q].get(s["id"], []))}
                       for s in r["samples"] if s["id"] in by or s["id"] in r["absent"][q]}
                   for q, by in r["table"].items()},
        # The frequency of the tone that each value belongs to, in Hz.
        **({"frequency": {q: by for q, by in r["frequency"].items() if by}} if any(r["frequency"].values()) else {}),
        "median": {q: {s: _sig(x, 10) for s, x in by.items()} for q, by in r["median"].items()},
        _difference_key(r): {q: {s: {k: _sig(d, 6) for k, d in ds.items()} for s, ds in by.items()}
                             for q, by in r["diff"].items()},
        "errors": {run["result"]["runner"]: run["errors"] for run in r["runs"] if run["errors"]},
        # Values published with some samples (not part of the median), each with its source.
        "published": [{**{k: x[k] for k in ("sample", "quantity", "value", "low", "high", "note") if k in x},
                       "source": x["_source"].get("name", x["source"]), "kind": x["_source"].get("kind", ""),
                       "url": x["_source"].get("url", ""),
                       _difference_key(r): {k: _sig(d, 6) for k, d in x["_diff"].items()},
                       **({"within": x["_within"]} if x["_within"] else {})}
                      for q in r["quantities"] for x in r["published"].get(q["id"], [])],
    }
    return json.dumps(out, ensure_ascii=False, indent=1, allow_nan=False) + "\n"


def _csv(cells: list) -> str:
    """One line of CSV: text quoted where it needs to be, numbers as they are, None empty."""
    out = []
    for c in cells:
        if c is None:
            out.append("")
        elif isinstance(c, bool):
            out.append("true" if c else "false")
        elif isinstance(c, (int, float)):
            out.append(repr(c))
        else:
            text = str(c)
            out.append('"' + text.replace('"', '""') + '"' if re.search(r'[",\n\r]', text) else text)
    return ",".join(out)


def run_csv(index: Index, mid: str) -> str:
    """The same values as one table: a row per sample, quantity and implementation, with a row also where an
    implementation returned no value (its error in the column error)."""
    r = index.runs[mid]
    extra = [k for k, _ in _tones(r)]
    lines = [",".join(["sample,class,category,sample_source,quantity,unit,implementation,version,value,error,median",
                       _difference_key(r), *extra])]
    for q in r["quantities"]:
        for s in r["samples"]:
            values = r["table"][q["id"]].get(s["id"], {})
            tones = r["frequency"][q["id"]].get(s["id"], {})
            for run in r["runs"]:
                rid = run["result"]["runner"]
                nothing = rid in r["absent"][q["id"]].get(s["id"], [])
                if rid in values:
                    value, error = float(values[rid]), None
                elif nothing:
                    value, error = None, None
                elif s["id"] in run["errors"]:
                    value, error = None, run["errors"][s["id"]]
                else:
                    continue
                med = r["median"][q["id"]].get(s["id"])
                d = r["diff"][q["id"]].get(s["id"], {}).get(rid)
                lines.append(_csv([s["id"], s["_category"]["_class"]["id"], s["category"], s["source"], q["id"],
                                   q["unit"], rid, str(run["result"]["version"]), value, error, _sig(med, 10),
                                   _sig(d, 6), *([tones.get(rid)] if "frequency" in extra else []),
                                   *([q["none"] if nothing else None] if "found" in extra else [])]))
    return "\n".join(lines) + "\n"


def _sample_row(index: Index, s: dict) -> dict:
    """One sound sample of LISQM's runs, for samples.json and samples.csv."""
    from .describe import _signal  # the parameters of a synthetic signal, in words
    f = s.get("file") or {}
    cal = s.get("calibration") or {}
    inp = s.get("_input") or {}
    src = s.get("_source") or {}
    return {
        "id": s["id"], "title": s["title"], "class": s["_category"]["_class"]["id"], "category": s["category"],
        "stationary": s["_stationary"], "outside": s.get("outside", ""),
        "sample_source": s["source"], "source_name": src.get("name", ""), "source_kind": src.get("kind", ""),
        "licence": s.get("licence") or ("CC0-1.0" if s.get("make") else ""), "credit": s.get("credit", ""),
        "file": (f"{index.site['repository']}/blob/main/validation/sounds/{s['id']}.wav" if s.get("make") else
                 f.get("url") or f.get("archive") or ""),
        "member": f.get("member", ""), "page": f.get("page", ""), "sha256": f.get("sha256", ""),
        "channel": s.get("channel"),
        "pa_per_full_scale": cal.get("pa_per_full_scale"),
        "parameters": _signal(s["make"]) + f", {s['make']['duration']:g} s" if s.get("make") else "",
        "make": s.get("make"),
        "field": s.get("field", "free"), "skip": s.get("skip") or [0, 0],
        "metrics": s.get("metrics") or src.get("metrics") or [],
        "duration": inp.get("duration"), "level": inp.get("level"), "input_sha256": inp.get("sha256", ""),
        "note": plain(s.get("note", "")),
    }


def _samples_in_order(index: Index) -> list[dict]:
    """The samples as the samples page lists them: in the order of their categories, within a category as
    samples.yaml gives them."""
    return sorted(index.validation["samples"].get("samples") or [], key=lambda s: s["_category"]["_order"])


def samples_json(index: Index) -> str:
    """Every sound sample of LISQM's runs: what it is, where it comes from, its licence, its calibration, the
    parameters of a synthetic signal, and the length, level and checksum of the input made from it."""
    v = index.validation
    out = {**_status(index), "page": absolute(index, SAMPLES_PAGE),
           "inputs": (v.get("inputs") or {}).get("set_sha256", ""),
           "classes": [{"id": k["id"], "name": k["name"],
                        "categories": [{k2: c[k2] for k2 in ("id", "name", "stationary") if k2 in c}
                                       for c in k.get("categories") or []]}
                       for k in v["samples"].get("classes") or []],
           "sources": [{k: g[k] for k in ("id", "kind", "name", "short", "metrics") if k in g}
                       for g in v["samples"].get("sources") or []],
           "samples": [_sample_row(index, s) for s in _samples_in_order(index)]}
    return json.dumps(out, ensure_ascii=False, indent=1) + "\n"


def results_template(index: Index) -> str:
    """The table to fill in with the results of commercial software: a row per sample, a column per quantity of each
    metric that was run; "-" where a metric is not run on a sample. The mark at its start tells Excel that it is
    UTF-8."""
    columns = [(r, q) for r in index.runs.values() for q in r["quantities"]]
    used = {mid: {s["id"] for s in r["samples"]} for mid, r in index.runs.items()}
    lines = ["\ufeff" + _csv(["sample", "title", "sound field", "level (dB SPL)", "level shown by the program (dB SPL)",
                   *(f"{r['metric']['name']}, {r['reference']['label']}: {q['name']}" + (f" ({q['unit']})" if q["unit"] else "")
                     for r, q in columns)])]
    for s in _samples_in_order(index):
        row = _sample_row(index, s)
        lines.append(_csv([row["id"], row["title"], row["field"], row["level"], None,
                           *(None if row["id"] in used[r["id"]] else "-" for r, _ in columns)]))
    return "\n".join(lines) + "\n"


SAMPLE_COLUMNS = ["id", "title", "class", "category", "stationary", "outside", "sample_source", "source_kind",
                  "licence", "credit", "file", "member", "sha256", "channel", "pa_per_full_scale", "parameters",
                  "field", "skip_start", "skip_end", "metrics", "duration", "level", "input_sha256", "note"]


def samples_csv(index: Index) -> str:
    """The same as samples.json, as one table: a row per sample."""
    lines = [",".join(SAMPLE_COLUMNS)]
    for s in _samples_in_order(index):
        row = _sample_row(index, s)
        row["skip_start"], row["skip_end"] = row["skip"]
        row["metrics"] = " ".join(row["metrics"])
        lines.append(_csv([row[k] for k in SAMPLE_COLUMNS]))
    return "\n".join(lines) + "\n"
