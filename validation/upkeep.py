#!/usr/bin/env python3
"""Keeps the validation up to date with the projects (docs/maintaining/validation.md, "New versions"). The steps of
.github/workflows/upkeep.yml, which the Review workflow calls.
What each step does is described in validation/lisqm_validation/upkeep.py.

    python validation/upkeep.py plan --out DIR [RUNNER | RUNNER@VERSION …]
    python validation/upkeep.py judge --state DIR --raw DIR --inputs DIR --logs DIR --out DIR
    python validation/upkeep.py publish --state DIR --raw DIR --inputs DIR --run-url URL --out DIR
    python validation/upkeep.py summary --state DIR            # what became of each runner, in Markdown

`plan` with a version of one's choice is for a trial. No step runs code of a project; `plan` locks packages, which
only resolves their versions.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "scripts")]

from lisqm_validation import upkeep  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["plan", "judge", "publish", "summary"])
    parser.add_argument("runner", nargs="*", help="plan: only these runners (default: every one that is behind)")
    for name in ("state", "raw", "inputs", "logs", "out"):
        parser.add_argument(f"--{name}", type=Path)
    parser.add_argument("--run-url", default="")
    args = parser.parse_args()

    if args.command == "plan":
        state = upkeep.plan(args.runner, datetime.now(timezone.utc).strftime("%Y-%m-%d"))
        upkeep.save_state(state, args.out)
        run = [i["runner"] for i in state["items"] if not i["verdict"] and not i["decision"]]
        upkeep.set_output(any="true" if state["items"] else "false", runners=" ".join(run),
                          problem=upkeep.one_line(state["problem"], 300))
    else:
        state = upkeep.load_state(args.state)
    if args.command == "judge":
        upkeep.judge(state, args.raw, args.inputs, args.logs)
        upkeep.save_state(state, args.out)
        upkeep.set_output(open="true" if upkeep.open_items(state) else "false")
    if args.command == "publish":
        from review_guard import bump_version

        result = upkeep.publish(state, args.raw, args.inputs, args.run_url, bump_version)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "result.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        upkeep.set_output(version=result["version"], title=result["title"])
    if args.command in ("plan", "judge", "summary"):
        print(upkeep.summary(state), file=sys.stdout if args.command == "summary" else sys.stderr)


if __name__ == "__main__":
    main()
