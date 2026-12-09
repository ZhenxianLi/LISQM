# LISQM's own runs of the implementations

The rest of LISQM records what each project states about its code. This folder is where LISQM runs the code
itself: every listed implementation of a metric on the same sound samples, with the same settings, so that their
numbers can be set side by side. The results are shown on the website apart from what the projects report:
under *Results by metric* on the Validation page, on one results page per metric (`validation/<metric>.html`,
with the values as JSON and CSV), and in a box under each implementation that was run on the metric and project
pages.

Agreement between implementations shows that they compute the same numbers, not that any of them follows the
standard. Where a sample comes with a published value (the reference values of a standard for its own test
signals, the value a unit's definition gives, or a value computed by a dataset's authors), the results pages show
each implementation's difference from it, apart from the comparison between implementations.

LISQM's own signals are kept in `validation/sounds/` (CC0). Every other file is downloaded at every run from where
its authors publish it, at a fixed version, and checked against its SHA-256: LISQM does not host it. The test
signals of ISO 532-1 Annex B come from ISO's site (standards.iso.org), under ISO's licence for electronic inserts,
which allows their use in their original form for the purposes of the standard.

## What is where

| Path | What it holds |
|---|---|
| `data/validation/samples.yaml` | The shared set of sound samples: synthetic signals (made from their parameters), a standard's own test signals and recordings (downloaded and checked against their SHA-256), with licence, credit and calibration. |
| `validation/sounds/` | LISQM's synthetic signals as 32-bit float WAV files (Pa, 48 kHz), written by `run.py sounds` and kept in git, CC0. |
| `data/validation/published.yaml` | Values published with some samples (a standard's reference values, the definitions of units, a dataset's own values), each with its source. |
| `data/validation/settings.yaml` | What every implementation receives, which metrics are run against which edition, the quantities reported, and how LISQM derives them. |
| `data/validation/inputs.json` | Written by `collect`: the checksum of the whole set of prepared inputs, and of each one, with its duration and level. |
| `data/validation/results/<runner>.json` | Written by `collect`: the numbers of one runner, the version run, its environment and the run it came from. |
| `validation/run.py` | The command line of the harness (below). |
| `validation/lisqm_validation/` | The harness: `signals.py` makes the synthetic signals, `prepare.py` the inputs, `runners.py` the environments and the runs, `collect.py` checks the outputs and writes the results, `status.py` reports runners behind their project's latest release. It never imports a project's code. |
| `validation/runners/<id>/` | One folder per runner: `runner.yaml`, the locked environment (`requirements.txt`) and the adapter (`run.py`, or `lisqm_run.m` for MATLAB) that calls the project. |
| `.github/workflows/validation.yml` | The Validation workflow, which makes the published runs. |

