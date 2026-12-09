#!/usr/bin/env python3
"""LISQM's own runs of the listed implementations (see validation/README.md).

    python validation/run.py sounds                  # make LISQM's own signals: validation/sounds/ (kept in git)
    python validation/run.py prepare                 # make the inputs: .cache/validation/inputs/
    python validation/run.py lock mosqito            # pin a Python runner's environment (requirements.txt)
    python validation/run.py run mosqito             # run one runner on the inputs: .cache/validation/raw/
    python validation/run.py run mosqito --container # the same in locked containers, as the workflow does
    python validation/run.py run sqat --interpreter octave   # a MATLAB runner, in GNU Octave
    python validation/run.py collect mosqito         # check its output, write data/validation/results/
    python validation/run.py all                     # prepare, run and collect every Python runner
    python validation/run.py status                  # runners behind the latest release of their project

The harness needs NumPy, SciPy and PyYAML (validation/requirements.txt). It never imports the code of a listed
project: each runner runs in its own environment, started with a clean set of environment variables.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lisqm_validation import CACHE, collect, prepare, runners, status  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["sounds", "prepare", "lock", "run", "collect", "all", "list", "matrix", "matlab", "status"])
    parser.add_argument("runner", nargs="*", help="runner ids (default: every runner)")
    parser.add_argument("--inputs", type=Path, default=CACHE / "inputs", help="prepared inputs")
    parser.add_argument("--raw", type=Path, default=CACHE / "raw", help="raw outputs of the runners")
    parser.add_argument("--interpreter", help="run the adapter with this interpreter instead of a local venv")
    parser.add_argument("--container", action="store_true",
                        help="install and run in locked containers (Docker), as the Validation workflow does")
    parser.add_argument("--only", nargs="*", help="prepare only these samples")
    parser.add_argument("--report", type=Path, help="status: write the report to this Markdown file")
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
        # The Validation workflow's MATLAB step: the release to set up, and the statement for MathWorks' run-command
        # action (in the runner's folder; the project's source is checked out at the pinned commit first).
        if len(chosen) != 1 or runners.load(chosen[0])["environment"]["kind"] != "matlab":
            raise SystemExit("matlab: give the id of one MATLAB runner")
        spec = runners.load(chosen[0])
        call = runners.matlab_call(spec, args.inputs, args.raw / f"{spec['id']}.json")
        print(f"release={spec['environment']['release']}")
        print(f"command=cd('{spec['dir'].resolve()}'); {call}")
    if args.command == "status":
        report = status.report()
        if args.report:
            args.report.write_text(report, encoding="utf-8")
        print(report, end="")
    if args.command == "sounds":
        written = prepare.write_sounds()
        print(f"{len(written)} signals in {prepare.SOUNDS}")
    if args.command in ("prepare", "all"):
        problems = prepare.check_sounds()
        if problems:
            raise SystemExit("\n".join(problems))
        manifest = prepare.prepare(args.inputs, only=args.only)
        print(f"{len(manifest['samples'])} inputs in {args.inputs} (set {manifest['set_sha256'][:12]})")
    if args.command == "lock":
        for r in chosen:
            print(runners.lock(r))
    if args.command in ("run", "all"):
        for r in chosen:
            if args.command == "all" and runners.load(r)["environment"]["kind"] != "python":
                print(f"{r}: skipped here ({runners.load(r)['environment']['kind']} runs in the workflow)")
                continue
            runners.run(r, args.inputs, args.raw / f"{r}.json", args.interpreter, container=args.container)
            print(f"{r}: raw output in {args.raw / (r + '.json')}")
    if args.command in ("collect", "all"):
        for r in chosen:
            raw = args.raw / f"{r}.json"
            if raw.exists():
                print(collect.collect(r, raw, args.inputs / "manifest.json"))


if __name__ == "__main__":
    main()
