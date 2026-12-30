"""HTML output: static, pre-rendered pages (no JavaScript needed) with Markdown twins and JSON-LD.

The page frame is that of an academic software site: a coloured masthead and tab bar over one container, with a
sidebar listing every metric. The text inside is set like a blog: serif type, ruled tables and plain links. Colour
is used where it helps reading: links stand out from the text, and the states that matter (current edition, new
project, release state, validation, language) are marked in colour.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import quote

from .data import (ACCESS, ACCESS_WORDS,
                   GROUP_NAMES, GROUPS, IMPL_STATUS, IMPL_STATUS_LONG, KINDS, PROJECT_KINDS, REGISTRIES,
                   VALIDATION, VALIDATION_LONG, VERIFICATION_META, Index, only_new, update_anchor)
from .describe import (COVERAGE_COLUMNS, GROUP_RULE, ONLY_NEW, VALIDATION_FORMS, activity_text, ai_guide,
                       commercial_guide,
                       by_language, claims_not_tests, coverage,
                       highlight_sentence, highlighted, validation_guide,
                       covers, current_statement, dedupe, dependence_note, derived_names, edition_state, faq,
                       how_to_cite,
                       impl_phrase, in_sentence, introduce, language_order, licence_flag, licence_flag_text,
                       licence_names, licence_terms, name_note,
                       only_related, ref_status, release_text, silent_line, standing_sentence, stated_conventions,
                       time_bins, timeline, validation_also, validation_groups, validation_label,
                       COMPARED_SAMPLES, LICENCE_WORDS, REFERENCES, RUN_STATES, call_label, cell_state,
                       check_lines, check_short,
                       difference_of, error_rows, fmt_diff, fmt_frequency,
                       fmt_largest, fmt_ratio, fmt_seconds, fmt_value, found_line, marks_from, nothing_found,
                       only_count, run_settings,
                       follows_what, in_unit, call_words, missing_rows, not_run, overview_counts, overview_line,
                       published_intro, series_note,
                       is_preview, marked_count, nothing_to_compare, origins_line, preview_version,
                       run_environment, run_errors,
                       run_days, run_lead, run_links_label, run_method, run_name, run_octave, run_reading, run_related,
                       samples_run,
                       run_short, run_shown, runs_byline, runs_overview, same_as,
                       sample_flag, sample_source_short, spread_line, spread_short, worst_sample)
from . import relations as RL
from . import validation as V
from .export import csv_fields
from .paths import (ABOUT, AI, BIBTEX, COMMERCIAL_PAGE, FAQ, HOME, LANGUAGES, MAP, METRICS, OVERVIEW_PAGE, PROJECTS, SAMPLES_PAGE,
                    STANDARDS, UPDATES, VALIDATION_PAGE, absolute, md_twin, metric_path, project_path, relative, run_path)
from .text import blocks, esc, first_sentence, inline, join_words, long_date, month, plain, plural

NAV = [("Home", HOME), ("Metrics", METRICS), ("Projects", PROJECTS), ("Languages", LANGUAGES), ("Standards", STANDARDS),
       ("Validation", VALIDATION_PAGE), ("FAQ", FAQ), ("Updates", UPDATES), ("For AI", AI), ("About", ABOUT)]

# The site's mark: an ear and three level bars, in white on green. site-src/favicon.svg is the same drawing.
LOGO = ('<svg class="brand-mark" viewBox="0 0 64 64" aria-hidden="true" focusable="false">'
        '<rect width="64" height="64" rx="14" fill="#25c59b"/>'
        '<g fill="none" stroke="#fff" stroke-width="4.4" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M26 31C26 19 33 11 42 11C51 11 56 18 56 27C56 35 50 39 47 44C44 49 45 55 38 56C34 57 31 54 31 51"/>'
        '<path d="M34 30C34 24 37 20 42 20C46.5 20 48 24.5 46 28.5C44.5 31.5 41 32.5 41 37"/></g>'
        '<g fill="#fff"><rect x="8" y="46" width="4" height="10" rx="2"/><rect x="14.5" y="40" width="4" height="16" '
        'rx="2"/><rect x="21" y="34" width="4" height="22" rx="2"/></g></svg>')

# Marks the page as running JavaScript (the search is shown only then), and opens each page at its top, also when
# the site is shown inside another page (a preview frame keeps its scroll position across links). Links to a
# #section and the Back button keep their usual behaviour.
TOP_SCRIPT = ("<script>document.documentElement.classList.add('js');"
              "(function(){var n=window.performance&&performance.getEntriesByType"
              "&&performance.getEntriesByType('navigation')[0];if(location.hash||(n&&n.type!=='navigate'))return;"
              "addEventListener('load',function(){var t=document.getElementById('top');"
              "if(t&&t.scrollIntoView)t.scrollIntoView({block:'start'});});})();</script>")

# Languages: a short code for the timeline (the usual file extension) and a colour class.
LANG_CODES = {"Python": ("py", "py"), "MATLAB": ("m", "m"), "Octave": ("m", "m"), "C": ("c", "c"),
             "C++": ("c++", "c"), "C#": ("c#", "c"), "Rust": ("rs", "rs"), "Julia": ("jl", "jl"),
               "JavaScript": ("js", "js"), "Pure Data": ("pd", "pd"), "R": ("r", "r")}
VALIDATION_KIND = {"standard-data": "ok", "reference-code": "ok", "cross-implementation": "info",
                   "self-tests": "warn", "not-stated": "neutral"}
REF_KIND = {"current": "ok", "superseded": "neutral", "withdrawn": "neutral", "in-development": "warn",
            "published": "info"}
GROUP_KIND = {"established": "ok", "newly-released": "new", "developing": "dev", "legacy": "legacy",
              "others": "neutral", "unknown": "neutral"}
ACTIVITY_KIND = {"active": "ok", "inactive": "warn", "archived": "neutral", "unknown": "neutral"}
# Sections of the Languages page: anchor, heading, the languages it covers.
LANGUAGE_SECTIONS = [("python", "Python", {"Python"}), ("matlab", "MATLAB and Octave", {"MATLAB", "Octave"}),
                     ("c", "C and C++", {"C", "C++"}), ("csharp", "C#", {"C#"}), ("rust", "Rust", {"Rust"}),
                     ("julia", "Julia", {"Julia"}),
                     ("pure-data", "Pure Data", {"Pure Data"})]
ABOUT_SECTIONS = [("why", "Why I built LISQM"), ("scope", "What is included"), ("checks", "How entries are checked"), ("status", "Status"),
                  ("validation", "Validation"), ("standing", "Groups of projects"), ("kinds", "Kinds of project"),
                  ("leads", "Leads"),
                  ("data", "Machine-readable data"), ("contributing", "Contributing"), ("citing", "Citing"),
                  ("licence", "Licence")]
# In the order of the projects page.
GROUP_HEADINGS = [("established", "Established projects"), ("newly-released", "Newly released projects"),
                  ("developing", "Developing projects"), ("legacy", "Legacy projects"), ("others", "Others"),
                  ("unknown", "Status unknown")]


# ---------------------------------------------------------------------------------------------- layout

# Pages ask for style.css?v=<hash of its content>, so that after a deployment no browser pairs new pages with a
# stylesheet it cached before.
STYLE_VERSION = hashlib.sha256((Path(__file__).resolve().parents[2] / "site-src" / "style.css").read_bytes()
                               ).hexdigest()[:10]
SEARCH_VERSION = hashlib.sha256((Path(__file__).resolve().parents[2] / "site-src" / "search.js").read_bytes()
                                ).hexdigest()[:10]
CHARTS_VERSION = hashlib.sha256((Path(__file__).resolve().parents[2] / "site-src" / "validation.js").read_bytes()
                                ).hexdigest()[:10]
# The search (site-src/search.js): a field in the tab bar on wide screens, a button that opens a dialog on narrow
# ones. Shown only when JavaScript runs (the "js" class).
SEARCH_ICON = ('<svg class="search-icon" viewBox="0 0 16 16" aria-hidden="true" focusable="false">'
               '<circle cx="6.5" cy="6.5" r="4.6"/><path d="M10 10l4 4"/></svg>')
SEARCH_FIELD = (f'<form class="site-search" role="search">{SEARCH_ICON}<input type="search" name="q" '
                'placeholder="Search the list" aria-label="Search the list" '
                'autocomplete="off" spellcheck="false"><kbd aria-hidden="true">/</kbd>'
                '<div class="search-results" aria-label="Search results" hidden></div></form>')
SEARCH_BUTTON = f'<button class="search-open" type="button">{SEARCH_ICON}<span class="label">Search</span></button>'
SEARCH_DIALOG = ('<dialog class="search-dialog" aria-label="Search the list">'
                 f'<form class="dialog-field" method="dialog" role="search">{SEARCH_ICON}<input type="search" name="q" '
                 'placeholder="Search the list" aria-label="Search the list" '
                 'autocomplete="off" spellcheck="false"><button type="submit" class="dialog-close">Close</button>'
                 '</form><div class="search-results" aria-label="Search results" hidden></div>'
                 '<p class="dialog-hint">Metrics, standards and papers, projects, function names and pages.</p>'
                 '</dialog>')


# The footer's sentence on where the facts come from.
FACTS = "Facts come from each project's own documentation and package metadata and are checked by hand."


def layout(index: Index, path: str, *, title: str, description: str, body: str, section: str,
           jsonld: list[dict] | None = None, og_type: str = "website", markdown: bool = True,
           side: str | None = None, search: bool = True, facts: str | None = None) -> str:
    """The page frame. The sidebar follows the tab: each tab lists its own contents (`side` overrides it).
    `search` adds the search, which needs pages at known depths (not the error page, served from any path).
    `facts` replaces the footer's sentence on where the facts come from."""
    site = index.site
    rel = lambda target: relative(path, target)  # noqa: E731
    canonical = absolute(index, path)
    current = ' aria-current="page"'
    tabs = "\n".join(f'<a href="{rel(target)}"{current if label == section else ""}>{label}</a>'
                     for label, target in NAV)
    ld = ""
    if jsonld:
        payload = jsonld[0] if len(jsonld) == 1 else {"@context": "https://schema.org", "@graph": jsonld}
        if len(jsonld) == 1:
            payload = {"@context": "https://schema.org", **payload}
        ld = ('<script type="application/ld+json">\n'
              + json.dumps(payload, ensure_ascii=False, indent=1).replace("</", "<\\/") + "\n</script>\n")
    page_title = title if path == HOME else f"{title} · {site['name']}"
    md_head = (f'<link rel="alternate" type="text/markdown" href="{esc(rel(md_twin(path)))}" title="Markdown version">\n'
               if markdown else "")
    md_foot = f'<a href="{rel(md_twin(path))}">This page as Markdown</a> · ' if markdown else ""
    side = _sidebar(index, path, section) if side is None else side
    page_class = ("page with-sidebar" + (" narrow-side" if path == HOME else "")) if side else "page"
    # Search engines look for their verification tag on the home page only.
    verify = "".join(f'<meta name="{VERIFICATION_META[engine]}" content="{esc(str(code))}">\n'
                     for engine, code in (site.get("verification") or {}).items() if code) if path == HOME else ""
    as_of = esc(long_date(index.as_of()))
    root = rel(HOME)[:-len(HOME)]
    search_head = (f'<script src="{esc(rel("search.js"))}?v={SEARCH_VERSION}" data-root="{esc(root)}" defer>'
                   "</script>\n" if search else "")
    return f"""<!doctype html>
<html lang="en"{'' if site.get('dark_mode') else ' data-theme="light"'}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(page_title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">
{md_head}<link rel="alternate" type="application/atom+xml" href="{esc(rel('feed.xml'))}" title="{esc(site['name'])}: updates">
<link rel="icon" href="{esc(rel('favicon.svg'))}" type="image/svg+xml">
<link rel="stylesheet" href="{esc(rel('style.css'))}?v={STYLE_VERSION}">
{verify}<meta name="theme-color" content="#25c59b">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="{esc(site['name'])}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{esc(site['base_url'])}social-preview.png">
<meta name="twitter:card" content="summary_large_image">
{ld}{TOP_SCRIPT}
{search_head}</head>
<body>
<a class="skip" href="#content">Skip to content</a>
<header class="masthead" id="top">
<div class="container masthead-row">
<a class="brand" href="{rel(HOME)}">{LOGO}<span class="brand-text"><span class="brand-name">{esc(site['name'])}</span> <span class="brand-tagline">{esc(site['tagline'])}</span></span></a>
<p class="masthead-meta">Version {esc(str(site.get('version', '')))} · data as of {as_of}<br><a href="{esc(site['repository'])}">Source on GitHub</a></p>
{SEARCH_BUTTON if search else ""}
</div>
<nav class="tabs" aria-label="Site"><div class="container">
{tabs}
{SEARCH_FIELD if search else ""}
</div></nav>
</header>
<div class="container {page_class}">
<main id="content">
{body}
</main>
{side}
</div>
<footer class="site-footer">
<div class="container">
<p class="credit">{credit(index)}</p>
<p>{facts or FACTS} Corrections
are welcome on <a href="{esc(site['repository'])}">GitHub</a>. Version {esc(str(site.get('version', '')))}, data as of {as_of}. {licences(site)}.</p>
<p><a href="{rel('index.json')}">JSON</a> · <a href="{rel('llms.txt')}">llms.txt</a> · {md_foot}<a href="{rel('feed.xml')}">Atom feed</a></p>
</div>
</footer>
{SEARCH_DIALOG if search else ""}
{_analytics(site)}</body>
</html>
"""


def _side(label: str, items: list[tuple[str, str, bool]], href: str = "", sub: bool = False,
          current: bool = False) -> str:
    """One block of a sidebar: a heading and links; the link to the current page is marked."""
    here = ' aria-current="page"'
    head = f'<a href="{esc(href)}"{here if current else ""}>{esc(label)}</a>' if href else esc(label)
    links = "".join(f'<li><a href="{esc(h)}"{here if cur else ""}>{text}</a></li>' for h, text, cur in items)
    return f'<p class="{"side-family" if sub else "side-head"}">{head}</p>' + (f"<ul>{links}</ul>" if items else "")


def _sidebar(index: Index, path: str, section: str) -> str:
    """The sidebar of a tab: its own contents, so that it always matches the page around it."""
    rel = lambda target: relative(path, target)  # noqa: E731
    blocks_: list[str] = []
    if section == "Home":
        blocks_.append(_side("On this page", [("#timeline", "Editions and implementations", False)]))
        blocks_.append('<ul class="side-sub">' + "".join(f'<li><a href="#{esc(f["id"])}">{esc(f["name"])}</a></li>'
                                                           for f, _ in index.families_with_metrics()) + "</ul>")
        blocks_.append("<ul>" + "".join(f'<li><a href="#{a}">{t}</a></li>' for a, t in (
            ("gaps", "Gaps"), ("updates", "Recent updates"), ("contribute", "Contribute"))) + "</ul>")
    elif section == "Metrics":
        blocks_.append(_side("All metrics", [], href=rel(METRICS)))
        for fam, metrics in index.families_with_metrics():
            if len(metrics) == 1 and metrics[0]["name"] == fam["name"]:
                m = metrics[0]
                blocks_.append(_side(fam["name"], [], href=rel(metric_path(m)), sub=True,
                                     current=metric_path(m) == path))
                continue
            blocks_.append(_side(fam["name"], [(rel(metric_path(m)), esc(m["name"]), metric_path(m) == path)
                                               for m in metrics], href=f"{rel(METRICS)}#{fam['id']}", sub=True))
    elif section == "Projects":
        blocks_.append(_side("All projects", [(rel(MAP), "Project map", path == MAP)], href=rel(PROJECTS)))
        for key, title in GROUP_HEADINGS:
            projects = index.group(key)
            if projects:
                label = title.replace(" projects", "")
                blocks_.append(_side(f"{label} ({len(projects)})", [
                    (rel(project_path(p)), _strong(p, _breakable(p["name"])),
                     project_path(p) == path) for p in projects], href=f"{rel(PROJECTS)}#{key}", sub=True))
    elif section == "Languages":
        blocks_.append(_side("On this page", [(f"{rel(LANGUAGES)}#{a}", t, False) for a, t in
                                              [("coverage", "Coverage by language")]
                                              + [(a, t) for a, t, _ in LANGUAGE_SECTIONS]
                                              + [("across", "Calling code across languages")]]))
    elif section == "Standards":
        blocks_.append(_side("On this page", [("#standards", "Standards and regulations", False),
                                              ("#models", "Model papers, books and theses", False)]))
        listed: set[str] = set()
        for fam, metrics in index.families_with_metrics():
            refs = [r for r in dict.fromkeys(r for m in metrics for r in m["current"]) if r not in listed]
            listed |= set(refs)
            if refs:
                blocks_.append(_side(fam["name"], [(f"{rel(STANDARDS)}#ref-{r}", esc(index.ref[r]["label"]), False)
                                                   for r in refs], sub=True))
    elif section == "Updates":
        if index.site.get("planned"):
            blocks_.append(_side("In the future", [], href="#planned"))
        blocks_.append(_side("Updates", [(f"{rel(UPDATES)}#{esc(update_anchor(u))}",
                                          f"{esc(long_date(u['date']))}: {esc(u['title'])}", False)
                                         for u in index.updates]))
    elif section == "About":
        blocks_.append(_side("On this page", [(f"#{a}", t, False) for a, t in ABOUT_SECTIONS]))
    if not blocks_:
        return ""
    return f'<aside class="sidebar" aria-label="{esc(section or "Site")} contents">' + "\n".join(blocks_) + "</aside>"


def _analytics(site: dict) -> str:
    """The Cloudflare Web Analytics beacon, on every page once data/site.yaml has the site's token. It sets no
    cookies."""
    token = str(site.get("cloudflare_analytics_token") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9]{16,64}", token):  # validated in data.py; letters and digits need no escaping
        return ""
    return ("<script type=\"module\" src=\"https://static.cloudflareinsights.com/beacon.min.js\" "
            f"data-cf-beacon='{{\"token\": \"{token}\"}}'></script>\n")


def licences(site: dict) -> str:
    """The footer's licence line: "Data and text: CC BY 4.0; code: MIT", with links to the licences."""
    data, code = licence_names(site)
    return (f'Data and text: <a href="{esc(site["license_url"])}">{esc(data)}</a>; code: '
            f'<a href="{esc(site["repository"])}/blob/main/LICENSE">{esc(code)}</a>')


def credit(index: Index) -> str:
    """The project's credit line from data/site.yaml, verbatim, with the maintainer's name linked."""
    site = index.site
    name = esc(site["maintainer"]["name"])
    link = f'<a href="https://github.com/{esc(site["maintainer"]["github"])}">{name}</a>'
    return esc(site["credit"]).replace(name, link, 1)


# ---------------------------------------------------------------------------------------------- small parts

def _tag(text: str, kind: str, title: str = "", href: str = "") -> str:
    tip = f' title="{esc(title)}"' if title else ""
    if href:
        return f'<a class="tag tag-{kind}" href="{esc(href)}"{tip}>{esc(text)}</a>'
    return f'<span class="tag tag-{kind}"{tip}>{esc(text)}</span>'


def _lang_tag(lang: str) -> str:
    _, cls = LANG_CODES.get(lang, (lang, "other"))
    return f'<span class="lang lang-{cls}">{esc(lang)}</span>'


def _langs(langs: list[str]) -> str:
    return " ".join(_lang_tag(lang) for lang in langs)


def _validation(i: dict, href: str = "") -> str:
    """Table cell: the stated evidence as a tag that names what the implementation was compared with, linked to the
    details further down the page."""
    v = i["validation"]
    cell = _tag(validation_label(i), _validation_kind(i), VALIDATION_LONG[v] + (" Details below." if href else ""),
                href=href)
    if i.get("validation_scope"):  # how far the check goes, e.g. "calibration signal only"
        cell += f'<br><span class="small muted">({esc(i["validation_scope"])})</span>'
    also = validation_also(i)
    if also:
        cell += f'<br><span class="small muted">{esc(also)}</span>'
    return cell


def _validation_kind(i: dict) -> str:
    """The colour of an evidence tag. Comparisons only with related code (the code it was ported from, a port of it,
    or another port of the same code) are grey: they show a faithful port, not an independent check."""
    if i["validation"] in ("cross-implementation", "reference-code") and only_related(i):
        return "neutral"
    return VALIDATION_KIND[i["validation"]]


def _maintainer_check(index: Index, p: dict) -> str:
    """The list maintainer's own observation about a project, clearly set apart from what the project states."""
    if not p.get("maintainer_check"):
        return ""
    return (f'<p class="maintainer-check"><strong>Checked by the maintainer of {esc(index.site["name"])}:</strong> '
            f"{inline(p['maintainer_check'])}</p>")


