"""The runners: one folder per listed project in validation/runners/<id>/, with runner.yaml (what is run, which
version, in which environment), the pinned environment, and the adapter that calls the project's code.

An adapter is started as `<interpreter> <adapter> INPUTS OUTPUT`: it reads INPUTS/manifest.json and the prepared WAV
files, calls the project, and writes the raw values to OUTPUT (see validation/README.md). It runs in the runner's
own environment, never in the one that collects and publishes the results.

With `container=True` (as in the Validation workflow) the environment is made and the adapter run in containers of
images pinned by digest: the packages are installed from wheels with their checksums (those of a Julia runner from
their repositories, with their checksums), a project without packages is built from its source in a container of its
own, and the adapter then runs with no network, a read-only file system, no capabilities, as an unprivileged user,
and the inputs read-only.

What an adapter writes is not trusted: the harness reads it without following links and up to a size limit, and
writes the raw output itself, with a record of what made it (`made`).
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import yaml

from . import CACHE, RUNNERS

PYPI = "https://pypi.org/pypi/{name}/{version}/json"
# Julia's registry of packages (their repositories and the checksum of each version), used at the commit that the
# runner names, and the files of a Julia runner that say what is installed: the packages, and their lock file.
REGISTRY = "https://github.com/JuliaRegistries/General"
JULIA_FILES = ("Project.toml", "Manifest.toml")
SHARED = RUNNERS.parent / "matlab"  # the functions that the adapters of the MATLAB runners share
MAX_OUTPUT = 1 << 30  # bytes of one raw output (1 GiB); the largest real ones are about 20 MB


def ids() -> list[str]:
    return sorted(p.name for p in RUNNERS.iterdir() if (p / "runner.yaml").exists())


def load(runner_id: str) -> dict:
    path = RUNNERS / runner_id / "runner.yaml"
    if not path.exists():
        raise SystemExit(f"no runner {runner_id!r} (validation/runners/{runner_id}/runner.yaml)")
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    spec["id"] = runner_id
    spec["dir"] = path.parent
    return spec


@contextmanager
def locked(runner_id: str, cache: Path = CACHE) -> Iterator[None]:
    """Hold the lock of a runner: one run of a runner at a time per cache, as two would share its environment and
    its parts. Stops when another process holds it. The system releases the lock when its process ends, however it
    ends, so the file that stays behind locks nothing."""
    import fcntl  # not on Windows, where the commands that run nothing still work
    path = cache / "locks" / f"{runner_id}.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit(f"{runner_id}: another run of this runner is in progress ({path})") from None
        yield


# --- Raw outputs -------------------------------------------------------------------------------------------------

class OutputError(ValueError):
    """A raw output that is missing, that is not a plain file of a reasonable size, or that is not a JSON object."""


def read_raw(path: Path, limit: int = MAX_OUTPUT) -> dict:
    """A raw output, read from a place that a project's code can write to: a link is not followed, a pipe does not
    block, and only a regular file of at most `limit` bytes is read."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError as e:
        why = "it is a symbolic link" if e.errno == errno.ELOOP else e.strerror
        raise OutputError(f"{path}: the raw output cannot be read: {why}") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise OutputError(f"{path}: the raw output is not a regular file")
        data = b""
        if info.st_size <= limit:
            with open(fd, "rb", closefd=False) as f:
                data = f.read(limit + 1)  # it may have grown since
        if max(info.st_size, len(data)) > limit:
            raise OutputError(f"{path}: the raw output is larger than {limit:,} bytes")
    finally:
        os.close(fd)
    try:
        raw = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError) as e:
        raise OutputError(f"{path}: the raw output is not valid JSON ({e})") from None
    if not isinstance(raw, dict):
        raise OutputError(f"{path}: the raw output is not a JSON object")
    return raw


def write_file(path: Path, text: str) -> None:
    """Write a file in one step, through a temporary file in the same folder: there is never half a file, and a
    link at `path` is replaced, not followed."""
    data = text.encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    try:
        with open(fd, "wb") as f:
            f.write(data)
        os.chmod(name, 0o644)  # mkstemp makes files that only their owner can read
        os.replace(name, path)
    except BaseException:
        os.unlink(name)
        raise


