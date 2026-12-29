#!/usr/bin/env python3
"""LISQM's own runs of the listed implementations (see validation/README.md).

    python validation/run.py sounds                  # make LISQM's own signals: validation/sounds/ (kept in git)
    python validation/run.py prepare                 # make the inputs: .cache/validation/inputs/
    python validation/run.py lock mosqito            # pin a Python runner's environment (requirements.txt)
    python validation/run.py run mosqito             # run one runner on the inputs: .cache/validation/raw/
    python validation/run.py run mosqito --container # the same in locked containers, as the workflow does
    python validation/run.py run mosqito --container --jobs 4   # in parts, four at a time; can be started again
    python validation/run.py run sqat --interpreter octave   # a MATLAB runner, in GNU Octave
    python validation/run.py stamp sqat --interpreter matlab   # record what made MATLAB's output (workflow only)
    python validation/run.py show mosqito            # the values of its raw output; writes nothing
    python validation/run.py compare mosqito         # its values against the published ones; writes nothing
    python validation/run.py collect mosqito         # check its output, write data/validation/results/
    python validation/run.py all                     # prepare, run and collect every Python runner
    python validation/run.py status                  # runners behind the latest release of their project

The harness needs NumPy, SciPy and PyYAML (validation/requirements.txt); `list`, `matrix`, `matlab`, `stamp`,
`lock`, `run`, `show` and `status` need only PyYAML. `run` and `all` make one run of a runner at a time per cache: a second
run of the same runner stops. `stamp` is only for a MATLAB runner that was started outside `run`, right after it
and in the same job; `run` records by itself what made its output. The harness never imports the code of a listed
project: each runner runs in its own environment, started with a clean set of environment variables.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# prepare and collect need NumPy and SciPy: they are imported only by the commands that use them.
from lisqm_validation import CACHE, runners, status  # noqa: E402


def raw_output(raw: Path, runner_id: str, chosen: list[str]) -> Path:
    """--raw: one runner's raw output (a .json file), or the folder that holds <runner>.json."""
    if raw.suffix != ".json":
        return raw / f"{runner_id}.json"
    if len(chosen) > 1:
        raise SystemExit("--raw: give a folder, not a file, for more than one runner")
    return raw