def _validation_ids(impls: list[dict], first) -> dict[int, str]:
    """Anchors of the validation details, e.g. v-sharpness-din-45692-2009 (or v-mosqito-… on a metric page)."""
    ids: dict[int, str] = {}
    seen: dict[str, int] = {}
    for i in impls:
        base = f"v-{first(i)}-{i['reference']}"
        seen[base] = seen.get(base, 0) + 1
        ids[id(i)] = base if seen[base] == 1 else f"{base}-{seen[base]}"
    return ids


def _validation_section(index: Index, path: str, impls: list[dict], ids: dict[int, str], *, on_metric: bool) -> str:
    """"How it was validated": for each implementation (rows with the same evidence and details together), the
    evidence it states, what it was compared with and the details it gives. Rows with nothing stated share one line."""
    groups, silent = validation_groups(impls, (lambda i: i["_project"]["id"]) if on_metric else (lambda i: ""))
    triples = [(i["_project"]["id"], i["metric"], i["reference"]) for i in impls]
    linked = lambda q: _project_link(path, q)  # noqa: E731

    def title(i: dict) -> str:
        if on_metric:
            p = i["_project"]
            head = _project_link(path, p) + (f" {GROUP_TAGS[p['_group']]}" if p["_group"] in GROUP_TAGS else "")
            if i.get("_via"):
                head += f' <span class="muted">via {esc(i["_via"]["name"])}</span>'
        else:
            head = _metric_link(path, i["_metric"])
        head += f' <span class="sep">·</span> {esc(i["_ref"]["label"])}'
        if i.get("scope") and triples.count((i["_project"]["id"], i["metric"], i["reference"])) > 1:
            head += f' <span class="muted">({esc(i["scope"])})</span>'
        return head

    # A row that LISQM has run gets an entry even when its project states nothing, so that its run can follow.
    groups += [[i] for i in silent if run_shown(i)]
    silent = [i for i in silent if not run_shown(i)]
    place = {id(i): n for n, i in enumerate(impls)}
    groups.sort(key=lambda g: min(place[id(j)] for j in g))  # in the order of the rows, as before
    entries = []
    checked_by_maintainer: set[str] = set()
    for group in groups:
        i = group[0]
        v = i["validation"]
        names = "".join(f'<dt id="{ids[id(j)]}">{title(j)}</dt>' for j in group)
        evidence = (f'<span class="tag tag-{_validation_kind(i)}" title="{esc(VALIDATION_LONG[v])}">'
                    f"{validation_label(i, linked, esc)}</span>")
        if i.get("validation_scope"):
            evidence += f' <span class="muted">({esc(i["validation_scope"])})</span>'
        also = validation_also(i, linked, esc)
        if also:
            evidence += f" {also}"
        origin = []
        if i.get("_derived"):
            own = " (the author's own code)" if i.get("derived_by_author") else ""
            origin.append(f"Ported or adapted from {join_words(derived_names(i, linked, esc))}{own}.")
        if dependence_note(i):
            origin.append(esc(dependence_note(i)))
        source = f'<p class="derived">{" ".join(origin)}</p>' if origin else ""
        details = i.get("validation_details") or []
        body = ("<ul>" + "".join(f"<li>{inline(d)}</li>" for d in details) + "</ul>" if details
                else ("" if source else '<p class="muted">No further details are recorded here.</p>'))
        # On a metric page, the maintainer's own check goes under the project's first entry.
        check = ""
        if on_metric and i["_project"]["id"] not in checked_by_maintainer:
            check = _maintainer_check(index, i["_project"])
            checked_by_maintainer.add(i["_project"]["id"])
        runs = "".join(_run_box(index, path, j, named=len(group) > 1 and not on_metric) for j in group
                       if run_shown(j))
        entries.append(f'{names}\n<dd><p class="evidence">{evidence}</p>{source}{body}{check}{runs}</dd>')
    who = "each project" if on_metric else "the project"
    site = esc(index.site["name"])
    if any(i.get("_run") for i in impls):
        reported = (f"As reported by {who}. Where {site} has run the code itself, the result of its run follows, set "
                    f'apart (<a href="{relative(path, VALIDATION_PAGE)}">independent validation</a>).')
    else:
        reported = f"As reported by {who}; {site} has not run the code."
    parts = [f'<h2 id="validation">How {"they were" if on_metric else "it was"} validated</h2>',
             f'<p class="small muted">{reported} Two implementations that agree can still share the same error. '
             f'<a href="{relative(path, ABOUT)}#validation">Kinds of evidence</a>.</p>']
    if not on_metric and impls:
        parts.append(_maintainer_check(index, impls[0]["_project"]))
    if entries:
        parts.append(f'<dl class="validation{" on-metric" if on_metric else ""}">\n' + "\n".join(entries) + "\n</dl>")
    if silent:
        if not entries:
            parts.append("<p>" + ("None of these projects says how its code was validated." if on_metric
                                  else "The project does not say how any of these were validated.") + "</p>")
        else:
            parts.append(f'<p class="muted">{esc(silent_line(impls, groups, silent, on_metric))}</p>')
    return "\n".join(parts)


def _metric_map_section(index: Index, path: str, m: dict, rel: dict) -> str:
    """The project map with the lines of one metric only."""
    if not RL.count_lines(rel):
        return ""
    to_map = relative(path, MAP)
    picture = _map_picture(index, path, rel, None, f"Project map for {m['name']}")
    if not picture:
        return ("\n".join(['<h2 id="map">Project map</h2>',
                           f'<p>The <a href="{to_map}">project map</a> shows how the projects for this metric are '
                           "connected.</p>"]))
    return "\n".join([
        '<h2 id="map">Project map</h2>',
        f'<p>The <a href="{to_map}">project map</a>, with only the lines for {esc(in_sentence(m["name"]))} between '
        "the projects listed for it."
        + (" Agreement between a project and the code it was ported or adapted from only checks the port."
           if rel["taken"] else "")
        + "</p>",
        picture,
    ])


def _project_map_section(index: Index, path: str, p: dict) -> str:
    """The project map around one project: the lines that join it to other projects, and nothing else."""
    rel = RL.around(index, p["id"])
    if not RL.count_lines(rel):
        return ""
    to_map = relative(path, MAP)
    intro = (f'<p>The lines of the <a href="{to_map}">project map</a> that join {esc(p["name"])} to other projects.'
             + (" Agreement between a project and the code it was ported or adapted from only checks the port."
                if rel["taken"] else "") + "</p>")
    picture = _map_picture(index, path, rel, ("#map-words", "below"),
                           f"Project map around {p['name']}: the same lines are listed in words below the picture.")
    return "\n".join(['<h2 id="map">Project map</h2>', intro] + ([picture] if picture else [])
                     + [_map_words(index, path, rel)])


def _conventions_section(index: Index, path: str, impls: list[dict], general: list[str], *, on_metric: bool) -> str:
    """"Before you compare numbers": choices that make correct implementations give different numbers. A metric
    page lists the metric's general points, then what each project states; a project page lists the project's
    general points, then those of single metrics."""
    stated = stated_conventions(impls, on_metric)
    if not general and not stated:
        return ""
    parts = ['<h2 id="conventions">Before you compare numbers</h2>',
             "<p>Implementations of the same metric can give different numbers without either being wrong. Check "
             "these choices first.</p>"]
    if general:
        parts.append('<ul class="conventions">' + "".join(f"<li>{inline(c)}</li>" for c in general) + "</ul>")
    if stated:
        parts.append("<p>What the projects state:</p>" if on_metric else
                     ("<p>For single metrics:</p>" if general else ""))
        rows = []
        for i, items in stated:
            if on_metric:
                p = i["_project"]
                who = _project_link(path, p) + (f" {GROUP_TAGS[p['_group']]}" if p["_group"] in GROUP_TAGS else "")
            else:
                who = _metric_link(path, i["_metric"]) + f' <span class="muted">({esc(i["_ref"]["label"])})</span>'
            rows.append(f"<dt>{who}</dt><dd><ul>" + "".join(f"<li>{inline(c)}</li>" for c in items) + "</ul></dd>")
        parts.append('<dl class="conventions">' + "".join(rows) + "</dl>")
    return "\n".join(part for part in parts if part)


def _ref_tag(r: dict) -> str:
    return _tag(ref_status(r), REF_KIND[r["status"]])


def _group_tag(p: dict) -> str:
    group = p["_group"]
    label = {"newly-released": "newly released", "others": "other", "unknown": "status unknown"}.get(group, group)
    return _tag(label, GROUP_KIND[group], GROUPS[group])


def _activity_tag(p: dict, short: bool = False) -> str:
    """The activity state; the short form, for tables that also show the last commit, keeps the date in a tooltip."""
    kind = ACTIVITY_KIND.get(p["_activity"], "neutral")
    if short:
        return _tag(p["_activity"], kind, activity_text(p))
    return _tag(activity_text(p), kind)


# Markers for the groups that need one; established projects have none.
NEW_TAG = _tag("new", "new", "Newly released. " + GROUPS["newly-released"])
DEV_TAG = _tag("developing", "dev", "Developing. " + GROUPS["developing"])
LEGACY_TAG = _tag("legacy", "legacy", "Legacy. " + GROUPS["legacy"])
GROUP_TAGS = {"newly-released": NEW_TAG, "developing": DEV_TAG, "legacy": LEGACY_TAG}


def _strong(p: dict, html: str) -> str:
    """A project's name as given, in bold for a super project."""
    return f"<strong>{html}</strong>" if p["_super"] else html


def _project_link(path: str, p: dict, narrow: bool = False) -> str:
    """A link to a project's page; the name of a super project is in bold, wherever it appears. In a narrow column a
    long name can break inside its words."""
    name = _breakable(p["name"]) if narrow else esc(p["name"])
    name = f"<strong>{name}</strong>" if p["_super"] else name
    return f'<a href="{relative(path, project_path(p))}">{name}</a>'


def _metric_link(path: str, m: dict, label: str | None = None) -> str:
    return f'<a href="{relative(path, metric_path(m))}">{esc(label or m["name"])}</a>'


def _ref_link(r: dict) -> str:
    url = r.get("url") or (f"https://doi.org/{r['doi']}" if r.get("doi") else "")
    return f'<a href="{esc(url)}">{esc(r["label"])}</a>' if url else esc(r["label"])


def _edition_link(path: str, r: dict) -> str:
    """An edition linked to the standard or paper, or, when it has no address online, to its full citation on the
    Standards page."""
    if r.get("url") or r.get("doi"):
        return _ref_link(r)
    return (f'<a href="{relative(path, STANDARDS)}#ref-{esc(r["id"])}" title="Full reference on the Standards page">'
            f'{esc(r["label"])}</a>')


def _functions(i: dict) -> str:
    return ", ".join(f"<code>{esc(f)}</code>" for f in i.get("functions") or [])


def _state_tag(state: str, href: str = "") -> str:
    """A row that is not simply available: unreleased (merged, not in a release), PR (proposed: an open pull
    request) or partial (it computes only part of the metric)."""
    kind = {"unreleased": "warn"}.get(state, "neutral")
    title = IMPL_STATUS_LONG.get(state, "Computes only part of the metric.")
    return _tag(IMPL_STATUS.get(state, state), kind, title, href=href)


def _licence_tag(p: dict, i: dict | None = None) -> str:
    """'no licence', 'non-commercial' or 'source-available' when the code may not be free to reuse."""
    flag = licence_flag(p, i)
    return _tag(flag, "neutral", licence_flag_text(p, i)) if flag else ""


def _status_note(i: dict, licence: bool = False) -> str:
    """Notes cell: state tags first (new project, licence where projects are compared, unreleased, pull request),
    then the free-text note."""
    bits = []
    if i["_project"]["_group"] in GROUP_TAGS:
        bits.append(GROUP_TAGS[i["_project"]["_group"]])
    if licence and _licence_tag(i["_project"], i):
        bits.append(_licence_tag(i["_project"], i))
    if i["status"] in ("unreleased", "proposed"):
        bits.append(_state_tag(i["status"], i.get("link", "")))
    if i.get("partial"):
        bits.append(_state_tag("partial"))
    if i.get("_via"):
        bits.append(f'Computed by {esc(i["_via"]["name"])}.')
    if i.get("_uses"):
        bits.append(f'Uses {esc(join_words([q["name"] for q in i["_uses"]]))}.')
    if i.get("note"):
        bits.append(inline(i["note"]))
    return " ".join(bits)


def _edition_cell(path: str, i: dict) -> str:
    """Edition label, linked to the standard or paper, with scope and first version underneath."""
    cell = _edition_link(path, i["_ref"])
    extra = [esc(i["scope"])] if i.get("scope") else []
    if i.get("since"):
        extra.append(f"since {esc(i['since'])}")
    if extra:
        cell += f'<br><span class="muted">{"; ".join(extra)}</span>'
    return cell


def _table(cls: str, head: list[str], rows: list[list[str]], caption: str = "", ids: list[str] | None = None) -> str:
    """A gridded table; on narrow screens it scrolls sideways inside its own box, or (lists of projects,
    implementations, editions and documents) shows each row as a block with the column names as labels. `ids`
    gives each row an id, so that a link can open the page at that row."""
    cap = f"<caption>{caption}</caption>" if caption else ""
    thead = "".join(f'<th scope="col">{h}</th>' for h in head)
    labels = [re.sub(r"<[^>]+>", "", h) for h in head]
    body = "\n".join((f'<tr id="{ids[i]}">' if ids else "<tr>")
                     + "".join(f'<td data-label="{labels[n] if n < len(labels) else ""}">{c}</td>' if c else
                               f'<td class="empty" data-label="{labels[n] if n < len(labels) else ""}">—</td>'
                               for n, c in enumerate(row)) + "</tr>" for i, row in enumerate(rows))
    return (f'<div class="table-wrap"><table class="grid {cls}">{cap}<thead><tr>{thead}</tr></thead>\n'
            f"<tbody>\n{body}\n</tbody></table></div>")


def _ref_list(refs: list[dict]) -> str:
    items = []
    for r in refs:
        link = r.get("url") or (f"https://doi.org/{r['doi']}" if r.get("doi") else "")
        text = inline(r["citation"]) if r.get("citation") else f"{esc(r['label'])}. {esc(r['title'])}."
        if link:
            text += f' <a href="{esc(link)}">{esc(link)}</a>'
        items.append(f'<li id="ref-{esc(r["id"])}">{text}</li>')
    return '<ol class="refs">\n' + "\n".join(items) + "\n</ol>"


def _software_ld(index: Index, p: dict) -> dict:
    d = {"@type": "SoftwareSourceCode", "name": p["name"], "codeRepository": p["repository"],
         "programmingLanguage": p["languages"], "description": plain(p["summary"]),
         "url": absolute(index, project_path(p))}
    if p.get("full_name"):
        d["alternateName"] = p["full_name"]
    if p["license"] not in ("none", "proprietary-free", "unknown"):
        d["license"] = p["license"]
    if p.get("_last_commit"):
        d["dateModified"] = p["_last_commit"]
    if p.get("_release"):
        d["version"] = str(p["_release"]["version"])
    return d


def _crumbs(*links: str) -> str:
    return '<p class="crumbs">' + ' <span class="sep" aria-hidden="true">›</span> '.join(links) + "</p>"


# ---------------------------------------------------------------------------------------------- timeline

def _breakable(text: str) -> str:
    """Escape a name and allow line breaks inside long CamelCase words and after '+', '/' and '.'."""
    out = esc(text)
    out = re.sub(r"(?<=[a-z])(?=[A-Z])", "<wbr>", out)
    return re.sub(r"(?<=[+/.])(?=\w)", "<wbr>", out)


def _impl_tip(i: dict) -> str:
    p = i["_project"]
    available = ("released" + (f" in {i['since']}" if i.get("since") else "") if p.get("_release") else
                 "on the default branch, no release")
    tip = [", ".join(p["languages"]), {"available": available,
                                       "unreleased": "merged, not yet released",
                                       "proposed": "open pull request, not merged"}[i["status"]],
           activity_text(p)]
    if i.get("_via"):
        tip.append(f"computed by {i['_via']['name']}")
    if p.get("highlight"):
        tip.append(p["highlight"])
    if standing_sentence(p):
        tip.append(standing_sentence(p))
    return p["name"] + ": " + "; ".join(tip)


def _lang_badge(lang: str) -> str:
    """The language as a short code in its colour, in a box: py, m, c++, rs, jl …"""
    code, cls = LANG_CODES.get(lang, (lang[:2].lower(), "other"))
    return f'<span class="lb lang-{cls}" title="{esc(lang)}">{esc(code)}</span>'


# Light markers for the dense timeline: a word after the name instead of a boxed tag. Legacy projects are grey.
TIMELINE_MARKS = {"newly-released": ("new", "new"), "developing": ("dev", "dev")}


def _timeline_impl(path: str, i: dict) -> str:
    """One line per project: its language as a short code, the name (in bold for super projects),
    a marker if the code is not released, and a small "new" or "dev" after newly released and developing projects;
    legacy projects are grey. Version, languages and activity are in the tooltip."""
    p = i["_project"]
    name = _strong(p, _breakable(p["name"]))
    bits = [f'<a href="{relative(path, project_path(p))}">{name}</a>']
    if i["status"] != "available":
        bits.append(_state_tag(i["status"], href=i.get("link", "") if i["status"] == "proposed" else ""))
    if p["_group"] in TIMELINE_MARKS:
        word, kind = TIMELINE_MARKS[p["_group"]]
        bits.append(f'<span class="mk mk-{kind}" title="{esc(GROUP_NAMES[p["_group"]].capitalize())}. '
                    f'{esc(GROUPS[p["_group"]])}">{word}</span>')
    quiet = ' class="quiet"' if p["_group"] == "legacy" else ""
    return (f'<li{quiet} title="{esc(_impl_tip(i))}">{_lang_badge(p["languages"][0])}'
            f'<span class="nm">{" ".join(bits)}</span></li>')


# An edition lists at most this many projects, the most established first. When there are more, the last line
# counts the rest and shows them in place when clicked.
TIMELINE_SHOWN = 4


def _timeline_edition(path: str, m: dict, ref: dict, impls: list[dict]) -> str:
    state = edition_state(m, ref)
    tip = f'{ref["title"]}. {ref_status(ref).capitalize()}.'
    # The label leads to the document's entry on the Standards page.
    label = (f'<a class="ed-label" href="{relative(path, STANDARDS)}#ref-{esc(ref["id"])}" title="{esc(tip)}">'
             f'{_breakable(ref["label"])}</a>')
    if state == "dev":
        label += " " + _tag("in development", "warn")
    # `impls` is in the order established, newly released, developing, legacy.
    shown, rest = (impls, []) if len(impls) <= TIMELINE_SHOWN else (impls[:TIMELINE_SHOWN - 1], impls[TIMELINE_SHOWN - 1:])
    lines = [_timeline_impl(path, i) for i in shown]
    if rest:
        kinds = {}
        for i in rest:
            kinds.setdefault(GROUP_NAMES[i["_project"]["_group"]], []).append(i["_project"]["name"])
        also = "; ".join(f"{', '.join(names)} ({kind})" for kind, names in kinds.items())
        hidden = "".join(_timeline_impl(path, i) for i in rest)
        lines.append(f'<li class="more"><details><summary title="Also: {esc(also)}"><span class="closed">'
                     f'+{len(rest)} more</span><span class="opened" hidden>show fewer</span></summary>'
                     f"<ul>{hidden}</ul></details></li>")
    body = f'<ul>{"".join(lines)}</ul>' if lines else ""
    # Every edition that is neither current nor a draft is grey: superseded standards and earlier model papers
    # alike. The tooltip keeps the exact status.
    return f'<div class="edition ed-{state or "old"}">{label}{body}</div>'