def _hash_folder(h, spec: dict, leave_out: tuple[str, ...] = ()) -> None:
    """Add the names and the contents of the files of the runner's folder to a checksum and, for a MATLAB runner
    whose adapter uses it (`shared` in runner.yaml), of the folder with the functions that such adapters share."""
    folders = [spec["dir"]]
    if (spec.get("environment") or {}).get("shared"):
        folders.append(SHARED)
    for folder in folders:
        for path in sorted(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
            name = path.relative_to(folder).as_posix()
            if name not in leave_out:
                h.update(name.encode() + b"\0" + path.read_bytes() + b"\0")


def runner_record(spec: dict) -> dict:
    """What a raw output records of its runner, from runner.yaml and the runner's folder as they are now: what is
    run and how it is called, and one checksum of the other files (the adapter, the locked environment)."""
    h = hashlib.sha256()
    _hash_folder(h, spec, ("runner.yaml",))
    record = {"version": str(spec.get("version", "")), "source": spec.get("source"),
              "environment": spec.get("environment"), "command": spec.get("command") or spec.get("call"),
              "files": h.hexdigest()}
    return json.loads(json.dumps(record, default=str))  # as it is read back from a raw output


def how_run(spec: dict, interpreter: str | None = None, container: bool = False) -> str:
    """How an adapter is run: in a container of the runner's image (which its digest names), or on the machine
    itself with an interpreter ("python" is that of the locked environment)."""
    if container:
        return f"container {spec['environment']['image']}"
    if spec["environment"]["kind"] == "matlab":
        return f"local {Path(interpreter or 'octave').name}"
    return f"local {interpreter or 'python'}"


def made_by(spec: dict, samples: list[dict], how: str) -> dict:
    """The record that the harness puts in every raw output (`made`): the runner, how it was run, and the SHA-256 of
    each input file, from the entries of the manifest that the adapter is given."""
    return {"runner": runner_record(spec), "how": how, "samples": {s["id"]: s["sha256"] for s in samples}}


def made_of(raw: dict) -> dict | None:
    """The record of a raw output, or None where it has none (or something else under that name)."""
    made = raw.get("made")
    if (isinstance(made, dict) and isinstance(made.get("runner"), dict) and isinstance(made.get("how"), str)
            and isinstance(made.get("samples"), dict)):
        return made
    return None


def differing(recorded: dict, current: dict) -> list[str]:
    """Which entries of two records of a runner differ (version, source, environment, command, files)."""
    return [key for key in current if recorded.get(key) != current[key]]


def some(ids: list[str], shown: int = 10) -> str:
    """A list of ids for a message, cut after the first ones."""
    return ", ".join(ids[:shown]) + (f" and {len(ids) - shown} more" if len(ids) > shown else "")


def stamp(runner_id: str, inputs: Path, output: Path, interpreter: str) -> None:
    """Add `made` to the raw output of a MATLAB runner whose interpreter was started outside `run`, as the Validation
    workflow does through MathWorks' action. It says what is true only right after that run, in the same job."""
    spec = load(runner_id)
    if spec["environment"]["kind"] != "matlab":
        raise SystemExit(f"{runner_id}: stamp is for MATLAB runners only; `run` records what made its output")
    try:
        raw = read_raw(output)
    except OutputError as e:
        raise SystemExit(f"{runner_id}: {e}") from None
    write_file(output, json.dumps({**raw, "made": made_by(spec, _samples(inputs), how_run(spec, interpreter))}))


def shown(raw: dict) -> str:
    """A raw output as lines of text: the runtime, and for each metric, sample and quantity the value (of a series its
    length, median and largest value) or the message of the call that failed."""
    def brief(value: object) -> str:
        if not isinstance(value, list):
            return f"{value:.6g}" if isinstance(value, int | float) else str(value)
        numbers = sorted(v for v in value if isinstance(v, int | float) and v == v)
        if not numbers:
            return f"{len(value)} values, none a number"
        return (f"{len(value)} values{f' ({len(numbers)} numbers)' if len(numbers) < len(value) else ''}, "
                f"median {numbers[len(numbers) // 2]:.6g}, largest {numbers[-1]:.6g}")

    lines = [f"{raw.get('runtime')}, {raw.get('platform')}, {raw.get('packages')}"]
    for part in ("values", "errors"):
        for metric, samples in (raw.get(part) or {}).items():
            lines.append(f"{metric}: {part}")
            for sample, quantities in samples.items():
                lines.append(f"  {sample}: " + "; ".join(f"{q} {brief(v)}" for q, v in quantities.items()))
    return "\n".join(lines) + "\n"


def _samples(inputs: Path) -> list[dict]:
    return json.loads((inputs / "manifest.json").read_text(encoding="utf-8"))["samples"]


# --- Python environments ---------------------------------------------------------------------------------------

def _python(version: str) -> str:
    """An interpreter of the runner's Python version (python3.13 …), or the current one when it matches."""
    if f"{sys.version_info.major}.{sys.version_info.minor}" == version:
        return sys.executable
    exe = shutil.which(f"python{version}")
    if not exe:
        raise SystemExit(f"Python {version} is needed for this runner and was not found")
    return exe


def lock(runner_id: str, keep: list[str] | None = None) -> Path:
    """Resolve the runner's direct requirements to exact versions and write requirements.txt with the SHA-256 of
    every file of each release on PyPI. Only wheels are considered and nothing is installed, so no code of the
    packages runs. `keep` lists packages (name==version) that are locked at these versions where they are needed.
    For a Julia runner, see `_lock_julia`."""
    spec = load(runner_id)
    env = spec["environment"]
    if env["kind"] == "julia":
        return _lock_julia(spec)
    if env["kind"] != "python":
        raise SystemExit(f"{runner_id}: lock handles Python and Julia environments only")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([_python(env["python"]), "-m", "venv", tmp], check=True)
        pip = str(Path(tmp) / "bin" / "pip")
        report = Path(tmp) / "report.json"
        constraints = Path(tmp) / "constraints.txt"
        constraints.write_text("".join(f"{package}\n" for package in keep or []), encoding="utf-8")
        result = subprocess.run([pip, "install", "-q", "--dry-run", "--ignore-installed", "--only-binary=:all:",
                                 "--disable-pip-version-check", "--constraint", str(constraints), "--report",
                                 str(report), *env["direct"]], stderr=subprocess.PIPE, text=True)
        if result.returncode:
            print(result.stderr, file=sys.stderr, end="")
            raise subprocess.CalledProcessError(result.returncode, "pip install --dry-run", stderr=result.stderr)
        resolved = json.loads(report.read_text())["install"]
    lines = [f"# Generated by `python validation/run.py lock {runner_id}` from runner.yaml; do not edit.",
             f"# Python {env['python']}; every file of each release is listed, so pip can pick the one for its "
             "platform."]
    for item in sorted(resolved, key=lambda i: i["metadata"]["name"].lower()):
        name, version = item["metadata"]["name"], item["metadata"]["version"]
        request = urllib.request.Request(PYPI.format(name=name, version=version),
                                         headers={"User-Agent": "LISQM-validation"})
        with urllib.request.urlopen(request, timeout=60) as r:
            files = json.load(r)["urls"]
        hashes = sorted({f["digests"]["sha256"] for f in files if f["packagetype"] == "bdist_wheel"})
        lines.append(f"{name}=={version} \\")
        lines += [f"    --hash=sha256:{h}" + (" \\" if i < len(hashes) - 1 else "") for i, h in enumerate(hashes)]
    path = spec["dir"] / env["requirements"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _build_key(spec: dict) -> bytes:
    """What an environment depends on besides its lock file when the project is built from its source: the commit,
    the recipe, and the files of the runner's folder that the recipe names. Empty for the other runners."""
    recipe = spec["environment"].get("build")
    if not recipe:
        return b""
    files = b"".join(name.encode() + b"\0" + (spec["dir"] / name).read_bytes() + b"\0"
                     for name in recipe.get("files", []))
    return json.dumps([spec["source"].get("commit") or spec["source"]["sha256"], recipe], sort_keys=True).encode() + files


def environment(runner_id: str, cache: Path = CACHE) -> Path:
    """A local virtual environment with exactly the locked packages (made once per lock file and, for a project that
    is built, commit and recipe). Returns its interpreter. The file `installed`, written last, says that it is
    complete: a folder without it (an installation that failed or was cut off, or one made before this file was
    written) is removed and made again."""
    spec = load(runner_id)
    env = spec["environment"]
    if env["kind"] == "julia":
        raise SystemExit(f"{runner_id}: its Julia packages are installed in a container only: use --container")
    if env["kind"] != "python":
        raise SystemExit(f"{runner_id}: a {env['kind']} environment is set up by the Validation workflow "
                         f"(see validation/README.md)")
    req = spec["dir"] / env["requirements"]
    digest = hashlib.sha256(req.read_bytes() + _build_key(spec)).hexdigest()[:12]
    where = cache / "envs" / f"{runner_id}-{digest}"
    python = where / "bin" / "python"
    done = where / "installed"
    if not done.exists():
        if where.exists():
            shutil.rmtree(where)
        subprocess.run([_python(env["python"]), "-m", "venv", str(where)], check=True)
        subprocess.run([str(where / "bin" / "pip"), "install", "-q", "--no-deps", "--only-binary=:all:",
                        "--require-hashes", "-r", str(req)], check=True)
        if env.get("build"):
            wheel = build(spec, cache)
            subprocess.run([str(where / "bin" / "pip"), "install", "-q", "--no-deps", str(wheel)], check=True)
        done.write_text(digest + "\n", encoding="utf-8")
    return python


def checkout(spec: dict, cache: Path = CACHE) -> Path:
    """The project's source at the commit named in runner.yaml or, for a project that is published as an archive
    only, the unpacked archive with the checksum that runner.yaml names (fetched once, read-only use)."""
    src = spec["source"]
    if src.get("archive"):
        return _unpacked(cache / "src" / f"{spec['id']}-{src['sha256'][:12]}", src, spec["id"], cache)
    return _at_commit(cache / "src" / f"{spec['id']}-{src['commit'][:12]}", src["git"], src["commit"], spec["id"])


def _at_commit(where: Path, git_url: str, commit: str, runner_id: str) -> Path:
    """The files of a repository at one commit, in the folder `where` (fetched once)."""
    if not (where / ".git").exists():
        where.mkdir(parents=True, exist_ok=True)
        git = ["git", "-C", str(where), "-c", "advice.detachedHead=false"]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "fetch", "-q", "--depth", "1", git_url, commit], check=True)
        subprocess.run([*git, "checkout", "-q", "FETCH_HEAD"], check=True)
    head = subprocess.run(["git", "-C", str(where), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()
    if head != commit:
        raise SystemExit(f"{runner_id}: the checkout is at {head}, not at {commit}")
    return where


def _download(url: str, sha256: str, cache: Path) -> Path:
    """A file from the web, kept under its SHA-256, which is checked before it is used."""
    path = cache / "downloads" / sha256
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(url, headers={"User-Agent": "LISQM-validation"})
        with urllib.request.urlopen(request, timeout=600) as r:
            path.write_bytes(r.read())
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
        path.unlink()
        raise SystemExit(f"{url}: SHA-256 differs from the one in runner.yaml")
    return path


def _unpacked(where: Path, src: dict, runner_id: str, cache: Path) -> Path:
    """The files of a ZIP or TAR archive (`archive`: its address, `sha256`: its checksum) in the folder `where`, with the
    `files` that the project downloads when it runs (each with a `path` in the folder, a `url` and a `sha256`). The
    folder is there only once all of them are. A name that leads out of it, or a link, stops the run."""
    if where.exists():
        return where
    archive = _download(src["archive"], src["sha256"], cache)
    where.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=where.parent) as tmp:
        files = Path(tmp) / "files"
        zipped = zipfile.is_zipfile(archive)
        with zipfile.ZipFile(archive) if zipped else tarfile.open(archive) as z:
            items = ([(i.filename, stat.S_ISLNK(i.external_attr >> 16)) for i in z.infolist()] if zipped else
                     [(i.name, not (i.isfile() or i.isdir())) for i in z.getmembers()])
            for name, link in items:
                if link or not (files / name).resolve().is_relative_to(files.resolve()):
                    raise SystemExit(f"{runner_id}: the archive has a name or a link that leads out of it: {name!r}")
            z.extractall(files, **({} if zipped else {"filter": "data"}))
        for item in src.get("files", []):
            (files / item["path"]).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(_download(item["url"], item["sha256"], cache), files / item["path"])
        os.replace(files, where)
    return where


def build(spec: dict, cache: Path = CACHE) -> Path:
    """Build a project that is not published as a package, from its source at the pinned commit, with the pinned
    tools (in their own virtual environment, complete once it has its file `installed`); return the wheel."""
    recipe = spec["environment"]["build"]
    if recipe.get("program"):
        raise SystemExit(f"{spec['id']}: its program is built in a container only: use --container")
    src = checkout(spec, cache)
    tools = cache / "envs" / f"{spec['id']}-build"
    done = tools / "installed"
    if not done.exists():
        if tools.exists():
            shutil.rmtree(tools)
        subprocess.run([sys.executable, "-m", "venv", str(tools)], check=True)
        subprocess.run([str(tools / "bin" / "pip"), "install", "-q", "--only-binary=:all:", *recipe["tools"]],
                       check=True)
        done.write_text("\n".join(recipe["tools"]) + "\n", encoding="utf-8")
    dist = src / "dist"
    if dist.exists():
        shutil.rmtree(dist)
    env = {**os.environ, "PATH": f"{tools / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}"}
    subprocess.run([part.format(out=dist) for part in recipe["command"]], cwd=src, env=env, check=True)
    wheels = sorted(dist.glob("*.whl"))
    if len(wheels) != 1:
        raise SystemExit(f"{spec['id']}: the build left {len(wheels)} wheels in dist/")
    return wheels[0]


def uses_source(spec: dict) -> bool:
    """Whether a Python runner's command names {source}: the project is then run from a checkout of its source at
    the pinned commit (a project that is not published as a package and needs no build), which the adapter adds to
    its import path."""
    return any("{source}" in part for part in spec.get("command") or [])


def run(runner_id: str, inputs: Path, output: Path, interpreter: str | None = None, *,
        container: bool = False, jobs: int = 1, chunk_seconds: float = 60.0,
        blocks: list[str] | None = None, parts: bool = False) -> None:
    """Start the adapter in the runner's environment, with a clean set of environment variables: no tokens or
    other secrets of the calling process reach the project's code. With `jobs` > 1, with `blocks` (only these
    metrics of the runner) or with `parts`, the inputs are run in parts (see `run_in_parts`). The caller holds the
    runner's lock (`locked`)."""
    if jobs > 1 or blocks or parts:
        run_in_parts(runner_id, inputs, output, interpreter, container=container, jobs=max(jobs, 1),
                     chunk_seconds=chunk_seconds, blocks=blocks)
        return
    try:
        run_whole(load(runner_id), inputs, output, interpreter, container=container)
    except OutputError as e:
        raise SystemExit(f"{runner_id}: {e}") from None


def run_whole(spec: dict, inputs: Path, output: Path, interpreter: str | None = None, *,
              container: bool = False) -> None:
    """Run the adapter once on all of the inputs, and write its output with `made`, the harness's record of what made
    it. The record is taken before the project's code starts; one that the adapter wrote is discarded."""
    if container:
        check_container(spec)
    made = made_by(spec, _samples(inputs), how_run(spec, interpreter, container))
    raw = run_in_container(spec, inputs) if container else run_locally(spec, inputs, output.parent, interpreter)
    write_file(output, json.dumps({**raw, "made": made}))


def run_locally(spec: dict, inputs: Path, beside: Path, interpreter: str | None = None) -> dict:
    """Run the adapter on the machine itself, with a clean set of environment variables; return what it wrote (to a
    temporary folder in `beside`)."""
    beside.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f".{spec['id']}-out-", dir=beside))
    output = work / "raw.json"
    if interpreter and os.sep in interpreter:
        interpreter = os.path.abspath(interpreter)  # the adapter runs in the runner's folder
    try:
        if spec["environment"]["kind"] == "matlab":
            # MATLAB or GNU Octave, as given (matlab -batch, octave --eval).
            exe = interpreter or "octave"
            call = matlab_call(spec, inputs, output)
            command = ([exe, "--no-gui", "--norc", "--quiet", "--eval", call] if "octave" in Path(exe).name
                       else [exe, "-batch", call])
        else:
            if interpreter is None:
                interpreter = str(environment(spec["id"]))
            source = str(checkout(spec).resolve()) if uses_source(spec) else ""
            command = [*(part.format(interpreter=interpreter, source=source) for part in spec["command"]),
                       str(inputs.resolve()), str(output.resolve())]
        keep = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TMPDIR") if k in os.environ}
        keep.update(CLEAN_ENV)
        subprocess.run(command, cwd=spec["dir"], env=keep, check=True)
        return read_raw(output)
    finally:
        shutil.rmtree(work, ignore_errors=True)


