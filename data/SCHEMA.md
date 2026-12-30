# Data model

Everything on the website, in the README tables and in `index.json` is generated from the files in this
directory. Edit these files, never the generated output.

| File | Edited by | Contents |
|---|---|---|
| `site.yaml` | people | Short name (LISQM), what it stands for, subtitle, base URL, maintainer, thresholds, IndexNow key, search engine verification codes, work planned for coming versions (`planned`) |
| `metrics.yaml` | people | Metric families and metrics (one page per metric) |
| `references.yaml` | people | Standard editions, model papers and books that metrics are defined by |
| `projects/<id>.yaml` | people | One file per listed project, including what it implements |
| `updates.yaml` | people | Dated notes shown on the Updates page, in the Atom feed and in `CHANGELOG.md` |
| `ignored.yaml` | people | Candidates that were reviewed and not included, so discovery does not report them again |
| `leads.yaml` | people | Candidates that could not be checked yet (shown on the About page, never as facts) |
| `snapshot.json` | `scripts/refresh.py` | Repository and package metadata fetched from GitHub, PyPI, crates.io and npm |
| `standards-watch.yaml` | people | Standards sources checked by the scheduled refresh (ISO Open Data patterns, Ecma pages) |
| `standards-watch.json` | `scripts/watch_standards.py` | Last seen state of those sources (format described in `scripts/watch_standards.py`) |
| `link-check.json` | `scripts/check_links.py` | External links that failed in the last check, with the date each first failed |
| `index.json` | `scripts/build.py` | The whole index as one JSON document (generated, do not edit) |
| `validation/samples.yaml` | people | The shared set of sound samples of LISQM's own runs ([below](#validation-lisqms-own-runs)) |
| `validation/settings.yaml` | people | What every implementation receives in those runs, which metrics and quantities are run, how values are compared |
| `validation/stopped.yaml` | `validation/upkeep.py publish` | Versions that the validation does not run, with the reason; they are not tried again ([validation.md](../docs/maintaining/validation.md#new-versions)). Absent while there is none |
| `validation/inputs.json` | `validation/run.py collect` | Checksums, durations and levels of the prepared inputs that the results were computed from |
| `validation/results/<runner>.json` | `validation/run.py collect` | The numbers of one runner (one project, one version), its environment and the run it came from |

Identifiers (`id`) are lowercase kebab-case and never change once published, because they are part of page URLs.
Dates are written `YYYY-MM-DD`, `YYYY-MM` or `YYYY`. Text fields marked *markdown* accept inline Markdown:
`[text](url)`, `` `code` ``, `*emphasis*` and `**strong**`.

## `metrics.yaml`

```yaml
families:
  - id: loudness
    name: Loudness
    summary: One or two sentences.            # markdown

metrics:                                      # one page per metric, in display order
  - id: loudness-zwicker
    family: loudness                          # a family id
    name: Zwicker loudness                    # short name used in tables
    title: Zwicker loudness (ISO 532-1, DIN 45631)   # page title
    aka: [ISO 532-1, ISO 532B, DIN 45631]     # other names people search for
    unit: sone, phon
    summary: >-                               # markdown, 2–5 sentences
      What the metric computes and how its editions differ.
    references: [iso-532-1975, din-45631-1991, iso-532-1-2017, iso-cd-532-1]   # chronological
    current: [iso-532-1-2017]                 # the edition(s) an up-to-date implementation should follow
    edition_notes:                            # optional: what each edition changed for this metric (markdown)
      iso-532-1-2017: Stationary and time-varying procedures.
    notes: optional markdown paragraph
    see_also: [loudness-moore-glasberg]       # metric ids
```

## `references.yaml`

A list of documents. A document can be shared by several metrics (ECMA-418-2 defines loudness, tonality,
roughness and fluctuation strength).

```yaml
- id: iso-532-1-2017
  label: ISO 532-1:2017                       # short label used in tables
  kind: standard                              # standard | technical-specification | publicly-available-specification
                                              # | amendment | draft | paper | book | thesis | regulation | method
  body: ISO                                   # ISO, IEC, DIN, Ecma, ANSI/ASA, ICAO, FAA, Nordtest, or "paper"
  title: "Acoustics — Methods for calculating loudness — Part 1: Zwicker method"
  edition: 1st edition                        # optional
  date: 2017-06-15
  status: current                             # current | superseded | withdrawn | in-development | published
  superseded_by: iso-cd-532-1                 # optional reference id
  revision: optional markdown, e.g. "Under revision: ISO/CD 532-1 registered 2024-11-01."
  url: https://www.iso.org/standard/63077.html
  doi: optional
  citation: optional full citation (papers, books, theses)
  note: optional markdown
  checked: 2026-10-06
```

`published` is the status for papers, books and theses. `in-development` is for drafts (CD, DIS, AWI …).

## `projects/<id>.yaml`

```yaml
id: metasona                                  # must equal the file name
name: MetaSona                                # the one name shown everywhere: page, lists, map, files
full_name: optional longer title, shown on the project page (e.g. AMT: Auditory Modeling Toolbox)
repository: https://github.com/huaaudio/metasona   # canonical source location (any host)
homepage: optional URL
docs: optional URL
languages: [C, Python]                        # programming languages a user calls it from, the main one first
                                              # (the home page shows the first)
kind: library                                 # library | research-code | application | plugin | reference-program (below)
                                              # | application | plugin | teaching
# core: C                                     # optional: the language the computation is written in, when it is
                                              # not the first of `languages` (Pure Data objects written in C)
based_on: sqat                                # optional: id of the listed project this one ports
language_note: optional markdown              # how the project is built and called (shown on the Languages page)
standing: newly-released                      # established | developing | newly-released (see below)
standing_note: First released in September 2026.   # required for newly-released: when it was first released;
                                              # optional for established: a sentence shown with its group
rank: 1                                       # optional: place within its group, 1 first (see below)
# super_project: 1                            # maintainer only: a super project, bold and first everywhere (below)
# highlight: widely used                      # required with super_project: the short label shown with it
license: GPL-3.0-only                         # SPDX expression, or "none" (no licence file), "proprietary-free",
                                              # or "unknown" (only when the code cannot be opened)
license_note: optional markdown
packages:                                     # optional
  - registry: pypi                            # pypi | crates | npm | julia | cran | conda-forge | file-exchange | other
    name: metasona
    url: optional URL
install: pip install metasona                 # optional one-liner
maintainers: [Jiahua Zhang]
# contributors: [Name]                        # optional: others who wrote code of their own for the project and
                                              #   also work on another listed project (from the git history; not
                                              #   one-line fixes); with maintainers, they draw "same contributor"
summary: >-                                   # markdown, 1–3 sentences: what it is, who it is for
ai_assistance: disclosed                      # disclosed | not-stated
ai_note: optional markdown (where and how the project discloses AI assistance)
paper:                                        # optional: a publication describing the software itself
  citation: ...
  doi: optional
  url: optional
notes: [optional markdown strings]            # neutral facts worth knowing
caveats: [optional markdown strings]          # known problems a user should check before relying on it
conventions: [optional markdown strings]      # choices that change its numbers for every metric (sample rate,
                                              # calibration, percentiles …); shown under "Before you compare numbers"
                                              # on the project page and on every metric page of the project. An
                                              # item that holds for some metrics only is {text: …, metrics: [ids]}
                                              # and is shown on those metric pages only
cite:                                         # optional: how the project asks to be cited (shown as "How to cite";
  doi: 10.5281/zenodo.0000000                 #   without it the page says to cite the paper, or the repository)
  cff: https://github.com/…/CITATION.cff      # URL of its CITATION.cff file
  text: optional markdown, what the README asks for
maintainer_check: optional markdown           # the list maintainer's own observation, shown as such (sparingly)
# access: restricted                          # only when the repository cannot be opened: the project is listed
# access_note: optional markdown              #   under "status unknown" with access_note and claim (what it is
# claim: markdown                             #   said to implement) instead of implements. `restricted`: it needs a
#                                             #   login; `unavailable`: it could be read before and cannot be opened
#                                             #   now (it returns 404); the claim then says what its code did, the
#                                             #   link check leaves its URLs out, and Refresh reports when it can be
#                                             #   opened again
implements:
  - metric: loudness-zwicker                  # a metric id
    reference: iso-532-1-2017                 # a reference id listed in that metric's references
    functions: [stationary_loudness, time_varying_loudness]
    scope: optional short text, e.g. "stationary and time-varying" (plain text, without Markdown)
    partial: true                             # optional: computes only part of the metric (say what in scope); the
                                              # row is listed with a "partial" tag but not counted as an
                                              # implementation of the metric (coverage, gaps, timeline)
    status: available                         # available | unreleased | proposed
    since: optional version
    link: optional URL (folder, pull request …)
    via: optional project id, when another listed project does the computation (wrappers; a project whose
         rows all have via is listed under Others and not under the metrics)
    validation: standard-data                 # standard-data | reference-code | cross-implementation
                                              # | self-tests | not-stated
    compared_with: [mosqito]                  # optional: what it was compared with, as listed project ids (linked)
                                              # or names ("ArtemiS SUITE (HEAD acoustics)")
    derived_from: [mosqito]                   # optional: the code it was ported or adapted from, as project ids or
                                              # names ("ISO 532-1 Annex A reference program"); default: based_on;
                                              # [] when the row took no code, although the project has based_on
    derived_by_author: true                   # optional: the code it was taken from was written by someone who also
                                              # maintains this project (a contribution, a move or a translation
                                              # within the same team, not a port by someone else)
    uses: [zwickerloudness-jl]                # optional: listed projects the row needs at run time, for example for
                                              # their results, although it computes the metric itself (else: via)
    validation_details: [markdown strings]    # optional: what was checked, against what, tolerance and result
    validation_scope: optional few words      # how far the check goes or how it came out, shown next to the
                                              # evidence tag (at most 60 characters): "calibration signal only",
                                              # "outcome not stated", "in v1.3, test signal 10 is off by 18.14 %"
    conventions: [markdown strings]           # optional: choices of this row that change its numbers
    note: optional markdown (other facts; validation goes in validation_details)
unclassified:                                 # optional: what the project computes but the list does not file under
  - family: fluctuation-strength              #   a model or edition (its sources disagree, or it follows none); shown
    functions: [names]                        #   on the project page under "Not assigned to a listed model", never
    text: markdown                            #   on metric pages or in counts. text says what disagrees and what the
                                              #   code does
manual:                                       # optional fallback when the refresher cannot reach the host
  last_commit: 2026-09-25
  latest_release: {version: 0.2.2, date: 2026-09-25}
  archived: false
sources: [URLs the facts above were taken from]
checked: 2026-10-06                           # last time this entry was compared with its sources
checked_version: 0.2.2                        # the version it was compared with, for a project with releases (quote
                                              # "1.10"). The scan asks for a new check when it is behind (see
                                              # docs/maintaining/review-issue.md); not shown on the website
```

### Standing and group of a project

| Standing | Meaning |
|---|---|
| `established` | Described in a publication, used by others, or written by the authors of the model, with more than a year of history |
| `newly-released` | First released less than about a year ago, and not yet seen to be widely used in the community |
| `developing` | Public for more than a year, but without a publication or documented use by others: research, teaching or personal code |

Three more groups follow from the data rather than from the project file:

- **legacy**: archived, or no commit for `legacy_after_days` (three years, see `site.yaml`). Super projects and
  reference programs (`kind: reference-program`) are never legacy.
- **others**: every implementation row has `via`, so the tool does not compute the metrics itself.
- **status unknown**: the project has `access` (its repository cannot be opened), so it lists a `claim` and no
  implementations; it is not shown under the metrics.

Every project is in exactly one group, decided in this order: status unknown, others, legacy, then its standing.
Every list follows the order of the groups, always established, newly released, developing, legacy, then
others and status unknown, so a project that is new, little used, no longer maintained or unverified is never
the first suggestion. Review the standing of `newly-released` projects once they are a year old: they become
`established` or `developing`.

**Super projects.** `super_project: n` is the maintainer's display setting, at present for SQAT (1), MoSQITo (2)
and sottek-hearing-model (3). It is not published as such: it makes the project's name bold wherever it appears and
puts the project first in its group in every list, in the order of `n`. Its `highlight` is the short label shown with
it in the README, in llms.txt, in `index.json` and on its page: "widely used" for SQAT and MoSQITo, "a very good
implementation" for sottek-hearing-model. A super project must be established, so it heads every list, and it is
never legacy. Only the maintainer sets it. An established project that is not in bold can still say why it matters
in its `standing_note`, shown with its group on its page (the Auditory Modeling Toolbox and the ITA-Toolbox: widely
used toolboxes that also include some psychoacoustic functions). Within a group, other projects with a `rank` come next, in rank order; MetaSona has
rank 1 among the newly released projects.

### Kind of a project

What a project is, for someone who wants to use it. Each project page shows the kind with its meaning, and the
About page lists them all.

| Kind | Meaning |
|---|---|
| `library` (shown as Library/Toolbox) | Functions to call from your own code: a Python package, a MATLAB toolbox, or a C, C++, C#, Rust or Julia library |
| `research-code` | Code published with a study, a thesis or a student project, to run or adapt; not packaged as a library |
| `application` | A program to run, with a graphical or command-line interface; no programming needed |
| `plugin` | Runs inside other software: a plug-in for an audio workstation, or a Pure Data external |
| `reference-program` | Code published with a standard or by the authors of the model, as the reference for it |

### Status of an implementation

| Value | Meaning |
|---|---|
| `available` | In the latest release, or on the default branch of a project that does not make releases |
| `unreleased` | Merged on the default branch but newer than the latest release |
| `proposed` | Open pull request or separate branch, not merged; tagged `PR` on the pages |

### Validation evidence (as stated by the project)

| Value | Meaning |
|---|---|
| `standard-data` | Compared with test signals or values published in the standard or the model paper |
| `reference-code` | Compared with the reference program or the model authors' own code |
| `cross-implementation` | Compared with another implementation, named in `compared_with` where the project says which |
| `self-tests` | Tests exist, but without external reference data |
| `not-stated` | The project does not say how it was validated |

These record what the project itself claims. The list does not run the code for them (its own runs are kept
apart: [below](#validation-lisqms-own-runs)). `compared_with` names what an
implementation was compared with: the tag then reads "compared with MoSQITo" (cross-implementation), "reference
code: SQAT" (reference-code) or adds "also compared with …" to another kind of evidence. `validation_details` are
shown, one bullet each, under *How it was validated* on the project and metric pages. Agreement with another
implementation shows that both compute the same values, not that either follows the standard.

A comparison with related code is not an independent check, and is marked so: with the code the row was ported
from, following `derived_from` (or the project's `based_on`) through further ports of the same metric, it reads
"(its source)"; with a port of the row's own code, "(a port of it)"; with another port of the same code, "(also
ported from …)". When every comparison of a row is of this kind, its evidence tag is grey. In `index.json`, such
rows carry `comparison_relations` (`source`, `port` or `shared:<project id>`).

### The project map

`projects/map.html` draws every relation between projects that the rows record, as a picture made by Graphviz when
the site is built, and lists the same relations in words; the Projects page opens with the same picture, and each
metric page draws the lines of its own rows only. Arrows point from the source to the project that uses it, and a
check points from the project to the one it checked its results against (placed like a source, on the left):

| Line | From the rows |
|---|---|
| ported or adapted from another project | `derived_from` (or the project's `based_on`); a grey box for a published program |
| the author's own code | the same, for the rows that have `derived_by_author`; a pair with rows of both kinds has both lines |
| used at run time | `via` (the source does the computation) and `uses` (the row needs the source) |
| results checked against | `compared_with`, without comparisons with related code and pairs already joined for the same metric |
| same contributor | a name in `maintainers` or `contributors` of both projects; no arrow; not drawn beside a line of the author's own code, which says the same |

A test fails when two projects with a person in common share code and no row of the pair has `derived_by_author`,
so that this is checked on the rows rather than guessed from the names.

## `snapshot.json` (machine-written)

```json
{
  "generated": "2026-10-06T06:00:00Z",
  "projects": {
    "metasona": {
      "fetched": "2026-10-06T06:00:00Z",
      "github": {
        "full_name": "huaaudio/metasona", "stars": 3, "forks": 0, "archived": false,
        "default_branch": "main", "pushed_at": "2026-09-25T15:50:48Z", "last_commit": "2026-09-25",
        "license": "GPL-3.0", "description": "…", "topics": [], "open_issues": 0,
        "latest_release": {"tag": "v0.2.2", "date": "2026-09-25", "url": "…"}
      },
      "packages": {
        "pypi:metasona": {"version": "0.2.2", "date": "2026-09-25", "url": "https://pypi.org/project/metasona/",
                          "prerelease": null}
      },
      "errors": []
    }
  }
}
```

Fields that cannot be fetched are `null`. When a fetch fails, the refresher keeps the previous value and
records the error. The build prefers snapshot values and falls back to `manual` in the project file.
A project counts as **inactive** when its last commit on the default branch is older than
`inactive_after_days` (see `site.yaml`), and **archived** when the host says so.

## `site.yaml`: `planned`

Work announced for a coming version. Each item is shown at the top of the Updates page under "In the future", with
a link to its page; it is not in the Atom feed or `CHANGELOG.md`, which hold what has happened. Remove an item once
its version is released, and write a dated note in `updates.yaml` instead.

```yaml
planned:
  - version: "0.7"                            # the version that brings it
    title: Independent validation of every listed implementation
    text: >-                                  # markdown: one or two sentences
      Every listed implementation will be run on the same sound samples …
    page: validation.html                     # optional: the page that says more
```

## `updates.yaml`

```yaml
- date: 2026-10-06
  title: First public version
  body: |                                     # markdown: paragraphs and "- " bullet lists
    Text.
```

## `ignored.yaml`

```yaml
- url: https://github.com/example/repo
  reason: Implements LUFS only (out of scope).
  checked: 2026-10-06
```

## `leads.yaml`

```yaml
- name: Example toolbox
  url: https://gitlab.example.org/group/toolbox
  languages: [MATLAB]
  claim: What the candidate is said to implement (markdown).
  why: Why it has not been checked yet (markdown).
  checked: 2026-10-06
```

## Validation: LISQM's own runs

LISQM runs the listed implementations itself on a shared set of sound samples, and shows the numbers apart from
what the projects report ([validation/README.md](../validation/README.md) says how). The website reads the five
kinds of files below; `inputs.json` and `results/` are written by `validation/run.py collect` and are not edited
by hand.

### `validation/samples.yaml`

```yaml
classes:                                      # what the sounds are: at most 4 classes, marked apart in the charts
  - id: steady                                # kebab-case
    name: Steady tones and noises
    categories:                               # the samples are listed by category, in this order
      - {id: pure-tones, name: Pure tones}
      - {id: steps, name: Level steps and events, stationary: false}   # optional: not stationary sounds, which
                                              # the stationary methods (quantities with stationary: true) are not
                                              # meant for: compared all the same, and marked
sources:                                      # where the samples come from
  - id: synthetic                             # kebab-case
    kind: synthetic                           # synthetic, standard (a standard's own test signals) or recording
    name: LISQM's synthetic signals
    short: Made by LISQM                      # how a sample's source line names it
    text: markdown                            # who made or recorded them, their licence and calibration
    metrics: [loudness-zwicker]               # optional: run for these entries of settings.yaml only (all when
                                              # not given), as a licence may require
samples:
  - id: sine-1k-40                            # kebab-case, never changes once published
    source: synthetic
    category: pure-tones                      # what it is: a category of one of the classes
    title: Sine, 1 kHz, 40 dB SPL
    note: markdown                            # optional: why it is in the set
    outside: plain text                       # optional: why it lies outside the range of the methods (a tone
                                              # beyond their bands); compared all the same, and marked
    outside_of: [loudness-zwicker, sharpness] # optional: the metrics whose methods this holds for (all when not
                                              # given); the sample is marked in the results of these only
    metrics: [loudness-zwicker]               # optional: as for a source, for this sample alone
    same_as:                                  # optional: a standard's signal or unit it has the parameters of
      - reference: iso-532-1-2017             #   an id of references.yaml
        text: test signal 3 of Annex B.3      #   what, in that reference
        sample: iso-532-1-ts03                #   optional: the standard's own file in the set
        close: true                           #   optional: close to it, not the same
    make: {signal: sine, frequency: 1000, level: 40, duration: 2}   # a synthetic signal: its parameters
  - id: ev-40
    source: vehicle
    category: vehicle-interiors
    title: Electric vehicle, 40 km/h, left ear
    licence: CC-BY-4.0                        # SPDX; needed for a file: it must allow sharing
    credit: Author (year), title, where       # who made it
    file:                                     # a file: either url, or archive with member
      url: https://…                          #   the file itself
      archive: https://…/audio.zip            #   or an archive that holds it,
      archive_sha256: …                       #   with its checksum,
      member: EV/EV40_MIX.wav                 #   and its path in the archive
      page: https://…                         # the page that describes it
      sha256: …                               # the checksum of the file itself
    channel: 1                                # optional: the channel used (1 = first, the left ear)
    calibration:
      pa_per_full_scale: 1.0                  # the sound pressure in Pa of a digital full scale of 1
      source: https://…                       # optional: where the calibration is stated
      note: plain text                        # optional: how it was chosen
    field: diffuse                            # optional: the sound field it is evaluated for (default free)
    skip: [0.1, 0.5]                          # optional: seconds left out of N5 and N50 at the start and the end
```

Synthetic signals (`make.signal`): `silence`; `sine` (`frequency`, `level`); `noise` (`shape` white or pink, `low`,
`high`, `level`, `seed`); `am` (`frequency`, or a noise carrier with `shape`, `low`, `high`, `seed`; `modulation`,
`depth`, `level`); `fm` (`frequency`, `deviation`, `modulation`, `level`); `harmonics` (`fundamental`, `high`,
`level` of each); `mix` (`parts`, each a signal with its own level); `burst` (`frequency`, `length`, `ramp`,
`start`, `level`); `bursts` (`frequency`, `burst`, `gap`, `level`); `step` (`shape`, `low`, `high`, `levels`
[before, after], `seed`); `events` (`shape`, `low`, `high`, `level`, `seed`, `rise_db`, `times`, `rise`, `hold`,
`fall`); `clicks` (`rate`, `width` in samples, `peak` in Pa, `start`). Each has a `duration` in seconds; levels are
RMS levels in dB SPL. They are made by `validation/lisqm_validation/signals.py` and kept as WAV files in
`validation/sounds/` (`validation/run.py sounds`). Files are downloaded from where their authors publish them,
never hosted by LISQM; the test signals of a standard come from the standard's own site, under its licence. Never
add a recording in which a private person can be recognised.

### `validation/published.yaml`

Values that come with some samples, shown apart from the implementations' values and not part of the median.

```yaml
sources:
  - id: iso-532-1-annex-b
    kind: standard                            # standard, definition, calculated (by LISQM, from the parameters of
                                              # one of its own signals) or dataset
    reference: iso-532-1-2017                 # optional: an id of references.yaml
    name: ISO 532-1:2017, Annex B
    url: https://…                            # optional: where the values are published
    text: markdown                            # what the values are and how they were computed
values:
  - sample: iso-532-1-ts03                    # an id of samples.yaml
    metric: loudness-zwicker                  # an entry of settings.yaml (its id) and one of its quantities
    quantity: N
    value: 4.0192
    low: 3.81824                              # optional, with high: the tolerance the source gives
    high: 4.22016
    source: iso-532-1-annex-b
    note: plain text                          # optional
```

### `validation/settings.yaml`

```yaml
status: preview                               # optional: preview while the set of samples is being settled
input: [markdown, …]                          # what every implementation receives (shown on the Validation page)
metrics:                                      # one entry per metric and edition that is run
  - metric: loudness-zwicker                  # an id of metrics.yaml
    id: loudness-zwicker                      # optional: the id of the entry, by default the metric's id; a metric
                                              # that is run in several editions has one entry for each, the others
                                              # with the id <metric>--<reference>
    reference: iso-532-1-2017                 # the edition run; it must be one of the metric's references
    samples:                                  # optional: the samples it is run on, by category of samples.yaml (all
      leave_out: [silence, …]                 # when not given): all but these, or `only` these
      text: markdown                          # why, shown with the settings
    settings: [markdown, …]                   # the settings every implementation is called with
    quantities:                               # the values reported for each sample, in this order
      - id: N5
        name: N5
        unit: sone                            # "" for a number without a unit
        stationary: true                      # optional: computed by a stationary method (see categories above)
        level: true                           # optional: a level or level difference, compared in dB and not in per
                                              # cent; all quantities of an entry, or none
        none: no tone                         # optional: what it means when an implementation returns no value because
                                              # it found nothing (null in the raw output and in the results)
        frequency: TNR_f                      # optional: the name under which the adapters return the frequency (Hz)
                                              # of the tone that the value belongs to
        from:                                 # optional: LISQM computes the quantity from a time series that the
          series: N_t                         # adapters return, the same way for every implementation
          statistic: percentile               # mean, max or percentile
          percentile: 95                      # with percentile: which one (N5 is the 95th percentile)
          skip_edges: true                    # optional: without the skipped edges of the sample (`skip`)
        text: markdown                        # what it is and, when LISQM derives it, how
    differences: [markdown, …]                # optional: sourced facts about how the implementations differ
                                              # (each with a link to the code or text); never a cause LISQM has
                                              # not tested
not_run:                                      # why rows of the list are not run (the Validation page, Not run yet)
  - text: markdown                            # the reason, shown above the rows it applies to
    short: text                               # the reason in a few words, for the overview (no Markdown, no full stop)
    missing: true                             # optional: the rows compute the metric from a sound, so their values are
                                              # missing; without it (and without via) there is nothing to compare
    projects: [id, …]                         # optional: only rows of these projects,
    metrics: [id, …]                          # of these metrics,
    references: [id, …]                       # of these editions,
    via: true                                 # that call another listed implementation (`via` of the row)
comparison: [markdown, …]                     # how the values are compared on the website
```

The id of an entry (the metric's id, or its `id`) is what `runner.yaml`, the results, `published.yaml` and the pages
`validation/<id>.html` use. A quantity without `from` is taken as each implementation returns it; where an
implementation returns both the quantity and the series, the series counts. With `skip_edges`, the seconds of `skip`
become positions in the series like this: the series is taken to cover the whole signal evenly, and of its n values
round(start · n / duration) are left out at the start and round(end · n / duration) at the end (rounded to the
nearest whole number, a half to the even one). The first entry of `not_run` that
matches a row gives its reason; a row with the status available that was not run and that no entry matches is
listed as not run yet, with no reason recorded.

### `validation/results/<runner>.json` (machine-written)

One file per runner, named after its folder in `validation/runners/`:

| Field | Contents |
|---|---|
| `runner`, `project`, `version` | the runner, the project id (`data/projects/<id>.yaml`) and the version run |
| `source` | where the code came from: the package and version, the repository, tag and commit, or the archive and its SHA-256 |
| `environment_kind`, `environment` | `python`, `julia` or `matlab`; the runtime, the platform and the installed packages, as the run reported them |
| `date`, `inputs`, `harness`, `run` | the date of the run, the `set_sha256` of its inputs, the commit of the harness, the workflow run |
| `metrics.<id>` | per entry of `settings.yaml` (by its id): `reference` (the edition, as in the project's row), `calls` (what was called), `values` (per sample, per quantity, six significant digits; null where the implementation found no tone or no onset, and the frequency of a tone under the name that `frequency` gives), `errors` (per sample, the message of a call that failed) |

The build checks that the project and its row for the metric and edition exist, and that every sample and quantity
is in the two files above. Results whose `inputs` differ from `inputs.json` were computed from other inputs: they
are not compared, and `validation/run.py status` reports them.

### `validation/inputs.json` (machine-written)

`set_sha256` (the checksum of the whole set of prepared inputs, with the sound field and skipped edges of the
samples that have them), `fs`, `format`, `made_with` (the versions of NumPy and SciPy that made them), and per
sample its `id`, `sha256`, `duration` (s), `level` (dB SPL, over the whole input), and `field` and `skip` where
they are not the default.

