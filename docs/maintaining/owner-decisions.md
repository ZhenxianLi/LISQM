# Owner decisions

Content, wording and rules that the owner, Zhenxian LI, set explicitly. Keep them as they are; change one only when
the owner asks, and then add a row here. Texts marked *owner's text* are kept word for word.

| Date | Decision | Where |
|---|---|---|
| 2026-10-06 | The repository holds data and a website only; LISQM contains no metric code. | whole repository |
| 2026-10-06 | Information detailed enough for AI agents to find and read; a clear, concise website and README for people. | site, README, llms files |
| 2026-10-06 | Credit line, word for word: "Developed by Zhenxian LI with assistance from Claude Code." | `credit` in `data/site.yaml`, every page, README, CITATION.cff |
| 2026-10-06 | No AI tool or model appears among the contributors: commits carry no co-author or session lines. | git history |
| 2026-10-06 | Name LISQM, "List of Implementations of Sound Quality Metrics"; tagline "A List of Open-Source Implementations of Psychoacoustic and Sound Quality Metrics" (also the home heading and the social preview, 2026-10-07). The repository is named LISQM. | `data/site.yaml`, assets, GitHub |
| 2026-10-06 | LISQM is a "list", never an "index". | everywhere |
| 2026-10-06 | English only: no translated README, no multilingual site. | repository, site |
| 2026-10-06 | Only the `main` branch; Dependabot is kept. | GitHub |
| 2026-10-06 | No text names the owner's laboratory (LVA, INSA Lyon); the logo is the only tribute, and the masthead uses the laboratory's green. | site |
| 2026-10-06 | The edition timeline is the first thing on the home page. | Home |
| 2026-10-06 | Plain, blog-like pages without rounded cards; colours that help reading; desktop first. | `site-src/style.css` |
| 2026-10-06 | Each tab has its own sidebar matching its content; the home page has one too. | all pages |
| 2026-10-06 | MetaSona and phonometry are very new: never the first recommendation; always say that they are new and not yet widely used. | all lists, FAQ |
| 2026-10-06 | Group names "newly released" and "legacy" (no maintenance for three years or more); PsychoacousticParametersMeasurer is legacy; MoSQITo is mainstream and never legacy. | groups |
| 2026-10-06 | No automatic move between groups: the field changes slowly, and standing is set by hand. | `standing` |
| 2026-10-06 | MetaSona comes first among the newly released projects. The order inside a group is not explained (confirmed 2026-10-08). | `rank` in `metasona.yaml` |
| 2026-10-06 | A group "Others" for tools that do not compute the metrics themselves (for example PsychoBox, an interface). | groups |
| 2026-10-06 | The FAQ starts with a message box that opens a GitHub issue; no comment system (giscus was tried and removed); only the key questions. | FAQ |
| 2026-10-06 | The website badge in the README is bright. | README |
| 2026-10-06 | The data is refreshed twice a month; routine facts are committed without an issue, and only what needs a person goes into the review issue. | `refresh.yml` |
| 2026-10-07 | No DOI for LISQM itself: it is a list for researchers and does not need to be cited as a paper. | CITATION.cff |
| 2026-10-07 | MetaSona is shown as a C library; Python is its interface. | `languages` in `metasona.yaml` |
| 2026-10-07 | Edition labels link to the standard or paper; "+N more" on the timeline opens the list in place. | Home, tables |
| 2026-10-07 | Validation is shown in detail and names what each project compared with; a comparison with one's own source is marked as such. | metric and project pages |
| 2026-10-07 | Each project page says how to cite it; all references are exported as BibTeX. | project pages, `references.bib` |
| 2026-10-07 | A section "Before you compare numbers" per metric (sound field, calibration, sample rate, percentiles, weightings, start of the signal). | metric pages |
| 2026-10-07 | External links are checked in the refresh, and broken ones go into the review issue. | `refresh.yml` |
| 2026-10-07 | Bold and first in every list, in this order: SQAT, MoSQITo, sottek-hearing-model. SQAT and MoSQITo are "widely used"; sottek-hearing-model is "a very good implementation". AMT and ITA-Toolbox are not bold; their pages say that they are widely used toolboxes that also include some psychoacoustic functions. | `super_project`, `highlight` |
| 2026-10-07 | The bold setting is hidden: the words "super project" never appear, and "most" is not used ("most widely used"). | all pages |
| 2026-10-07 | sottek-hearing-model shows the owner's own check: very good agreement with HEAD acoustics ArtemiS SUITE in personal use. | `maintainer_check` |
| 2026-10-07 | Group order everywhere: established, newly released, developing, legacy (then others and status unknown). | all lists |
| 2026-10-07 | Newly released projects are "not yet seen to be widely used in the community". | everywhere |
| 2026-10-07 | The kind "Library/Toolbox" (so that MATLAB users recognise their toolboxes). | kinds |
| 2026-10-07 | Mosqito.NET and ITA-Toolbox are listed; a group "Status unknown" comes after Others (PsyTools). | data |
| 2026-10-07 | FAQ question 1, as shaped by the owner: choose by your own environment, not only the widely used projects; newer projects often check against MoSQITo or SQAT; MetaSona is in C for real-time analysis with input in chunks (confirmed by the owner with its author); pySQAT in one sentence; no sentence on Kirin Hypha's plug-in; the examples stay when projects change group. | `faq()` in `describe.py` |
| 2026-10-07 | Home lead, *owner's text*: "Find an open-source method to calculate psychoacoustic metrics such as loudness, sharpness, roughness and tonality, one that you can trust and that best fits your coding environment, whether Python, MATLAB, C/C++, Rust, Julia or another language. Each implementation is listed under the edition of the standard or model it follows, with the validation it reports, so that you can judge whether its results are credible. The chart below shows which projects implement which edition." The description for search engines starts "Find an open-source method you can trust …". | `home()` in `render_html.py` |
| 2026-10-07 | On the timeline, the line of years stands out more than the table borders, and no border cuts it. | Home |
| 2026-10-07 | For AI opens with, *owner's text*: "This page is for AI agents, crawlers and LLMs that read the list on someone's behalf. Humans are welcome too: it lists the same data in forms that are easy to retrieve, parse and quote." | `ai_guide()` in `describe.py` |
| 2026-10-07 | The About page opens with the owner's texts `about_lead` and `about_story` (*owner's text*), including "renewed monthly". | `data/site.yaml` |
| 2026-10-07 | Wherever the site gives the update frequency it says "monthly", although Refresh runs twice a month while the list is young. | site |
| 2026-10-07 | Updates are short. | `data/updates.yaml` |
| 2026-10-07 | Dark mode is switched off (kept in the code). | `dark_mode` in `data/site.yaml` |
| 2026-10-07 | Cloudflare Web Analytics with the owner's token; visits by bots, including AI agents, are not excluded. | `data/site.yaml` |
| 2026-10-07 | The repository description and topics are set by the owner. | GitHub |
| 2026-10-08 | Data and text under CC BY 4.0, code under MIT. | `LICENSE`, `LICENSE-DATA`, About |
| 2026-10-08 | Ported code is marked on each implementation and the project is listed as usual; no project-level "Ported code" section. | data, project pages |
| 2026-10-08 | About: no separate section on how LISQM uses AI; the current wording stays. | About |
| 2026-10-08 | The project map: drawn with Graphviz, curved lines, named "Project map", at the top of the Projects page and one level down in its sidebar. Each metric page has the map with only that metric's lines, instead of a list of who ported code from whom. | map, Projects, metric pages |
| 2026-10-08 | On the map, "A's results checked against B" points from A to B; "same contributor" (not "same maintainer") lines, backed by the `contributors` data; the lines are redrawn so that their ends are tidy. | map |
| 2026-10-08 | "Metric", never "method", also in code and data. | everywhere |
| 2026-10-08 | Plainer, less AI-sounding wording across the site; the owner's texts are not changed. | site |
| 2026-10-08 | The phone layout must not change the desktop view. | `site-src/style.css` |
| 2026-10-08 | Space at the bottom of the sidebars. | all pages |
| 2026-10-08 | The 0.4 update note was shortened; old update notes are not rewritten. | `data/updates.yaml` |
| 2026-10-08 | All "newly" tags read "new". | tags |
| 2026-10-08 | SQAT and MoSQITo stay bold (recognised in the field); iso532-3 stays as it is. | data |
| 2026-10-08 | "current" is enough: standards in force such as DIN 45631, ANSI S3.4 and NT ACOU 112 are current beside ISO editions, and the timeline draws them as current. | timeline, `data/references.yaml` |
| 2026-10-08 | "HMS" in sone_HMS and the other units is not spelled out. | units |
| 2026-10-08 | The group summaries on the Metrics page use the wording most common in the field and keep their length; change them only when they are wrong. No glossary for now. | `families` in `data/metrics.yaml` |
| 2026-10-08 | Licence tags (no licence, non-commercial, source-available) on the metric pages and the Languages page; an FAQ answer saying that a listing is not a certification. | metric pages, Languages, FAQ |
| 2026-10-08 | Not done for now: "suggest a correction" links on project pages, a change of the refresh wording, the round of phone and accessibility fixes. | – |
| 2026-10-08 | Opinions and designs are shown as previews first; concrete requested changes are pushed. Only what was asked is changed. | working rule |
| 2026-10-09 | The project map gives every line its own end on each box, in the order of the boxes at the other end, instead of meeting at one point. Same-contributor lines join every pair of projects that share a person, also beside other lines, but not beside a green line of the author's own code. | map |
| 2026-10-09 | On the project map, code from another project is "ported or adapted from another project", which names the ports; never "code taken", which sounded like taking without leave. The 0.4 update note was changed too, at the owner's request. | map, metric pages, `data/updates.yaml` |
| 2026-10-09 | On the home timeline, each standard or paper links to its entry on the Standards page. | Home |
| 2026-10-09 | Every project map, the whole map and those of the metric pages, also draws the projects that no line joins, as boxes without lines under "no relation recorded". | map, Projects, metric pages |
| 2026-10-09 | On the whole map, the smaller groups (AMT's and iso532-3's) are under the largest group, and the projects that no line joins are in rows under the map, not in a column. | map, Projects |
| 2026-10-09 | One reading width for all text, legends, bylines and notes included (option B of three previews); only tables, the timeline and the maps are wider. | every page |
| 2026-10-09 | Version 0.5.0 takes in all the changes of 2026-10-09, also those made after it was first tagged: the 0.5 update note lists them, at the owner's request. The tag `v0.5.0` stays on its first commit. | `data/updates.yaml` |
| 2026-10-19 | FAQ question 1: the pySQAT sentence names the SQAT version it ports (v1.3) and says that the graphical interface SQAT added in v2.0 follows the layout of pySQAT's interface, as the header of `SQAT_GUI.m` and the commit that added it say; no code of pySQAT is said to be reused. | `faq()` in `scripts/pmi/describe.py` |
| 2026-10-27 | ROTA (the owner's project, renamed rota-order) is listed like any other project: no sentence saying that its author maintains LISQM. Its id is rota-order, not rota, at the owner's request: an exception to the rule that ids never change, as the entry had been listed for a few hours only. Its order analysis is the project's distinctive feature and leads its description. Updates to the entry made on 2026-10-27 and 2026-10-28 (up to its version 0.7.0), and the fixes pushed with them, stay in version 0.5.10. | `data/projects/rota-order.yaml`, `data/updates.yaml` |
| 2026-10-10 | Every pushed update raises the version by itself: small fixes and content updates the third number, new website features the second; 1.0 is the official release. | `data/site.yaml`, `CITATION.cff`, `data/updates.yaml` |
| 2026-12-30 | The validation follows new versions of the projects without the owner. When the run of a new version fails or its values change by more than 0.1 %, Claude looks into it. When it still does not run after that, it is left alone: no further attempts, to save tokens. Work on code always uses the newest Opus, at effort high or medium. | `.github/workflows/upkeep.yml`, `validation/upkeep.py`, `scripts/validation_agent.py`, [validation.md](validation.md#new-versions) |
| 2026-12-30 | No comment, issue, pull request, commit or release on GitHub carries a line that names an AI tool. A session posts a reply once the owner has approved its text, then reminds the owner, who deletes the line that the connection of the session adds. | [README.md](README.md#commits-pushes-and-versions), `.claude/`, `tests/test_rules.py` |
| 2026-12-30 | A whole entry is checked again by the automated review when the first or second number of the project's version changed since the last check, after soneflow's sharpness (0.4.0) was missed. Smaller changes, projects without releases and projects that the scan cannot read are checked at longer intervals. | `recheck()` in `scripts/refresh.py`, `checked_version` |
| 2026-12-30 | LISQM is a list and an independent validation: it points out where the numbers differ. Finding the error in a project's code is not LISQM's work but that of the project. | [validation.md](validation.md) |
| 2026-12-15 | Independent validation moves to version 0.7 (decision of 2026-11-23). Version 0.6 brings the relation map on each project page: the project and the projects directly joined to it; work starts on 2026-12-23, and it is released as 0.6.0 when done. The owner brought the work forward: released as 0.6.0 on 2026-12-18. | Validation, `planned` in `data/site.yaml`, project pages |
| 2026-12-02 | The comments of the Review workflow on the review issue name neither the model nor the API cost, and do not explain how the owner's answers are read; the estimated cost stays in the run's log. Neither appears on the website. | `comment()` in `scripts/review_guard.py` |
| 2026-12-02 | iso532-1-rs, renamed soneflow by its author and published in a new repository ([issue #6](https://github.com/ZhenxianLi/LISQM/issues/6)), returns to its group with what it implements, under the new id `soneflow` (`projects/soneflow.html`): an exception to the rule that ids never change, at the owner's request. The old page is not kept; iso532-1-rs is named only in the text of the entry, as its former name. This settles the decision of 2026-11-18. | `data/projects/soneflow.yaml` |
| 2026-11-23 | Independent validation is the goal of version 0.6: every listed implementation run on the same sound samples, with the same settings, and the numerical results published side by side. It will be done in this repository, as a large update; until then the repository holds data and the website only (decision of 2026-10-06). A Validation tab, between Standards and FAQ, announces it now and asks for ideas and sound samples through two GitHub issue forms, and the Updates page lists it under "In the future". This page is version 0.5.14, not 0.6.0. | Validation, Updates, `planned` in `data/site.yaml`, `.github/ISSUE_TEMPLATE/` |
| 2026-11-19 | The name LISQM in the masthead is set in the serif of the text (Charter where it is installed, as on Apple systems), not in the sans of the rest of the masthead. This change has no version number of its own. | `site-src/style.css` |
| 2026-11-18 | iso532-1-rs, whose repository has returned 404 since 2026-11-15, is under status unknown (`access: unavailable`), not deleted: the owner expects it to come back. Its URLs are left out of the link check, and Refresh reports when the repository can be opened again; the entry then returns with its implementations. | `data/projects/iso532-1-rs.yaml`, `access` |
| 2026-11-01 | Versions 0.5.12 and 0.5.13 (both of 2026-11-01) are merged into 0.5.11, with one update note; the version stays 0.5.11. Likewise, 0.5.8 and 0.5.9 (2026-10-19) are merged into 0.5.7 (2026-10-17); the numbers 0.5.8 and 0.5.9 are not used again. | `data/site.yaml`, `CITATION.cff`, `data/updates.yaml` |
| 2026-11-01 | What a project computes but its own sources attribute to different models (PySQA Web's fluctuation strength: "D&W" in the README, Zwicker & Fastl in the code, in-house in the documentation) is listed on the project page under "Not assigned to a listed model", with the conflicts, and filed under no model or edition until the sources agree. | `unclassified` in project files, project pages |
| 2026-11-01 | Refresh starts at 01:17 UTC instead of 05:17 on the 1st and the 15th, because GitHub often starts scheduled runs hours late. | `.github/workflows/refresh.yml` |
| 2026-10-29 | The About page ("a person reviews them before anything is added") and the footer ("checked by hand") stay as they are with the Review workflow: the owner still checks the website by hand; the workflow only takes routine work off the owner. | About, footer (`scripts/pmi/render_html.py`) |
| 2026-10-29 | The review issue is worked through by Claude (`claude-opus-5-5`) in the Review workflow after each Refresh, reached with Workload Identity Federation (no API key). What passes `scripts/review_guard.py` and the tests is published without waiting for the owner, as a new third version number, committed in the owner's name; the owner's decisions are asked on the issue, and the owner answers there in a comment. | `.github/workflows/review.yml`, `scripts/review_agent.py`, `scripts/review_guard.py` |
| 2026-10-27 | Each new second number of the version (0.6.0, 0.7.0, …) is released: its commit begins "Release X.Y.0", and the release workflow creates the tag and the GitHub release, with the update notes since the previous release and the list as data. Third numbers are only pushed. Earlier versions get no release afterwards. Whether to release monthly instead is for the owner to decide later. This replaces the decision of 2026-10-09 to make no release before 1.0. | `.github/workflows/release.yml`, versions, GitHub |
| 2026-10-10 | The Projects page opens with the paragraph on the order of the lists, then the map with its legend above it (as before); the two sentences on what the map shows are gone (the map page explains it). | Projects |
| 2026-10-10 | On a metric page the project map comes before the implementations: editions, map, implementations, validation, conventions, references. | metric pages |
| 2026-10-10 | A line on the map of a metric page joins only projects listed for that metric; the whole map keeps every recorded relation. | metric pages |
| 2026-10-14 | The whole map shows every line of every metric page's map: a pair with the author's own code for one metric and ported code for another has both lines, and a comparison for one metric is drawn beside a code line for another. Only a grey same-contributor line is left out beside a green line (decision of 2026-10-09). | map, Projects, metric pages |
| 2026-10-10 | An exploratory document of suggestions for developing a metric function sits in the repository root, marked as a draft for discussion in its name and at its top; it is not on the website for now. | repository |
| 2026-10-10 | The maps of the metric pages also put the projects that no line joins in rows, not in a column: under the columns of the map, or side by side from the left when that takes fewer rows; a single box stays where it was. | metric pages |
| 2026-10-09 | An open pull request is tagged "PR", whose meaning is clear; the value in the data stays `proposed`. Code merged but not released stays "unreleased". | tags, Markdown twins |
| 2026-10-09 | HEAD acoustics ArtemiS SUITE, a reference in psychoacoustics, is named wherever a project compared its results with it, never as "commercial software": SQAT's validation pages name it (and its version) in their source. | `compared_with` |
| 2026-10-09 | Search: a field in the tab bar on desktop and a filter above the tables of the Projects page; on phones (and tablets) a Search button that opens a dialog. | every page, Projects |
| 2026-10-06 – 2026-10-09 | Versions 0.1 (2026-10-06), 0.2 and 0.3 (2026-10-07), 0.4 (2026-10-08), 0.5 (2026-10-09). | `version`, GitHub |