# --- Runs in parts -----------------------------------------------------------------------------------------------

def chunks(samples: list[dict], seconds: float) -> list[list[dict]]:
    """The samples of a manifest dealt into parts of at most `seconds` of sound each (a longer sample is a part of
    its own): the longest first, each into the first part that still has room. The same samples always give the
    same parts."""
    parts: list[tuple[float, list[dict]]] = []
    for s in sorted(samples, key=lambda s: (-float(s.get("duration") or 0), s["id"])):
        d = float(s.get("duration") or 0)
        for n, (total, members) in enumerate(parts):
            if total + d <= seconds:
                members.append(s)
                parts[n] = (total + d, members)
                break
        else:
            parts.append((d, [s]))
    return [members for _, members in parts]


def _fingerprint(spec: dict, members: list[dict], how: str) -> str:
    """What names the output of one part: the runner's folder (runner.yaml, the adapter, the locked environment),
    how it is run (`how_run`) and the inputs of the part. A part whose output is already there under this name is
    not run again."""
    h = hashlib.sha256()
    _hash_folder(h, spec)
    h.update(how.encode() + b"\0")
    for s in members:
        h.update(json.dumps({k: s.get(k) for k in ("id", "sha256", "field", "skip", "metrics")},
                            sort_keys=True).encode())
    return h.hexdigest()[:16]


