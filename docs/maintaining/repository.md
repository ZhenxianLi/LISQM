# Repository standards

What the GitHub repository shows besides the website, who changes it, and how.

## Settings on GitHub

These are set in the repository settings, not in files, and only the owner changes them. Propose a change in an
issue or to the owner; do not change them yourself. Current values:

| Setting | Value |
|---|---|
| Repository | `ZhenxianLi/LISQM` |
| Description | "LISQM: List of Implementations of Sound Quality Metrics. A living list of open-source implementations of psychoacoustic and sound quality metrics, tracked by standard edition and refreshed twice a month." |
| Website | https://zhenxianli.github.io/LISQM/ |
| Topics | acoustics, awesome-list, awesome-lists, ecma-418-2, fluctuation-strength, iso-532-1, loudness, nvh, psychoacoustic-metrics, psychoacoustics, roughness, sharpness, signal-processing, sound-quality, tonality |
| Social preview | `assets/social-preview.png`, drawn from `assets/social-preview.svg` with the tagline as subtitle; uploaded by the owner. The build also copies it into the site for link previews. |
| Branches | `main` only; delete any other branch after it is merged (Dependabot's are temporary) |
| Pages | source: GitHub Actions |
| Releases and tags | one GitHub release for each new second number (0.6.0, 0.7.0, …), made by the release workflow; third numbers are only pushed; no releases for versions before 0.6.0 (one old tag, `v0.5.0`) |
| Comments | none on the website; the FAQ message box opens an issue |
| Actions variables | optional, for the Review workflow: `REVIEW_BUDGET_USD`, `VALIDATION_BUDGET_USD` (the upkeep of the validation), and `ANTHROPIC_ORGANIZATION_ID`, `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`, `ANTHROPIC_WORKSPACE_ID` to override the IDs in `review.yml` ([review-issue.md](review-issue.md#automated-review)). No secrets: Claude is reached with Workload Identity Federation. |

When the name, the tagline or the scope changes, the description, the topics and the social preview may need to
follow: list what to change for the owner.

## Files on the repository page

| File | Standard |
|---|---|
| `README.md` | Generated parts sit between `<!-- BEGIN GENERATED: key -->` and `<!-- END GENERATED: key -->` (stats, overview, gaps, coverage, projects): never edit them; the build rewrites them. Everything else is written by hand: the title and tagline, the bright website badge (the main way from GitHub to the site), the introduction, the credit line, the data links and badges, "Why this list exists", the introduction to the overview, the paragraph on groups after the projects table, "How it is maintained", "Using the data", "Contributing", "Citing" and "Licence". When a hand-written part repeats the data (the names of the bold projects, the update frequency, the licences), update it in the same commit as the data. English only. |
| `CHANGELOG.md` | Generated from `data/updates.yaml`; never edit it. |
| `CITATION.cff` | The owner is the only author. `version` equals `version` in `data/site.yaml` (a test checks), `date-released` is the date of that version, `license: CC-BY-4.0`, and `message` ends with the credit line. LISQM has no DOI and does not need one. |
| `LICENSE`, `LICENSE-DATA` | MIT for the code (`scripts/`, `site-src/`, `tests/`); CC BY 4.0 for the data and the text. Versions up to 0.3.0 were MIT as a whole (the README and the About page say so). Change only with the owner. |
| `CONTRIBUTING.md` | Inclusion rules, how to propose, correct and report, writing rules, local checks, the automation and the review process. Keep it in step with `data/SCHEMA.md` and the validation in `scripts/pmi/data.py`. |
| `data/SCHEMA.md` | Every field of the data and what it means. Change it in the same commit as a new or changed field. |
| `CODE_OF_CONDUCT.md`, `SECURITY.md` | Stable; change only with the owner. |
| `EXPLORATORY-SUGGESTIONS-developing-a-metric-function.md` | Exploratory suggestions on what to do when developing a metric function, a draft for discussion; it says so in its name and at its top. Not on the website. Its examples come from the data and name their source; change it only with the owner. |
| `AGENTS.md`, `CLAUDE.md`, `docs/maintaining/` | These standards. Change them in the same commit as a change of practice; record new owner decisions in `owner-decisions.md`. |
| `.github/ISSUE_TEMPLATE/` | Forms for adding a project, a correction, a standard edition, ideas, sound samples and results of commercial software for the validation, and corrections of a run (`validation-correction.yml`, linked from the results pages); `config.yml` keeps blank issues and links to the website and the schema. |
| `.github/pull_request_template.md` | The checklist for pull requests. |
| `requirements.txt` | Python packages for the build. Graphviz is installed by the workflows. |

Labels: `review` (the automated review issue), `new-project`, `correction` and `standards`. The Refresh workflow
creates them when they are missing.

## Versions and releases

- Versions follow semantic versioning, and every pushed update gets one without asking: small fixes and content
  updates raise the third number (`0.5.2` → `0.5.3`), new website features the second (`0.5.x` → `0.6.0`). Version
  1.0 is for the official release, when the owner decides.
- A version is prepared in one commit: `version` in `data/site.yaml`; `version` and `date-released` in
  `CITATION.cff`; an entry "Version 0.Y: <what is new>" at the top of `data/updates.yaml`, short.
- A new third number is only pushed: no tag and no GitHub release.
- A new second number is released. Begin the first line of its commit with "Release X.Y.0" (for example
  "Release 0.6.0: search by edition"), make it the last commit of the push, and push it to `main`. The release
  workflow (`release.yml`) checks that `data/site.yaml` and `CITATION.cff` carry that version and that its tag does
  not exist yet, validates the data, runs the tests and a full build, then creates the tag `vX.Y.0` and the GitHub
  release: its title is "LISQM X.Y.0: …" from the update note, its text the update notes since the previous
  release (`scripts/release.py`), and `lisqm-X.Y.0.json` (the whole list as data) is attached. Afterwards, check
  that the run succeeded and that the release is there.
- Agents never create or push tags or releases by hand; the workflow does. Versions before 0.6.0 get no release
  afterwards, and the tag `v0.5.0` (on the first commit of that version) stays as it is. Whether releases move to a
  monthly rhythm is for the owner to decide.

## Workflows

| Workflow | Runs | Does |
|---|---|---|
| CI (`ci.yml`) | pull requests, and pushes to branches other than `main` | validation, tests and a full build |
| Pages (`pages.yml`) | pushes to `main` that touch `data/`, `scripts/`, `site-src/`, `assets/`, the README or `requirements.txt`; by hand; called by Refresh | builds the site, commits the regenerated files, deploys to GitHub Pages |
| Refresh (`refresh.yml`) | 01:17 UTC on the 1st and the 15th of every month; by hand | commits the metadata refresh, then discovery, standards watch, link check, the review issue, Pages and search engines |
| Review (`review.yml`) | after each successful Refresh; when the owner comments on the open review issue; by hand | Claude works through the review issue; a second job checks its changes, raises the version, tests, commits, reports on the issue, then Pages and search engines. After a Refresh it also starts itself with *validation*, the next row |
| Validation upkeep (`upkeep.yml`) | called by Review, in a run of its own after each successful Refresh; by hand: Review with *validation* | follows the new versions of the projects that the validation runs: moves the runner, computes, compares; Claude is asked only when a run fails or values change by more than 0.1 %; publishes, or gives the version up and opens an issue ([validation.md](validation.md#new-versions)) |
| Search engines (`indexnow.yml`) | after Refresh and Review; by hand | submits the pages in the sitemap to IndexNow |
| Release (`release.yml`) | pushes to `main` whose last commit begins "Release X.Y.Z"; by hand, with the version | checks, tests and a build, then the tag and the GitHub release with the notes and the data file |
| Validation (`validation.yml`) | by hand, with the runners to run ([validation.md](validation.md#running-the-workflow)) | prepares the sound samples, runs each implementation in its own job (in locked containers, MATLAB in MathWorks' actions), checks the outputs in a job that runs no project code, commits `data/validation/results/`; on `main` then Pages |
| Dependabot (`dependabot.yml`) | monthly | proposes newer versions of the actions; merge when CI passes |

The site says the list is renewed "monthly" while Refresh runs twice a month: the owner wants it more active while
the list is young, and will move the schedule to once a month later. Then change only the `cron` line, and the
GitHub description.

The workflows commit as `github-actions[bot]`, except Review, which commits in the owner's name at the owner's request. Refresh and Pages commit only generated files and machine-written
data (`data/snapshot.json`, `data/standards-watch.json`, `data/link-check.json`). Everything that describes a
project, a metric or an edition is changed by a person or an agent working for the owner: in the Review workflow,
that agent is Claude, within the limits of `scripts/review_guard.py`.

## Services outside GitHub

- **Website**: GitHub Pages, https://zhenxianli.github.io/LISQM/.
- **Analytics**: Cloudflare Web Analytics; the token is `cloudflare_analytics_token` in `data/site.yaml` (it is
  public in every page). Visits by bots are kept in the counts, because the owner wants to see visits by AI agents.
- **Search engines**: the Google verification tag is under `verification` in `data/site.yaml`; IndexNow (Bing,
  Yandex and others) uses `indexnow_key`, whose key file the build publishes. After a large change, run the Search
  engines workflow by hand.
