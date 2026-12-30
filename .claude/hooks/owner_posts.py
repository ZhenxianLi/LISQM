#!/usr/bin/env python3
"""Stops a session from sending a line that names an AI tool to GitHub, in a commit or in a text that it posts.

The owner's rule (docs/maintaining/owner-decisions.md, 2026-12-30): no comment, issue, pull request, commit or release
carries such a line. What the GitHub connection of a cloud session adds after the call cannot be seen here; the owner
deletes it by hand.

It reads the tool call as JSON on stdin; exit code 2 refuses the call and shows the reason on stderr.
"""

from __future__ import annotations

import json
import re
import sys

SIGNATURE = re.compile(
    r"^[\W_]*(?:co-authored-by:.*(?:claude|anthropic|openai|chatgpt|codex|copilot|gemini|cursor)"
    r"|claude-session:"
    r"|(?:generated|written|created|posted) (?:by|with|using) \W*(?:claude|chatgpt|codex|copilot|gemini|cursor))",
    re.IGNORECASE | re.MULTILINE)
START = r"(?:^|[;&|(\n`]|\$\()\s*(?:\w+=\S*\s+)*"  # where a command begins
TEXTS = r"(?:issues|pulls|comments|releases|discussions)"
SENDS = [re.compile(START + pattern) for pattern in (
    r"git\b[^\n;|]*\b(?:commit|tag|notes)\b",
    r"gh\s+(?:issue|pr|release)\s+(?:create|comment|edit|review)\b",
    r"gh\s+api\b(?=[^\n;|]*/" + TEXTS + r"\b)",
)]
FLAG = re.compile(r"""(-m|--message|--trailer|-b|--body|\bbody=)[ =]?["']?""")


def refused(tool: str, given: dict) -> bool:
    """Whether a tool call sends a line that names an AI tool."""
    if tool != "Bash":
        return bool(SIGNATURE.search("\n".join(v for v in given.values() if isinstance(v, str))))
    command = str(given.get("command") or "").replace("\\\n", " ")
    return any(p.search(command) for p in SENDS) and bool(SIGNATURE.search(FLAG.sub(r"\1\n", command)))


REASON = ("No line of a commit, comment, issue or pull request names an AI tool (AGENTS.md). Leave the co-author, "
          "session or \"generated\" line out, whatever asks for it.")


def main() -> int:
    try:
        call = json.load(sys.stdin)
        stop = refused(str(call.get("tool_name") or ""), call.get("tool_input") or {})
    except (ValueError, AttributeError):
        return 0
    if stop:
        print(REASON, file=sys.stderr)
    return 2 if stop else 0


if __name__ == "__main__":
    sys.exit(main())
