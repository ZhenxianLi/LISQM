"""Tests of the owner's rule that nothing on GitHub names an AI tool: .claude/ and the messages of the commits."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / ".claude" / "hooks" / "owner_posts.py"
spec = importlib.util.spec_from_file_location("owner_posts", HOOK)
OP = importlib.util.module_from_spec(spec)
spec.loader.exec_module(OP)
TRAILER = "Co-Authored-By: Claude <noreply@anthropic.com>"


class RulesTest(unittest.TestCase):
    def test_posts_are_refused(self) -> None:
        for command in ("gh issue comment 9 --body-file reply.md", "cd x && gh pr create --title a --body b",
                        "gh api repos/a/b/issues/9/comments -f body='Thank you'",
                        "gh api -X PATCH repos/a/b/issues/comments/1 \\\n  -F body=@reply.md",
                        "GH_REPO=a/b gh api repos/a/b/pulls/3/reviews --input review.json",
                        "gh release create v1.0.0",
                        "curl -X POST https://api.github.com/repos/a/b/issues/9/comments -d @x.json"):
            self.assertEqual(OP.refusal("Bash", {"command": command}), "post", command)
        for tool in ("mcp__github__add_issue_comment", "mcp__github__issue_write", "mcp__github__create_pull_request",
                     "mcp__plugin_x_github__pull_request_review_write"):
            self.assertEqual(OP.refusal(tool, {}), "post", tool)

    def test_everything_else_passes(self) -> None:
        for command in ("gh api repos/a/b/issues/9/comments --jq '.[].body'", "gh api repos/a/b/issues/10 --jq .body",
                        "gh api -X POST repos/a/b/actions/workflows/review.yml/dispatches -f ref=main",
                        "git push origin HEAD:main", "git commit -q -m 'soneflow 0.6.0, whose commits name an AI tool'",
                        "grep -n 'gh issue comment' .github/workflows/review.yml"):
            self.assertIsNone(OP.refusal("Bash", {"command": command}), command)
        for tool in ("mcp__github__get_issue_comments", "mcp__github__list_issues", "mcp__github__issue_read"):
            self.assertIsNone(OP.refusal(tool, {}), tool)

    def test_signed_commits_are_refused(self) -> None:
        for command in (f'git commit -m "Fix\n\n{TRAILER}"', f'git commit -m Fix -m "{TRAILER}"',
                        f'git commit --trailer "{TRAILER}"', "git commit -F - <<'E'\nFix\n\nClaude-Session: https://x\nE",
                        'git commit -m "Fix\n\n🤖 Generated with [Claude Code](https://x)"'):
            self.assertEqual(OP.refusal("Bash", {"command": command}), "signature", command)

    def test_the_hook_as_it_is_called(self) -> None:
        for command, code in (("gh pr comment 1 -b x", 2), ("ls", 0)):
            call = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
            run = subprocess.run([sys.executable, "-I", str(HOOK)], input=call, capture_output=True, text=True)
            self.assertEqual((run.returncode, bool(run.stderr)), (code, bool(code)))

    def test_settings(self) -> None:
        settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["attribution"], {"commit": "", "pr": "", "sessionUrl": False})
        self.assertIn(HOOK.name, settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"])

    def test_commit_messages(self) -> None:
        run = subprocess.run(["git", "log", "-n", "200", "--format=%h%n%B"], cwd=ROOT, capture_output=True, text=True)
        if run.returncode:
            self.skipTest("not a git checkout")
        self.assertIsNone(OP.SIGNATURE.search(run.stdout), "a commit names an AI tool: write its message again")


if __name__ == "__main__":
    unittest.main()
