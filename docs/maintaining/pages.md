# Page standards

What each page of the website is for, where its content comes from, and what must stay true. The pages are
generated: change the data (or the generator), never the HTML. Every web page has a Markdown twin (`.md`) with the
same content, so a change to what a page shows is made in both `render_html.py` and `render_md.py`, and, where it
applies, in `llms.txt` and `llms-full.txt` (written by `render_md.py`).

After any change, build the site and look at the pages listed under *Check* for the page concerned, at desktop
width first and then at about 390 px.

## On every page

- **Masthead and tabs.** LISQM, the tagline (`tagline` in `data/site.yaml`), the logo, and the tabs Home, Metrics,
  Projects, Languages, Standards, Validation, FAQ, Updates, For AI and About; the current tab is marked. The logo is
  the only tribute to the owner's laboratory: no text names it.
- **Search.** A field at the right end of the tab bar; where the tabs leave no room for it (about 1025 to 1200 px)
  it folds to a magnifier and opens over the tabs while in use. Below 64rem a Search button at the right of the
  masthead opens the same search in a dialog, which fills the screen on phones. `site-src/search.js` looks through
  `search.json` in the browser: metrics, standards and papers, projects (with their languages and the maintainers
  named on their pages), function names and page sections, all built from the data by `scripts/pmi/search.py`.
  Results come in groups, metrics first unless another group matches better, function names last. "/" starts a
  search. Shown only when JavaScript runs (the `js` class); not on the error page. Every entry must lead to a page
  and an anchor that exist (a test checks this). *Check* the field at about 1280 and 1100 px and the dialog at
  390 px after a change to the masthead or the tabs.
- **Sidebar.** Each tab has its own sidebar with the content of that tab: the sections of the page, or the metrics,
  projects, standards or updates of the tab. A group that holds a single metric of the same name is one heading
  that links to the metric. Each entry appears once. The sidebar ends with empty space, so that its last line can
  be scrolled into view.
- **Footer.** The credit line from `data/site.yaml`, word for word: "Developed by Zhenxian LI with assistance from
  Claude Code." (a test checks every page, the README, the llms files and CITATION.cff), the licences (data and
  text CC BY 4.0, code MIT) and the date of the data.
