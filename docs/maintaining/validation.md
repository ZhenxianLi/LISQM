# LISQM's own runs (validation)

The independent validation of version 0.7: LISQM runs every listed implementation of a metric on the same sound
samples, with the same settings, and publishes the numbers side by side, apart from what the projects report. How
the runs are made, and how the code of others is kept apart, is in [validation/README.md](../../validation/README.md);
the fields of `data/validation/` are in [data/SCHEMA.md](../../data/SCHEMA.md#validation-lisqms-own-runs). Until
the owner releases 0.7, the results are a preview (`status: preview` in `data/validation/settings.yaml`), and the
pages say so.

## Who does what

| Part | Done by |
|---|---|
| The shared set of samples (`samples.yaml`), the settings, which metrics are run | the owner; agents propose |
| A runner: `runner.yaml`, its adapter, its locked environment | an agent or a person, from the project's documentation; checked by a person before its first results are published |
| Running the code | the Validation workflow, or `validation/run.py run` as *Reproduce a run* in validation/README.md describes (the Python runners in locked containers or, without Docker, in local virtual environments; the Julia runners in locked containers; the MATLAB runners in GNU Octave or MATLAB); never the collect job, never Refresh or Review |
| Checking the outputs and writing `data/validation/results/` | `collect`, which runs no project code |
| Comparing and showing the numbers | the build (`scripts/pmi/validation.py`) |

## How a comparison is summed up

`summed()` in `scripts/pmi/validation.py` sums up every comparison over its samples; `site-src/validation.js` does
the same for the charts, so a change to one is made in both.

- **Typical**: the median of the differences, taken with their signs.
- **Largest**: a difference from 1 % between values too close in the unit to be marked is left out, unless there is
  no other: 0 and 0.0005 sone are 200 % apart. Sizes are compared rounded to 9 decimals, so that the noise of binary
  fractions does not choose. Of several samples with the largest size, the one whose values lie farthest apart in
  the unit is named, else the first in the order of the page's samples; `ties` counts them (the pages write "and 44
  more samples"), and `both` says that they lie on both sides (the pages write "±").
- **Counts**: `n` is the number of samples compared, which can be smaller than the number of samples on the page: a
  sample with one value has no median, and an implementation has no value where it raised an error or found no tone.
- **Quantities in dB** (`level: true` in `settings.yaml`) are compared by their difference in dB, marked from 0.1 dB
  and strongly from 1 dB (`DB_MARKS`). LISQM chose these two steps, like 1 % and 5 %, to make the pages readable; they
  are not tolerances. The rules for small values do not apply to them, since 0 dB is a value like any other. Their
  values and differences are written with two decimals.
- **No tone, no onset** (`none` in `settings.yaml`) is a result without a number: it is counted (*In how many samples a
  tone is found*, and for two implementations the samples in which only one finds a tone), and enters no median, no
  spread and no difference.
- **Calculated values** (`kind: calculated` in `published.yaml`): for a tone in white noise the result follows from the
  level of the tone, that of the noise and the bandwidths of the method. The noise of a sample is one random noise of
  5 s, whose level in a critical band lies about 0.15 dB above or below the calculated one.
- **Values** are written with four significant digits by `fmt_value()` in `scripts/pmi/describe.py` and by
  `fmtValue()` in the script. Both round in decimal, from the number to 10 significant digits, a final 5 to the even
  digit (11.555 is 11.56, 11.585 is 11.58). Ratios have three significant digits (`fmt_ratio()`). A test
  compares the two.

## Running the workflow

Actions → Validation → Run workflow, with the ids of the runners to run (empty: all). It prepares the inputs, runs
each runner in its own job, collects the outputs, commits `data/validation/results/` and `inputs.json` to the branch
it ran on, and on `main` publishes the site. A runner that fails, or whose output `collect` refuses, leaves its
previous results in place; the run's summary lists it, and the results of the others are committed and published. A
refused output fails the collect job at its end: the log of its step *Check and collect the results* says why.

Before results are published for the first time, or when they change by more than about 0.1 %:

1. Read the diff of the results commit: the versions, the environment, the errors, the values that changed.
2. Look at the results page of the metric and edition (`validation/<id>.html`): a value far from the others is checked
   against the project's documentation first. It is often the adapter (a wrong argument, a quantity of another
   method) rather than the project; fix the adapter, run again, and say in `notes` what the project needs.
3. A difference that remains is the finding. Tell the project when it looks like a bug, with the input, the
   values and how to repeat the run; LISQM states the numbers and does not judge.

## Keeping runners up to date

- `python validation/run.py status` names each runner behind its project's latest release (from
  `data/snapshot.json`), and each runner whose results are of another version or of other inputs. Its report has
  the format of the review issue.
- A new release: read the release notes, change `version` and the source in `runner.yaml` (for a package also
  `direct`), run `python validation/run.py lock <id>` (it reads PyPI and runs nothing), check that the adapter still
  calls the same documented functions, and run the workflow for that runner.
- A new implementation of a metric that is run: add a runner (validation/README.md, *Adding or updating a runner*).
- A new metric, or another edition of one: the owner chooses it and its settings in `settings.yaml` (one entry per
  metric and edition), then each runner that has an implementation of it lists it.
- A row that cannot be run, or is not run on purpose: its reason goes under `not_run` in `settings.yaml`, so that
  the Validation page lists no row without one.

## After the release of 0.7 (to turn on with the owner)

- **Monthly runs**: uncomment the `schedule` of `.github/workflows/validation.yml`.
- **Review issue**: Refresh adds a section *Validation* from `python validation/run.py status --report …`, so that
  new releases of run projects reach the Review workflow. The agent may then edit `validation/runners/<id>/`
  (`runner.yaml`, the adapter) and lock the environment, which `scripts/review_guard.py` refuses today; the second
  job of Review, which runs no model, starts the Validation workflow for those runners
  (`gh workflow run validation.yml -f runners="<ids>"`, which needs `actions: write`). The agent never runs a
  project's code itself; the numbers come only from the Validation workflow.
- **Announcements**: the `planned` item of `data/site.yaml` (the Updates page lists the validation under "In the
  future") goes, and an entry of `data/updates.yaml` says what is new. The other texts (README, `CITATION.cff`,
  About, the FAQ, For AI agents, the issue forms) already say that LISQM runs the implementations and keeps the
  numbers apart from what the projects state.
- **Preview**: remove `status: preview` from `data/validation/settings.yaml`; the tag "preview of 0.7", the
  "(preview)" of the run boxes and the `status` of the CSV and JSON files go with it. Whether the results of a
  release are kept frozen at a version, apart from later runs, is for the owner to decide.