def _timeline(index: Index, path: str) -> str:
    """The editions-by-implementations matrix that opens the home page."""
    bins = time_bins(index)
    head = ['<th scope="col" class="rowhead">Metric</th>']
    for n, (label, _, _) in enumerate(bins):
        head.append(f'<th scope="col" class="now">{esc(label)}</th>' if n == len(bins) - 1
                    else f'<th scope="col">{esc(label)}</th>')
    groups = []
    for fam, rows in timeline(index):
        lines = [f'<tr class="family" id="{esc(fam["id"])}"><th scope="rowgroup" colspan="{len(bins) + 1}">'
                 f'<span>{esc(fam["name"])}</span></th></tr>']
        for row in rows:
            m = row["metric"]
            cells = []
            for n, cell in enumerate(row["cells"]):
                cls = "bin life" if n >= row["first"] else "bin"
                editions = "".join(_timeline_edition(path, m, ref, impls) for ref, impls in cell)
                cells.append(f'<td class="{cls}">{editions}</td>')
            lines.append(f'<tr><th scope="row" class="rowhead">{_metric_link(path, m)}'
                         f'<span class="unit">{esc(m["unit"])}</span></th>' + "".join(cells) + "</tr>")
        groups.append("<tbody>\n" + "\n".join(lines) + "\n</tbody>")
    used = {i["_project"]["languages"][0] for _, rows in timeline(index) for row in rows for cell in row["cells"]
            for _, impls in cell for i in impls}
    labels = {"MATLAB": "MATLAB or Octave"}
    key_langs = " ".join(f'<span class="key-lang">{_lang_badge(lang)} {esc(labels.get(lang, lang))}</span>'
                         for lang in sorted(used, key=language_order))
    legend = (
        '<div class="legend">'
        '<p><span class="key key-current">ISO 532-1:2017</span> current edition '
        '<span class="key key-old">ISO 226:2003</span> earlier or other edition '
        f'{_tag("in development", "warn")} draft or new work item '
        '<span class="key key-life"></span> years since the metric’s first edition</p>'
        f'<p class="key-langs">Language: {key_langs}</p>'
        f"<p><strong>Bold name</strong>: {esc(' or '.join(dict.fromkeys(p['highlight'] for p in index.super_projects())))} "
        "· no marker: established · "
        '<span class="mk mk-new">new</span> newly released, first released less than about a year ago and not yet '
        'seen to be widely used · <span class="mk mk-dev">dev</span> developing: public for more than a year, without a '
        'publication or documented use by others · <span class="key-quiet">grey name</span>: legacy, archived or '
        f"no commit for three years or more · each edition shows at most {TIMELINE_SHOWN} projects, the most "
        "established first; <em>+ more</em> shows the rest</p>"
        f'<p>{_state_tag("unreleased")} merged, not in a release yet · {_state_tag("proposed")} open pull request · '
        "hover over a name for its languages, version and status</p>"
        "</div>")
    return "\n".join([
        '<section class="timeline-section" aria-labelledby="timeline">',
        '<h2 id="timeline">Editions and implementations</h2>',
        "<p>Each standard edition or model paper is placed in the column of the year it appeared, with the projects "
        "that implement it below. Projects in bold and other established projects come first, then newly released, "
        "developing and legacy ones. Hover over a name for details, or open a metric’s page for its function names and "
        "validation.</p>",
        legend,
        '<div class="table-wrap"><table class="timeline"><thead><tr>' + "".join(head) + "</tr></thead>\n"
        + "\n".join(groups) + "\n</table></div>",
        _others_note(index, path),
        "</section>",
    ])


def _others_note(index: Index, path: str) -> str:
    """Tools that call one of the listed projects instead of computing the metrics themselves."""
    others = index.others()
    if not others:
        return ""
    names = join_words([f'{_project_link(path, p)} (via '
                        f'{join_words(list(dict.fromkeys(i["_via"]["name"] for i in p["_impls"])))})' for p in others])
    one = len(others) == 1
    return (f'<p class="others-note"><strong>Others.</strong> {names} {"calls" if one else "call"} one of the '
            "projects above instead of computing the metrics themselves, so "
            f'{"it is" if one else "they are"} not in the timeline. See '
            f'<a href="{relative(path, PROJECTS)}#others">Others</a> on the projects page.</p>')


# ---------------------------------------------------------------------------------------------- pages