def manifest_path(inputs: Path) -> Path:
    path = inputs / "manifest.json"
    if not path.exists():
        raise SystemExit(f"no prepared inputs in {inputs} (python validation/run.py prepare --inputs {inputs})")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["sounds", "prepare", "lock", "run", "show", "collect", "compare", "all",
                                            "list", "matrix", "matlab", "stamp", "status"])
    parser.add_argument("runner", nargs="*", help="runner ids (default: every runner)")
    parser.add_argument("--inputs", type=Path, default=CACHE / "inputs", help="prepared inputs")
    parser.add_argument("--raw", type=Path, default=CACHE / "raw",
                        help="raw outputs of the runners: their folder, or one runner's file")
    parser.add_argument("--interpreter", help="run the adapter with this interpreter instead of a local venv")
    parser.add_argument("--container", action="store_true",
                        help="install and run in locked containers (Docker), as the Validation workflow does")
    parser.add_argument("--only", nargs="*", help="prepare only these samples")
    parser.add_argument("--jobs", type=int,
                        help="run: this many parts of the inputs at a time (default: `jobs` of runner.yaml, else the "
                             "whole set in one piece; a run in parts can be started again)")
    parser.add_argument("--parts", action="store_true",
                        help="run: in parts with one job too (one part at a time, where a part needs much memory)")
    parser.add_argument("--chunk-seconds", type=float, default=60.0,
                        help="run --jobs: the most sound in one part, in seconds (default 60)")
    parser.add_argument("--blocks", nargs="*",
                        help="run: only these metrics of the runner; the raw output keeps its other metrics")
    parser.add_argument("--report", type=Path, help="status: write the report to this Markdown file")
    parser.add_argument("--tolerance", type=float, default=1e-6,
                        help="compare: the relative difference up to which two values agree (default 1e-6)")
    args = parser.parse_args()
    chosen = args.runner or runners.ids()

    if args.command == "list":
        for r in runners.ids():
            spec = runners.load(r)
            print(f"{r:24} {spec['project']} {spec['version']} ({spec['environment']['kind']})")
    if args.command == "matrix":
        # The Validation workflow's jobs, one per runner: runners=[{"id": ..., "kind": ...}, ...]
        for r in chosen:
            runners.load(r)  # an unknown id stops here
        print("runners=" + json.dumps([{"id": r, "kind": runners.load(r)["environment"]["kind"]} for r in chosen]))
    if args.command == "matlab":
        # The Validation workflow's MATLAB step: the release and the products to set up, and the statement for
        # MathWorks' run-command action (in the runner's folder; the project's source is checked out at the pinned
        # commit first).
        if len(chosen) != 1 or runners.load(chosen[0])["environment"]["kind"] != "matlab":
            raise SystemExit("matlab: give the id of one MATLAB runner")
        spec = runners.load(chosen[0])
        call = runners.matlab_call(spec, args.inputs, raw_output(args.raw, spec["id"], chosen))
        print(f"release={spec['environment']['release']}")
        print(f"products={' '.join(spec['environment'].get('products', []))}")
        print(f"command=cd('{spec['dir'].resolve()}'); {call}")
    if args.command == "stamp":
        # The Validation workflow, after its MATLAB step: the record that `run` adds to the outputs it makes.
        if len(chosen) != 1 or not args.interpreter:
            raise SystemExit("stamp: give the id of one MATLAB runner and --interpreter, which ran it")
        raw = raw_output(args.raw, chosen[0], chosen)
        runners.stamp(chosen[0], manifest_path(args.inputs).parent, raw, args.interpreter)
        print(f"{chosen[0]}: {raw} says what made it")
    if args.command == "status":
        report = status.report()
        if args.report:
            args.report.write_text(report, encoding="utf-8")
        print(report, end="")
    if args.command == "sounds":
        from lisqm_validation import prepare
        written = prepare.write_sounds()
        print(f"{len(written)} signals in {prepare.SOUNDS}")
    if args.command in ("prepare", "all"):
        from lisqm_validation import prepare
        problems = prepare.check_sounds()
        if problems:
            raise SystemExit("\n".join(problems))
        prepared = prepare.prepare(args.inputs, only=args.only)
        print(f"{len(prepared['samples'])} inputs in {args.inputs} (set {prepared['set_sha256'][:12]})")
    if args.command == "lock":
        for r in chosen:
            print(runners.lock(r))
    if args.command in ("run", "all"):
        for r in chosen:
            kind = runners.load(r)["environment"]["kind"]
            if args.command == "all" and kind != "python" and not (kind == "julia" and args.container):
                print(f"{r}: skipped here ({kind} runs in the workflow)")
                continue
            raw = raw_output(args.raw, r, chosen)
            named = runners.load(r).get("jobs")  # a runner that names its jobs runs in parts, also one at a time
            with runners.locked(r):
                runners.run(r, args.inputs, raw, args.interpreter, container=args.container,
                            jobs=args.jobs or int(named or 1), chunk_seconds=args.chunk_seconds, blocks=args.blocks,
                            parts=args.parts or bool(named))
            print(f"{r}: raw output in {raw}")
    if args.command in ("collect", "all"):
        from lisqm_validation import collect
        for r in chosen:
            raw = raw_output(args.raw, r, chosen)
            if raw.exists():
                print(collect.collect(r, raw, manifest_path(args.inputs)))
    if args.command == "show":
        for r in chosen:
            print(runners.shown(runners.read_raw(raw_output(args.raw, r, chosen))), end="")
    if args.command == "compare":
        # A runner's values, derived from its raw output as collect derives them, against its published results.
        from lisqm_validation import collect
        agree = True
        for r in chosen:
            runners.load(r)  # an unknown id stops here
            raw = raw_output(args.raw, r, chosen)
            if not raw.exists():
                print(f"{r}: no raw output in {raw}")
                agree = False
                continue
            report, same = collect.compare(r, raw, manifest_path(args.inputs), args.tolerance)
            print(report, end="")
            agree = agree and same
        if not agree:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
