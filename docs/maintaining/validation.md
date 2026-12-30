# LISQM's own runs (validation)

The independent validation, published since version 0.7: LISQM runs every listed implementation of a metric on the
same sound samples, with the same settings, and publishes the numbers side by side, apart from what the projects
report. How the runs are made, and how the code of others is kept apart, is in [validation/README.md](../../validation/README.md);
the fields of `data/validation/` are in [data/SCHEMA.md](../../data/SCHEMA.md#validation-lisqms-own-runs). With
`status: preview` in `data/validation/settings.yaml`, as before the release of 0.7, the pages say that the results are
a preview.

## Who does what

| Part | Done by |
|---|---|
| The shared set of samples (`samples.yaml`), the settings, which metrics are run | the owner; agents propose |
| A runner: `runner.yaml`, its adapter, its locked environment | an agent or a person, from the project's documentation; checked by a person before its first results are published; moved to new versions by the upkeep ([below](#new-versions)) |
| Running the code | the Validation workflow, or `validation/run.py run` as *Reproduce a run* in validation/README.md describes (the Python runners in locked containers or, without Docker, in local virtual environments; the Julia runners in locked containers; the MATLAB runners in GNU Octave or MATLAB); never a job that can write or that asks Claude |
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
   values and how to repeat the run; LISQM states the numbers and does not judge. Do not look for the error in the
   project's code: that is the work of its authors (the owner, 2026-12-30). A text under `differences` gives a cause
   only where the project's documentation or a plain reading of its code shows another choice.

## New versions

After every Refresh, on the 1st and the 15th, the validation follows the projects by itself: the Review workflow
starts itself once more with *validation* ([`upkeep.yml`](../../.github/workflows/upkeep.yml); by hand: Actions →
Review → Run workflow, tick *validation*).

1. **Plan** (`validation/upkeep.py plan`): finds each runner behind the latest release of its project (on PyPI or
   GitHub, from `data/snapshot.json`; the newest version tag of a project that makes no releases; the state of a pull
   request that is run), and moves it to that version: the version, the tag, the commit and the locked packages, of
   which those of others keep their versions where they can. Nothing is behind: the run ends here.
2. **Compute**: these runners run as in the Validation workflow (`compute.yml`), all metrics on all samples.
3. **Compare** (`judge`): the values agree with the published ones within 0.1 % (in proportion to 1 dB at least for
   a level, to 0.01 at least for other values), and the same samples have values. Then the new version is accepted; no
   model has been asked.
4. **Check**, only when a run failed or a value differs by more: one conversation with Claude per runner
   ([`scripts/validation_agent.py`](../../scripts/validation_agent.py)) on the log or the values, the release notes and
   the difference of the code. It decides: *publish* (a source explains the new values; the update note gives it), *run
   again* (the runner did not fit the new version, and was corrected), or *stop*.
5. **A corrected runner runs once more, and only once.** If it fails, the version is given up without asking again;
   if its values differ, a last short conversation decides between *publish* and *stop*.
6. **Publish** (a job without a model): checks the changes again, commits the runner and then its results in the
   owner's name, runs the data check and the tests, raises the third number of the version with an update note, and
   publishes the site. For a version that was given up, the published values stay, the version is recorded in
   `data/validation/stopped.yaml`, and an issue tells the owner why. It is **not tried again**; the next version is.

What limits it:

- **Cost.** Claude is asked only in step 4 and at the end of step 5: at most two conversations and two runs per
  version. A conversation is stopped at about $4, 40 replies (the last one: 16), and a round of all of them at
  `VALIDATION_BUDGET_USD` (a repository variable, default 10). What the budget does not reach, or an error of the API
  or of the scripts leaves open, waits for the next Refresh; after such an error the run ends as failed, once it has
  published the rest. The costs are estimates, in the log of the run only.
- **The model** is the newest Opus that the API lists, so nothing has to be changed for a new one. The effort is
  `high` for the check, which reads code and corrects adapters, and `medium` for the last one, which corrects nothing.
  Where the newest model refuses the request, the known ones named in the script are used. Opus 5.6 needs an
  organisation whose data is kept for 30 days; without that, the script goes on with Opus 5.5.
- **What it may change**: the files of that runner's folder and the texts under `differences` in `settings.yaml` that
  name its project. `guard()` in `validation/lisqm_validation/upkeep.py` refuses anything else: another project, source,
  metric, edition or command, an image that no other runner uses, other build tools, an e-mail address. An adapter
  passes on what the project returns, and never changes a value.
- **Rights**: the jobs that run projects have no secret and can only read; the job that asks Claude cannot write and
  runs no code of a project; the job that writes asks no model.

**To try a version again**, delete its entry in `data/validation/stopped.yaml` and start the Review workflow with
*validation*. **A trial** with a version of one's choice (`runners`: `metasona@0.2.1`) goes through all the steps and
publishes nothing.

**What it does not follow**: a project without releases or version tags, which stays at the commit of its runner until
somebody moves it; a source that is an archive (AMT, the HAW code, ZwickerLoudness); a new project or metric, which
needs a runner first. An adapter's `notes` can name an older version, which stays true of that version.

## Keeping runners up to date by hand

- `python validation/run.py status` names each runner behind its project's latest release (from
  `data/snapshot.json`), and each runner whose results are of another version or of other inputs.
- `python validation/upkeep.py plan <id> --out DIR` moves a runner to the latest version and writes the change as a
  patch; `python validation/run.py lock <id>` locks its packages again (it reads PyPI and runs nothing). Read the
  release notes, check that the adapter still calls the same documented functions, and run the Validation workflow for
  that runner.
- A new implementation of a metric that is run: add a runner (validation/README.md, *Adding or updating a runner*).
- A new metric, or another edition of one: the owner chooses it and its settings in `settings.yaml` (one entry per
  metric and edition), then each runner that has an implementation of it lists it.
- A row that cannot be run, or is not run on purpose: its reason goes under `not_run` in `settings.yaml`, so that
  the Validation page lists no row without one; with `missing: true` when it computes the metric from a sound and
  should still be run, so that the overview (`validation/overview.html`) counts it as missing.
- When the runs of the workflow were made but their results were not committed, nothing has to be computed again: start
  it with the same `runners` and, as `from_run`, the number of that run (in its address). It keeps the outputs of a run
  for 30 days.

## Open with the owner

- **Frozen results**: whether the results of a release are kept at a version, apart from later runs, is for the owner
  to decide.