def only_blocks(members: list[dict], every: list[str], blocks: list[str]) -> list[dict]:
    """The samples of a part with their `metrics` limited to `blocks` (of the runner's metrics, `every`): an adapter
    runs a sample only for the metrics that its entry lists."""
    return [{**s, "metrics": [m for m in s.get("metrics", every) if m in blocks]} for s in members]


ENVIRONMENT = ("runtime", "platform", "packages")  # of a raw output, as the adapter reports them


def common(key: str, a: object, b: object) -> object | None:
    """What two outputs of one run have in common under a key of ENVIRONMENT, or None when they come from different
    environments. Only the version of Linux in the platform may differ, as the machine can be updated between two
    parts of a long run and no value depends on it; it is then left out: "Linux-6.18.44-x86_64-with-glibc2.36"
    becomes "Linux-x86_64-with-glibc2.36"."""
    if key == "platform":
        a, b = (re.sub(r"^Linux-.*-([^-]+-with-)", r"Linux-\1", str(t)) for t in (a, b))
    return a if a == b else None


def merge(parts: list[dict]) -> dict:
    """The raw outputs of the parts of one run as one raw output. The parts must come from the same environment and
    from the same runner, run in the same way; the inputs that they record are put together."""
    merged: dict = {"values": {}, "errors": {}}
    for raw in parts:
        made = made_of(raw)
        if made is None:
            raise SystemExit("a part of the run does not say what made it")
        if "made" not in merged:
            merged["made"] = {**made, "samples": dict(made["samples"])}
        else:
            for key, what in (("runner", "runner"), ("how", "way of running it")):
                if merged["made"][key] != made[key]:
                    raise SystemExit(f"the parts of the run differ in their {what}; start the run again")
            merged["made"]["samples"].update(made["samples"])
        for key in ENVIRONMENT:
            value = raw.get(key)
            if value == "" and merged.get(key):  # an adapter learns the runtime from its program, which was not started
                continue                         # for a part whose samples are not run for any of the metrics
            if merged.get(key, "") != "" and merged[key] != value:
                value = common(key, merged[key], value)
                if value is None:
                    raise SystemExit(f"the parts of the run differ in their {key}")
            merged[key] = value
        if "date" in raw:
            merged["date"] = max(str(raw["date"]), merged.get("date", ""))
        for key in ("values", "errors"):
            for metric, by_sample in (raw.get(key) or {}).items():
                merged[key].setdefault(metric, {}).update(by_sample)
    return merged