def home(index: Index) -> str:
    path = HOME
    site = index.site
    langs = index.languages()
    parts = [
        f"<h1>{esc(site['tagline'])}</h1>",
        f'<p class="byline">Updated {esc(long_date(index.as_of()))} · {plural(len(index.metrics), "metric")} · '
        f'{plural(len(index.projects), "project")} · {plural(len(langs), "language")} · '
        f'{plural(len(index.references), "standard or paper", "standards and papers")}</p>',
        '<p class="lead">Find an open-source method to calculate psychoacoustic metrics such as loudness, sharpness, '
        "roughness and tonality, one that you can trust and that best fits your coding environment, whether "
        "Python, MATLAB, C/C++, Rust, Julia or another language. Each implementation is listed under the edition of "
        "the standard or model it follows, with the validation it reports, so that you can judge whether its "
        "results are credible. The chart below shows which projects implement which edition.</p>",
        _timeline(index, path),
        '<div class="columns">',
        '<section class="col-main" aria-labelledby="gaps">',
        '<h2 id="gaps">Gaps</h2>',
    ]
    gaps = index.gaps()
    if gaps:
        parts.append("<p>No available open-source implementation of the current edition has been found for:</p>")
        parts.append("<ul>" + "".join(f"<li>{_metric_link(path, m, m['title'])}</li>" for m in gaps) + "</ul>")
    else:
        parts.append("<p>Every metric in the list has at least one available open-source implementation of its "
                     "current edition.</p>")
    if index.new_only():
        parts.append("<p>For the following metrics, the only released implementations of the current edition come "
                     "from newly released projects, not yet seen to be widely used:</p>")
        parts.append("<ul>" + "".join(f"<li>{_metric_link(path, m, m['title'])}</li>"
                                      for m in index.new_only()) + "</ul>")
    parts.append(f'<p>The <a href="{relative(path, LANGUAGES)}">Languages</a> page shows which metrics can be '
                 "computed in Python, MATLAB, C and other languages.</p>")
    parts.append("</section>")
    parts.append('<section class="col-side" aria-labelledby="updates">')
    parts.append('<h2 id="updates">Recent updates</h2>')
    parts.append('<ul class="updates">' + "".join(
        f'<li><a href="{relative(path, UPDATES)}#{esc(update_anchor(u))}">{esc(long_date(u["date"]))}</a>: '
        f'{esc(u["title"])}</li>' for u in index.updates[:5]) + "</ul>")
    parts.append('<h2 id="contribute">Contribute</h2>')
    parts.append(f'<p>If an implementation is missing or a fact is wrong, '
                 f'<a href="{esc(site["repository"])}/issues/new/choose">open an issue</a>, send a pull request or '
                 f'<a href="{relative(path, FAQ)}#message">leave a message</a>.</p>')
    parts.append("</section>")
    parts.append("</div>")

    ld = [
        {"@type": "WebSite", "name": site["name"], "alternateName": site["title"], "url": site["base_url"],
         "description": plain(site["description"])},
        {"@type": "Dataset", "name": f"{site['name']}: {site['title']}", "description": plain(site["description"]),
         "url": site["base_url"], "license": site["license_url"],
         "creator": {"@type": "Person", "name": site["maintainer"]["name"],
                     "url": f"https://github.com/{site['maintainer']['github']}"},
         "creditText": site["credit"],
         "dateModified": index.as_of(), "isAccessibleForFree": True,
         "keywords": ["psychoacoustics", "psychoacoustic metrics", "sound quality", "loudness", "sharpness",
                      "roughness", "fluctuation strength", "tonality", "ISO 532", "ECMA-418", "DIN 45692",
                      "open-source software"],
         "distribution": [
             {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": site["base_url"] + "index.json"},
             {"@type": "DataDownload", "encodingFormat": "text/markdown", "contentUrl": site["base_url"] + "llms-full.txt"}]},
    ]
    description = (f"Find an open-source method you can trust to calculate psychoacoustic metrics such as loudness, "
                   f"sharpness, roughness and tonality: {len(index.projects)} projects in {join_words(langs)}, each listed under "
                   f"the edition of the standard or model it follows. Updated {index.as_of()}.")
    return layout(index, path, title=f"{site['name']}: {site['tagline']}", description=description, body="\n".join(parts),
                  section="Home", jsonld=ld)


def _in_short_block(index: Index, m: dict, path: str) -> str:
    """The answer first: current edition, then its implementations grouped by language, then the rest."""
    name = lambda p: _project_link(path, p)  # noqa: E731
    groups = by_language(m["_current_impls"], name, tags=GROUP_TAGS)
    first = esc(current_statement(index, m)) + (" Open-source implementations of it:" if groups
                                                else " No open-source implementation of it has been found.")
    parts = ['<div class="in-short">', f"<p>{first}</p>"]
    if groups:
        parts.append('<ul class="by-lang">' + "".join(
            f"<li>{_lang_tag(lang)} {', '.join(names)}</li>" for lang, names in groups) + "</ul>")
    if only_new(m):
        parts.append(f'<p class="caution">{esc(ONLY_NEW)}</p>')
    older = [i for i in dedupe(m["_older_impls"]) if i["_ref"]["status"] != "in-development"]
    if older:
        parts.append('<p class="older">Earlier editions or related models: '
                     + join_words([impl_phrase(i, name, esc, with_ref=True) for i in older]) + ".</p>")
    parts.append("</div>")
    return "\n".join(parts)


def metric_page(index: Index, m: dict) -> str:
    path = metric_path(m)
    rel = RL.relations(index, m)  # the project map, for this metric only
    name = lambda p: _project_link(path, p)  # noqa: E731
    fam = m["_family"]
    meta = [f"Unit: {esc(m['unit'])}"]
    if m.get("aka"):
        meta.append("Also known as " + esc(", ".join(m["aka"])))
    parts = [
        _crumbs(f'<a href="{relative(path, METRICS)}">Metrics</a>',
                f'<a href="{relative(path, METRICS)}#{esc(fam["id"])}">{esc(fam["name"])}</a>'),
        f"<h1>{esc(m['title'])}</h1>",
        f'<p class="byline">{" · ".join(meta)}</p>',
        blocks(m["summary"]),
        _in_short_block(index, m, path),
    ]
    if m.get("notes"):
        parts.append(blocks(m["notes"]))

    parts.append('<h2 id="editions">Editions and who implements them</h2>')
    rows = []
    for rid in reversed(m["references"]):
        r = index.ref[rid]
        impls = dedupe([i for i in m["_impls"] if i["reference"] == rid])
        who = ", ".join(name(i["_project"]) + (f" {GROUP_TAGS[i['_project']['_group']]}"
                                               if i["_project"]["_group"] in GROUP_TAGS else "")
                        + ("" if i["status"] == "available" else " " + _state_tag(i["status"]))
                        + (" " + _state_tag("partial") if i.get("partial") else "")
                        for i in impls)
        status = _ref_tag(r)
        if r.get("revision"):
            status += f'<br><span class="muted">{inline(r["revision"])}</span>'
        label = _edition_link(path, r)
        if r["status"] in ("superseded", "withdrawn"):
            label = f'<span class="old">{label}</span>'
        elif rid in m["current"]:
            label = f"<strong>{label}</strong>"
        rows.append([esc(month(r.get("date"))) or "—", label, status,
                     inline((m.get("edition_notes") or {}).get(rid, "")), who])
    parts.append(_table("editions", ["Date", "Edition", "Status", "What changed", "Implemented by"], rows))

    parts.append(_metric_map_section(index, path, m, rel))
    parts.append('<h2 id="implementations">Implementations</h2>')
    checked = m["_all_impls"]  # every row, also those computed by another project
    ids = _validation_ids(checked, lambda i: i["_project"]["id"])
    stated = {id(i) for group in validation_groups(checked, lambda i: i["_project"]["id"])[0] for i in group}
    if m["_impls"]:
        rows = [[f'{name(i["_project"])}<br>{_langs(i["_project"]["languages"])}', _edition_cell(path, i),
                 _functions(i), _validation(i, f"#{ids[id(i)]}" if id(i) in stated else ""),
                 _status_note(i, licence=True)]
                for i in m["_impls"]]
        parts.append(_table("impls", ["Project", "Edition", "Functions", "Validation (as stated)", "Notes"], rows))
        ported = (' The <a href="#map">project map</a> above shows which project was ported or adapted from which.'
                  if rel["taken"] else "")
        parts.append(f'<p class="small muted">Projects in bold and other established projects come first, then '
                     f"newly released, developing and legacy ones. Validation is what each project says about its own "
                     f'testing. The details are <a href="#validation">below</a>, and the kinds of evidence are '
                     f'explained on <a href="{relative(path, ABOUT)}#validation">the About page</a>.{ported}</p>')
    else:
        parts.append("<p>No open-source implementation has been found yet. If you know one, please "
                     f'<a href="{esc(index.site["repository"])}/issues/new/choose">open an issue</a>.</p>')
    if m["_via_impls"]:
        calls = dedupe(m["_via_impls"])
        parts.append("<p>Also available through tools that call one of these implementations: " + join_words(
            [f'{name(i["_project"])} (via {esc(i["_via"]["name"])}, {esc(i["_ref"]["label"])})' for i in calls])
            + ".</p>")
    if m.get("see_also"):
        parts.append("<p>See also: " + ", ".join(_metric_link(path, index.metric[s], index.metric[s]["title"])
                                                  for s in m["see_also"]) + ".</p>")
    if checked:
        parts.append(_validation_section(index, path, checked, ids, on_metric=True))
    if any(r["metric"] is m for r in index.runs.values()):
        parts.append(_runs_section(index, path, [r for r in index.runs.values() if r["metric"] is m]))
    parts.append(_conventions_section(index, path, checked, m.get("conventions") or [], on_metric=True))
    parts.append('<h2 id="references">References</h2>')
    parts.append(_ref_list([index.ref[r] for r in m["references"]]))

    projects = list(dict.fromkeys(i["_project"]["id"] for i in m["_impls"]))
    ld = [{"@type": "CollectionPage", "name": m["title"], "url": absolute(index, path),
           "description": plain(m["summary"]), "dateModified": index.as_of(),
           "about": {"@type": "DefinedTerm", "name": m["name"], "alternateName": m.get("aka") or [],
                     "description": plain(m["summary"])},
           "mainEntity": {"@type": "ItemList", "numberOfItems": len(projects), "itemListElement": [
               {"@type": "ListItem", "position": n, "item": _software_ld(index, index.project[pid])}
               for n, pid in enumerate(projects, 1)]}},
          {"@type": "BreadcrumbList", "itemListElement": [
              {"@type": "ListItem", "position": 1, "name": index.site["name"], "item": index.site["base_url"]},
              {"@type": "ListItem", "position": 2, "name": m["title"], "item": absolute(index, path)}]}]
    current = join_words([index.ref[r]["label"] for r in m["current"]])
    impl_names = join_words(list(dict.fromkeys(i["_project"]["name"] for i in m["_current_impls"])))
    description = (f"Open-source implementations of {m['title']}: {impl_names or 'none found yet'}. "
                   f"Current edition {current}; which tool implements which edition, functions and validation.")
    return layout(index, path, title=f"{m['title']}: open-source implementations", description=description,
                  body="\n".join(parts), section="Metrics", jsonld=ld, og_type="article")


def project_page(index: Index, p: dict) -> str:
    path = project_path(p)
    facts: list[tuple[str, str]] = [("Full name", esc(p["full_name"]))] if p.get("full_name") else []
    facts.append(("Repository", f'<a href="{esc(p["repository"])}">{esc(p["repository"])}</a>'))
    if p.get("homepage"):
        facts.append(("Homepage", f'<a href="{esc(p["homepage"])}">{esc(p["homepage"])}</a>'))
    if p.get("docs"):
        facts.append(("Documentation", f'<a href="{esc(p["docs"])}">{esc(p["docs"])}</a>'))
    facts.append(("Language", _langs(p["languages"])))
    facts.append(("Kind", f'{esc(PROJECT_KINDS[p["kind"]])}<br><span class="muted">{esc(KINDS[p["kind"]])}</span>'))
    group = f'{_group_tag(p)} <span class="muted">{esc(GROUPS[p["_group"]])}'
    if highlight_sentence(p):
        group += " " + esc(highlight_sentence(p))
    facts.append(("Group", group + "</span>"))
    lic = esc(p["license"]) if p["license"] != "none" else "none stated (no licence file)"
    if p.get("license_note"):
        lic += f'<br><span class="muted">{inline(p["license_note"])}</span>'
    facts.append(("Licence", lic))
    for pkg in p.get("packages") or []:
        reg, tmpl = REGISTRIES[pkg["registry"]]
        url = pkg.get("url") or (tmpl.format(name=pkg["name"]) if tmpl else "")
        label = f"{esc(reg)} <code>{esc(pkg['name'])}</code>"
        facts.append(("Package", f'<a href="{esc(url)}">{label}</a>' if url else label))
    if p.get("install"):
        facts.append(("Install", f"<code>{esc(p['install'])}</code>"))
    rel = esc(release_text(p))
    if p.get("_prerelease"):
        pr = p["_prerelease"]
        rel += f'; pre-release {esc(pr.get("version"))} ({esc(month(pr.get("date")))})'
    facts.append(("Latest release", rel))
    facts.append(("Last commit", f'{esc(p["_last_commit"] or "unknown")} {_activity_tag(p)}'))
    if p.get("_stars") is not None:
        facts.append(("GitHub stars", esc(p["_stars"])))
    if p.get("maintainers"):
        facts.append(("Maintainers", esc(", ".join(p["maintainers"]))))
    ai = "disclosed" if p["ai_assistance"] == "disclosed" else "not stated"
    if p.get("ai_note"):
        ai += f' <span class="muted">({inline(p["ai_note"])})</span>'
    facts.append(("AI assistance", ai))
    if p.get("paper"):
        paper = inline(p["paper"]["citation"])
        link = p["paper"].get("url") or (f"https://doi.org/{p['paper']['doi']}" if p["paper"].get("doi") else "")
        if link:
            paper += f' <a href="{esc(link)}">{esc(link)}</a>'
        facts.append(("Paper", paper))
    facts.append(("How to cite", inline(how_to_cite(p))))
    if p["_runs"]:
        # One line per version and day of a run, with the results pages of what was run.
        by_run: dict[tuple[str, str], list[str]] = {}
        for run in p["_runs"]:
            by_run.setdefault((str(run["result"]["version"]), run["result"]["date"]), []).append(
                f'<a href="{relative(path, run_path(run["block"]))}">{esc(index.runs[run["block"]]["name"])}</a>')
        facts.append((f"Run by {esc(index.site['name'])}", "<br>".join(
            f'{", ".join(links)}: version {esc(version)}, {esc(long_date(day))}'
            for (version, day), links in by_run.items())))
    facts.append(("Entry checked", esc(long_date(p["checked"]))))

    parts = [
        _crumbs(f'<a href="{relative(path, PROJECTS)}">Projects</a>',
                f'<a href="{relative(path, PROJECTS)}#{esc(p["_group"])}">'
                f'{esc(dict(GROUP_HEADINGS)[p["_group"]])}</a>'),
        f"<h1>{esc(p['name'])}</h1>",
        f'<p class="byline">{_langs(p["languages"])} · {esc(PROJECT_KINDS[p["kind"]].lower())} · '
        f"{_group_tag(p)} {_activity_tag(p)}</p>",
    ]
    if p.get("access"):
        parts.append(f'<p class="notice notice-info"><strong>Status unknown.</strong> {esc(ACCESS[p["access"]])} '
                     f'{inline(p["access_note"])} {esc(ACCESS_WORDS[p["access"]][0])}</p>')
    if p["_others"]:
        callee = join_words([_project_link(path, q) for q in {i["_via"]["id"]: i["_via"] for i in p["_impls"]}.values()])
        parts.append(f'<p class="notice notice-info"><strong>Listed under Others.</strong> It does not compute the '
                     f"metrics itself; its results come from {callee}.</p>")
    if p["standing"] == "newly-released" and not p.get("access"):
        parts.append(f'<p class="notice"><strong>Newly released project.</strong> {esc(standing_sentence(p))} '
                     "Check its validation before relying on it.</p>")
    elif p["_group"] == "legacy":
        parts.append(f'<p class="notice notice-legacy"><strong>Legacy project.</strong> {esc(standing_sentence(p))} '
                     "Its code may follow an older edition and may not run with current software.</p>")
    parts.append(blocks(p["summary"]))
    parts.append('<table class="facts"><tbody>' + "".join(f'<tr><th scope="row">{k}</th><td>{v}</td></tr>'
                                                         for k, v in facts) + "</tbody></table>")
    if p.get("access"):
        _, heading, note = ACCESS_WORDS[p["access"]]
        parts.append(f'<h2 id="claim">{esc(heading)}</h2>')
        parts.append(f"<p>{inline(p['claim'])}</p>")
        parts.append(f'<p class="small muted">{esc(note)}</p>')
    else:
        parts.append('<h2 id="implements">What it implements</h2>')
        ids = _validation_ids(p["_impls"], lambda i: i["metric"])
        stated = {id(i) for group in validation_groups(p["_impls"], lambda i: "")[0] for i in group}
        rows = [[_metric_link(path, i["_metric"]), _edition_cell(path, i), _functions(i),
                 _validation(i, f"#{ids[id(i)]}" if id(i) in stated else ""), _status_note(i)] for i in p["_impls"]]
        parts.append(_table("impls", ["Metric", "Edition", "Functions", "Validation (as stated)", "Notes"], rows))
        if p.get("unclassified"):
            parts.append('<h3 id="unclassified">Not assigned to a listed model</h3>')
            parts.append('<p class="small muted">Computed by the project, but not filed under a model or edition of '
                         "this list, so not counted on the metric pages: the project's sources disagree on the model, "
                         "or it follows none of them.</p>")
            parts.append(_table("impls", ["Metric family", "Functions", "Notes"], [
                [esc(index.family[u["family"]]["name"]), _functions(u), inline(u["text"])]
                for u in p["unclassified"]]))
        parts.append(_validation_section(index, path, p["_impls"], ids, on_metric=False))
        parts.append(_project_map_section(index, path, p))
        parts.append(_conventions_section(index, path, p["_impls"], p["_general_conventions"], on_metric=False))
    if p.get("notes"):
        parts.append('<h2 id="notes">Notes</h2>')
        parts.append("<ul>" + "".join(f"<li>{inline(n)}</li>" for n in p["notes"]) + "</ul>")
    if p.get("caveats"):
        parts.append('<h2 id="caveats">Before you rely on it</h2>')
        parts.append('<ul class="caveats">' + "".join(f"<li>{inline(c)}</li>" for c in p["caveats"]) + "</ul>")
    parts.append('<h2 id="sources">Sources</h2>')
    parts.append('<ol class="refs">' + "".join(f'<li><a href="{esc(s)}">{esc(s)}</a></li>' for s in p["sources"])
                 + "</ol>")
    metrics = join_words(list(dict.fromkeys(i["_metric"]["name"] for i in p["_impls"])))
    description = f"{p['name']} ({', '.join(p['languages'])}): {plain(p['summary'])}" + (
        f" Implements: {metrics}." if metrics else "")
    ld = [_software_ld(index, p)]
    return layout(index, path, title=f"{p['name']}: {', '.join(p['languages'])} implementation of psychoacoustic metrics",
                  description=description[:300], body="\n".join(parts), section="Projects", jsonld=ld,
                  og_type="article")


def _project_names(path: str, impls: list[dict]) -> str:
    """Projects as a compact inline list: language code, name (bold for super projects), and markers for
    unreleased code and newly released projects; legacy projects are grey."""
    best: dict[str, dict] = {}
    for i in impls:
        key = i["_project"]["id"]
        if key not in best or (i["status"] == "available" and best[key]["status"] != "available"):
            best[key] = i
    out = []
    for i in best.values():
        p = i["_project"]
        bit = _lang_badge(p["languages"][0]) + _project_link(path, p)
        if i["status"] != "available":
            bit += " " + _state_tag(i["status"])
        if p["_group"] in GROUP_TAGS:
            bit += " " + GROUP_TAGS[p["_group"]]
        cls = "pn quiet" if p["_group"] == "legacy" else "pn"
        out.append(f'<span class="{cls}" title="{esc(_impl_tip(i))}">{bit}</span>')
    return " ".join(out)


def _key(index: Index) -> str:
    """The language codes and the tags used in the lists of projects."""
    langs = sorted({lang for p in index.projects for lang in p["languages"][:1]}, key=language_order)
    labels = {"MATLAB": "MATLAB or Octave"}
    codes = " ".join(f'<span class="key-lang">{_lang_badge(lang)} {esc(labels.get(lang, lang))}</span>'
                     for lang in langs)
    tags = (f"{NEW_TAG} newly released · {DEV_TAG} developing · {LEGACY_TAG} legacy · "
            f"{_state_tag('unreleased')} merged, not in a release yet · {_state_tag('proposed')} open pull request")
    return f'<p class="key-langs small">{codes}</p>\n<p class="small muted">{tags}</p>'


def metrics_page(index: Index) -> str:
    path = METRICS
    parts = [
        "<h1>Metrics</h1>",
        f'<p class="byline">{plural(len(index.metrics), "metric")} in {plural(len(index.families), "group")}</p>',
        '<p class="lead">Each metric with its unit, the edition that an up-to-date implementation should follow, and '
        "the open-source projects that implement that edition. Every metric has its own page with all editions, "
        "function names and validation.</p>",
        _key(index),
    ]
    for fam, metrics in index.families_with_metrics():
        parts.append(f'<h2 id="{esc(fam["id"])}">{esc(fam["name"])}</h2>')
        if fam.get("summary"):
            parts.append(f"<p>{inline(fam['summary'])}</p>")
        rows = []
        for m in metrics:
            current = join_words([index.ref[r]["label"] for r in m["current"]])
            names = _project_names(path, m["_current_impls"]) or '<span class="muted">none found</span>'
            rows.append([_metric_link(path, m) + f'<br><span class="muted">{esc(m["unit"])}</span>', esc(current),
                         names])
        parts.append(_table("metrics", ["Metric", "Current edition", "Implementations of it"], rows))
    return layout(index, path, title="Psychoacoustic metrics and their current editions",
                  description=(f"{len(index.metrics)} psychoacoustic metrics, from Zwicker loudness to aural "
                               "detectability: unit, current standard edition and open-source implementations."),
                  body="\n".join(parts), section="Metrics")


def _how(p: dict, langs: set[str], index: Index, path: str) -> str:
    """How a project is used from one language: written in it, or a core in another language with an interface
    for it; whether it is a port of another project; how to install it; and the project's own notes."""
    core = p.get("core") or p["languages"][0]
    lang = sorted(langs & set(p["languages"]))[0]
    how = f"Written in {esc(core)}" if core in langs else f"Written in {esc(core)}, with a {esc(lang)} interface"
    if p.get("based_on"):
        how += f"; based on {_project_link(path, index.project[p['based_on']])}"
    how += "."
    install = p.get("install") or ""
    if install and (lang == "Python") == install.startswith("pip") and (lang == "Julia") == ("Pkg" in install):
        how += f" <code>{esc(install)}</code>"
    elif not p.get("packages") and not p.get("language_note"):
        how += ' <span class="muted">From the repository.</span>'
    if p.get("language_note"):
        how += f'<br><span class="muted">{inline(p["language_note"])}</span>'
    return how


def languages_page(index: Index) -> str:
    path = LANGUAGES
    cols = [c for c, _ in COVERAGE_COLUMNS] + ["Other"]
    marks = {"current": "available implementation of the current edition",
             "new": "available implementation of the current edition, but only from newly released projects",
             "partial": "only unreleased, proposed, older-edition or partial implementations",
             "": "none found"}

    def mark(state: str) -> str:
        return (f'<span class="mark mark-{state or "none"}" role="img" aria-label="{esc(marks[state])}" '
                f'title="{esc(marks[state])}"></span>')
    listed = [p for p in index.projects_by_group() if p["_group"] not in ("others", "unknown")]
    parts = [
        "<h1>Languages</h1>",
        f'<p class="byline">{plural(len(index.languages()), "language")} · '
        f'{plural(len(listed), "project")} that compute the metrics themselves</p>',
        '<p class="lead">Which metrics can be computed from each programming language, and how to use each project '
        "from it. Some projects are written in the language itself, some have a compiled core with an interface "
        "for it, and some are ports of another project.</p>",
        '<h2 id="coverage">Coverage by language</h2>',
        f'<p class="small mark-key">{mark("current")} an available implementation of the current edition '
        f'· {mark("new")} the same, but only from newly released projects not yet seen to be widely used · '
        f'{mark("partial")} only unreleased, proposed, older-edition or partial implementations · {mark("")} none '
        "found. A library with bindings counts for each language it can be called from.</p>",
    ]
    rows = []
    for m in index.metrics:
        cov = coverage(m)
        rows.append([_metric_link(path, m)] + [mark(cov[c]) for c in cols])
    parts.append(_table("coverage", ["Metric"] + [esc(c) for c in cols], rows))
    for anchor, title, langs in LANGUAGE_SECTIONS:
        projects = [p for p in listed if langs & set(p["languages"])]
        if not projects:
            continue
        parts.append(f'<h2 id="{anchor}">{esc(title)} <span class="count">{len(projects)}</span></h2>')
        rows = []
        for p in projects:
            name = _project_link(path, p)
            if p["_group"] in GROUP_TAGS:
                name += " " + GROUP_TAGS[p["_group"]]
            if _licence_tag(p):
                name += " " + _licence_tag(p)
            metrics = list(dict.fromkeys((i["_metric"]["id"], bool(i.get("partial"))) for i in p["_impls"]
                                         if i["reference"] in i["_metric"]["current"] and i["status"] == "available"
                                         and not i.get("_via")))
            cover = (", ".join(_metric_link(path, index.metric[mid]) + (" " + _tag("partial", "neutral", "Computes "
                                                                                     "only part of the metric.")
                                                                         if partial else "")
                               for mid, partial in metrics) if metrics else
                     '<span class="muted">older editions or unreleased code only</span>')
            rows.append([name, _how(p, langs, index, path), cover])
        parts.append(_table("langs", ["Project", "How it is used", "Current editions it implements"], rows))
    parts += [
        '<h2 id="across">Calling code across languages</h2>',
        "<p>A project can often be used from a language other than its own. The routes below are general; check "
        "that the code you want to call works with them.</p>",
        "<ul>",
        "<li><strong>MATLAB code from Python.</strong> The "
        '<a href="https://www.mathworks.com/help/matlab/matlab-engine-for-python.html">MATLAB Engine API for '
        "Python</a> runs MATLAB functions from Python. It needs a MATLAB installation and licence. This is how a "
        "MATLAB toolbox such as SQAT or the Auditory Modeling Toolbox can be used from Python. Without MATLAB, "
        "there are Python ports: pySQAT of SQAT, and torch_amt and NumpyLibforPsychoAcoustic of some AMT loudness "
        "models.</li>",
        '<li><strong>Octave code from Python.</strong> <a href="https://pypi.org/project/oct2py/">oct2py</a> runs '
        "GNU Octave functions from Python, without a MATLAB licence, for code that runs in Octave.</li>",
        "<li><strong>Python packages from MATLAB.</strong> MATLAB can "
        '<a href="https://www.mathworks.com/help/matlab/call-python-libraries.html">call Python libraries</a> '
        "directly, so a Python package such as MoSQITo can be used from MATLAB.</li>",
        "<li><strong>C libraries from other languages.</strong> A C library can be called from Python "
        '(<a href="https://docs.python.org/3/library/ctypes.html">ctypes</a> or cffi), Julia (<code>ccall</code>), '
        "Rust and most other languages. MetaSona's Python package loads its C library this way, and soneflow "
        "has a C interface for the same purpose.</li>",
        '<li><strong>Python from Julia.</strong> <a href="https://github.com/JuliaPy/PythonCall.jl">PythonCall.jl</a> '
        "calls Python packages from Julia.</li>",
        "</ul>",
    ]
    return layout(index, path, title="Psychoacoustic metrics by programming language",
                  description=("Which psychoacoustic metrics can be computed in Python, MATLAB, Octave, C, C++, Rust, "
                               "Julia and Pure Data, and how each open-source project is called."),
                  body="\n".join(parts), section="Languages")


PROJECT_COLUMNS = ["Project", "Language", "Licence", "Latest release", "Last commit"]


def _project_row(path: str, p: dict, last: str) -> list[str]:
    """A row of the projects tables: the kind of project goes under its name, and its activity under the date of
    its last commit."""
    # The month of a release stays whole when the cell wraps: "v1.2.1" above "(2024-04)".
    release = re.sub(r" \((\d{4}-\d{2})\)$", r' <span class="when">(\1)</span>', esc(release_text(p)))
    return [f'{_project_link(path, p)}<br><span class="muted">{esc(PROJECT_KINDS[p["kind"]])}</span>',
            _langs(p["languages"]), esc(p["license"]), release,
            f'{esc(p["_last_commit"] or "unknown")}<br>{_activity_tag(p, short=True)}', last]


def projects_page(index: Index) -> str:
    path = PROJECTS
    langs = index.languages()
    to_map = relative(path, MAP)
    # The project map comes first; its own page explains the kinds of line and lists the relations in words.
    picture = _map_picture(index, path, RL.relations(index), (f"{to_map}#words", "on the map page"),
                           "Project map: the same relations are listed in words on the map page.")
    parts = [
        "<h1>Projects</h1>",
        f'<p class="byline">{plural(len(index.projects), "project")} · {plural(len(langs), "language")}</p>',
        "<p>" + highlighted(index.super_projects(), lambda p: esc(p["name"]), esc)
        + " are in bold and come first in every list. The other established projects follow, then newly released, "
        "developing and legacy ones. Tools that only call another project are listed under Others, and projects "
        "whose code could not be opened under Status unknown. “Last commit” is the last commit on the default "
        f"branch. A project is marked inactive after {index.site.get('inactive_after_days', 365)} days without a "
        "commit, and listed as legacy after three years.</p>",
        picture,
        (f'<p class="small muted">The <a href="{to_map}">map page</a> explains each kind of line and lists the same '
         "relations in words.</p>" if picture else ""),
        # Shown only when JavaScript runs (site-src/search.js filters the rows).
        '<div class="table-filter"><label for="project-filter">Filter projects</label><input id="project-filter" '
        'type="search" placeholder="Name, language, licence or metric" autocomplete="off" spellcheck="false">'
        '<span class="count" aria-live="polite"></span></div>',
    ]
    for key, title in GROUP_HEADINGS:
        projects = index.group(key)
        if not projects or key in ("others", "unknown"):
            continue
        parts.append(f'<h2 id="{key}">{esc(title)} <span class="count">{len(projects)}</span></h2>')
        parts.append(f'<p class="muted">{esc(GROUPS[key])}</p>')
        rows = [_project_row(path, p, ", ".join(_metric_link(path, m) + (" " + _state_tag(state) if state else "")
                                                for m, state in covers(p))) for p in projects]
        parts.append(_table("projects", PROJECT_COLUMNS + ["Covers"], rows))
    others = index.others()
    if others:
        parts.append(f'<h2 id="others">Others <span class="count">{len(others)}</span></h2>')
        parts.append(f'<p class="muted">{esc(GROUPS["others"])} They are not listed under the metrics.</p>')
        rows = [_project_row(path, p, join_words([_project_link(path, q) for q in {
                    i["_via"]["id"]: i["_via"] for i in p["_impls"]}.values()])) for p in others]
        parts.append(_table("projects", PROJECT_COLUMNS + ["Calls"], rows))
    unknown = index.group("unknown")
    if unknown:
        parts.append(f'<h2 id="unknown">Status unknown <span class="count">{len(unknown)}</span></h2>')
        parts.append(f'<p class="muted">{esc(GROUPS["unknown"])}</p>')
        rows = [_project_row(path, p, inline(first_sentence(p["claim"]))) for p in unknown]
        parts.append(_table("projects", PROJECT_COLUMNS + ["Claims"], rows))
    ld = [{"@type": "CollectionPage", "name": "Projects", "url": absolute(index, path),
           "mainEntity": {"@type": "ItemList", "numberOfItems": len(index.projects), "itemListElement": [
               {"@type": "ListItem", "position": n, "item": _software_ld(index, p)}
               for n, p in enumerate(index.projects_by_group(), 1)]}}]
    return layout(index, path, title="Projects that implement psychoacoustic metrics",
                  description=(f"{len(index.projects)} open-source projects implementing psychoacoustic metrics in "
                               f"{join_words(langs)}, with licence, latest release and activity."),
                  body="\n".join(parts), section="Projects", jsonld=ld)


def _line_sample(kind: str) -> str:
    """A short sample of a kind of line, for the legend."""
    colour, width, style, arrow = RL.LINES[kind]
    dash = {"dashed": ' stroke-dasharray="6 4"', "dotted": ' stroke-dasharray="2 4"'}.get(style, "")
    head = f'<path d="M30,2 L38,6 L30,10 z" fill="{colour}"/>' if arrow else ""
    return (f'<svg class="line-sample" width="40" height="12" aria-hidden="true"><line x1="1" y1="6" '
            f'x2="{31 if arrow else 39}" y2="6" stroke="{colour}" stroke-width="{width}"{dash}/>{head}</svg>')


def _map_words(index: Index, path: str, rel: dict) -> str:
    """The relations of the map as lists, for readers who cannot see the picture or want to search it. On the map of
    one project (a project page) only the kinds of line it has are listed, under the page's "Project map" heading."""
    link = lambda p: _project_link(path, p)  # noqa: E731

    def source(e: dict) -> str:
        if e["source"]:
            return link(e["source"])
        ref = rel["code_refs"].get(e["key"])
        return f'<a href="{relative(path, STANDARDS)}#ref-{esc(ref)}">{esc(e["name"])}</a>' if ref else esc(e["name"])

    def what(names: list[str]) -> str:
        return f' <span class="muted">({esc(join_words(names))})</span>'

    def by_source(own: bool) -> str:
        groups: dict[str, list[dict]] = {}
        for e in rel["taken"]:
            if e["own"] == own:
                groups.setdefault(e["key"], []).append(e)
        items = []
        for es in groups.values():
            people = list(dict.fromkeys(m for e in es for m in e["shared"]))
            who = f" ({esc(join_words(people))})" if own and people else ""
            items.append(f"<li>From {source(es[0])}{who}: "
                         + "; ".join(link(e["project"]) + what(e["metrics"]) for e in es) + "</li>")
        return "".join(items)

    uses = []
    for (a, b), d in rel["uses"].items():
        bits = ([f"calls {link(index.project[b])}{what(d['calls'])}"] if d["calls"] else []) + \
               ([f"needs {link(index.project[b])}{what(d['needs'])}"] if d["needs"] else [])
        uses.append(f"<li>{link(index.project[a])} {' and '.join(bits)}</li>")
    compares = "".join(f"<li>{link(index.project[a])} against {link(index.project[b])}{what(ms)}</li>"
                       for (a, b), ms in rel["compares"].items())
    people = "".join(f"<li>{link(index.project[a])} and {link(index.project[b])} "
                     f'<span class="muted">({esc(join_words(names))})</span></li>'
                     for (a, b), names in rel["people"].items())
    groups = [("Ported or adapted from another project", by_source(False)), ("The author's own code", by_source(True)),
              ("Used at run time", "".join(uses)), ("Results checked against another project", compares),
              ("Same contributor", people)]
    if rel.get("project"):
        return "\n".join(['<p id="map-words">The same lines in words:</p>']
                         + [f'<h3>{name}</h3>\n<ul class="map-words">{items}</ul>' for name, items in groups if items])
    parts = ['<h2 id="words">In words</h2>']
    for name, items in groups:
        parts += [f"<h3>{name}</h3>", f'<ul class="map-words">{items}</ul>']
    alone = RL.alone(index, rel)
    if alone:
        whom = "it" if len(alone) == 1 else "them"
        parts.append(f"<p>On the map without a line, as no relation is recorded for {whom}: "
                     + join_words([link(p) for p in alone]) + ".</p>")
    unknown = index.group("unknown")
    if unknown:
        whose = "its" if len(unknown) == 1 else "their"
        parts.append(f"<p>Left out, as {whose} code could not be opened: " + join_words([link(p) for p in unknown])
                     + ".</p>")
    return "\n".join(parts)


def _map_picture(index: Index, path: str, rel: dict, words: tuple[str, str] | None,
                 title: str = "Project map: the same relations are listed in words below the picture.") -> str:
    """The legend and the picture of a project map (the map page, the top of the Projects page, a metric page), or ""
    when Graphviz is missing. The legend names only what the picture shows. On phones a hint says that a wide
    picture scrolls sideways, and `words` (a link and where it leads) points to the same relations in words."""
    picture = RL.svg(index, rel, path, LANG_CODES, title)
    if not picture:
        return ""
    shown = RL.shown(index, rel)
    legend = [f"<li>{_line_sample(kind)} {esc(text)}</li>" for kind, text in RL.LEGEND if kind in shown]
    if "super" in shown:
        legend.append('<li><span class="key-box super">SQAT</span> '
                      + esc(join_words([p["name"] for p in index.super_projects()])) + "</li>")
    if "legacy" in shown:
        legend.append('<li><span class="key-box legacy">legacy</span> legacy project</li>')
    if "code" in shown:
        legend.append('<li><span class="key-box code">ISO 532-1</span> program published with a standard or a paper</li>')
    wide = re.search(r"min-width:(\d+)px", picture)
    hint = ""
    if words and (not wide or int(wide.group(1)) > 340):
        hint = (f'<p class="small muted phone-only">Scroll the picture sideways, or read the same relations '
                f'<a href="{words[0]}">in words</a> {words[1]}.</p>')
    elif wide and int(wide.group(1)) > 340:
        hint = '<p class="small muted phone-only">Scroll the picture sideways.</p>'
    return "\n".join(part for part in [
        '<ul class="map-legend">' + "".join(legend) + "</ul>",
        hint,
        f'<div class="map-wrap">{picture}</div>',
    ] if part)


def map_page(index: Index) -> str:
    path = MAP
    rel = RL.relations(index)
    picture = _map_picture(index, path, rel, ("#words", "below"))
    shown = len({e["project"]["id"] for e in rel["taken"]} | {e["key"] for e in rel["taken"] if e["source"]}
                | {k for pair in list(rel["uses"]) + list(rel["compares"]) + list(rel["people"]) for k in pair}
                | {p["id"] for p in RL.alone(index, rel)})
    kinds = "".join(f"<dt>{_line_sample(kind)} {esc(name)}</dt><dd>{esc(text)}</dd>" for kind, name, text in RL.KINDS)
    # A metric page shows the lines of its own metric; one with code ported or adapted from another project as the
    # example.
    example = next((m for m in index.metrics if RL.relations(index, m)["taken"]), None)
    body = "\n".join([
        _crumbs(f'<a href="{relative(path, PROJECTS)}">Projects</a>'),
        "<h1>Project map</h1>",
        f'<p class="byline">{plural(shown, "project")} · {plural(RL.count_lines(rel), "line")}</p>',
        '<p class="lead">Each line joins two projects: code ported or adapted from another project, the author\'s '
        "own code moved between projects, a project that uses another one at run time, results checked against another "
        "project, or a shared contributor. The lines come from the implementation rows on the project pages.</p>",
        "<p>Arrows point from the source to the project that uses it, so sources stand on the left. A check points "
        "the other way: from the project to the one it checked its results against. Click a box to open the "
        "project, or hover over a line to see the metrics behind it.</p>",
        picture or ('<p class="notice notice-info">The picture could not be drawn where this page was built '
                    "(Graphviz is missing). The same relations are listed below.</p>"),
        ('<p class="small muted">Each metric page has the same map with only the lines for that metric, for '
         f'example <a href="{relative(path, metric_path(example))}#map">{esc(example["name"])}</a>.</p>'
         if example else ""),
        '<h2 id="kinds">Kinds of line</h2>',
        f'<dl class="map-kinds">{kinds}</dl>',
        _map_words(index, path, rel),
    ])
    html = layout(index, path, title="Project map",
                  description="How the open-source projects that implement psychoacoustic metrics are connected: "
                              "code ported or adapted from another project, the author's own code, use at run "
                              "time, results checked against another project, and shared contributors.",
                  body=body, section="Projects")
    return html


def standards_page(index: Index) -> str:
    path = STANDARDS
    docs = [r for r in index.references if r["kind"] not in ("paper", "book", "thesis")]
    papers = [r for r in index.references if r["kind"] in ("paper", "book", "thesis")]
    parts = [
        "<h1>Standards and models</h1>",
        f'<p class="byline">{plural(len(docs), "standard document")} · {plural(len(papers), "model reference")}</p>',
        "<p>All documents the list refers to, newest first. Each implementation in the list is tied to one of "
        "these editions, so the tables also show how the definitions changed over time.</p>",
        f'<p class="small">They are also available as BibTeX, together with the papers that describe the listed '
        f'software: <a href="{relative(path, BIBTEX)}">{BIBTEX}</a>.</p>',
    ]
    for title, anchor, refs in (("Standards and regulations", "standards", docs),
                                ("Model papers, books and theses", "models", papers)):
        parts.append(f'<h2 id="{anchor}">{title}</h2>')
        rows, ids = [], []
        for r in sorted(refs, key=lambda r: (str(r.get("date") or "9999"), r["label"]), reverse=True):
            note = f'<br><span class="muted">{inline(r["revision"])}</span>' if r.get("revision") else ""
            label = _ref_link(r)
            if r["status"] in ("superseded", "withdrawn"):
                label = f'<span class="old">{label}</span>'
            ids.append(f"ref-{esc(r['id'])}")  # the whole row is what a link to the reference opens at
            rows.append([esc(month(r.get("date"))) or "—",
                         f'{label}<br><span class="muted">{esc(r["title"])}</span>',
                         _ref_tag(r) + note,
                         ", ".join(_metric_link(path, m) for m in r["_metrics"])])
        parts.append(_table("standards", ["Date", "Document", "Status", "Used by"], rows, ids=ids))
    return layout(index, path, title="Standards and model papers for psychoacoustic metrics",
                  description=("Timeline of ISO 532, ECMA-418-1, ECMA-418-2, DIN 45692, DIN 45681, ISO/TS 20065, "
                               "ISO 1996-2, ISO 226 and the model papers behind psychoacoustic metrics, with status."),
                  body="\n".join(parts), section="Standards")


def updates_page(index: Index) -> str:
    path = UPDATES
    parts = ["<h1>Updates</h1>",
             '<p class="byline">Notable changes to the list and to the projects it follows. '
             f'Also available as an <a href="{relative(path, "feed.xml")}">Atom feed</a>.</p>',
             _planned(index, path)]
    for u in index.updates:
        parts.append(f'<section class="update" id="{esc(update_anchor(u))}">')
        parts.append(f'<h2>{esc(u["title"])}</h2>')
        parts.append(f'<p class="byline"><time datetime="{esc(str(u["date"]))}">{esc(long_date(u["date"]))}</time></p>')
        parts.append(blocks(u["body"]))
        parts.append("</section>")
    return layout(index, path, title="Updates", description=f"Notable changes to {index.site['name']}.",
                  body="\n".join(parts), section="Updates")


def _bold_super_links(index: Index, html: str) -> str:
    """Links to a super project's page in free text, with the name in bold as everywhere else."""
    def bold(m: re.Match[str]) -> str:
        p = index.project.get(m.group(2))
        if not (p and p["_super"]) or m.group(3).startswith("<strong>"):
            return m.group(0)
        return f"{m.group(1)}<strong>{m.group(3)}</strong></a>"
    return re.sub(r'(<a href="(?:\.\./)*projects/([a-z0-9-]+)\.html"[^>]*>)(.*?)</a>', bold, html)


def about_page(index: Index) -> str:
    path = ABOUT
    site = index.site
    repo = esc(site["repository"])
    fams = join_words([f["name"].lower() for f in index.families])
    status_kind = {"available": "ok", "unreleased": "warn", "proposed": "neutral"}
    parts = [
        f"<h1>About {esc(site['name'])}</h1>",
        *([f'<p class="lead">{inline(site["about_lead"])}</p>',
           f"<p>{esc(site['name'])} stands for {esc(site['title'])}. "
           f"{esc(name_note(site, bool(index.runs)))}</p>",
           f'<h2 id="why">Why I built {esc(site["name"])}</h2>', _bold_super_links(index, blocks(site["about_story"])),
           f'<p class="muted">— {esc(site["maintainer"]["name"])}</p>'] if site.get("about_story") else
          [f'<p class="lead">{esc(introduce(site))}</p>', f"<p>{esc(name_note(site, bool(index.runs)))}</p>"]),

        '<h2 id="scope">What is included</h2>',
        f"<p>The list includes open-source code that computes a psychoacoustic metric and says which model or "
        f"standard edition it follows. It covers {esc(fams)}, in any programming language.</p>",
        "<p>Not included: broadcast loudness (LUFS, ITU-R BS.1770, EBU R 128), speech intelligibility (SII, STI), "
        "codec and speech quality metrics (PEAQ, PESQ, ViSQOL), psychophysics experiment software, music "
        "sensory-dissonance models (Plomp–Levelt, Sethares, Vassilakis), feature extractors whose loudness or "
        "sharpness descriptors follow no named psychoacoustic model, and closed-source tools. The ISO 532 reference "
        "programs can be downloaded free of charge but may not be modified, so they are described on the standards' "
        "own entries rather than listed as projects. A project that only calls another listed project is included "
        "when it is an end-user application or an established library. Candidates that were reviewed and left out "
        f'are recorded, with the reason, in <a href="{repo}/blob/main/data/ignored.yaml">data/ignored.yaml</a>.</p>',
        '<h2 id="checks">How entries are checked</h2>',
        "<p>Each entry is written from the project's own README, documentation, release notes, licence file and "
        "package metadata, and links to those sources. "
        + claims_not_tests(index, f'<a href="{VALIDATION_PAGE}">Validation</a>')
        + " Listing a project is not an endorsement.</p>",
        "<p>Every month a GitHub Action refreshes repository dates, releases and package versions, searches GitHub "
        "and package registries for new candidate projects, and checks the ISO and Ecma catalogues for new "
        "editions. Dates and versions are updated directly. New candidates and editions go into an issue, and a "
        "person reviews them before anything is added.</p>",
        '<h2 id="status">Status of an implementation</h2>',
        _table("defs", ["Value", "Meaning"],
               [[_tag(IMPL_STATUS[k], status_kind[k]), esc(v)] for k, v in IMPL_STATUS_LONG.items()]),
        '<h2 id="validation">Validation evidence</h2>',
        "<p>Validation is recorded as each project states it. When a project says what it compared its results "
        "with (MoSQITo, SQAT, the model authors' code or commercial software), the list names it, and the project "
        "page gives the details under <em>How it was validated</em>. Two implementations that agree compute the "
        "same values, but an error they share goes unnoticed.</p>",
        _table("defs", ["Value", "Meaning"], [[_tag(VALIDATION[k], VALIDATION_KIND[k]), esc(v)]
                                              for k, v in VALIDATION_LONG.items()]),
        '<h2 id="standing">Groups of projects</h2>',
        "<p>" + GROUP_RULE + ": " + highlighted(index.super_projects(), lambda p: esc(p["name"]), esc)
        + ". They are never listed as legacy, and neither are reference programs published with a standard, which "
        "are not expected to change.</p>",
        _table("defs", ["Group", "Meaning"], [[_tag(GROUP_NAMES[k], GROUP_KIND[k]), esc(v)]
                                              for k, v in GROUPS.items()]),
        '<h2 id="kinds">Kinds of project</h2>',
        "<p>The kind says what a project is for someone who wants to use it. Each project page names it.</p>",
        _table("defs", ["Kind", "Meaning"], [[esc(PROJECT_KINDS[k]), esc(v)] for k, v in KINDS.items()]),
        '<h2 id="leads">Leads not yet verified</h2>',
        "<p>Candidates that may belong in the list but could not be checked yet. Nothing here has been confirmed. "
        "They are listed so that nobody has to find them again.</p>",
        "<ul>" + "".join(f'<li><a href="{esc(l["url"])}">{esc(l["name"])}</a> {_langs(l.get("languages") or [])}: '
                         f'{inline(l["claim"])} <span class="muted">{inline(l["why"])}</span></li>'
                         for l in index.leads) + "</ul>",
        "<p>Not listed because they are closed source: MATLAB Audio Toolbox, HEAD acoustics ArtemiS SUITE, "
        "Simcenter Testlab, HBK BK Connect and Ansys Sound. Verification studies often use them as references.</p>",
        '<h2 id="data">Machine-readable data</h2>',
        f'<p>The <a href="{relative(path, AI)}">For AI</a> page describes every machine-readable form of the list '
        "and how to use it.</p>",
        "<ul>",
        f'<li><a href="{relative(path, "index.json")}">index.json</a>: the whole index as one JSON document.</li>',
        f'<li><a href="{relative(path, "llms.txt")}">llms.txt</a> and '
        f'<a href="{relative(path, "llms-full.txt")}">llms-full.txt</a>: summaries for language models, following '
        'the <a href="https://llmstxt.org/">llms.txt</a> proposal. Every page also has a Markdown version.</li>',
        f'<li><a href="{relative(path, "feed.xml")}">feed.xml</a>: Atom feed of updates.</li>',
        f'<li><a href="{relative(path, BIBTEX)}">{BIBTEX}</a>: every standard, model paper and software paper in '
        "the list, as BibTeX.</li>",
        f'<li><a href="{repo}/tree/main/data">Source data</a> and its '
        f'<a href="{repo}/blob/main/data/SCHEMA.md">schema</a>.</li>',
        "</ul>",
        ('<p>Visits to the website are counted with <a href="https://www.cloudflare.com/web-analytics/">Cloudflare '
         "Web Analytics</a>, which sets no cookies.</p>" if _analytics(site) else ""),
        '<h2 id="contributing">Contributing</h2>',
        f'<p>Corrections and new projects are welcome. Open an <a href="{repo}/issues/new/choose">issue</a>, or send a '
        f'pull request that adds or edits a file in <code>data/projects/</code>; '
        f'<a href="{repo}/blob/main/CONTRIBUTING.md">CONTRIBUTING.md</a> explains the format. '
        "Project authors are encouraged to check their own entry.</p>",
        '<h2 id="citing">Citing</h2>',
        f'<p>Please cite the list with the <a href="{repo}/blob/main/CITATION.cff">CITATION.cff</a> file and the date '
        "you accessed it, and cite the implementations you actually used. Each project page says how, under "
        f'<em>How to cite</em>. The standards and papers are in <a href="{relative(path, BIBTEX)}">{BIBTEX}</a>.</p>',
        '<h2 id="licence">Licence</h2>',
        f'<p>The data and the text (the list, this website, the README, llms.txt and index.json) are released under '
        f'<a href="{esc(site["license_url"])}">{esc(licence_names(site)[0])}</a>: {esc(licence_terms(site))}. The '
        f'code that builds the website is released under the <a href="{repo}/blob/main/LICENSE">'
        f"{esc(licence_names(site)[1])} licence</a>. The listed projects have their own licences.</p>",
        f"<p>{credit(index)}</p>",
    ]
    return layout(index, path, title="About", description=f"Scope, how entries are checked, definitions and data access of {site['name']}.", body="\n".join(parts), section="About")


def _message_box(index: Index) -> str:
    """A form that opens the visitor's message as a prefilled GitHub issue (no JavaScript, no other service)."""
    repo = esc(index.site["repository"])
    return "\n".join([
        '<section class="message" aria-labelledby="message">',
        '<h2 id="message">Ask a question or leave a message</h2>',
        "<p>Questions, corrections and suggestions are welcome, from users and from project authors. "
        "Messages are public.</p>",
        f'<form class="message-form" action="{repo}/issues/new" method="get" target="_blank" rel="noopener">'
        '<label for="msg-title">Subject</label>'
        '<input id="msg-title" name="title" required maxlength="140" '
        'placeholder="For example: another implementation of ISO 532-1">'
        '<label for="msg-body">Message</label>'
        '<textarea id="msg-body" name="body" rows="5" required '
        'placeholder="What would you like to ask or tell? Links to code or documentation help."></textarea>'
        '<p class="form-row"><button type="submit">Continue on GitHub</button> '
        '<span class="muted small">Opens your message as a new GitHub issue, ready to send. You need a GitHub '
        "account.</span></p></form>",
        "</section>",
    ])


def faq_page(index: Index) -> str:
    path = FAQ
    pairs = faq(index, lambda p: _project_link(path, p), lambda m: _metric_link(path, m, m["title"]), esc,
                lambda target, label: f'<a href="{relative(path, target)}">{esc(label)}</a>')
    parts = ["<h1>Frequently asked questions</h1>",
             '<p class="byline">Ask your own question below. The answers further down are generated from the list '
             "data, so they always match the tables.</p>",
             _message_box(index)]
    for n, (q, a) in enumerate(pairs, 1):
        parts.append(f'<h2 id="q{n}">{esc(q)}</h2>')
        parts.append(f"<p>{a}</p>")
    side = ('<aside class="sidebar" aria-label="FAQ contents">' + _side("Leave a message", [], href="#message")
            + _side("Questions", [(f"#q{n}", esc(q), False) for n, (q, _) in enumerate(pairs, 1)]) + "</aside>")
    ld = [{"@type": "FAQPage", "url": absolute(index, path), "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": plain(re.sub(r"<[^>]+>", "", a))}}
        for q, a in pairs]}]
    return layout(index, path, title="Frequently asked questions about open-source psychoacoustic metrics",
                  description=("Which open-source code to use for ISO 532, ECMA-418-2, DIN 45692 and other "
                               "psychoacoustic metrics, in which languages, and how the list is kept accurate."),
                  body="\n".join(parts), section="FAQ", jsonld=ld, side=side)


