# LISQM's own runs of the implementations

The rest of LISQM records what each project states about its code. This folder is where LISQM runs the code
itself: every listed implementation of a metric on the same sound samples, with the same settings, so that their
numbers can be set side by side. The results are shown on the website apart from what the projects report:
under *Results by metric* on the Validation page, on one results page per metric and edition
(`validation/<id>.html`, with the values as JSON and CSV), and in a box under each implementation that was run on
the metric and project pages.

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
| `data/validation/settings.yaml` | What every implementation receives, which metrics are run against which edition, the quantities reported, how LISQM derives them, and why some rows of the list are not run. |
| `data/validation/inputs.json` | Written by `collect`: the checksum of the whole set of prepared inputs, and of each one, with its duration and level. |
| `data/validation/results/<runner>.json` | Written by `collect`: the numbers of one runner, the version run, its environment and the run it came from. |
| `validation/run.py` | The command line of the harness (below). |
| `validation/lisqm_validation/` | The harness: `signals.py` makes the synthetic signals, `prepare.py` the inputs, `runners.py` the environments and the runs, `collect.py` checks the outputs and writes the results, `status.py` reports runners behind their project's latest release. It never imports a project's code. |
| `validation/runners/<id>/` | One folder per runner: `runner.yaml`, the locked environment (`requirements.txt`, or `Project.toml` and `Manifest.toml` for Julia) and the adapter (`run.py`, `run.jl` for Julia, or `lisqm_run.m` for MATLAB) that calls the project; for a project in Rust, C# or C++ also LISQM's program that the adapter starts, with its build. `octave/` in the folder of a MATLAB runner holds functions of MATLAB for GNU Octave (*MATLAB code in GNU Octave*, below). |
| `validation/matlab/` | `lisqm_samples.m`, the part that the adapters of most MATLAB runners share: it reads the inputs, runs several samples at a time and writes the output. A runner that uses it says `shared: true` under `environment`, so that a change of it counts as a change of the runner. |
| `validation/octave/` | A container of GNU Octave, in which the runners of SQAT and fluctuation-strength-TUe are run locally. |
| `.github/workflows/validation.yml` | The Validation workflow: each runner in its own job (`compute.yml`), then `collect`, which commits the results. The same steps can be run by hand (*Reproduce a run*, below). |