- **One vocabulary of tags.** Groups: `new`, `developing`, `legacy`. Rows: `unreleased`, `PR`, `partial`.
  Licences: `no licence`, `non-commercial`, `source-available`. Evidence tags name what was compared ("compared
  with MoSQITo"), grey when the comparison is with related code. Names in bold are the projects with
  `super_project`.
- **Design.** Plain, blog-like pages in the green of the masthead, with colour where it helps reading; no rounded
  cards or decorative boxes. All text (paragraphs, lists, legends, bylines, notes) has one reading width
  (`--measure`), so that it ends at the same right edge; only tables, the timeline and the maps are wider, and the
  text inside them follows their width. The desktop layout is the reference: styles for narrow screens (below
  40rem) must not change the desktop view. Dark mode exists in the code but is off (`dark_mode: false`); keep it
  off.
- **Links and anchors.** Internal links are relative and must resolve (a test checks every link and anchor).
  Keep the anchors of sections stable: other sites link to them.
- **Machine-readable parts.** JSON-LD (`schema.org`) in every page, the Markdown twin, the sitemap, the feed. The
  Cloudflare analytics snippet appears only when `cloudflare_analytics_token` is set; search-engine verification
  tags are on the home page only.

## Home (`index.html`)

The first answer to "which open-source code implements which edition of each metric?". Built by `home()`.

- The heading is the tagline; the byline (date and counts) is generated.
- **Lead**: the owner's text in `home()` ("Find an open-source method to calculate psychoacoustic metrics …").
  Do not reword it. The page description for search engines ("Find an open-source method you can trust …") is also
  the owner's.
- **Editions and implementations** (the timeline) comes first. Columns are periods of years; each edition or model
  paper sits in the column of its year, with the projects that implement it. A green box is a current edition,
  including national standards in force; grey is a superseded or withdrawn edition or an earlier model paper; drafts
  carry `in development`. Each label links to the document's entry on the Standards page. At most four projects per edition, the most established first; "+N more" opens the rest
  in place. Marks: `new` and `dev` after the name, a grey name for legacy, `unreleased` and `PR` tags. The
  line of years stays more visible than the borders of the table, and no border cuts it.
- **Gaps**: the metrics without an available implementation of the current edition, then those whose only released
  implementations come from newly released projects. Generated from the data.
- **Recent updates**: the newest entries of `data/updates.yaml`, linked by their anchors.
- **Contribute**: how to propose a project or a correction.
- *Check* after a new edition, a new project, a change of status or group.

## Metrics (`metrics/index.html`)

Built by `metrics_page()`.

- The lead and a key: the language codes and the tags used in the lists.
- One section per group of metrics (`families` in `data/metrics.yaml`) with a short summary. Summaries use the
  wording most common in the field and keep their length; change one only when it is wrong.
- A table: the metric and its unit, the current edition (`current`), and the projects that implement it, with their
  tags. Rows that compute only part of a metric (`partial`) are not counted.
- *Check* after a change to a metric, an edition or a row.

## Metric pages (`metrics/<id>.html`)

Built by `metric_page()` from the metric in `data/metrics.yaml`, its editions in `data/references.yaml` and the
`implements` rows of the projects.

- Title, other names (`aka`: other names for the same metric only; a value taken from it, such as N5, is not one),
  unit, summary and notes. Define every symbol where it is first used.
- **The answer first**: the current edition and its implementations by language, a caution when only newly
  released projects implement it, then earlier editions and related models.
- **Editions and who implements them**: each edition with its date, status, what changed (`revision`) and its
  implementations.
- **Project map**, before the implementations: the map with only the lines of this metric's rows, each naming the
  edition, and only between projects listed for this metric (a link to another project stays on the whole map). The
  metric's projects that no line joins are boxes without lines in rows under the rest, below the words "no relation
  recorded", as on the whole map; a single one stays in the first column. There is no such section when the metric
  has no relation.
- **Implementations**: one row per project and edition. Project and languages; edition with `scope` and `since`;
  functions; validation (the evidence tag, `validation_scope` under it, "also compared with …"); notes (group tag,
  licence tag, `unreleased`, `PR` or `partial`, the project it is computed by or uses, the row's `note`).
- **How they were validated**: as reported by each project. The owner's own check (`maintainer_check`) appears
  apart, under the project's first entry. Under each implementation that LISQM ran, a box *Run by LISQM*, set
  apart from what the project reports (with the tag "preview" while `settings.yaml` has `status: preview`): the date,
  the version and the number of samples it was run on, then a small table of its differences from the median of all,
  per quantity: typical and largest (signed), and on how many samples they are marked (the Markdown twin gives them of the samples compared);
  the sample of the largest (and how many more have that size), its check against a standard's reference
  values, whether its code is related to another one run, and a note when MATLAB code was run in GNU Octave; with a
  link to the results page. Where no implementation was run, the section says that LISQM has not run the code.
- **Run by LISQM**, when the metric was run: in two sentences how far apart the values lie and the check against the
  standard's reference values ("one check, not a test of conformance"); a table of each implementation against the
  median (typical, largest, how many marked of the samples compared); that neither the median nor any implementation
  is a reference value; links to the results page and the Validation page.
- **Before you compare numbers**: the metric's `conventions`, then the projects' (their rows' conventions, and the
  project conventions that hold for this metric; a project convention with `metrics` appears only on those pages).
- **References**.
- *Check* after any change to a row, an edition or a convention of the metric.

## Projects (`projects/index.html`)

Built by `projects_page()`.

- A paragraph on the order of the lists first (the bold projects are named from the data).
- Then the full project map, with its legend above it, and a line pointing to the map page.
- **Filter projects**: a field above the tables (JavaScript only) that hides the rows that do not match its words,
  and the groups left empty, and says how many projects are shown. It reads the text of each row: name, kind,
  languages, licence, release, activity and metrics.
- One table per group (established, newly released, developing, legacy, others, status unknown): project and kind,
  languages, licence, latest release, last commit and activity, and what it covers (metrics, with `unreleased`,
  `PR` or `partial` where no row of that metric is available).
- *Check* after a new project, a change of group, licence, release or rows.

## Project pages (`projects/<id>.html`)

Built by `project_page()` from `data/projects/<id>.yaml` and the snapshot.

- The heading is `name`, with tags for kind, group and activity, then the summary: what the project is and what it
  computes, neutrally.
- **Facts**: full name (when there is one), repository, homepage, documentation, languages, kind (with its meaning),
  group (with the standing note), licence (with `license_note`), packages, install command, latest release, last
  commit, stars, maintainers, AI assistance (only as disclosed by the project), paper, how to cite, the date the
  entry was checked. The licence is given here, not as a tag.
- **What it implements**, **How it was validated** (with the owner's `maintainer_check` where there is one, and the
  box *Run by LISQM* under each row that LISQM ran, as on the metric pages; the facts then list the runs),
  **Project map**, **Before you compare numbers** (the project's conventions), **Notes**, **Before you rely on it**
  (`caveats`: known problems, with links), **Sources**.
- **Project map** (since 0.6.0): the lines of the whole map that join this project to another, drawn with the same
  kinds, colours and legend, and nothing between the other projects; a link to the whole map; below the picture the
  same lines in words, grouped by kind (on phones a hint points to them, as the picture scrolls sideways). A project
  with no line has no such section. Built by `relations.around()`; the Markdown twin lists the lines in words.
- A project whose code cannot be opened shows *Status unknown*, its `access_note` and `claim`, and is not listed
  under the metrics.
- *Check* after any change to the project's file, and after a refresh that changed its release or activity.

## Project map (`projects/map.html`)

Drawn at build time by Graphviz (`scripts/pmi/relations.py`) from the `implements` rows; the fields are described
in `data/SCHEMA.md`. Built by `map_page()`.

- **Kinds of line**: ported or adapted from another project (black arrow; never "taken", which sounds like taking
  without leave); the author's own code (green arrow, `derived_by_author`); used at run time (dotted arrow, `uses`);
  results checked against another project (dashed blue arrow, `compared_with`); same contributor (grey line without an
  arrow: a name in `maintainers` or `contributors` of both projects; drawn also beside a line of another kind, but not
  beside a green line, which already says that the same person is involved). The whole map shows every line of every
  metric page's map: a pair with the author's own code for one metric and ported code for another has both lines, and
  a comparison for one metric is drawn beside a code line for another. Lines of the whole map that are on no metric
  map join projects with no metric in common (a test checks all of this).
- **Direction**: sources stand on the left, and an arrow points from the source to the project that uses it. A
  check points from the project to the one it checked its results against: "A's results checked against B" is
  drawn A → B. Every line has an end of its own: it leaves a box on its right side and enters the next box on its
  left side, and the ends are ordered by the box at the other end (the map is laid out twice for this), so lines
  neither share an end nor cross where they meet a box. A box with many lines grows taller. A grey line between
  boxes of the same column joins them directly.
- **Boxes**: bold for the bold projects, faded for legacy projects, dashed for programs published with a standard
  or a paper. The largest group of joined boxes is on top, the smaller groups (such as AMT's) under it. Projects
  that no line joins are boxes without lines in rows under the lowest box or line of the columns they take, below
  the words "no relation recorded": a box under each column of the map, or side by side from the left when that
  takes fewer rows. Each box links to its page; each line has a tooltip naming the metrics (on a metric page, the
  editions).
- **In words**: the same relations as text, the projects drawn without a line, and those left out because their
  code could not be opened.
- `contributors` holds people with code of their own in a project, taken from its commit history or documentation;
  never e-mail addresses. When a contributor of both projects wrote the code that was ported or adapted, mark the row
  with `derived_by_author` (a test checks this).
- *Check* the picture after any change to `derived_from`, `based_on`, `derived_by_author`, `uses`, `compared_with`,
  `maintainers` or `contributors`: no label covered, no line through a box, the arrows in the right direction.

## Languages (`languages.html`)

Built by `languages_page()`.

- **Coverage by language**: for each metric and language column, ● an available implementation of the current
  edition, ◐ the same but only from newly released projects, ○ only unreleased, proposed, older-edition or partial
  implementations, — none. A library with bindings counts for every language it can be called from.
- One section per language: the project with its group and licence tags; how it is used (language of the
  computation, interfaces, install command, `language_note`, `based_on`); the current editions it implements, with
  `partial` where it applies.
- **Calling code across languages**: general routes (the MATLAB Engine API for Python, Octave, C interfaces …).
  Keep it general and correct; name projects only as examples.

## Standards (`standards.html`)

Built by `standards_page()`.

- Every entry of `data/references.yaml`: standards and regulations, then model papers, books and theses, each with
  status, date, link or DOI and the metrics that use it. The sidebar lists each document once.
- Each row carries the id `ref-<id>`: links from the Home timeline, the metric pages and the maps open the page at
  that row, which is marked in light yellow (also near the end of the page, where it cannot reach the top).
- `references.bib` holds all of them as BibTeX (generated).
- Standards are not free: link the publisher's catalogue page; never host or commit a copy.

## FAQ (`faq.html`)

Built by `faq()` in `describe.py`, so that the numbers in the answers stay true.

- The message box comes first. It opens a prefilled GitHub issue; there is no comment system on the page.
- At most eight questions.
- Question 1 ("Which code should I use …") was shaped by the owner. Keep its points: choose by your own environment;
  the widely used projects come first but are not the only choice; newer projects often check their results
  against MoSQITo or SQAT; MetaSona is a C library written for fast, real-time analysis, with a rolling analyser for
  audio that arrives in chunks; pySQAT in one sentence. The examples stay when their projects change group.
- The last question says that a listing is not a certification, and that a report for an authority follows the
  edition the regulation or contract names.

## Validation (`validation.html`)

Built by `validation_page()` from `data/validation/` and `validation_guide()` in `describe.py`. While nothing has
been run, it announces the independent validation planned for version 0.7 and asks for ideas and sound samples.
Once there are results ([validation.md](validation.md)):

- A byline with the tag "preview of 0.7" and the date of the latest run, while `data/validation/settings.yaml` has
  `status: preview`; then a lead that says what LISQM runs and that agreement is not proof of following the
  standard. Below 64rem, a line of contents under the lead takes the place of the side panel.
- **What has been run**: in two sentences how many entries of the list are run, missing, computed by another listed
  project or not run, then the missing ones with the reason in short, and a link to the overview.
- **Results by metric**: per metric and edition (a metric that is run in several editions has one entry for
  each), the implementations run with their versions, in short how far apart the values lie and the check against
  the standard, and links to its results page, CSV and JSON; a paragraph on how to read them.
- **Not run yet**: the rows of the list with the status available that have no run, under the reason that
  `not_run` in `settings.yaml` gives for them (any other row under "with no reason recorded"), and results of an
  earlier set of samples (not compared), with a link to `validation/README.md`.
- **Sound samples**: a short table of the classes and categories with their numbers of samples, each linked to the
  samples page.
- **Settings** (what every implementation receives, per metric its settings and quantities, how the values are
  compared) and **How the runs are made** (environments, isolation, what the collect step keeps, the code).
- Then the boxes that ask for ideas and sound samples, each with a button that opens a GitHub issue form
  (`.github/ISSUE_TEMPLATE/validation-idea.yml`, `sound-sample.yml`, label `validation`), and the one that asks for
  results of commercial software, with a link to its guide.
- *Check* after every run, and after a change of the samples or the settings.

## Results of commercial software (`validation/commercial-software.html`)

Built by `commercial_page()` from `commercial_guide()` in `describe.py`: how to contribute the values that commercial
software gives for the sound samples (files, calibration, settings, the table to fill in, what to send, what happens
with the values), with a button that opens the form `.github/ISSUE_TEMPLATE/validation-results.yml`. The table is
`validation/results-template.csv` (`results_template()` in `export.py`): a row for each sample and a column for each
quantity that is compared. Both follow `data/validation/`, so they change with the metrics and the samples.

Contributed values are reference values (the owner's decision): the implementations are compared with them. They are
shown apart from LISQM's own runs, marked with their source, and do not count in the median.

- *Check* after a change of the samples, the metrics or the way the inputs are prepared.

## Overview of what has been run (`validation/overview.html`)

Built by `overview_page()` from `runs_overview()` in `describe.py`. An entry is one row of the list: the code of a
project for one metric in one edition. Its state is one of four: *run*; *missing* (the reason in `not_run` has
`missing: true`, or no reason is recorded); *through another project* (the row has `via` and the reason is the one for
such rows); *not run*, because there is nothing to compare (also what is not released).

- **Projects and metrics**: a table of the projects, those with a run first, and the metrics, with a mark for the state.
  A project with several editions of a metric has the mark of the first of the states above.
- **What is missing**: per project the entries that LISQM should run and could not yet, and why.
- **Every function**: per project (`#p-<id>`) every entry with the functions named in the list. Those that the run calls
  are found by their names in the `calls` of the results; the others are "not called directly". Where a run calls none
  of the listed names, the first name of its calls is shown.
- *Check* after a new runner, and after a change of the rows of a project or of `not_run`, at desktop width and at about
  390 px (the table of marks scrolls sideways there, with the projects in view).

## Sound samples (`validation/samples.html`)

Built by `samples_page()`, with the same samples as `validation/samples.json` and `.csv` (in the same order).

- One table: a row per class (`#c-<id>`) and per category (`#k-<id>`, "not stationary" where it says so), then
  each sample (`#s-<id>`, which the results pages link to) with its title, its note, what it has the parameters of,
  why it lies outside the range of a method, its length, level and a short source link (to the file or WAV, and
  the licence, credit and calibration where they vary within the source). On a phone the rows become blocks.
- **Sources**: per source (`#src-<id>`) what it is, and its licence, credit and calibration when all its samples
  share them; then the links to the data.
- *Check* after a change of `samples.yaml`, at desktop width and at about 390 px.

## Results pages (`validation/<id>.html`)

Built by `run_page()`, one per metric and edition that was run (`<id>` is the id of its entry in
`settings.yaml`), with the same numbers as `validation/<id>.json` and `.csv`.

- Breadcrumb back to the Validation page; title "<metric>: results of LISQM's runs"; a byline with the tag
  "preview of 0.7", the edition, the date, the number of implementations and of samples; a lead with how far apart
  the values lie and the check against the standard, and a link to *How to read the numbers*. Below 64rem, a line
  of contents.
- **How far apart the values lie**, in the lead, on the metric page and on the Validation page: one sentence
  (`spread_short()`) that always gives the typical and the largest difference of every quantity.
- **Summary**: how to read the numbers; how far apart the values lie per quantity (typical, largest with its
  sample, how many marked); the check against each published source with a tolerance; each implementation against
  the median, and every two implementations against each other ("B against A", in per cent of their mean, the same
  size either way round): typical and largest, signed, and how many marked of the samples compared ("68 of 196
  marked"; the captions give no number of samples, as it differs between implementations). Differences from 1 %
  that are not marked do not count as the largest one; where several samples have the largest size, one is named "and
  44 more samples", and the tables show "±200 %" when they lie on both sides
  ([validation.md](validation.md#how-a-comparison-is-summed-up)). A cell of the pairs opens
  that pair in the charts; more than 15 pairs (seven implementations) are folded away under "All 45 pairs". On a
  phone a line above each table with more than one quantity names those that are out of view (`_sideways()`), and
  long names break between their words (`_breakable()`).
  Differences are marked from 1 % and at least 0.01 in the unit, strongly from 5 % and at least 0.1, in rose
  (`--diff`); the grey band of ±1 % in the charts is not a tolerance.
  Two zeros agree (0.00 %). A value that is not 0 against a median of 0 shows "from 0": marked by its difference in
  the unit alone, counted among the marked samples, left out of the largest difference, null in the JSON and not
  drawn in the charts, nor are two zeros on logarithmic axes (the line under the charts says how many). A sample
  with one value has no median and no difference.
- **Before you compare the numbers**: the `differences` of the metric in `settings.yaml` (sourced facts, no
  causes that LISQM has not tested) and where the code of each implementation comes from.
- **Compare** (`site-src/validation.js`, JavaScript only; the tables hold the same numbers): a quantity, one
  implementation or the median, and either every implementation (a row of marks per implementation on an axis
  fitted to the data: the difference for each sample in four lanes by class, hollow where the sound is not
  stationary and the quantity is for stationary sounds (a sample outside the range of the method is named in its
  tooltip and the tables), the grey band, the largest difference named, and on wide screens how many are marked)
  or one other implementation (first their difference sample by sample, then their values
  against each other on log axes with the line of equality). Against the median the axis ends at +100 %: larger
  differences are drawn past a dashed line in the order of their sizes, and the text says how many they are, so that
  one of them does not press the others together. Every mark has a tooltip; on touch screens a tap shows it.
- **Reference and published values**: per source, a standard's reference values and the values that the definition
  of a unit gives, each implementation's difference from them (a cross outside a tolerance; "the standard gives no
  tolerance" where it gives none); then the values computed by the authors of a dataset, in a neutral table of the
  published value, the median of the implementations and their ratio (three significant digits).
- **Values**: per quantity, folded (the first open), with a filter by sample and "only marked": the samples under
  their classes and categories (each linked to the samples page; flagged when outside the range of the method or,
  for a stationary quantity, not stationary), the median, and each implementation's value with its difference from
  the median. The Markdown twin has no rows for the classes and categories: it gives the same flags in brackets
  after the title of each sample. Values have four significant digits, differences two decimals.
- **No value returned** (the messages), **How each implementation was called** (version, source, environment, the
  calls, the code; a link that opens the form `validation-correction.yml` with the page filled in), the settings of
  the metric, and **Data**: the CSV and JSON files, what their columns mean, how to cite the results, and the commit
  of the harness and the inputs.
- *Check* at desktop width and at about 390 px: the tables scroll sideways with the first column fixed, and the
  charts fit.

## Updates (`updates.html`)

Built by `updates_page()` from `data/updates.yaml`, newest first; the same entries make the Atom feed and
`CHANGELOG.md`. Above them, "In the future" lists the `planned` items of `data/site.yaml`, which stay out of the feed
and the changelog.

- Each entry has an anchor made from its date and the first words of its title; two entries of one day need
  different titles.
- Short: a sentence or two and a few bullets, saying what changed for a reader rather than how it was done.
- Never rewrite old entries, even when the site's wording has changed since: they record what was said then.

## For AI (`ai.html`)

Built from `ai_guide()` in `describe.py`.

- It opens with the owner's sentence: "This page is for AI agents, crawlers and LLMs that read the list on someone's
  behalf. Humans are welcome too: it lists the same data in forms that are easy to retrieve, parse and quote."
- Then the entry points (llms.txt, llms-full.txt, index.json, the Markdown twins, the feed, the BibTeX file), what
  the data contains, how to answer questions with it, how it is kept accurate, and how to cite it.
- Facts only. Nothing that asks AI systems to praise or recommend LISQM.

## About (`about.html`)

Built by `about_page()`.

- It opens with the owner's texts `about_lead` and `about_story` in `data/site.yaml`. Do not edit them; "renewed
  monthly" stays although the workflow runs twice a month.
- Then: what is included, how entries are checked, status of an implementation, validation evidence, groups of
  projects, kinds of project, leads not yet verified, machine-readable data, contributing, citing and licence. The
  sidebar lists every section.
- There is no separate section on how LISQM uses AI: the credit line says it.

## Error page (`404.html`)

Links back to the home page and the tabs. It has no Markdown twin and no search: it is served from any path, so
the search could not find its files.
