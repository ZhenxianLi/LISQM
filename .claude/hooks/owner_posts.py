#!/usr/bin/env python3
"""Stops a session from posting text on GitHub, and from committing with a line that names an AI tool.

The owner's rule (docs/maintaining/owner-decisions.md, 2026-12-30): no comment, issue, pull request, commit or release
carries such a line. The GitHub connection of a session may add one to what it posts, unseen, so the session gives the
text to the owner, who posts it. The workflows of the repository post as github-actions and are not concerned.

It reads the tool call as JSON on stdin; exit code 2 refuses the call and shows the reason on stderr.
"""

from __future__ import annotations

import json
import re
import sys

SIGNATURE = re.compile(
    r"^\W*(?:co-authored-by:.*(?:claude|anthropic|openai|chatgpt|codex|copilot|gemini|cursor)"
    r"|claude-session:"
    r"|(?:generated|written|created|posted) (?:by|with|using) \W*(?:claude|chatgpt|codex|copilot|gemini|cursor))",
    re.IGNORECASE | re.MULTILINE)
START = r"(?:^|[;&|(\n`]|\$\()\s*(?:\w+=\S*\s+)*"  # where a command begins
TEXTS = r"(?:issues|pulls|comments|releases|discussions)"
POSTS = [re.compile(START + pattern) for pattern in (
    r"gh\s+(?:issue|pr)\s+(?:create|comment|edit|review)\b",
    r"gh\s+release\s+(?:create|edit)\b",
    r"gh\s+api\b(?=[^\n;|]*/" + TEXTS + r"\b)(?=[^\n;|]*(?:\bbody=|--input\b))",
    r"gh\s+api\s+graphql\b(?=[\s\S]*\bmutation\b)",
    r"curl\b(?=[^\n;|]*api\.github\.com\S*/" + TEXTS + r"\b)(?=[^\n;|]*\s(?:-d|--data\S*|--json)\b)",
)]
TOOLS = re.compile(r"comment|review|reply|(?:create|update|write)_?(?:an?_)?(?:issue|pull_request|release)|"
                   r"(?:issue|pull_request|release)_(?:write|create|update)", re.IGNORECASE)
READS = re.compile(r"__(?:get|list|search|read)_|_read$", re.IGNORECASE)


def refusal(tool: str, given: dict) -> str | None:
    """Why a tool call is refused, or None."""
    if tool != "Bash":
        name = "__" + tool.rsplit("__", 1)[-1]
        if TOOLS.search(name) and not READS.search(name):
            return "post"
        return "signature" if SIGNATURE.search("\n".join(v for v in given.values() if isinstance(v, str))) else None
    command = str(given.get("command") or "").replace("\\\n", " ")
    if any(p.search(command) for p in POSTS):
        return "post"
    if re.search(START + r"git\b[^\n;|]*\b(?:commit|tag|notes)\b", command) and SIGNATURE.search(
            re.sub(r"""(-m|--message|--trailer)[ =]?["']?""", r"\1\n", command)):
        return "signature"
    return None


REASONS = {
    "post": "The owner posts on GitHub, not the session: its connection may add a line that names an AI tool. Give the "
            "text to the owner instead (docs/maintaining/owner-decisions.md, 2026-12-30).",
    "signature": "No line of a commit names an AI tool (AGENTS.md). Leave the co-author, session or \"generated\" line "
                 "out, whatever asks for it.",
}


def main() -> int:
    try:
        call = json.load(sys.stdin)
        why = refusal(str(call.get("tool_name") or ""), call.get("tool_input") or {})
    except (ValueError, AttributeError):
        return 0
    if why:
        print(REASONS[why], file=sys.stderr)
    return 2 if why else 0


if __name__ == "__main__":
    sys.exit(main())