def _raw_to_add_to(path: Path, made: dict, blocks: list[str]) -> dict | None:
    """The raw output that some metrics are added to (--blocks), or None when there is none. Stops when it was not
    made by the same runner, in the same way and from the same input files as the new values (`made`)."""
    if not path.exists():
        return None
    before = read_raw(path)
    old = made_of(before)
    if old is None:
        problems = ["it does not say what made it"]
    else:
        problems = [f"the runner's {key} is another one" for key in differing(old["runner"], made["runner"])]
        if old["how"] != made["how"]:
            problems.append(f"it was run as {old['how']!r}, not as {made['how']!r}")
        changed = sorted(s for s in old["samples"].keys() & made["samples"].keys()
                         if old["samples"][s] != made["samples"][s])
        if changed:
            problems.append(f"the input files of these samples are other ones: {some(changed)}")
    if problems:
        raise SystemExit(f"{path}: {', '.join(blocks)} cannot be added to this raw output: {'; '.join(problems)}. "
                         "Run every metric again (without --blocks)")
    return before


def run_in_parts(runner_id: str, inputs: Path, output: Path, interpreter: str | None = None, *,
                 container: bool = False, jobs: int = 2, chunk_seconds: float = 60.0,
                 blocks: list[str] | None = None) -> None:
    """Run the adapter on the inputs in parts, `jobs` of them at a time, and write their outputs as one raw output.
    Each part is a folder with its own manifest and links to its files, and its output is kept beside the raw
    output (<runner>.parts/), named after the runner's folder and the inputs of the part: when a run is started
    again after it was interrupted, or after a part failed, the parts that are done are not run again. The values
    are those of a run in one piece, as an adapter treats each sample by itself.

    With `blocks`, only these metrics of the runner are run (the manifest of each part lists them for its samples),
    and their values take the place of those in the raw output that is already there, which keeps its other
    metrics: the metrics of a runner are run a few at a time, or one of them again. Both must come from the same
    environment, the same runner run in the same way (the same adapter and locked packages), and the same input
    files."""
    spec = load(runner_id)
    if container:
        check_container(spec)
    manifest = json.loads((inputs / "manifest.json").read_text(encoding="utf-8"))
    if blocks:
        unknown = sorted(set(blocks) - set(spec["metrics"]))
        if unknown:
            raise SystemExit(f"{runner_id}: runner.yaml has no metric {', '.join(unknown)}")
        manifest = {**manifest, "samples": only_blocks(manifest["samples"], list(spec["metrics"]), blocks)}
    how = how_run(spec, interpreter, container)
    if blocks:  # refused before the run, which may take hours, and once more after it
        try:
            _raw_to_add_to(output, made_by(spec, manifest["samples"], how), blocks)
        except OutputError as e:
            raise SystemExit(f"{runner_id}: {e}") from None
    parts_dir = output.parent / f"{runner_id}.parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    if not container and spec["environment"]["kind"] != "matlab" and interpreter is None:
        environment(runner_id)  # made once, before the parts start
    elif container:
        container_environment(spec)
    if spec["environment"]["kind"] == "matlab" or uses_source(spec):
        checkout(spec)
    todo = []
    for members in chunks(manifest["samples"], chunk_seconds):
        name = _fingerprint(spec, members, how)
        todo.append((name, members, parts_dir / f"{name}.json"))

    def one(part: tuple[str, list[dict], Path]) -> float:
        name, members, target = part
        if target.exists():
            try:
                if made_of(read_raw(target)) == made_by(spec, members, how):
                    return 0.0
            except OutputError:
                pass  # not one that the harness wrote: run it again
        folder = parts_dir / f"{name}.inputs"
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        for s in members:
            try:
                os.link(inputs / s["file"], folder / s["file"])
            except OSError:
                shutil.copyfile(inputs / s["file"], folder / s["file"])
        (folder / "manifest.json").write_text(json.dumps({**manifest, "samples": members}), encoding="utf-8")
        started = time.monotonic()
        try:
            run_whole(spec, folder, target, interpreter, container=container)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        return time.monotonic() - started

    failed = []
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = [(part, pool.submit(one, part)) for part in todo]
        for part, future in futures:
            try:
                seconds = future.result()
            except (subprocess.CalledProcessError, OSError, ValueError) as e:  # OutputError is a ValueError
                failed.append(f"{', '.join(s['id'] for s in part[1])}: {e}")
                continue
            if seconds:
                sound = sum(float(s.get("duration") or 0) for s in part[1])
                print(f"{runner_id}: part {part[0]} ({len(part[1])} samples, {sound:.0f} s of sound) in "
                      f"{seconds:.0f} s", flush=True)
    if failed:
        raise SystemExit(f"{runner_id}: {len(failed)} of {len(todo)} parts failed; the others are kept, so the "
                         "run can be started again:\n  " + "\n  ".join(failed))
    try:
        merged = merge([read_raw(target) for _, _, target in todo])
        before = _raw_to_add_to(output, merged["made"], blocks) if blocks else None
    except OutputError as e:
        raise SystemExit(f"{runner_id}: {e}") from None
    if before is not None:
        # The other metrics stay as they are in the raw output; these ones are replaced.
        for key in ENVIRONMENT:
            if before.get(key) != merged.get(key):
                merged[key] = common(key, before.get(key), merged.get(key))
                if merged[key] is None:
                    raise SystemExit(f"{runner_id}: the raw output that is there was made with another {key}; run "
                                     "every metric again (without --blocks)")
        for key in ("values", "errors"):
            kept = {m: x for m, x in (before.get(key) or {}).items() if m not in blocks}
            merged[key] = {**kept, **{m: x for m, x in merged[key].items() if m in blocks}}
        merged["made"]["samples"] = {**before["made"]["samples"], **merged["made"]["samples"]}
    write_file(output, json.dumps(merged))