The fields of the files in `data/validation/` are described in [data/SCHEMA.md](../data/SCHEMA.md#validation-lisqms-own-runs).

**One entry per metric and edition.** Each entry of `metrics` in `settings.yaml` is one metric in one edition of its
method, with its own settings, quantities and results page. Its id is the metric's id, or the entry's own `id`
where a metric is run in several editions (`<metric>--<reference>`, such as `loudness-ecma-418-2--ecma-418-2-ed2`).
`runner.yaml`, the raw outputs, the results and the pages `validation/<id>.html` use these ids. Implementations of
different editions are not compared with each other.

## How a run is made

1. **Prepare** (`prepare.py`, no project code): each sample becomes the same input for every implementation:
   sound pressure in pascals (the sample's calibration applied), one channel (the one named for a binaural
   recording), 48 kHz (other rates resampled once with SciPy's `resample_poly`), as a 32-bit float WAV file, listed
   in `manifest.json` with its SHA-256, the sound field it is evaluated for (free unless the sample names a diffuse
   field), the seconds left out of its percentiles and the entries of `settings.yaml` it is run for (`metrics`: the
   test signals of ISO 532-1 are run for the loudness of that standard only, as their licence allows them only for
   its purposes, and `samples` of an entry can leave out some categories, such as pure tones where a method compares a
   tone with noise). LISQM's own signals are read from `validation/sounds/`, so the same files are used
   everywhere; `prepare` stops if they are no longer what their parameters make. The checksum of the whole set
   (`set_sha256`) names it; `metrics` is not part of it, as it changes no value.
2. **Run** (`runners.py`): each runner's adapter reads the inputs, calls the project as `runner.yaml` lists, and
   writes the raw values as JSON (below). It runs in the runner's own environment, with a clean set of environment
   variables. The harness then writes the raw output and records in it what made it (`made`): the version, source,
   environment and command of `runner.yaml`, a checksum of the other files of the runner's folder, how it was run
   (in a container of which image, or on the machine with which interpreter), and the SHA-256 of each input file.
   One run of a runner is made at a time: `run` holds a lock (`.cache/validation/locks/`), and a second run of the
   same runner stops. With `--jobs N` the inputs are split into parts of at most 60 s of sound (`--chunk-seconds`),
   the longest samples first, and N parts run at a time, each in its own process or container. The outputs of the
   parts are kept in `<runner>.parts/` beside the raw output, named by a checksum of the runner's folder, of how it
   is run and of the part's inputs: a run that is started again runs only the parts that are missing. When a part
   fails, the others are kept and no raw output is written. Without `--jobs`, a runner runs as many parts at a time
   as its `runner.yaml` says (`jobs`, for the runners that take hours: `jobs: 1` is one part at a time, where a
   part needs much memory; without `jobs` the whole set runs in one process), which is how the Validation workflow
   runs it. `--parts` runs in parts with one job. `--blocks <id> …` runs only these entries of `runner.yaml` and
   replaces only them in the raw output: the metrics of a runner can be run a few at a time, or one of them again.
   The raw output that is there must come from the same runtime, platform and packages, the same runner run in the
   same way (so the adapter and the locked environment must not have changed in between), and the same input files;
   otherwise every metric is run again. The parts of a run must agree in the same way. Only the version of Linux may
   differ, as a machine can be updated between two parts; the platform is then recorded without it.
3. **Collect** (`collect.py`, no project code): the raw output is read as JSON. It is refused, and nothing is
   written, when it does not say what made it (`made`), when the runner has changed since (`runner.yaml` or another
   file of its folder), or when a sample was computed from another input file than the current one. Then only what
   the settings ask for is kept: known metrics, samples and quantities, finite numbers, short plain texts for
   errors and versions. The values and errors of a metric are left out for the samples that are not run for it
   (`metrics` of the sample, or else of its source, in `samples.yaml`), and those of samples that are not in the
   inputs: when samples are removed from `samples.yaml`, `prepare` and `collect` again from the same raw output, as
   the files that remain are the same. A metric of the runner that has no value and no error in the raw output was
   not run (a run of some entries only, `--blocks`) and is left out of the results. A quantity with a `from` rule
   in `settings.yaml` is computed by LISQM from the time series that the rule names, the same way for every
   implementation: its mean, its largest value or a percentile, with or without the skipped edges of a sample (N5,
   N50 and Nmax from the loudness-time series; K and K5 from the tonality-time series; the roughness after Daniel
   and Weber as the mean of its frames). Every other quantity is taken as the implementation returns it. A value
   that is not a finite number, or a time series that is empty or has more than 200,000 values, is recorded as an
   error of the quantities it concerns; the other quantities of the sample are kept. The values are rounded to six
   significant digits. The result is written to `data/validation/results/<runner>.json`, and
   `data/validation/inputs.json` records the inputs it was computed from. Its `date` is the day of the run: the
   `date` that the raw output gives, else the day (UTC) on which the raw file was last modified (after a run with
   `--blocks`, the day on which those metrics were added). Its `harness` is the commit of the harness that made it,
   so `collect` refuses to run while `validation/` or `data/validation/` has changes that are not committed, apart
   from the two files it writes.
4. **Compare** (`scripts/pmi/validation.py`, when the site is built): for each sample, the values of all
   implementations, their median and each value's difference from it; for each pair of implementations, the typical
   and the largest difference over the samples (in per cent of the mean of the two values, or in dB for the quantities
   that `settings.yaml` marks as levels). Results computed from
   other inputs than the current ones are not compared. Code that was ported from another implementation that was
   run is marked, as their agreement is not an independent check.

## Running the code of others safely

The projects' code is untrusted, and it runs only as described here.

- **Python runners**: the environment is locked with `python validation/run.py lock <id>`, which resolves the
  runner's direct requirements (`direct` in `runner.yaml`) to exact versions and writes `requirements.txt` with the
  SHA-256 of every wheel of each release on PyPI; nothing is installed and no package code runs. The environment is
  then installed with `pip --require-hashes --only-binary=:all:` (wheels only, so no build script runs).
- **Julia runners**: `Project.toml` names what the adapter uses, with the version of the project, and `run.py lock <id>`
  resolves it to exact versions of the commit of Julia's General registry that `runner.yaml` names (`registry`). It
  writes `Manifest.toml`, with a checksum of each package's files. The packages are installed in containers only: one
  fetches them from their repositories and checks them, together with the libraries that some of them bring, and runs
  no build script; the next one compiles them, without network.
- **Containers** (`--container`, as in the workflow): the packages are installed in a container of the runner's
  image, pinned by digest (`environment.image`). A project that is not published as a package is built from its
  source at the pinned commit in a container of its build image (`environment.build`), with its build tools taken
  from archives checked against their SHA-256; the build fetches the locked dependencies of the project. A project
  in Rust, C#, C or C++ that has no package for Python is built the same way together with a small program of LISQM's,
  which calls the project's functions and which the adapter starts. The versions of what it is built with are those
  that the project names (its `Cargo.lock`, its project file, its commit of KissFFT); only the packages of Ubuntu
  for deeuu/loudness (GCC, FFTW, zlib) are the current ones of Ubuntu 26.04. The
  adapter then runs in a container with **no network**, a read-only file system, no capabilities, no new
  privileges, as an unprivileged user, with at most 8 GB of memory (or what `memory` in `runner.yaml` gives, up to
  14 GB), with the inputs and the runner's folder read-only and an empty folder for its output. Where a project's
  function needs more memory than that for a long sound, the adapter lets the call fail (a `MemoryError`), and it
  is recorded as an error for that sample.
- **The output file** is not trusted either, in a container or outside: the harness reads it without following a
  link, and only when it is a regular file of at most 1 GiB; otherwise the run fails. The harness writes the raw
  output itself.
- **MATLAB runners** run in MATLAB on the job's machine in the workflow (MathWorks' `setup-matlab` and
  `run-command` actions, free for public repositories, with the toolboxes that `products` in `runner.yaml` names),
  as MATLAB cannot run in a container there. The project's source is fetched at the pinned commit or, for a project
  that is published as an archive (HAW loudness tool, Auditory Modeling Toolbox), downloaded and checked against the
  SHA-256 in its `runner.yaml`. Locally the adapters of SQAT and fluctuation-strength-TUe also run in GNU Octave, in
  the container of `validation/octave/` (`--interpreter validation/octave/octave`), which is locked as those of the
  Python runners are; `--interpreter octave` or `matlab` starts the program of the machine itself, outside a container.
- **The workflow** gives a run job no secret and a token that can only read the repository, and does not keep it
  in the checkout. Its only output is the JSON file, which the collect job checks before anything is written to
  the repository; the collect job runs no project code.
- **What remains**: a MATLAB runner runs outside a container, so its code could reach the job's own runtime token
  (with which a job stores caches and artifacts of its run). The collect job therefore takes each runner's output
  only from that runner's own artifact, and any change of the numbers shows in the commit of the results. Such code
  could also change what the harness records of its run (`made`), which guards against a mix-up of outputs, not
  against a project that means to deceive.

Never run a project's code outside these steps: not in the environment of the harness, not in the collect job,
not while reviewing the list.

## MATLAB code in GNU Octave

The published results of every MATLAB runner come from MATLAB, in the Validation workflow: from the release that its
`runner.yaml` names, R2025b for all but PsySound3 (R2024b, the last release that runs two of its analysers). Without
MATLAB, the adapters of SQAT and fluctuation-strength-TUe run in GNU Octave 11.1.0 with its signal package 1.4.7,
in the container of `validation/octave/`. The projects' code is not changed. Where Octave does not do what MATLAB
documents, the adapter gives it the function, from the folder `octave/` beside it (in MATLAB that folder is not
used):

| Function | What MATLAB documents | What Octave does |
|---|---|---|
| `buffer(x, n, p, 'nodelay')` | `ceil((L-p)/(n-p))` frames of a signal of L samples | one frame more, filled up with zeros, for signals of some lengths: with frames of 2 s every 0.2 s, those whose length is a multiple of 0.2 s |
| `buffer(x, n)` (SQAT only, for its EPNL) | frames without overlap, the last one filled up with zeros | the same, but the function above takes its place |
| `ifft(x, 'symmetric')` | the inverse transform of a spectrum taken as conjugate symmetric, a real signal | does not know the option |
| `interp1` with the method `spline` or `pchip` | extrapolates outside the table | returns NA there |

The two do not give the same numbers everywhere. SQAT's loudness, sharpness, tonality and EPNL are the same to the six
digits that are published. Its roughness differs by more than 1 % in four of 199 samples: by 1.2 % in two, by 3.1 % in
one of 0.015 asper, and by a fifth in a tone of 20 dB, whose roughness is about 0.000001 asper. The fluctuation strength
differs by at most 1.2 % in SQAT and 1.3 % in fluctuation-strength-TUe, and the annoyance by at most 0.4 %. Where the
envelope of a band is as small as the rounding errors of the Fourier transform, SQAT's roughness depends on that rounding,
as a [comment in its code](https://github.com/ggrecow/SQAT/blob/94f489c053d1366da05d5e62838c3f54ac7715c3/psychoacoustic_metrics/Roughness_Daniel1997/Roughness_Daniel1997.m#L346-L351)
says: in Octave, changes of the input by about 1e-15 of its values moved it by up to 0.9 % in three of these samples.

The adapter of SQAT leaves out its functions for ECMA-418-2 in Octave, which cannot read the `arguments` block at
their start. GNU Octave 8.4 runs neither SQAT's roughness and fluctuation strength nor fluctuation-strength-TUe: its
`cov(x, y)` returns one number, where their code reads a matrix.

## The output of an adapter

An adapter is started as `<interpreter> <adapter> INPUTS OUTPUT` (Python and Julia; `<adapter> SOURCE INPUTS OUTPUT`
when the runner's `command` names `{source}`, the checkout of the project at the pinned commit) or as the MATLAB call
in `runner.yaml`. It writes one JSON object:

```json
{
  "runtime": "Python 3.13.18",
  "platform": "Linux-…",
  "packages": {"mosqito": "1.2.1", "numpy": "2.5.5"},
  "values": {"loudness-zwicker": {"sine-1k-40": {"N": 0.998, "N_t": [0.0, 0.41, …]}}},
  "errors": {"loudness-zwicker": {"white-60": {"N_t": "ValueError: …"}}}
}
```

`values` holds, per entry of `settings.yaml` (by its id) and sample, the quantities that the settings list and the
time series that their `from` rules name (`N_t` for N5, N50 and Nmax); a series of one value may be a number, as MATLAB
does not tell the two apart. Where an implementation finds no tone or no onset, the value is `null` (only for a
quantity with `none` in the settings); the frequency of the tone that a value belongs to goes beside it, under the
name that the settings give (`"TNR": 30.8, "TNR_f": 1000.2`). The adapter calls each sample with the sound
field that the manifest names for it (`field`, free or diffuse), and only for the entries that it lists
(`metrics`). A call that fails is recorded under `errors`, and the others go on. An adapter may also
write `date`, the day of the run (UTC, `YYYY-MM-DD`); without it, `collect` takes the day on which the file was
last modified.

The harness adds the key `made` to the raw output (*How a run is made*, step 2). An adapter must not write it:
what it writes there is discarded.

```json
"made": {
  "runner": {"version": "1.2.1", "source": {…}, "environment": {…}, "command": […], "files": "<SHA-256>"},
  "how": "container python:3.13-slim-bookworm@sha256:…",
  "samples": {"sine-1k-40": "<SHA-256 of the input file>"}
}
```

`how` is `container` with the image, or `local` with the interpreter (`local python` for the locked environment,
`local octave`, `local matlab`).

## Commands

```bash
pip install -r validation/requirements.txt
python validation/run.py sounds                          # LISQM's own signals, after a change of their parameters
python validation/run.py prepare                         # inputs in .cache/validation/inputs/
python validation/run.py run mosqito --container         # one runner, in locked containers (needs Docker)
python validation/run.py run mosqito                     # the same in a local virtual environment
python validation/run.py run phonometry --container --jobs 4   # in parts of 60 s of sound, four at a time
python validation/run.py run mosqito --container --blocks roughness-daniel-weber   # only this entry of the runner
docker build -t lisqm-octave validation/octave           # GNU Octave in a container, for the MATLAB runners
python validation/run.py run sqat --interpreter validation/octave/octave
python validation/run.py stamp sqat --interpreter matlab # record what made an output of MATLAB (workflow only)
python validation/run.py show mosqito                    # a short view of the raw values and errors
python validation/run.py compare mosqito                 # its values against the published ones; writes nothing
python validation/run.py collect mosqito                 # check the output, write the results
python validation/run.py status                          # runners behind their project's latest release
python validation/run.py lock mosqito                    # lock the environment of a Python or Julia runner again
```

`stamp` is only for the Validation workflow, which starts MATLAB through MathWorks' action and not through `run`:
it adds `made` to the raw output, right after MATLAB and in the same job. It cannot tell what made an older output,
so it is never used on one. `run` does the same by itself.

Everything downloaded or made locally stays in `.cache/validation/` (ignored by git).

## Reproduce a run

Anyone can run the implementations on the same inputs and compare their numbers with the published ones, in a
clone of this repository (the commands are run at its root).

**What it needs.** Python 3.13 with the packages of `validation/requirements.txt`, Git, and Docker for the locked
containers (`--container`) in which the Python and Julia runners are run. For the MATLAB runners, MATLAB with the
toolboxes that `products` in their `runner.yaml` names (`--interpreter matlab`); for SQAT and fluctuation-strength-TUe
instead Docker for the container of GNU Octave, or GNU Octave 11.1 with its signal package (the packages `octave` and
`octave-signal` of Ubuntu 26.04). The other MATLAB runners are not made for Octave. Without Docker,
`run` installs the same locked packages in local virtual environments, and soneflow is then built with the
machine's own Rust toolchain; the runners with a program of LISQM's (deeuu/loudness, Kirin Hypha, Mosqito.NET,
SoundPalette and zwickerloudness) and those in Julia (PsychoacousticMetrics.jl, ZwickerLoudnessAudio.jl) run in containers only.

**Where it downloads from.** Each sample file is checked against its SHA-256; the packages, images and sources are
pinned as described under *Running the code of others safely*.

| Host | What |
|---|---|
| `zenodo.org` | The recordings of six datasets (CCSM, Chalmers, Driving-Speed-JND, ECMA-418-2, Osses et al., RWTH Aachen), and the HAW loudness tool |
| `downloads.sourceforge.net`, `amtoolbox.org` | The Auditory Modeling Toolbox and zwickerloudness, and the filter that `moore2016` of the toolbox downloads |
| `standards.iso.org` | The test signals of ISO 532-1 |
| `raw.githubusercontent.com` | The sound files taken from the repositories of MoSQITo and phonometry |
| `pypi.org`, `files.pythonhosted.org` | The packages of the harness and of the Python runners, and maturin, which builds soneflow |
| `github.com` | The source of the projects that are not run from PyPI, among them SQAT, pySQAT and LoudnessModel, at the commits that their `runner.yaml` names (`source`), and KissFFT for SoundPalette; Julia's registry of packages, and the packages and libraries of the Julia runners (also from `api.github.com`) |
| `registry-1.docker.io`, `auth.docker.io`, `production.cloudflare.docker.com` (Docker Hub) | The images `python:3.10-slim-bookworm` to `python:3.14-slim-bookworm`, whichever the `runner.yaml` names, and, to build the others, `rust:1.97.0-slim-bookworm` (soneflow, Kirin Hypha), `gcc:14-bookworm` (SoundPalette, zwickerloudness) and `ubuntu:26.04` (deeuu/loudness, GNU Octave), and `julia:1.12.7-bookworm` for the Julia runners; when Docker Hub refuses a pull, the harness takes the same images from `mirror.gcr.io` or `public.ecr.aws` |
| `index.crates.io`, `static.crates.io` | The Rust crates that the `Cargo.lock` of soneflow and of Kirin Hypha lists |
| `mcr.microsoft.com`, `api.nuget.org` | The .NET SDK (`dotnet/sdk:8.0-bookworm-slim`) and the packages that Mosqito.NET is built with |
| `archive.ubuntu.com`, `security.ubuntu.com` | The packages of Ubuntu with GNU Octave, and those that deeuu/loudness is built with |

In their containers, the adapters themselves run without network.

**Disk space**, measured after runs of every runner:

| Folder | What it holds | Size |
|---|---|---|
| `.cache/validation/downloads/` | The downloaded archives and files | 374 MB |
| `.cache/validation/inputs/` | The prepared inputs | 195 MB |
| `.cache/validation/containers/` | The environments of the runners for the containers: 5.6 GB for ecma418-torch and 4.9 GB for torch-amt, as PyTorch's packages for Linux bring those for NVIDIA's processors; 80 to 600 MB for each of the others | 15 GB |
| `.cache/validation/src/` | The sources from GitHub, the largest of them Julia's registry of packages, Kirin Hypha and pySQAT | 1.6 GB |
| `.cache/validation/raw/` | The raw outputs | 0.3 GB |

Docker keeps the images in its own folder: about 190 MB for each version of Python, and 1 to 2 GB each for GNU Octave,
Rust, GCC, the .NET SDK and Julia. A run of every runner, with containers, thus needs about 25 GB; without the two
that use PyTorch, about 14 GB. Without `--container`, the environments are in `.cache/validation/envs/` and take
about as much.

**Time and memory**, measured on a Linux machine with four cores (Intel Xeon, 2.1 GHz), every runner in containers. The
processor time is that of one core for all samples: a run that makes one part at a time takes about as long, one that
makes four at a time (`--jobs 4`) about a quarter of it. LoudnessModel uses every core by itself, so that one part at
a time takes about a quarter too. The memory is that of one part; a runner whose parts need more than 8 GB makes one at
a time.

| Runner | Processor time | Memory |
|---|---|---|
| Kirin Hypha, soneflow | under a minute | 0.4 GB |
| SoundPalette, zwickerloudness, ZwickerLoudnessAudio.jl | 2 minutes | 0.1, 0.2 and 1.4 GB |
| acoustic-toolbox, python-acoustics | 4 and 5 minutes | 0.1 GB |
| MoSQITo-FDP | 5 minutes | 0.9 GB |
| MoSQITo, pull request #97 | 10 minutes | 0.2 GB |
| MetaSona | under 30 minutes | 0.2 GB |
| NumpyLibforPsychoAcoustic | 50 minutes | 12.4 GB |
| ecma418-torch | 1 hour | 1.6 GB |
| sottek-hearing-model | 1 hour | 0.7 GB |
| PySQA Web | 1.2 hours | 1.9 GB |
| MoSQITo | 1.3 hours | 12.8 GB |
| PsychoacousticParametersMeasurer | 1.5 hours | 0.5 GB |
| PsychoacousticMetrics.jl | 1.5 hours | 1.4 GB |
| torch_amt | 2 hours | 1.1 GB |
| deeuu/loudness | 2.5 hours | 0.1 GB |
| phonometry | 3 hours | 9.9 GB |
| Mosqito.NET | 3 hours | 8.5 GB |
| pySQAT | 4.5 hours | 0.9 GB |
| SQAT, in GNU Octave (without ECMA-418-2) | 4.5 hours | 1.1 GB |
| fluctuation-strength-TUe, in GNU Octave | 5 hours | 0.5 GB |
| LoudnessModel | 8 hours | 0.9 GB |

In the Validation workflow, with MATLAB R2025b unless noted:

| Project | Time |
|---|---|
| fluctuation-strength-TUe | 23 minutes |
| HAW loudness tool | 30 minutes |
| AARAE | 36 minutes |
| PsySound3 (R2024b) | 39 minutes |
| refmap-psychoacoustics | 1.7 hours |
| Auditory Modeling Toolbox, `moore2016` | 1.9 hours |
| SQAT, with its functions for ECMA-418-2 | 2.2 hours |
| iso532-3 (tv2018.m) | 3.7 hours |

**Steps.**

```bash
pip install -r validation/requirements.txt
python validation/run.py prepare                         # download the samples, make the inputs
python validation/run.py run mosqito --container         # one Python runner, in locked containers
python validation/run.py compare mosqito                 # its values against the published ones
docker build -t lisqm-octave validation/octave           # GNU Octave in a container
python validation/run.py run sqat --interpreter validation/octave/octave
python validation/run.py compare sqat
```

1. `prepare` downloads the samples, checks them and writes the inputs to `.cache/validation/inputs/`. It ends with
   the checksum of the set (`set …`); the published results were computed from the set that
   `data/validation/inputs.json` names (`set_sha256`).
2. `run <runner> --container` makes the runner's locked environment (the first time) and runs its adapter on the
   inputs in a container without network. The raw output is written to `.cache/validation/raw/<runner>.json`.
   A MATLAB runner is given its interpreter: `run sqat --interpreter validation/octave/octave` fetches SQAT at the
   pinned commit and runs the adapter in the container of GNU Octave; `--interpreter octave` or `matlab` runs it in
   the program of the machine itself.
3. `compare <runner>` derives the values from the raw output as `collect` does, and compares them with
   `data/validation/results/<runner>.json`. A raw output that another version of the runner or other input files
   made is not compared: it says what differs, and exits with 1. For each metric and quantity it prints how many
   samples were compared, the largest relative difference (the difference divided by the larger of the two values)
   with its sample, and the samples that have values on one side only. It writes nothing. It exits with 0 when
   every value agrees within the tolerance (`--tolerance`, a relative difference, 1e-6 unless given) and no sample
   has values on one side only, and with 1 otherwise. The values are compared as they are published, rounded to six
   significant digits: a run on another machine may differ in the last digit, which `--tolerance 1e-5` allows. A run
   of SQAT or fluctuation-strength-TUe in GNU Octave differs by more (*MATLAB code in GNU Octave*, above).
   `--raw` names another raw output (a file, or the folder of `<runner>.json`), `--inputs` other prepared inputs.

Then, for the maintainers only:

4. `collect <runner>` writes `data/validation/results/<runner>.json` and `data/validation/inputs.json` (step 3 of
   *How a run is made*). It runs only while `validation/` and `data/validation/` have no changes that are not
   committed, apart from these two files, as the results name the commit of the harness that made them.
5. Build the site, read the numbers ([docs/maintaining/validation.md](../docs/maintaining/validation.md)), and
   commit the results.

## Adding or updating a runner

1. Copy the folder of a runner of the same kind. In `runner.yaml`: `project` (its id in `data/projects/`),
   `version`, `source` (the package and version, or the repository with `ref` and the full `commit`), the
   `environment`, and under `metrics`, for each entry of `settings.yaml` that the project implements (by the
   entry's id), the edition (`reference`, as in the project's row) and the `calls`, word for word as the adapter
   makes them. The project's row in `data/projects/<id>.yaml` must list the same metric and edition.
   - A project that is not published as a package and needs no build is run from a checkout at the pinned commit:
     its `command` names `{source}`, and the adapter receives the checkout as its first argument and puts it on
     its import path (in a container it is mounted read-only at `/source`).
   - A project in another language, without a package for Python, is called by a program of LISQM's. Its source is in
     the runner's folder, and `environment.build` says how to build it with the project: the `image`, the `command` (run
     in a copy of the checkout, with the runner's folder at `/runner`), the `files` of the folder that it uses, and the
     name of the `program` that it leaves in `{out}`. The adapter starts the program that is beside its interpreter; the
     program reads the signal from its standard input (Pa, 64-bit floats) and prints the runtime and the value as JSON.
     Copy the folder of Kirin Hypha (Rust), Mosqito.NET (C#) or SoundPalette (C++).
   - A Julia runner has a `Project.toml` with the packages that its adapter uses and the version of the project's
     package (`"=0.5.0"`), and names the image of Julia and the commit of the registry; the version in the registry
     must have the files of the `commit` in `source`: its `git-tree-sha1` in the registry is
     `git rev-parse <commit>^{tree}` in the project's repository.
   - A MATLAB runner names its release of MATLAB (`release`) and the toolboxes to install with it (`products`, as
     MathWorks' `setup-matlab` action spells them, such as `Signal_Processing_Toolbox`). Its `lisqm_run.m` sets the
     path, lists the values that it computes and hands them to `lisqm_samples` (`validation/matlab/`), with
     `shared: true` in `runner.yaml`. The adapters run the project from a copy where its code writes beside itself.
   - A project that is published as an archive has `source` with `archive` (the address of the ZIP or TAR file) and its
     `sha256`, `url` (the page for readers) and, where the project downloads a file at its first call, that file
     under `files` (`path`, `url`, `sha256`).
   - `jobs` is the number of parts that a long run makes at a time (*How a run is made*, step 2); leave it out
     for a runner that takes minutes. A part may need several gigabytes of memory.
   - `memory` is the memory of the runner's container in GB, a whole number up to 14 (the machines of the Validation
     workflow have 16); leave it out where 8 GB are enough for the longest sample. An error for lack of memory is
     one of LISQM's run, not of the project: raise `memory` before such an error is published.
2. Call the project's documented functions with the settings of `settings.yaml` (the sound field of each sample,
   the standard's own weighting …), and its defaults otherwise. Note in `notes` anything that the environment
   needs beyond the project's declared dependencies. If the project's code draws random numbers, set their seed
   before each call, in the adapter and in `calls`, and say so in the `differences` of `settings.yaml` (pySQAT):
   without it, no one can repeat the run.
   A runner that cannot be tried on your own machine, as for MATLAB, is tried in the Validation workflow with the ids
   of a few samples (`samples`): the values are shown in the log of the job, and nothing is collected or committed.
3. Lock (`run.py lock <id>`), run with `--container`, collect, build the site and read the numbers: a value far from
   the others is checked against the project's documentation before it is published.
4. A new release of a project is followed twice a month without anybody's help
   ([docs/maintaining/validation.md](../docs/maintaining/validation.md#new-versions)). By hand: `run.py status` names
   the runner. Read the release notes, change `version` and the source, lock again, check that the adapter still calls
   the same functions, and run the Validation workflow.
5. Code that is not in a release (a pull request that is not merged) is run only when the owner asks, in a runner
   of its own: `version` "PR #<number>", and a `source` with `ref: refs/pull/<number>/head`, the full `commit` and
   the `url` of the pull request; it is built like a project that is not published as a package. `run.py status`
   names such a runner every month, to check whether the pull request was merged, closed or changed; once its code
   is in a release, that release is run instead. The results page says that the code run is a pull request.