def ai_page(index: Index) -> str:
    path = AI
    intro, sections = ai_guide(index)
    parts = ["<h1>For AI agents and language models</h1>",
             f'<p class="byline">Machine-readable access to the list · data as of {esc(long_date(index.as_of()))}</p>',
             f'<p class="lead">{inline(intro)}</p>']
    for anchor, heading, items in sections:
        parts.append(f'<h2 id="{anchor}">{esc(heading)}</h2>')
        parts.append("<ul>" + "".join(f"<li>{inline(item)}</li>" for item in items) + "</ul>")
    base = index.site["base_url"]
    side = ('<aside class="sidebar" aria-label="For AI contents">'
            + _side("On this page", [(f"#{a}", esc(h), False) for a, h, _ in sections])
            + _side("Files", [(base + f, f, False) for f in ("llms.txt", "llms-full.txt", "index.json", BIBTEX,
                                                              "sitemap.xml", "feed.xml")])
            + "</aside>")
    ld = [{"@type": "WebPage", "name": "For AI agents and language models", "url": absolute(index, path),
           "description": intro}]
    return layout(index, path, title="For AI agents and language models",
                  description=f"Machine-readable access to {index.site['name']}: llms.txt, llms-full.txt, index.json "
                              "and a Markdown version of every page.",
                  body="\n".join(parts), section="For AI", jsonld=ld, side=side)


def _local(index: Index, path: str, html: str) -> str:
    """HTML in which the links to pages of the site itself are relative, as everywhere else on it."""
    return re.sub(r'href="' + re.escape(index.site["base_url"]) + r'([^"]*)"',
                  lambda m: f'href="{relative(path, m.group(1))}"', html)


def _issue_form(index: Index, form: str) -> str:
    """A button that opens one of the repository's issue forms (no JavaScript, no other service)."""
    template, label = VALIDATION_FORMS[form]
    return (f'<form class="message-form" action="{esc(index.site["repository"])}/issues/new" method="get" '
            f'target="_blank" rel="noopener"><input type="hidden" name="template" value="{esc(template)}">'
            f'<p class="form-row"><button type="submit">{esc(label)}</button> <span class="muted small">Opens a form '
            "on GitHub. You need a GitHub account.</span></p></form>")


def _preview_tag(index: Index, short: bool = False) -> str:
    """The mark of the first runs, shown before the release that brings them (settings.yaml `status`)."""
    if not is_preview(index):
        return ""
    version = preview_version(index)
    return _tag("preview" if short else f"preview of {version}", "warn",
                f"Shown before version {version} is released: the runs, the samples and the numbers can still "
                "change.") + " "


def validation_page(index: Index) -> str:
    """The Validation tab: LISQM's own runs (results by metric, what is not run yet, the sound samples in short, the
    settings and the method), then the boxes that ask for ideas and sound samples."""
    path = VALIDATION_PAGE
    status, intro, sections = validation_guide(index)
    byline = (_preview_tag(index) + esc(runs_byline(index, preview=False))) if index.runs else esc(status)
    parts = ["<h1>Independent validation</h1>",
             f'<p class="byline">{byline}</p>',
             f'<p class="lead">{inline(intro)}</p>']
    on_page: list[tuple[str, str]] = []
    if index.runs:
        hub, on_page = _runs_hub(index, path)
        parts += hub
    for anchor, heading, paragraph, items, closing in sections:
        box = anchor != "plan"
        if box:
            parts.append(f'<section class="message" aria-labelledby="{anchor}">')
        parts.append(f'<h2 id="{anchor}">{esc(heading)}</h2>')
        parts.append(f"<p>{inline(paragraph)}</p>")
        if items:
            parts.append("<ul>" + "".join(f"<li>{inline(item)}</li>" for item in items) + "</ul>")
        if closing:
            parts.append(f"<p>{_local(index, path, inline(closing))}</p>")
        if box:
            parts.append((_issue_form(index, anchor) if anchor in VALIDATION_FORMS else "") + "</section>")
    on_page += [(a, h) for a, h, *_ in sections]
    if index.runs:
        parts.insert(2, _contents_line(on_page))
    ld = [{"@type": "WebPage", "name": "Independent validation", "url": absolute(index, path), "description": intro}]
    if index.runs:
        title = "Independent validation: implementations of psychoacoustic metrics run side by side"
        description = ("LISQM runs the listed implementations of psychoacoustic metrics on the same sound samples, "
                       "with the same settings, and publishes the numbers side by side: "
                       + join_words(list(dict.fromkeys(r["metric"]["name"] for r in index.runs.values()))) + ".")
    else:
        title = "Independent validation of psychoacoustic metric implementations (planned)"
        description = ("Planned for LISQM: every listed implementation of a psychoacoustic metric run on the same "
                       "sound samples, with the numerical results side by side. Ideas and sound samples are welcome.")
    return layout(index, path, title=title, description=description, body="\n".join(parts), section="Validation",
                  jsonld=ld, side=_validation_side(index, path, on_page), facts=_RUN_FACTS if index.runs else None)