def _quoted(path: Path) -> str:
    """A path inside a MATLAB string (between single quotes)."""
    text = str(path.resolve())
    if "'" in text:
        raise SystemExit(f"a path with a quote cannot be given to MATLAB: {text}")
    return text


def matlab_call(spec: dict, inputs: Path, output: Path) -> str:
    """The MATLAB statement that runs a MATLAB runner's adapter (in its folder) on the inputs: the project's source
    is fetched first (`checkout`)."""
    output.parent.mkdir(parents=True, exist_ok=True)
    return spec["call"].format(inputs=_quoted(inputs), output=_quoted(output), source=_quoted(checkout(spec)))


# --- Containers --------------------------------------------------------------------------------------------------

CLEAN_ENV = {"OMP_NUM_THREADS": "1", "MPLBACKEND": "Agg"}
# Registries that serve the same images as Docker Hub (an image pinned by digest is the same wherever it comes
# from): used when Docker Hub refuses a pull, as it does when too many come from one address.
MIRRORS = ("mirror.gcr.io/", "public.ecr.aws/docker/")
# What the adapter may do in its container: read the inputs and the runner's folder, write its output, use
# /tmp; no network, no capabilities, no new privileges, a bounded number of processes (and memory: `memory`).
LOCKED = ["--network", "none", "--read-only", "--tmpfs", "/tmp:rw,size=2g", "--cap-drop", "ALL",
          "--security-opt", "no-new-privileges", "--pids-limit", "512",
          "--user", "65534:65534", "-e", "HOME=/tmp", "-e", "MPLCONFIGDIR=/tmp"]
# The memory of a container in GB, and the most that a runner.yaml can ask for: the machines of the Validation
# workflow have 16.
MEMORY, MOST_MEMORY = 8, 14


def _docker(*args: str, **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], check=True, **kwargs)