The fields of the files in `data/validation/` are described in [data/SCHEMA.md](../data/SCHEMA.md#validation-lisqms-own-runs).

## How a run is made

1. **Prepare** (`prepare.py`, no project code): each sample becomes the same input for every implementation:
   sound pressure in pascals (the sample's calibration applied), one channel (the one named for a binaural
   recording), 48 kHz (other rates resampled once with SciPy's `resample_poly`), as a 32-bit float WAV file, listed
   in `manifest.json` with its SHA-256, the sound field it is evaluated for (free unless the sample names a diffuse
   field) and the seconds left out of its percentiles. LISQM's own signals are read from `validation/sounds/`, so
   the same files are used everywhere; `prepare` stops if they are no longer what their parameters make. The
   checksum of the whole set (`set_sha256`) names it.
2. **Run** (`runners.py`): each runner's adapter reads the inputs, calls the project as `runner.yaml` lists, and
   writes the raw values as JSON (below). It runs in the runner's own environment, with a clean set of
   environment variables.
3. **Collect** (`collect.py`, no project code): the raw output is read as JSON and only what the settings ask for is
   kept: known metrics, samples and quantities, finite numbers, short plain texts for errors and versions. LISQM
   derives the statistics it computes the same way for all (N5, N50 and Nmax from the loudness-time series,
   leaving out the skipped edges of a sample from the percentiles) and rounds to six significant digits. The result is written to `data/validation/results/<runner>.json`, and
   `data/validation/inputs.json` records the inputs it was computed from.
4. **Compare** (`scripts/pmi/validation.py`, when the site is built): for each sample, the values of all
   implementations, their median and each value's difference from it; for each pair of implementations, the
   largest difference over the samples (in per cent of the first one's value). Results computed from other inputs
   than the current ones are not compared. Code that was ported from another implementation that was run is
   marked, as their agreement is not an independent check.

## Running the code of others safely

The projects' code is untrusted, and it runs only as described here.

- **Python runners**: the environment is locked with `python validation/run.py lock <id>`, which resolves the
  runner's direct requirements (`direct` in `runner.yaml`) to exact versions and writes `requirements.txt` with the
  SHA-256 of every wheel of each release on PyPI; nothing is installed and no package code runs. The environment is
  then installed with `pip --require-hashes --only-binary=:all:` (wheels only, so no build script runs).
- **Containers** (`--container`, as in the workflow): the packages are installed in a container of the runner's
  image, pinned by digest (`environment.image`). A project that is not published as a package is built from its
  source at the pinned commit in a container of its build image (`environment.build`), with its build tools taken
  from archives checked against their SHA-256; the build fetches the locked dependencies of the project. The adapter then runs in a
  container with **no network**, a read-only file system, no capabilities, no new privileges, as an unprivileged
  user, with the inputs and the runner's folder read-only and an empty folder for its output.
- **MATLAB runners** run in MATLAB on the job's machine in the workflow (MathWorks' `setup-matlab` and
  `run-command` actions, free for public repositories), as MATLAB cannot run in a container there. The project's
  source is fetched at the pinned commit. Locally the same adapter runs in GNU Octave
  (`--interpreter octave`), for checks only.
- **The workflow** gives a run job no secret and a token that can only read the repository, and does not keep it
  in the checkout. Its only output is the JSON file, which the collect job checks before anything is written to
  the repository; the collect job runs no project code.
- **What remains**: a MATLAB runner runs outside a container, so its code could reach the job's own runtime token
  (with which a job stores caches and artifacts of its run). The collect job therefore takes each runner's output
  only from that runner's own artifact, and any change of the numbers shows in the commit of the results.

Never run a project's code outside these steps: not in the environment of the harness, not in the collect job,
not while reviewing the list.

## The output of an adapter

An adapter is started as `<interpreter> <adapter> INPUTS OUTPUT` (Python) or as the MATLAB call in `runner.yaml`.
It writes one JSON object:

```json
{
  "runtime": "Python 3.13.18",
  "platform": "Linux-…",
  "packages": {"mosqito": "1.2.1", "numpy": "2.5.5"},
  "values": {"loudness-zwicker": {"sine-1k-40": {"N": 0.998, "N_t": [0.0, 0.41, …]}}},
  "errors": {"loudness-zwicker": {"white-60": {"N_t": "ValueError: …"}}}
}
```

`values` holds, per metric and sample, the quantities that the settings list, and for loudness the series `N_t`
from which LISQM derives N5, N50 and Nmax. The adapter calls each sample with the sound field that the manifest
names for it (`field`, free or diffuse). A call that fails is recorded under `errors`, and the others go on.

## Commands

```bash
pip install -r validation/requirements.txt
python validation/run.py sounds                          # LISQM's own signals, after a change of their parameters
python validation/run.py prepare                         # inputs in .cache/validation/inputs/
python validation/run.py run mosqito --container         # one runner, in locked containers (needs Docker)
python validation/run.py run mosqito                     # the same in a local virtual environment
python validation/run.py run sqat --interpreter octave   # a MATLAB runner, in GNU Octave
python validation/run.py collect mosqito                 # check the output, write the results
python validation/run.py status                          # runners behind their project's latest release
python validation/run.py lock mosqito                    # lock a Python runner's environment again
```

Everything downloaded or made locally stays in `.cache/validation/` (ignored by git).

## Adding or updating a runner

1. Copy the folder of a runner of the same kind. In `runner.yaml`: `project` (its id in `data/projects/`),
   `version`, `source` (the package and version, or the repository with `ref` and the full `commit`), the
   `environment`, and for each metric the edition (`reference`, as in the project's row) and the `calls`, word for
   word as the adapter makes them. The project's row in `data/projects/<id>.yaml` must list the same metric and
   edition.
2. Call the project's documented functions with the settings of `settings.yaml` (the sound field of each sample,
   the standard's own weighting …), and its defaults otherwise. Note in `notes` anything that the environment needs beyond the
   project's declared dependencies.
3. Lock (`run.py lock <id>`), run with `--container`, collect, build the site and read the numbers: a value far from
   the others is checked against the project's documentation before it is published.
4. A new release of a project: `run.py status` (or the review issue, once the Validation workflow runs every
   month) names the runner. Read the release notes, change `version` and the source, lock again, check that the
   adapter still calls the same functions, and run the Validation workflow.