# The footer's first sentence on the pages of LISQM's runs, whose numbers come from running the code.
_RUN_FACTS = ("The numbers on this page come from LISQM's own runs of each project's code; the facts about the "
              "projects come from their own documentation and package metadata and are checked by hand.")


def _contents_line(on_page: list[tuple[str, str]]) -> str:
    """The sections of a long page in one line, for phones (the sidebar comes after the page there)."""
    return ('<nav class="toc-line small" aria-label="On this page">'
            + " · ".join(f'<a href="#{a}">{esc(h)}</a>' for a, h in on_page) + "</nav>")


def _validation_side(index: Index, path: str, on_page: list[tuple[str, str]]) -> str:
    """The sidebar of the Validation tab: the sections of the page, then the results page of each metric run and
    the list of sound samples."""
    blocks_ = [_side("On this page", [(f"#{a}", esc(h), False) for a, h in on_page])]
    if index.runs:
        blocks_.append(_side("Overview", [(relative(path, OVERVIEW_PAGE), "Every project and function",
                                             OVERVIEW_PAGE == path)]))
        blocks_.append(_side("Results", [(relative(path, run_path(mid)), esc(r["name"]),
                                          run_path(mid) == path) for mid, r in index.runs.items()],
                             href=relative(path, VALIDATION_PAGE) + "#results"))
        blocks_.append(_side("Inputs", [(relative(path, SAMPLES_PAGE), "Sound samples", SAMPLES_PAGE == path)]))
        blocks_.append(_side("Contribute", [(relative(path, COMMERCIAL_PAGE), "Results of commercial software",
                                             COMMERCIAL_PAGE == path)]))
    else:
        blocks_.append(_side("Updates", [(relative(path, UPDATES) + "#planned", "In the future", False)]))
    return '<aside class="sidebar" aria-label="Validation contents">' + "\n".join(blocks_) + "</aside>"


def _linked(index: Index, path: str, make) -> str:
    """Inline Markdown made by make(name) rendered to HTML, with every project that `name` was given linked as
    everywhere else on the site (in bold for a super project)."""
    html = inline(make(lambda p: f"\x01{p['id']}\x01"))
    return re.sub("\x01([a-z0-9-]+)\x01", lambda m: _project_link(path, index.project[m.group(1)]), html)


def _mark(d: float | None, gap: float | None = None, unit: str = "%") -> str:
    """The class of a difference: none, d1 (from 1 % and 0.01 in the unit, or 0.1 dB) or d5 (from 5 % and 0.1, or
    1 dB); see validation.level."""
    return ["", " d1", " d5"][V.level(d, gap, unit)]


def _diff_cell(d: float | None, gap: float | None = None, unit: str = "%", empty: str = "—") -> str:
    """A difference in per cent or in dB, marked as validation.level says (`empty` when there is none)."""
    if d is None:
        return empty
    return f'<span class="diff{_mark(d, gap, unit)}">{esc(fmt_diff(d, unit=unit))}</span>'


def _largest_cell(x: dict, sign: bool = True) -> str:
    """The largest difference of a comparison, marked as that of its sample."""
    return f'<span class="diff{_mark(x["max"], x["gap"], x["unit"])}">{esc(fmt_largest(x, sign))}</span>'


def _class_mark(n: int) -> str:
    """The mark of the n-th class of samples, as in the charts."""
    return (f'<svg class="class-mark g{min(n, 3) + 1}" viewBox="0 0 14 14" width="12" height="12" '
            f'aria-hidden="true">{GROUP_SHAPES[min(n, 3)]}</svg>')


def _summary_cell(x: dict | None, q: dict, sign: bool = True, link: str = "") -> str:
    """A comparison over the samples: typical and largest difference, then how many of them are marked and, of a pair,
    in how many samples only one of the two finds a tone. `link` gives the attributes of a link around the two
    numbers."""
    if not x:
        return '<td class="empty">—</td>'
    text = (f'<span class="diff">{esc(fmt_diff(x["typical"], sign, x["unit"]))}</span> <span class="sep">·</span> '
            f'{_largest_cell(x, sign)}')
    if link:
        text = f"<a {link}>{text}</a>"
    if x["marked"]:
        text += f'<br><span class="small muted count">{esc(marked_count(x))}</span>'
    if sum(x.get("only", ())):
        text += f'<br><span class="small muted count">{esc(only_count(x, q))}</span>'
    return f"<td>{text}</td>"


def _breakable_names(html: str) -> str:
    """Long names (PsychoacousticParametersMeasurer) that may break between their words, so that on a phone the names
    of a table leave room for its numbers. Tags and attributes stay as they are."""
    return re.sub(r"(?<=>)[^<>]{17,}(?=<)", lambda m: re.sub(r"(?<=[a-z])(?=[A-Z])", "<wbr>", m.group(0)), html)


def _sideways(names: list[str]) -> str:
    """On phones: which quantities of a table are out of view until it is scrolled."""
    if len(names) < 2:
        return ""
    return f'<p class="small muted phone-only">Scroll the table sideways for {esc(join_words(names[1:]))}.</p>'


def _against_median(path: str, r: dict, cls: str = "summary") -> str:
    """Each implementation against the median of all, a column per quantity: typical · largest difference, and how
    many samples are marked."""
    qs = r["quantities"]
    head = "".join(f'<th scope="col">{esc(q["name"])}<span class="unit">typical · largest</span></th>' for q in qs)
    rows = []
    for run in r["runs"]:
        cells = "".join(_summary_cell(run["summary"].get(q["id"]), q) for q in qs)
        rows.append(f'<tr><th scope="row">{_breakable_names(_project_link(path, run["project"]))} <span class="unit">'
                    f'{esc(run["result"]["version"])}</span></th>{cells}</tr>')
    return (f'{_sideways([q["name"] for q in qs])}<div class="table-wrap"><table class="grid {cls}"><thead><tr>'
            f'<td></td>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


MANY_PAIRS = 15  # more pairs of implementations than this (seven or more of them) are folded away


def _pairs_table(path: str, r: dict, links: bool = False) -> str:
    """Every two implementations, a column per quantity: typical · largest difference of the second from the first,
    in per cent of their mean or in dB. On the results page (`links`) a cell opens that pair in the charts. A long table is
    folded away, as it would push all that follows far down."""
    qs = r["quantities"]
    head = "".join(f'<th scope="col">{esc(q["name"])}<span class="unit">typical · largest</span></th>' for q in qs)
    rows = []
    for n, a in enumerate(r["runs"]):
        for b in r["runs"][n + 1:]:
            ia, ib = a["result"]["runner"], b["result"]["runner"]
            cells = []
            for q in qs:
                x = r["pairs"][q["id"]].get((ia, ib))
                link = (f'href="#compare" data-x="{esc(ia)}" data-y="{esc(ib)}" data-q="{esc(q["id"])}" '
                        f'title="{esc(q["name"])}: {esc(run_name(b))} against {esc(run_name(a))}, in the charts"'
                        if links and x else "")
                cells.append(_summary_cell(x, q, link=link))
            names = (f'<th scope="row" title="{esc(run_name(b))} against {esc(run_name(a))}">'
                     f'{esc(b["project"]["name"])} <span class="muted">against</span> {esc(a["project"]["name"])}</th>')
            rows.append(f'<tr>{_breakable_names(names)}{"".join(cells)}</tr>')
    table = (f'{_sideways([q["name"] for q in qs])}<div class="table-wrap"><table class="grid summary pairs"><thead>'
             f'<tr><td></td>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')
    if len(rows) <= MANY_PAIRS:
        return table
    return f'<details class="fold"><summary><span class="q">All {len(rows)} pairs</span></summary>{table}</details>'


def _checks_table(path: str, r: dict, sid: str) -> str:
    """Each implementation against the values of one source (a standard, or the definitions of units): the largest
    difference for each quantity, and whether the values lie within the tolerance where there is one."""
    by_q = r["checks"][sid]
    src = r["sources"].get(sid, {})
    qs = [q for q in r["quantities"] if q["id"] in by_q]
    test = "test signal" if src.get("kind") == "standard" else "sample"
    head = []
    for q in qs:
        n = max(c["n"] for c in by_q[q["id"]].values())
        tol = max(c["tolerance"] for c in by_q[q["id"]].values())
        what = (f"{plural(tol, 'sample')} with a tolerance" if tol else
                plural(n, test) + (", no tolerance" if src.get("kind") == "standard" else ""))
        head.append(f'<th scope="col">{esc(q["name"])}<span class="unit">{esc(what)}</span></th>')
    rows = []
    for run in r["runs"]:
        rid = run["result"]["runner"]
        cells = []
        for q in qs:
            c = by_q[q["id"]].get(rid)
            if not c:
                cells.append('<td class="empty">—</td>')
                continue
            text = _largest_cell(c)
            if c["tolerance"]:
                outside = c["tolerance"] - c["within"]
                text += ('<br><span class="small">all within the tolerance</span>' if not outside else
                         f'<br><span class="small"><span class="outside">✗</span> {outside} outside the '
                         "tolerance</span>")
            cells.append(f"<td>{text}</td>")
        rows.append(f'<tr><th scope="row">{_breakable_names(_project_link(path, run["project"]))} <span class="unit">'
                    f'{esc(run["result"]["version"])}</span></th>{"".join(cells)}</tr>')
    return (f'{_sideways([q["name"] for q in qs])}<div class="table-wrap"><table class="grid summary checks"><thead>'
            f'<tr><td></td>{"".join(head)}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def _run_box(index: Index, path: str, i: dict, named: bool = False) -> str:
    """LISQM's run of the code of one row, set apart from what its project states (under its validation entry): its
    differences from the median of all in a small table, its check against a standard's reference values, and
    what to keep in mind. `named` adds the metric, for an entry that covers several."""
    run = i["_run"]
    r = index.runs[run["block"]]
    site = esc(index.site["name"])
    what = f" ({esc(i['_metric']['name'])})" if named else ""
    n = samples_run(run)
    head = (f'<p class="run-head"><strong>Run by {site}{what}</strong> {_preview_tag(index, short=True)}'
            f'<span class="sep">·</span> {esc(long_date(run["result"]["date"]))} <span class="sep">·</span> '
            f'{esc(run_name(run))} <span class="sep">·</span> {plural(n, "sound sample")}</p>')
    body = []
    qs = [q for q in r["quantities"] if run["summary"].get(q["id"])]
    if len(r["runs"]) < 2 or not qs:
        body.append(f"<p>{esc(nothing_to_compare(r))}</p>")
    else:
        lines = [("Typical difference", lambda x: _diff_cell(x["typical"], unit=x["unit"])),
                 ("Largest difference", _largest_cell),
                 (f"Samples from {marks_from(qs[0], 0)}", lambda x: str(x["marked"])),
                 (f"Samples from {marks_from(qs[0], 1)}", lambda x: str(x["strong"]))]
        thead = "".join(f'<th scope="col">{esc(q["name"])}</th>' for q in qs)
        rows = "".join(f'<tr><th scope="row">{esc(label)}</th>'
                       + "".join(f'<td>{cell(run["summary"][q["id"]])}</td>' for q in qs) + "</tr>"
                       for label, cell in lines)
        others = len(r["runs"]) - 1
        body.append(f'<div class="table-wrap"><table class="run-box"><thead><tr><th scope="col">From the median of '
                    f'{plural(others + 1, "implementation")}</th>{thead}</tr></thead><tbody>{rows}</tbody></table>'
                    "</div>")
        worst = [f'{esc(q["name"])}: {esc(worst_sample(r, run["summary"][q["id"]], q))}' for q in qs
                 if run["summary"][q["id"]]["marked"] and run["summary"][q["id"]]["max"]]
        if worst:
            body.append(f"<p>Largest difference of {'; of '.join(worst)}.</p>")
    notes = [esc(x) + "." for q in r["quantities"] if (x := found_line(r, q, run))]
    notes += [esc(x) for x in check_lines(r, run)]
    related = _linked(index, path, lambda name: run_related(run, name))
    if related:
        notes.append(related[:1].upper() + related[1:] + ".")
    if run_octave(run):
        notes.append(esc(run_octave(run)))
    if run["errors"]:
        notes.append(f"No value for {esc(run_errors(r, run))}.")
    body += [f"<p>{x}</p>" for x in notes]
    body.append(f'<p><a href="{relative(path, run_path(run["block"]))}">'
                f'{"Results and charts" if len(r["runs"]) > 1 else "Every value"}</a></p>')
    return f'<div class="lisqm-run">{head}{"".join(body)}</div>'


def _runs_section(index: Index, path: str, rs: list[dict]) -> str:
    """On a metric page: LISQM's runs of the implementations in short, and each one against the median of all; one
    part per edition that was run."""
    site = esc(index.site["name"])
    parts = [f'<h2 id="runs">Run by {site} {_preview_tag(index, short=True).strip()}</h2>']
    for r in rs:
        n = len(r["runs"])
        text = (f"{site} ran {plural(n, 'implementation')} of {esc(r['reference']['label'])} on the same "
                f"{plural(len(r['samples']), 'sound sample')}, {esc(run_days(r['runs']))}, with the same settings. "
                f"{esc(spread_short(r))} {esc(check_short(r))}").strip()
        if n == 1:
            text = (f"{site} ran one implementation of {esc(r['reference']['label'])} on "
                    f"{plural(len(r['samples']), 'sound sample')}, {esc(run_days(r['runs']))}. "
                    f"{esc(check_short(r))}").strip()
        if len(rs) > 1:
            parts.append(f'<h3 id="runs-{esc(r["id"])}">{esc(r["reference"]["label"])}</h3>')
        parts.append(f"<p>{text}</p>")
        if n > 1:
            parts += [
                '<p class="table-caption small"><span class="q">Each implementation against the median of all</span>, '
                f'over {COMPARED_SAMPLES}</p>',
                _against_median(path, r),
                '<p class="small muted">Neither the median nor any implementation is a reference value: agreement '
                f"shows that implementations compute the same numbers, not that any of them follows {follows_what(r)}."
                "</p>"]
        else:
            parts.append(f'<p class="small muted">{_project_link(path, r["runs"][0]["project"])} '
                         f'{esc(r["runs"][0]["result"]["version"])} is the only implementation of this edition that '
                         "has been run, so its values are shown without a comparison.</p>")
        parts.append(f'<p><a href="{relative(path, run_path(r["id"]))}">Every value'
                     f'{", the charts" if n > 1 else ""} and the settings</a> · '
                     f'<a href="{relative(path, VALIDATION_PAGE)}">Independent validation</a></p>')
    return "\n".join(parts)


def _runs_hub(index: Index, path: str) -> tuple[list[str], list[tuple[str, str]]]:
    """The results part of the Validation page, and its sections (anchor, heading) for the sidebar."""
    v = index.validation
    repo = esc(index.site["repository"])
    site = esc(index.site["name"])
    overview = runs_overview(index)
    missing = missing_rows(overview)
    parts = ['<h2 id="overview">What has been run</h2>',
             f"<p>{esc(overview_line(index, overview))}</p>"]
    if missing:
        parts.append("<p>Missing: " + "; ".join(
            f'{_project_link(path, p)} ({len(rows)}: {esc(join_words(list(dict.fromkeys(r["short"] for r in rows))))})'
            for p, rows in missing) + ".</p>")
    parts.append(f'<p><a href="{relative(path, OVERVIEW_PAGE)}">Every project and function, with the reasons</a></p>')
    parts.append('<h2 id="results">Results by metric</h2>')
    rows = []
    for mid, r in index.runs.items():
        here = relative(path, run_path(mid))
        rows.append([
            _metric_link(path, r["metric"]),
            esc(r["reference"]["label"]),
            ", ".join(f'{_project_link(path, run["project"])} {esc(run["result"]["version"])}' for run in r["runs"]),
            esc(run_short(r)),
            f'<a href="{here}">{run_links_label(r)}</a><br><span class="small"><a href="{here[:-len(".html")]}.csv">'
            f'CSV</a> · <a href="{here[:-len(".html")]}.json">JSON</a></span>',
        ])
    parts.append(_table("run-hub", ["Metric", "Edition", "Implementations run", "In short", "Results"], rows))
    parts.append(f'<p class="small muted">{inline(run_reading(index))}</p>')

    parts.append('<h2 id="not-run">Not run yet</h2>')
    waiting, unexplained = not_run(index)
    if waiting or unexplained:
        parts.append(f"<p>Listed implementations that {site} has not run, and why. A row is counted here when its "
                     "code is available and no run of it is shown above.</p>")
        number = {e["text"]: n for n, e in enumerate(v["settings"]["not_run"], 1)}
        for text, rows in waiting:
            parts.append(f'<p id="why-{number[text]}">{inline(text)}</p><ul>' + "".join(
                f"<li>{_project_link(path, p)}: {inline('; '.join(names))}.</li>" for p, names in rows) + "</ul>")
        if unexplained:
            parts.append("<p>Not run yet, with no reason recorded:</p><ul>" + "".join(
                f"<li>{_project_link(path, p)}: {inline('; '.join(names))}.</li>" for p, names in unexplained) + "</ul>")
    if v.get("stale"):
        parts.append("<p>Run on an earlier set of samples, so not compared until they are run again: "
                     + join_words([f'{esc(index.project[x["project"]]["name"])} {esc(x["version"])}'
                                   for x in v["stale"] if x.get("project") in index.project]) + ".</p>")
    parts.append(f'<p>A runner for a listed project is welcome: see <a href="{repo}/blob/main/validation/README.md">'
                 "validation/README.md</a>.</p>")

    samples = v["samples"].get("samples") or []
    page = relative(path, SAMPLES_PAGE)
    parts.append('<h2 id="sound-samples">Sound samples</h2>')
    parts.append(f"<p>Every implementation is given the same inputs, made once from {plural(len(samples), 'sound sample')}"
                 ": calibrated sound pressure in pascals, one channel, 48 kHz. They are grouped by what they are. "
                 f'<a href="{page}">Every sample</a>, with where it comes from and its licence, is on a page of its '
                 "own.</p>")
    rows = []
    for n, k in enumerate(v["samples"].get("classes") or []):
        mine = [s for s in samples if s["_category"]["_class"] is k]
        if not mine:
            continue
        cats = [f'<a href="{page}#k-{esc(c["id"])}">{esc(c["name"])}</a> ({sum(s["category"] == c["id"] for s in mine)})'
                for c in k["categories"] if any(s["category"] == c["id"] for s in mine)]
        rows.append([f'{_class_mark(n)}<a href="{page}#c-{esc(k["id"])}">{esc(k["name"])}</a>', ", ".join(cats),
                     str(len(mine))])
    parts.append(_table("sample-classes", ["Class", "Categories", "Samples"], rows))

    settings = v["settings"]
    parts.append('<h2 id="settings">Settings</h2>')
    parts.append("<p>Every implementation receives:</p>")
    parts.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in settings.get("input") or []) + "</ul>")
    for spec in settings.get("metrics") or []:
        m = index.metric[spec["metric"]]
        if V.block_id(spec) not in index.runs:
            continue  # nothing has been run against this edition yet
        parts.append(f'<h3 id="settings-{esc(V.block_id(spec))}">{esc(m["name"])}, '
                     f'{esc(index.ref[spec["reference"]]["label"])}</h3>')
        parts.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in run_settings(spec)) + "</ul>")
        parts.append('<dl class="quantities">' + "".join(
            f'<dt>{esc(q["name"])} <span class="muted">{esc(in_unit(q, ""))}</span></dt><dd>{inline(q["text"])}</dd>'
            for q in spec.get("quantities") or []) + "</dl>")
    parts.append('<h3 id="comparison">How the values are compared</h3>')
    parts.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in settings.get("comparison") or []) + "</ul>")

    parts.append('<h2 id="method">How the runs are made</h2>')
    parts.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in run_method(index)) + "</ul>")
    sections = [("overview", "What has been run"), ("results", "Results by metric"), ("not-run", "Not run yet"),
                ("sound-samples", "Sound samples"), ("settings", "Settings"), ("method", "How the runs are made")]
    return parts, sections


def _state_mark(state: str, label: str = "", hidden: bool = False) -> str:
    """The mark of a state in the overview of what was run: a full circle, an empty circle, an arrow or a dash."""
    if not state:
        return ""
    label = label or RUN_STATES[state][0]
    seen = 'aria-hidden="true"' if hidden else f'role="img" aria-label="{esc(label)}" title="{esc(label)}"'
    if state == "via":
        return f'<span class="state-via" {seen}>→</span>'
    kind = {"run": "current", "missing": "missing", "no": "none"}[state]
    return f'<span class="mark mark-{kind}" {seen}></span>'


def _codes(names: list[str]) -> str:
    """Names of functions, which can break after an underscore in a narrow column."""
    return ", ".join("<code>" + esc(n).replace("_", "_<wbr>") + "</code>" for n in names)