def _downloads() -> list[str]:
    """Options of the containers that download (to install packages or build): the proxy and the certificate
    bundle of the machine they run on, when it has them (GitHub's runners have neither). The containers that run
    the adapters have no network at all."""
    options: list[str] = []
    bundle = os.environ.get("PIP_CERT") or os.environ.get("SSL_CERT_FILE")
    if bundle and Path(bundle).is_file():
        inside = "/etc/ssl/certs/lisqm-bundle.pem"
        options += ["-v", f"{bundle}:{inside}:ro"]
        for name in ("PIP_CERT", "SSL_CERT_FILE", "CARGO_HTTP_CAINFO", "GIT_SSL_CAINFO"):
            options += ["-e", f"{name}={inside}"]
    proxied = False
    for name in ("HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "https_proxy", "http_proxy", "no_proxy"):
        if os.environ.get(name):
            options += ["-e", f"{name}={os.environ[name]}"]
            proxied = proxied or "PROXY" in name.upper() and any(
                host in os.environ[name] for host in ("127.0.0.1", "localhost")) and "NO_" not in name.upper()
    if proxied:  # a proxy on this machine is reached from the container through the machine's network
        options += ["--network", "host"]
    return options


def image(ref: str) -> str:
    """A local copy of an image pinned by digest (name:tag@sha256:...): the reference that it was pulled under."""
    if "@sha256:" not in ref:
        raise SystemExit(f"{ref}: an image must be pinned by its digest")
    name = ref if "/" in ref.split(":")[0] else f"library/{ref}"
    candidates = [ref] + [f"{mirror}{name}" for mirror in MIRRORS]
    for candidate in candidates:
        if subprocess.run(["docker", "image", "inspect", candidate], capture_output=True).returncode == 0:
            return candidate
    for candidate in candidates:
        if subprocess.run(["docker", "pull", "-q", candidate]).returncode == 0:
            return candidate
    raise SystemExit(f"{ref} could not be pulled from Docker Hub or its mirrors")


def container_environment(spec: dict, cache: Path = CACHE) -> tuple[str, Path]:
    """The runner's image and a virtual environment with exactly the locked packages, made in a container of that
    image (once per lock file and image and, for a project that is built, commit and recipe). Installing wheels runs
    none of their code; for the packages of a Julia runner, see `_install_julia`. The file `installed`, written last,
    says that it is complete."""
    env = spec["environment"]
    ref = image(env["image"])
    julia = env["kind"] == "julia"
    files = b"".join((spec["dir"] / name).read_bytes() for name in (JULIA_FILES if julia else [env["requirements"]]))
    digest = hashlib.sha256(files + env["image"].encode() + _build_key(spec)).hexdigest()[:12]
    where = (cache / "containers" / f"{spec['id']}-{digest}").resolve()
    venv = where / "venv"
    done = where / "installed"
    if not done.exists():
        if where.exists():
            shutil.rmtree(where)
        venv.mkdir(parents=True)
        if julia:
            _install_julia(spec, ref, venv, cache)
            done.write_text(ref + "\n", encoding="utf-8")
            return ref, venv
        mounts = ["-v", f"{venv}:/venv", "-v", f"{spec['dir'].resolve()}:/runner:ro"]
        steps = ["python -m venv /venv",
                 f"/venv/bin/pip install -q --disable-pip-version-check --no-deps --only-binary=:all: --require-hashes -r /runner/{env['requirements']}"]
        if env.get("build"):
            built = container_build(spec, cache)
            mounts += ["-v", f"{built.parent}:/built:ro"]
            inside = shlex.quote(f"/built/{built.name}")  # the build chose the name of a wheel
            steps.append(f"install -m 755 {inside} /venv/bin/" if env["build"].get("program") else
                         f"/venv/bin/pip install -q --disable-pip-version-check --no-deps {inside}")
        _docker("run", "--rm", *_downloads(), *mounts, ref, "sh", "-c", " && ".join(steps))
        done.write_text(ref + "\n", encoding="utf-8")
    return ref, venv


# Julia's settings in a container. Its packages are in /venv/depot (and those that come with Julia where the last
# colon stands), the locked environment in /venv/project. The package manager takes them from their repositories,
# not from Julia's package server, and compiles them only when it is told to.
JULIA_ENV = {"JULIA_DEPOT_PATH": "/venv/depot:", "JULIA_PROJECT": "/venv/project", "JULIA_PKG_SERVER": "",
             "JULIA_PKG_PRECOMPILE_AUTO": "0"}


def _julia(spec: dict, ref: str, folder: Path, cache: Path, code: str, *options: str, **kwargs) -> None:
    """Run a statement of Julia's package manager in a container of the runner's image, on the environment in
    `folder` (/venv), with the registry at the commit that runner.yaml names."""
    commit = spec["environment"]["registry"]
    registry = _at_commit(cache / "src" / f"julia-registry-{commit[:12]}", REGISTRY, commit, spec["id"])
    variables = [x for k, v in JULIA_ENV.items() for x in ("-e", f"{k}={v}")]
    _docker("run", "--rm", *options, *variables, "-v", f"{folder.resolve()}:/venv",
            "-v", f"{registry.resolve()}:/venv/depot/registries/General:ro", ref,
            "julia", "--startup-file=no", "-e", f"import Pkg; {code}", **kwargs)


def _install_julia(spec: dict, ref: str, venv: Path, cache: Path) -> None:
    """Install the packages of a Julia runner's lock file, in two containers. The first fetches them: each from the
    repository that the registry names, checked against the checksum in the lock file, and the libraries that come
    with some of them, checked against the checksums in these packages; it runs no build script. The second compiles
    them, which runs code of theirs, with no network. It leaves out what it cannot compile without the network, a
    package that the others only need on request (MKL for FFTW.jl)."""
    (venv / "project").mkdir()
    for name in JULIA_FILES:
        shutil.copyfile(spec["dir"] / name, venv / "project" / name)
    _julia(spec, ref, venv, cache,
           "Pkg.instantiate(; update_registry=false, allow_build=false, allow_autoprecomp=false)", *_downloads())
    _julia(spec, ref, venv, cache, "Pkg.precompile()", "--network", "none", "--cap-drop", "ALL",
           "--security-opt", "no-new-privileges")


def _lock_julia(spec: dict, cache: Path = CACHE) -> Path:
    """Resolve the packages of a Julia runner's Project.toml, which is written by hand, to exact versions of the
    registry at the commit that runner.yaml names, and write Manifest.toml with the checksum of each. The package
    manager reads the packages to do this, and runs none of their code."""
    tmp = Path(tempfile.mkdtemp())
    try:
        project = tmp / "project"
        project.mkdir()
        shutil.copyfile(spec["dir"] / "Project.toml", project / "Project.toml")
        _julia(spec, image(spec["environment"]["image"]), tmp, cache, "Pkg.resolve()", *_downloads(),
               stderr=subprocess.PIPE, text=True)
        shutil.copyfile(project / "Manifest.toml", spec["dir"] / "Manifest.toml")
    except subprocess.CalledProcessError as e:
        print(e.stderr, file=sys.stderr, end="")
        raise
    finally:
        # The container writes as root: what only root can delete (on GitHub, all of it) stays in the temporary folder.
        shutil.rmtree(tmp, ignore_errors=True)
    return spec["dir"] / "Manifest.toml"


def _binaries(recipe: dict, cache: Path) -> Path:
    """The build tools named in the recipe's `binaries`, each taken from an archive (a wheel) checked against its
    SHA-256: a folder with the executables, to mount in the build container. They are only unpacked here."""
    digest = hashlib.sha256(json.dumps(recipe.get("binaries", []), sort_keys=True).encode()).hexdigest()[:12]
    folder = (cache / "containers" / f"tools-{digest}").resolve()
    for tool in recipe.get("binaries", []):
        target = folder / tool["name"]
        if target.exists():
            continue
        archive = _download(tool["url"], tool["sha256"], cache)
        folder.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as z:
            target.write_bytes(z.read(tool["member"]))
        target.chmod(0o755)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def container_build(spec: dict, cache: Path = CACHE) -> Path:
    """Build a project that is not published as a package from its source at the pinned commit, in a container of
    the build image with the pinned tools; return the wheel or, for a recipe with `program`, that program. The build
    has network access, to fetch the locked dependencies; the checkout it starts from and the runner's folder
    (/runner) are only read. What it leaves is in the folder `wheel`; the file `built` beside it, out of reach of
    the build and written last, says that it is complete: a folder without it (a build that was cut off, or one made
    before this file was written) is removed and built again."""
    recipe = spec["environment"]["build"]
    src = checkout(spec, cache).resolve()
    key = hashlib.sha256(_build_key(spec)).hexdigest()[:12]
    where = (cache / "containers" / f"{spec['id']}-wheel-{key}").resolve()
    out = where / "wheel"
    done = where / "built"
    if done.exists():
        return _built(spec, out)
    if where.exists():
        shutil.rmtree(where)
    out.mkdir(parents=True)
    tools = _binaries(recipe, cache)
    command = " ".join(part.format(out="/out") for part in recipe["command"])
    _docker("run", "--rm", *_downloads(), "-v", f"{src}:/source:ro", "-v", f"{tools}:/tools:ro",
            "-v", f"{spec['dir'].resolve()}:/runner:ro", "-v", f"{out}:/out", image(recipe["image"]),
            "sh", "-c", f"cp -r /source /build && cd /build && PATH=/tools:$PATH {command}")
    built = _built(spec, out)
    done.write_text(built.name + "\n", encoding="utf-8")
    return built


def _built(spec: dict, folder: Path) -> Path:
    """What a build left in its folder: the program that the recipe names, else the one wheel."""
    program = spec["environment"]["build"].get("program")
    if program:
        path = folder / program
        if not path.is_file() or path.is_symlink():
            raise SystemExit(f"{spec['id']}: the build left no program {program}")
        return path
    wheels = sorted(p for p in folder.glob("*.whl") if p.is_file() and not p.is_symlink())
    if len(wheels) != 1:
        raise SystemExit(f"{spec['id']}: the build left {len(wheels)} wheels")
    return wheels[0]


def check_container(spec: dict) -> None:
    """Stops for a runner that cannot run in a container (MATLAB)."""
    kind = spec["environment"]["kind"]
    if kind == "matlab":
        raise SystemExit(f"{spec['id']}: a {kind} runner is run in the Validation workflow or with "
                         f"--interpreter (see validation/README.md)")


def memory(spec: dict) -> int:
    """The memory of the runner's container, in GB: `memory` of runner.yaml, 8 when it gives none. It bounds the run
    and changes no value, so it is not part of what a raw output records (`made`)."""
    value = spec.get("memory", MEMORY)
    if type(value) is not int or not 1 <= value <= MOST_MEMORY:
        raise SystemExit(f"{spec['id']}: `memory` is a whole number of GB from 1 to {MOST_MEMORY}, not {value!r}")
    return value


def run_in_container(spec: dict, inputs: Path, cache: Path = CACHE) -> dict:
    """Run the adapter in a locked container: the inputs and the runner's folder read-only, an empty folder for
    its output, no network. Return what it wrote."""
    check_container(spec)
    bound = ["--memory", f"{memory(spec)}g"]
    ref, venv = container_environment(spec, cache)
    work = Path(tempfile.mkdtemp(prefix=f"{spec['id']}-out-"))
    try:
        os.chmod(work, 0o777)  # written by the container's unprivileged user
        mounts = ["-v", f"{inputs.resolve()}:/inputs:ro", "-v", f"{spec['dir'].resolve()}:/runner:ro",
                  "-v", f"{venv}:/venv:ro", "-v", f"{work}:/out"]
        if uses_source(spec):  # the project's source at the pinned commit, read-only
            mounts += ["-v", f"{checkout(spec, cache).resolve()}:/source:ro"]
        named, interpreter = CLEAN_ENV, "/venv/bin/python"
        if spec["environment"]["kind"] == "julia":  # it can write to the first folder of its path only
            named = {**CLEAN_ENV, **JULIA_ENV, "JULIA_DEPOT_PATH": "/tmp/depot:/venv/depot:"}
            interpreter = "julia"
        variables = [x for k, v in named.items() for x in ("-e", f"{k}={v}")]
        command = [part.format(interpreter=interpreter, source="/source") for part in spec["command"]]
        _docker("run", "--rm", *LOCKED, *bound, *variables, *mounts, "-w", "/runner", ref, *command, "/inputs",
                "/out/raw.json")
        return read_raw(work / "raw.json")
    finally:
        shutil.rmtree(work, ignore_errors=True)