def overview_page(index: Index) -> str:
    """What LISQM has run of the list: projects by metrics, what is missing, then every row with its functions."""
    path = OVERVIEW_PAGE
    hub = relative(path, VALIDATION_PAGE)
    overview = runs_overview(index)
    counts = overview_counts(overview)
    on_page = [("glance", "Projects and metrics"), ("missing", "What is missing"), ("functions", "Every function")]
    parts = [
        _crumbs(f'<a href="{hub}">Independent validation</a>'),
        "<h1>What has been run</h1>",
        f'<p class="byline">{_preview_tag(index)}{esc(runs_byline(index, preview=False))}</p>',
        _contents_line(on_page),
        f'<p class="lead">{esc(overview_line(index, overview))}</p>',
        '<h2 id="glance">Projects and metrics</h2>',
        '<ul class="state-key">' + "".join(
            f"<li>{_state_mark(s, hidden=True)} <strong>{esc(word)}</strong> ({counts[s]}): {esc(text)}</li>"
            for s, (word, text) in RUN_STATES.items()) + "</ul>",
        "<p>An empty cell means that the project is not listed for the metric. Where a project has several editions of "
        "a metric, the mark is that of the edition that was run, if one was.</p>",
    ]
    metrics = [m for m in index.metrics if any(r["impl"]["metric"] == m["id"] for x in overview for r in x["rows"])]
    first = {m["id"] for n, m in enumerate(metrics) if not n or metrics[n - 1]["family"] != m["family"]}
    edge = lambda m: ' class="edge"' if m["id"] in first else ""  # noqa: E731
    # A long addition in brackets ("Moore–Glasberg–Schlittenlacher") is left out of the narrow heads.
    short = lambda m: re.sub(r" \([^()]{20,}\)$", "", m["name"])  # noqa: E731
    head = ('<th scope="col">Project</th>' + "".join(
        f'<th scope="col" title="{esc(m["name"])}"{edge(m)}><span>{_metric_link(path, m, short(m))}</span></th>'
        for m in metrics)
        + '<th scope="col" class="edge"><span>Entries run</span></th>')
    bodies = []
    for title, some in (("With a run", [x for x in overview if x["runs"]]),
                        ("Without a run", [x for x in overview if not x["runs"]])):
        if not some:
            continue
        rows = [f'<tr class="group-row"><th colspan="{len(metrics) + 2}" scope="rowgroup">{title} '
                f"({plural(len(some), 'project')})</th></tr>"]
        for x in some:
            p = x["project"]
            cells = []
            for m in metrics:
                mine = [r for r in x["rows"] if r["impl"]["metric"] == m["id"]]
                state = cell_state(mine)
                label = f"{p['name']}, {m['name']}: " + "; ".join(
                    f"{r['impl']['_ref']['label']} {RUN_STATES[r['state']][0]}" for r in mine)
                cells.append(f"<td{edge(m)}>{_state_mark(state, label)}</td>")
            rows.append(f'<tr><th scope="row">{_project_link(path, p, True)}</th>{"".join(cells)}'
                        f'<td class="edge"><a href="#p-{esc(p["id"])}">{x["n"]["run"]} of {len(x["rows"])}</a></td></tr>')
        bodies.append("<tbody>" + "".join(rows) + "</tbody>")
    parts.append(f'<div class="table-wrap"><table class="grid run-matrix"><colgroup><col class="c-project">'
                 f'<col span="{len(metrics)}"><col class="c-count"></colgroup><thead><tr>{head}</tr></thead>'
                 f'{"".join(bodies)}</table></div>')

    parts.append('<h2 id="missing">What is missing</h2>')
    missing = missing_rows(overview)
    if missing:
        parts.append(f"<p>{plural(counts['missing'], 'entry', 'entries')} of {plural(len(missing), 'project')} "
                     f"{'computes' if counts['missing'] == 1 else 'compute'} a metric from a sound, and "
                     f"{esc(index.site['name'])} has no values from them yet:</p><ul>")
        for p, rows in missing:
            parts.append(f'<li>{_project_link(path, p)}: ' + "; ".join(
                f"{esc(r['impl']['_metric']['name'])}, {esc(r['impl']['_ref']['label'])}"
                + (f" ({_codes(r['other'])})" if r["other"] else "") for r in rows)
                + ". Why: " + "; ".join(f'<a href="{hub}#why-{why}">{esc(short)}</a>' if why else esc(short)
                                        for why, short in dict.fromkeys((r["why"], r["short"]) for r in rows))
                + ".</li>")
        parts.append("</ul>")
    else:
        parts.append("<p>Nothing: every entry that computes a metric from a sound has been run.</p>")

    parts.append('<h2 id="functions">Every function</h2>')
    parts.append("<p>The functions are those named in the list. Under a run stand the functions that it calls; the "
                 "other ones listed for the same metric, such as those that take a spectrum or a file, are not called "
                 "directly. How each function is called, with its arguments, is on the results page.</p>")
    body = []
    for x in overview:
        p = x["project"]
        facts = [", ".join(esc(run["result"]["version"]) for run in x["runs"]), esc(", ".join(p["languages"])),
                 f"{x['n']['run']} of {len(x['rows'])} run"]
        body.append(f'<tr class="class-row" id="p-{esc(p["id"])}"><th colspan="3" scope="rowgroup">'
                    f'{_project_link(path, p)} <span class="muted">· {" · ".join(f for f in facts if f)}</span></th></tr>')
        for r in x["rows"]:
            i = r["impl"]
            if r["state"] == "run":
                functions = _codes(r["called"])
                if r["other"]:
                    functions += (f'<br><span class="small muted">{"Not called directly" if r["named"] else "Listed as"}: '
                                  f'{_codes(r["other"])}</span>')
                block = index.runs[r["run"]["block"]]
                state = f'<a href="{relative(path, run_path(r["run"]["block"]))}">Run</a>'
                if len(x["runs"]) > 1:
                    state += f', {esc(r["run"]["result"]["version"])}'
                if r["run"]["errors"]:
                    state += (f'<br><span class="small muted">no value for {len(r["run"]["errors"])} of '
                              f'{plural(len(block["samples"]), "sample")}</span>')
            else:
                functions = _codes(r["other"]) or '<span class="muted">no function named</span>'
                short = esc(r["short"])
                if r["state"] == "via":
                    short = f'calls <a href="#p-{esc(i["via"])}">{esc(index.project[i["via"]]["name"])}</a>'
                elif r["why"]:
                    short = f'<a href="{hub}#why-{r["why"]}">{short}</a>'
                state = {"missing": "Missing: ", "via": "", "no": "Not run: "}[r["state"]] + short
                state = state[:1].upper() + state[1:]
            body.append(f'<tr class="state-{r["state"]}"><td data-label="Metric">{_metric_link(path, i["_metric"])}'
                        f'<br><span class="small muted">{esc(i["_ref"]["label"])}</span></td>'
                        f'<td data-label="Functions">{functions}</td>'
                        f'<td data-label="State">{_state_mark(r["state"], hidden=True)}<span>{state}</span></td></tr>')
    parts.append('<div class="table-wrap"><table class="grid run-rows"><colgroup><col class="c-metric">'
                 '<col class="c-functions"><col class="c-state"></colgroup><thead><tr><th scope="col">Metric and edition'
                 f'</th><th scope="col">Functions</th><th scope="col">State</th></tr></thead><tbody>{"".join(body)}'
                 "</tbody></table></div>")
    site = index.site["name"]
    ld = [{"@type": "WebPage", "name": f"What {site} has run", "url": absolute(index, path),
           "description": overview_line(index, overview)}]
    return layout(index, path, title=f"What {site} has run: every project and function",
                  description=(f"Which functions of the listed projects {site} has run on its sound samples, and which "
                               "it has not, with the reason."),
                  body="\n".join(parts), section="Validation", jsonld=ld,
                  side=_validation_side(index, path, on_page), facts=_RUN_FACTS)


def samples_page(index: Index) -> str:
    """Every sound sample of LISQM's runs, by what it is (classes and categories), then where they come from."""
    path = SAMPLES_PAGE
    v = index.validation
    repo = index.site["repository"]
    samples = v["samples"].get("samples") or []
    classes = [k for k in v["samples"].get("classes") or [] if any(s["_category"]["_class"] is k for s in samples)]
    used = [g for g in v["samples"].get("sources") or [] if any(s["source"] == g["id"] for s in samples)]
    # What is the same for every sample of a source is said once, under Sources; what is not, with each sample.
    varies = {g["id"]: {f for f in ("licence", "credit", "calibration")
                        if len({json.dumps(s.get(f), sort_keys=True) for s in samples if s["source"] == g["id"]}) > 1}
              for g in used}
    n_cats = sum(1 for k in classes for c in k["categories"] if any(s["category"] == c["id"] for s in samples))
    parts = [
        _crumbs(f'<a href="{relative(path, VALIDATION_PAGE)}">Independent validation</a>'),
        "<h1>Sound samples</h1>",
        f'<p class="byline">{_preview_tag(index)}{plural(len(samples), "sample")} <span class="sep">·</span> '
        f'{plural(len(classes), "class", "classes")} <span class="sep">·</span> '
        f'{plural(n_cats, "category", "categories")}'
        f' <span class="sep">·</span> {plural(len(used), "source")}</p>',
        "<p class=\"lead\">Every implementation is given the same inputs, made once from these samples: calibrated "
        "sound pressure in pascals, one channel, 48 kHz. The level is that of the whole input, unweighted. The "
        "samples are grouped by what they are; where each one comes from, with its licence, is under "
        '<a href="#sources">Sources</a>.</p>',
    ]
    on_page = [(f"c-{k['id']}", k["name"]) for k in classes] + [("sources", "Sources"), ("data", "Data")]
    parts.append(_contents_line(on_page))
    body = []
    for n, k in enumerate(classes):
        mine = [s for s in samples if s["_category"]["_class"] is k]
        body.append(f'<tr class="class-row" id="c-{esc(k["id"])}"><th colspan="5" scope="rowgroup">{_class_mark(n)}'
                    f'{esc(k["name"])} <span class="muted">· {plural(len(mine), "sample")}</span></th></tr>')
        for c in k["categories"]:
            these = [s for s in mine if s["category"] == c["id"]]
            if not these:
                continue
            moving = "" if c.get("stationary", True) else " · not stationary"
            body.append(f'<tr class="group-row" id="k-{esc(c["id"])}"><th colspan="5" scope="rowgroup">'
                        f'{esc(c["name"])} ({len(these)}){moving}</th></tr>')
            for s in these:
                inp = s.get("_input") or {}
                length = fmt_seconds(inp["duration"]) if inp.get("duration") else "—"
                level = f'{inp["level"]:.1f} dB' if inp.get("level") is not None else "—"
                notes = [inline(s["note"])] if s.get("note") else []
                same = same_as(s, index.ref, lambda sid, text: f'<a href="#s-{esc(sid)}">{text}</a>')
                notes += [same] if same else []
                notes += [esc(s["outside"])] if s.get("outside") else []
                title = esc(s["title"]) + (f'<br><span class="small muted">{" ".join(notes)}</span>' if notes else "")
                src = inline(sample_source_short(s, repo, varies.get(s["source"], set())))
                body.append(f'<tr id="s-{esc(s["id"])}"><td data-label="Sample">{title}</td>'
                            f'<td data-label="Id"><code>{esc(s["id"])}</code></td>'
                            f'<td data-label="Length">{length}</td><td data-label="Level">{level}</td>'
                            f'<td data-label="Source">{src}</td></tr>')
    head = "".join(f'<th scope="col">{h}</th>' for h in ("Sample", "Id", "Length", "Level", "Source"))
    parts.append('<div class="table-wrap"><table class="grid sample-list"><colgroup><col class="c-sample">'
                 '<col class="c-id"><col class="c-length"><col class="c-level"><col class="c-source"></colgroup>'
                 f'<thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>')

    parts.append('<h2 id="sources">Sources</h2>')
    parts.append("<p>Where the samples come from, who made or recorded them, and how their files are read.</p>")
    for g in used:
        these = [s for s in samples if s["source"] == g["id"]]
        parts.append(f'<h3 id="src-{esc(g["id"])}">{esc(g["name"])} '
                     f'<span class="muted">({plural(len(these), "sample")})</span></h3>')
        parts.append(f'<p>{inline(g["text"])}</p>')
        first = these[0]
        facts = []
        if "licence" not in varies[g["id"]]:
            facts.append("Licence: " + esc(LICENCE_WORDS.get(first.get("licence") or "CC0-1.0",
                                                             first.get("licence") or "CC0")))
        if first.get("credit") and "credit" not in varies[g["id"]]:
            facts.append("Credit: " + inline(first["credit"]))
        cal = first.get("calibration") or {}
        if cal.get("pa_per_full_scale") and "calibration" not in varies[g["id"]]:
            facts.append(f"Calibration: {cal['pa_per_full_scale']:g} Pa per full scale"
                         + (f" ({inline(cal['note'])})" if cal.get("note") else ""))
        if facts:
            parts.append(f'<p class="small">{". ".join(f.rstrip(".") for f in facts)}.</p>')

    parts.append('<h2 id="data">Data</h2>')
    parts.append(f'<p><a href="samples.csv">Every sample (CSV)</a> · <a href="samples.json">Every sample (JSON)</a>, '
                 "with the parameters of LISQM's synthetic signals and the checksum of every file · "
                 f'<a href="{esc(repo)}/blob/main/data/validation/samples.yaml">samples.yaml</a> in the repository · '
                 f'<a href="{esc(repo)}/blob/main/data/validation/inputs.json">the checksums of the inputs</a>.</p>')
    ld = [{"@type": "Dataset", "name": f"Sound samples of {index.site['name']}'s runs", "url": absolute(index, path),
           "description": f"{len(samples)} sound samples on which {index.site['name']} runs the listed implementations "
                          "of psychoacoustic metrics: synthetic signals, the test signals of standards and recordings.",
           "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv",
                             "contentUrl": absolute(index, "validation/samples.csv")},
                            {"@type": "DataDownload", "encodingFormat": "application/json",
                             "contentUrl": absolute(index, "validation/samples.json")}]}]
    return layout(index, path, title=f"Sound samples of {index.site['name']}'s runs",
                  description=(f"The {len(samples)} sound samples of {index.site['name']}'s independent validation, by "
                               "what they are, with where each one comes from, its licence and its calibration."),
                  body="\n".join(parts), section="Validation", jsonld=ld,
                  side=_validation_side(index, path, on_page), facts=_RUN_FACTS)


def commercial_page(index: Index) -> str:
    """How to contribute the results of commercial software for the sound samples of LISQM's runs."""
    path = COMMERCIAL_PAGE
    lead, sections = commercial_guide(index)
    on_page = [(anchor, heading) for anchor, heading, _ in sections]
    text = lambda x: _local(index, path, inline(x))  # noqa: E731
    parts = [_crumbs(f'<a href="{relative(path, VALIDATION_PAGE)}">Independent validation</a>'),
             "<h1>Contribute results of commercial software</h1>", f'<p class="lead">{text(lead)}</p>',
             _contents_line(on_page)]
    for anchor, heading, blocks in sections:
        parts.append(f'<h2 id="{anchor}">{esc(heading)}</h2>')
        for block in blocks:
            if isinstance(block, str):
                parts.append(f"<p>{text(block)}</p>")
            elif isinstance(block, list):
                parts.append("<ul>" + "".join(f"<li>{text(item)}</li>" for item in block) + "</ul>")
            else:
                parts.append(_table("contribute-metrics", block[0], [[text(c) for c in row] for row in block[1]]))
        if anchor in VALIDATION_FORMS:
            parts.append(_issue_form(index, anchor))
    description = ("How to contribute the values that commercial software, such as ArtemiS SUITE, gives for the sound "
                   f"samples of {index.site['name']}'s independent validation: files, calibration, settings, table and form.")
    ld = [{"@type": "WebPage", "name": "Contribute results of commercial software", "url": absolute(index, path),
           "description": description}]
    return layout(index, path, title="Contribute results of commercial software", description=description,
                  body="\n".join(parts), section="Validation", jsonld=ld, side=_validation_side(index, path, on_page))


def _published_section(index: Index, path: str, r: dict) -> list[str]:
    """The values published with some samples: a standard's reference values and the definitions of units, each
    implementation's difference from them; then the values of datasets, against the median only."""
    samples = relative(path, SAMPLES_PAGE)
    parts = ['<h2 id="published">Reference and published values</h2>',
             f"<p>{esc(published_intro(r))}</p>"]
    order = {"standard": 0, "definition": 1, "calculated": 2, "dataset": 3}
    by_source: dict[str, list[dict]] = {}
    for q in r["quantities"]:
        for x in r["published"].get(q["id"]) or []:
            by_source.setdefault(x["source"], []).append({**x, "_q": q})
    sources = sorted(by_source, key=lambda sid: (order.get(r["sources"].get(sid, {}).get("kind"), 4), sid))

    def title(x: dict) -> str:
        note = f'<br><span class="small muted">{inline(x["note"])}</span>' if x.get("note") else ""
        flag = sample_flag(x["_sample"], x["_q"], r)
        flag = f'<br><span class="small muted">{esc(flag)}</span>' if flag and not note else ""
        return (f'<th scope="row"><a href="{samples}#s-{esc(x["sample"])}">{esc(x["_sample"]["title"])}</a>'
                f"{note}{flag}</th>")

    for sid in sources:
        src = r["sources"].get(sid, {})
        kind = src.get("kind")
        name = esc(src.get("name", sid))
        if src.get("url"):
            name = f'<a href="{esc(src["url"])}">{name}</a>'
        words = REFERENCES.get(kind, {"title": "Computed by the authors of a dataset"})
        heading = words["title"]
        named = src.get("name", sid)
        named = named[:1].lower() + named[1:] if named.startswith("The ") else named
        parts.append(f'<h3 id="published-{esc(sid)}">{heading}: {esc(named)}</h3>')
        if kind == "dataset":
            parts.append(f'<p class="small">{name}. {inline(src.get("text", ""))}</p>')
            body = []
            for x in by_source[sid]:
                med = x["_median"]
                ratio = fmt_ratio(x["value"], med)
                body.append(f'<tr>{title(x)}<td>{esc(x["_q"]["name"])}</td><td>{x["value"]:.6g}</td>'
                            f'<td class="med">{esc(fmt_value(med, x["_q"]))}</td><td>{esc(ratio)}</td></tr>')
            parts.append('<div class="table-wrap"><table class="grid run-values run-published"><thead><tr>'
                         '<th scope="col">Sample</th><th scope="col">Quantity</th><th scope="col">Published</th>'
                         '<th scope="col">Median of the implementations</th><th scope="col">Published ÷ median</th>'
                         f'</tr></thead><tbody>{"".join(body)}</tbody></table></div>')
            continue
        lead = f"{name}. " if src.get("url") else ""
        parts.append(f'<p class="small">{lead}{inline(src.get("text", ""))}</p>')
        for q in r["quantities"]:
            rows = [x for x in by_source[sid] if x["_q"] is q]
            if not rows:
                continue
            tol = any("low" in x for x in rows)
            head = (f'<th scope="col">Sample</th><th scope="col">{words["column"]}'
                    f'<span class="unit">{esc(", ".join(x for x in (q["name"], q["unit"]) if x))}</span></th>'
                    + "".join(f'<th scope="col">{esc(run["project"]["name"])} <span class="unit">'
                              f'{esc(run["result"]["version"])}</span></th>' for run in r["runs"]))
            body = []
            for x in rows:
                rng = (f'<br><span class="small muted range">{x["low"]:.6g} to {x["high"]:.6g}</span>'
                       if "low" in x else "")
                shown = fmt_value(x["value"], q) if q.get("level") else f'{x["value"]:.6g}'
                cells = [title(x), f'<td class="med">{shown}{rng}</td>']
                for run in r["runs"]:
                    rid = run["result"]["runner"]
                    if rid in x["_diff"]:
                        outside = ('<span class="outside" title="outside the tolerance">✗</span> '
                                   if x["_within"].get(rid) is False else "")
                        cells.append(f'<td>{outside}{_diff_cell(x["_diff"][rid], x["_gap"][rid], x["_unit"])}</td>')
                    elif rid in r["absent"][q["id"]].get(x["sample"], []):
                        cells.append(f'<td class="empty">{esc(q["none"])}</td>')
                    else:
                        cells.append('<td class="empty">—</td>')
                body.append("<tr>" + "".join(cells) + "</tr>")
            caption = (f'<span class="q">{esc(q["name"])}</span>: each value as its difference from the '
                       + words["value"]
                       + ("; a cross marks a value outside the tolerance" if tol else
                          ("; the standard gives no tolerance for it" if kind == "standard" else "")))
            parts.append(f'<p class="table-caption small">{caption}</p>')
            parts.append(f'<div class="table-wrap"><table class="grid run-values run-published"><thead><tr>{head}'
                         f'</tr></thead><tbody>{"".join(body)}</tbody></table></div>')
        parts.append(f'<p class="small muted">{esc(words["note"])}</p>')
    return parts


# The marks of the classes of samples in the charts and their legend (site-src/validation.js draws the same shapes).
GROUP_SHAPES = ['<circle cx="7" cy="7" r="4.6"/>', '<path d="M7 1l6 6l-6 6l-6-6z"/>',
                '<path d="M7 1.5l5.6 10H1.4z"/>', '<rect x="2.5" y="2.5" width="9" height="9"/>']


def _values_table(path: str, r: dict, q: dict, classes: list[str]) -> tuple[str, int]:
    """Every value of one quantity, one line per sample (value and difference from the median), under rows for the
    classes and categories of the samples; and how many samples have a marked difference. `classes` are the ids of all
    classes in their order, so that a class has the same mark on every page."""
    samples = relative(path, SAMPLES_PAGE)
    single = len(r["runs"]) == 1  # one implementation: its values, with no median and no differences
    unit = V.diff_unit(q)
    ncol = len(r["runs"]) + (1 if single else 2)
    body, last_class, last_cat, marked = [], None, None, 0
    for s in r["samples"]:
        k = s["_category"]["_class"]
        if k is not last_class:
            last_class = k
            body.append(f'<tr class="class-row"><th colspan="{ncol}" scope="rowgroup">{_class_mark(classes.index(k["id"]))}'
                        f'{esc(k["name"])}</th></tr>')
        if s["category"] != last_cat:
            last_cat = s["category"]
            moving = (" · not stationary sounds" if q.get("stationary") and not s["_stationary"] else "")
            body.append(f'<tr class="group-row"><th colspan="{ncol}" scope="rowgroup">'
                        f'{esc(s["_category"]["name"])}{moving}</th></tr>')
        values = r["table"][q["id"]].get(s["id"], {})
        flag = "outside the range of the method" if V.outside(s, r) else ""
        cells = [f'<th scope="row"><a href="{samples}#s-{esc(s["id"])}">{esc(s["title"])}</a>'
                 + (f'<br><span class="small muted">{flag}</span>' if flag else "") + "</th>"]
        if not single:
            cells.append(f'<td class="med">{esc(fmt_value(r["median"][q["id"]].get(s["id"]), q))}</td>')
        level = 0
        tones = r["frequency"][q["id"]].get(s["id"], {})
        for run in r["runs"]:
            rid = run["result"]["runner"]
            tone = f'<br><span class="small muted tone">{esc(fmt_frequency(tones[rid]))}</span>' if rid in tones else ""
            if rid in values and single:
                cells.append(f'<td><span class="val">{esc(fmt_value(values[rid], q))}</span>{tone}</td>')
            elif rid in values:
                d = r["diff"][q["id"]].get(s["id"], {}).get(rid)
                gap = r["gap"][q["id"]].get(s["id"], {}).get(rid)
                level = max(level, V.level(d, gap, unit))
                cells.append(f'<td><span class="val">{esc(fmt_value(values[rid], q))}</span> '
                             f'{_diff_cell(d, gap, unit, empty="<span class=diff></span>")}{tone}</td>')
            elif rid in r["absent"][q["id"]].get(s["id"], []):
                cells.append(f'<td class="empty none">{esc(q["none"])}</td>')
            elif s["id"] in run["errors"]:
                cells.append('<td class="empty"><a href="#errors">no value</a></td>')
            else:
                cells.append('<td class="empty">—</td>')
        marked += level > 0
        mark = ' data-marked="1"' if level else ""
        body.append(f'<tr id="v-{esc(q["id"])}-{esc(s["id"])}"{mark}>' + "".join(cells) + "</tr>")
    head = ('<th scope="col">Sample</th>' + ("" if single else '<th scope="col" class="med">Median</th>')
            + "".join(f'<th scope="col">{esc(run["project"]["name"])} <span class="unit">'
                      f'{esc(run["result"]["version"])}</span></th>' for run in r["runs"]))
    return (f'<div class="table-wrap"><table class="grid run-values{" single" if single else ""}"><thead><tr>{head}'
            "</tr></thead>"
            f'<tbody>{"".join(body)}</tbody></table></div>', marked)


def run_page(index: Index, mid: str) -> str:
    """The results of LISQM's runs of one metric: a summary (the spread, the check against the standard, each
    implementation against the median, every two of them), what the code does differently, the comparison charts,
    the reference and published values, every value, how each implementation was called, the settings and the
    data."""
    r = index.runs[mid]
    m = r["metric"]
    path = run_path(mid)
    site = esc(index.site["name"])
    repo = esc(index.site["repository"])
    label = r["reference"]["label"]
    errors = error_rows(r)
    differences = r["spec"].get("differences") or []
    single = len(r["runs"]) == 1  # one implementation: its values are listed, with nothing to compare them with
    before = "What the code does" if single else "Before you compare the numbers"
    called = "How the implementation was called" if single else "How each implementation was called"
    on_page = ([("summary", "Summary")] + ([("before", before)] if differences else [])
               + ([] if single else [("compare", "Compare")])
               + ([("published", "Reference and published values")] if r["published"] else [])
               + [("values", "Values")] + ([("errors", "No value returned")] if errors else [])
               + [("calls", called), ("settings", "Settings"), ("data", "Data")])
    parts = [
        _crumbs(f'<a href="{relative(path, VALIDATION_PAGE)}">Independent validation</a>'),
        f"<h1>{esc(r['name'])}: results of {site}'s runs</h1>",
        f'<p class="byline">{_preview_tag(index)}{esc(label)} <span class="sep">·</span> run '
        f'{esc(run_days(r["runs"]))} <span class="sep">·</span> {plural(len(r["runs"]), "implementation")} '
        f'<span class="sep">·</span> {plural(len(r["samples"]), "sound sample")}</p>',
        _contents_line(on_page),
        f'<p class="lead">{esc(run_lead(r, index.site["name"]))} {esc(check_short(r))} '
        '<a href="#reading">How to read the numbers</a>.</p>',
    ]

    # Summary
    parts.append('<h2 id="summary">Summary</h2>')
    parts.append(f'<p id="reading"><strong>How to read the numbers.</strong> {inline(run_reading(index, r))} What '
                 f'each project reports about its own validation is on the <a href="{relative(path, metric_path(m))}'
                 '#validation">page of the metric</a>.</p>')
    spread = [spread_line(r, q) for q in r["quantities"]]
    if any(spread):
        parts.append('<h3 id="spread">How far apart the implementations are</h3>')
        parts.append("<p>For each sample, its largest value against its smallest, "
                     f"{difference_of(r, 'their mean')}:</p>")
        parts.append('<ul class="run-spread">' + "".join(f"<li>{esc(x)}.</li>" for x in spread if x) + "</ul>")
    found = [(q, x) for q in r["quantities"] if (x := found_line(r, q))]
    if found:
        parts.append(f'<h3 id="found">In how many samples {esc(nothing_found(found[0][0]))} is found</h3>')
        parts.append('<ul class="run-spread">' + "".join(f"<li>{esc(x)}.</li>" for _, x in found) + "</ul>")
    for sid in r["checks"]:
        src = r["sources"].get(sid, {})
        kind = src.get("kind")
        words = REFERENCES[kind]
        parts.append(f'<h3 id="check-{esc(sid)}">{words["check"]}</h3>')
        parts.append(f'<p class="table-caption small"><span class="q">{esc(src.get("name", sid))}</span>: '
                     + ("the difference of the implementation from " if len(r["runs"]) == 1 and kind == "definition" else
                        "the largest difference of the implementation from " if len(r["runs"]) == 1 else
                        "the largest difference of each implementation from ")
                     + words["from"] + f' (<a href="#published-{esc(sid)}">every value</a>)</p>')
        parts.append(_checks_table(path, r, sid))
        parts.append(f'<p class="small muted">{esc(words["note"])}</p>')
    if len(r["runs"]) > 1:
        parts.append('<h3 id="against-median">Each implementation against the median of all</h3>')
        parts.append(f"<p>The typical and the largest difference of each implementation from the median, over "
                     f"{COMPARED_SAMPLES}, and on how many of them it is marked.</p>")
        parts.append(_against_median(path, r))
        parts.append('<h3 id="pairs">Every two implementations</h3>')
        parts.append("<p>The difference of the first from the second, sample by sample, "
                     f"{difference_of(r, 'their mean')}: typical and largest. Choose a pair to see it in the charts "
                     "below.</p>")
        parts.append(_pairs_table(path, r, links=True))
    notes = []
    for run in r["runs"]:
        related = _linked(index, path, lambda name: run_related(run, name))  # noqa: B023
        if related:
            notes.append(f"<li>{_project_link(path, run['project'])}: {related}.</li>")
        if run["errors"]:
            notes.append(f"<li>{_project_link(path, run['project'])} returned no value for "
                         f'<a href="#errors">{esc(run_errors(r, run))}</a>.</li>')
    if notes:
        parts.append(f'<ul class="small run-notes">{"".join(notes)}</ul>')

    # What the code does differently, as facts
    if differences:
        parts.append(f'<h2 id="before">{before}</h2>')
        parts.append(f"<p>As its code and documentation show. {site} gives these as facts.</p>" if single else
                     f"<p>What the code of the implementations does differently, as their code and documentation "
                     f"show. {site} gives these as facts; unless it says so, it has not tested whether they explain "
                     "the differences above.</p>")
        parts.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in differences) + "</ul>")
        origins = _linked(index, path, lambda name: origins_line(r, name, esc))
        if origins:
            parts.append(f"<p>{origins}</p>")

    # Comparison charts (site-src/validation.js); the tables below hold the same numbers.
    data = V.chart_data(index, mid)
    classes = [k["id"] for k in index.validation["samples"].get("classes") or []]
    data["groups"] = [{"id": k["id"], "name": k["name"], "mark": min(n, 3)}
                      for n, k in enumerate(index.validation["samples"].get("classes") or [])
                      if any(s["_category"]["_class"] is k for s in r["samples"])]
    options = '<option value="">the median of all</option>' + "".join(
        f'<option value="{esc(x["id"])}">{esc(x["name"])} {esc(x["version"])}</option>' for x in data["runners"])
    quantities = "".join(f'<option value="{esc(q["id"])}">{esc(q["name"] + in_unit(q))}</option>'
                         for q in r["quantities"])
    legend = "".join(f'<span class="key"><svg viewBox="0 0 14 14" width="14" height="14" aria-hidden="true" '
                     f'class="g{g["mark"] + 1}">{GROUP_SHAPES[g["mark"]]}</svg>{esc(g["name"])}</span>'
                     for g in data["groups"])
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    script = f'<script src="{relative(path, "validation.js")}?v={CHARTS_VERSION}" defer></script>'
    parts += [script] if single else [
        '<h2 id="compare">Compare</h2>',
        '<p class="small muted no-js">The charts need JavaScript; the same numbers are in the tables below.</p>',
        '<form class="compare-controls" hidden onsubmit="return false">'
        f'<label><span>Quantity</span> <select name="q">{quantities}</select></label> '
        f'<label><span>Compare</span> <select name="x">{options}</select></label> '
        '<label><span>with</span> <select name="y"><option value="all">every implementation</option></select>'
        "</label></form>",
        '<p id="compare-summary" class="small chart-summary" aria-live="polite"></p>',
        '<div id="compare-chart" class="run-chart" hidden></div>',
        f'<p class="chart-legend small" hidden>{legend}<span class="key band-key"><span class="band-swatch"></span>'
        + ("±0.1&nbsp;dB" if r["level"] else "±1&nbsp;%") + " (not a tolerance)</span><span class=\"key flag-key\"><svg viewBox=\"0 0 14 14\" width=\"14\" "
        'height="14" aria-hidden="true" class="flagged"><circle cx="7" cy="7" r="4.6"/></svg>not a stationary sound'
        "</span></p>",
        f'<script type="application/json" id="run-data">{payload}</script>',
        script,
    ]

    # Values published with the samples: a standard's reference values, the definitions of units, a dataset's own
    if r["published"]:
        parts += _published_section(index, path, r)

    # Every value, one quantity at a time
    parts.append('<h2 id="values">Values</h2>')
    each = " Open one quantity at a time." if len(r["quantities"]) > 1 else ""
    parts.append(f"<p>The value that the implementation returned for each sample.{each}</p>" if single else
                 "<p>For each sample: the median of all the implementations, then each value with its difference "
                 f"from the median.{each}</p>")
    parts.append('<form class="values-filter small" hidden onsubmit="return false"><label><span>Filter samples</span> '
                 '<input type="search" name="text" autocomplete="off"></label>'
                 + ("" if single else ' <label><input type="checkbox" name="marked"> only samples with a marked '
                    "difference</label>") + "</form>")
    if not single:
        first, second = (re.sub(r"(?<=\d) ", "&nbsp;", esc(marks_from(r["quantities"][0], n))) for n in (0, 1))
        parts.append(f'<p class="key small">Differences are marked <span class="diff d1">from {first}</span> and '
                     f'<span class="diff d5">from {second}</span>. Column heads keep each project\'s spelling of its '
                     "name.</p>")
    for n, q in enumerate(r["quantities"]):
        table, marked = _values_table(path, r, q, classes)
        what = ("" if single else ' <span class="muted small">· '
                + (f"{plural(marked, 'sample')} marked" if marked else "no marked difference") + "</span>")
        text = f'<p class="small muted">{inline(q["text"])}</p>' if q.get("text") else ""
        parts.append(f'<details class="values" id="values-{esc(q["id"])}"{" open" if n == 0 else ""}><summary>'
                     f'<span class="q">{esc(q["name"])}</span>{esc(in_unit(q))}{what}</summary>{text}{table}'
                     "</details>")

    # Errors
    if errors:
        parts.append('<h2 id="errors">No value returned</h2>')
        parts.append(f"<p>Where an implementation raised an error or returned something that is not a finite number, "
                     f"{site} records no value. The message is the error, or that of {site}'s check of the "
                     "output.</p>")
        parts.append("<ul>" + "".join(f"<li>{esc(run_name(run))}, {esc(title)}: "
                                      f"<code>{esc(msg)}</code></li>" for run, title, msg in errors) + "</ul>")

    # How each implementation was called
    parts.append(f'<h2 id="calls">{called}</h2>')
    rows = []
    for run in r["runs"]:
        res = run["result"]
        src = res.get("source") or {}
        where = src.get("package") or (f'{src.get("git", "")} at {str(src.get("commit", ""))[:12]}'
                                        if src.get("git") else src.get("url") or src.get("archive", ""))
        url = src.get("url") or src.get("git") or src.get("archive") or ""
        where = f'<a href="{esc(url)}">{esc(where)}</a>' if url else esc(where)
        calls = "<br>".join(f'<span class="call-label">{esc(call_label(k))}:</span> <code>{esc(c)}</code>'
                            for k, c in run["calls"].items())
        env = esc(run_environment(run)) + ('<br><span class="small muted">not in MATLAB</span>'
                                           if run_octave(run) else "")
        rows.append([f'{_project_link(path, run["project"])} {esc(res["version"])}<br>'
                     f'<span class="small">{where}</span>', env, calls,
                     f'<a href="{repo}/tree/main/validation/runners/{esc(res["runner"])}">runner</a>'])
    parts.append(_table("calls", ["Implementation", "Run in", "Calls", "Code"], rows))
    series = series_note(r, site)
    words = join_words([f"<code>{word}</code>{' is' if n == 0 else ''} {text}"
                        for n, (word, text) in enumerate(call_words(r))])
    parts.append(f'<p class="small muted">{words}.{series}</p>')
    title = f"Validation correction: {r['name']}"
    parts.append(f'<p class="small">Maintain {"this project" if single else "one of these projects"}? If a call, a '
                 f'version or a setting is wrong, '
                 f'please say so: <a href="{repo}/issues/new?template=validation-correction.yml&amp;title='
                 f'{esc(quote(title))}&amp;page={esc(quote(absolute(index, path), safe=""))}">suggest a correction '
                 f'on GitHub</a> (a form; you need a GitHub account). '
                 "Everything sent this way is public.</p>")

    # Settings
    parts.append('<h2 id="settings">Settings</h2>')
    parts.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in run_settings(r["spec"])) + "</ul>")
    parts.append(f'<p>What every implementation receives, the sound samples and how the runs are made: '
                 f'<a href="{relative(path, VALIDATION_PAGE)}#settings">Independent validation</a>.</p>')

    # Data, and how to cite it
    inputs = index.validation.get("inputs") or {}
    parts.append('<h2 id="data">Data</h2>')
    parts.append(f'<p><a href="{esc(mid)}.csv">Every value (CSV)</a> · <a href="{esc(mid)}.json">Every value '
                 f'(JSON)</a> · <a href="samples.csv">The sound samples (CSV)</a> · '
                 f'<a href="{repo}/tree/main/data/validation/results">The results of each runner</a> in the '
                 "repository, with the version of every package used.</p>")
    parts.append('<dl class="fields small">' + "".join(f"<dt><code>{esc(k)}</code></dt><dd>{esc(t)}</dd>"
                                                       for k, t in csv_fields(r)) + "</dl>")
    harness = sorted({run["result"].get("harness", "") for run in r["runs"]} - {""})
    cite = (f"{index.site['name']} {index.site.get('version', '')}"
            + (f" (preview of {preview_version(index)})" if is_preview(index) else "")
            + f". {m['name']} ({label}): results of {index.site['name']}'s runs, run {run_days(r['runs'])}.")
    if inputs.get("set_sha256"):
        cite += f" Inputs: set {inputs['set_sha256'][:16]}."
    parts.append('<h3 id="cite">Cite these results</h3>')
    parts.append(f'<p class="cite">{esc(cite)} <a href="{esc(absolute(index, path))}">{esc(absolute(index, path))}'
                 "</a></p>")
    made = []
    if harness:
        made.append("Made with the harness at " + join_words(
            [f'<a href="{repo}/tree/{esc(h)}/validation"><code>{esc(h[:7])}</code></a>' for h in harness]) + ".")
    if inputs.get("set_sha256"):
        made.append(f'Inputs: set <code>{esc(inputs["set_sha256"][:16])}</code> '
                    f'(<a href="{repo}/blob/main/data/validation/inputs.json">checksums of every file</a>).')
    if made:
        parts.append(f'<p class="small muted">{" ".join(made)}</p>')

    ld = [{"@type": "Dataset", "name": f"{m['name']} ({label}): results of {index.site['name']}'s runs",
           "url": absolute(index, path), "dateModified": r["date"],
           "version": str(index.site.get("version", "")),
           "description": f"Values of {m['name']} computed by {plural(len(r['runs']), 'open-source implementation')} "
                          f"on the same {len(r['samples'])} sound samples.",
           "distribution": [{"@type": "DataDownload", "encodingFormat": "application/json",
                             "contentUrl": absolute(index, f"validation/{mid}.json")},
                            {"@type": "DataDownload", "encodingFormat": "text/csv",
                             "contentUrl": absolute(index, f"validation/{mid}.csv")}]}]
    description = (f"{m['name']} ({label}) computed by {join_words([run_name(run) for run in r['runs']])} on the "
                   f"same {len(r['samples'])} sound samples: "
                   + ("every value." if single else "the values side by side, with their differences."))
    return layout(index, path, title=f"{m['name']} ({label}): results of {index.site['name']}'s runs",
                  description=description[:300], body="\n".join(parts), section="Validation", jsonld=ld,
                  side=_validation_side(index, path, on_page), facts=_RUN_FACTS)


def _planned(index: Index, path: str) -> str:
    """The work announced for coming versions ("In the future"), at the top of the Updates page."""
    planned = index.site.get("planned") or []
    if not planned:
        return ""
    items = []
    for p in planned:
        more = f' <a href="{esc(relative(path, p["page"]))}">Read more and take part</a>.' if p.get("page") else ""
        items.append(f'<li><strong>Version {esc(str(p["version"]))}: {esc(p["title"])}.</strong> '
                     f'{inline(p["text"])}{more}</li>')
    return ('<section class="message planned" aria-labelledby="planned"><h2 id="planned">In the future</h2>'
            f'<ul>{"".join(items)}</ul></section>')


def not_found(index: Index) -> str:
    # Served from any depth, so links are absolute.
    base = esc(index.site["base_url"])
    body = (f'<h1>Page not found</h1><p>The page you asked for does not exist. Start from the '
            f'<a href="{base}">home page</a> or the <a href="{base}projects/">list of projects</a>.</p>')
    page = layout(index, "404.html", title="Page not found", description="Page not found.", body=body, section="",
                  markdown=False, side="", search=False)
    return re.sub(r'href="(?!https?:|#|mailto:)([^"]*)"', lambda m: f'href="{base}{m.group(1)}"', page)
