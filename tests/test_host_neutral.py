#!/usr/bin/env python3
"""Shared content (``skills/``) names no agent host or host tool.

Host-specific facts belong in package-root files, ``tests/``, CI and docs.
Model IDs (``grok-4.6``, ``claude-opus-4.8``) and the ``githubcopilot.com``
MCP endpoint are not host names and pass.
"""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ("skills",)
SKIP_PARTS = {".venv", "__pycache__", "node_modules", ".pytest_cache"}

HOST = re.compile(
    r"""(?ix)
      (?<![a-z])copilot(?![a-z])
    | (?<![a-z])grok(?![a-z]|-\d)
    | cursor[-\ ](?:cli|agent) | cursoragent | \.cursor(?:-plugin)?/
    | claude[-\ ]code | \.claude/ | (?<![a-z])claude_
    | \b(?:ask_user|write_agent|read_agent|list_agents)\b
    | `task`\ tool | \btask\ tool\b | session\ database | session\ files\ folder
    """
)


def violations(roots: list[Path]) -> list[str]:
    """``path:line: match`` for every host reference under the given roots."""
    found = []
    for root in roots:
        for path in sorted(root.rglob("*")):
            if (not path.is_file() or SKIP_PARTS & set(path.parts)
                    or path.suffix == ".lock" or path.name.endswith(".min.js")):
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for number, line in enumerate(text.splitlines(), 1):
                found += [f"{path}:{number}: {m.group(0)}" for m in HOST.finditer(line)]
    return found


class HostNeutralTest(unittest.TestCase):
    def test_shared_content_names_no_host(self):
        self.assertEqual(violations([ROOT / name for name in SHARED]), [])

    def test_seeded_host_names_are_caught(self):
        with tempfile.TemporaryDirectory() as temp:
            seeded = Path(temp) / "SKILL.md"
            seeded.write_text("Run `copilot skill list`, read $GROK_HOME, use .claude/, .cursor-plugin/ or the ask_user tool.\n"
                              "Model grok-4.6 and claude-opus-4.8 at api.githubcopilot.com; move the cursor.\n")
            hits = [hit.rsplit(": ", 1)[1] for hit in violations([Path(temp)])]
        self.assertEqual(hits, ["copilot", "GROK", ".claude/", ".cursor-plugin/", "ask_user"])


if __name__ == "__main__":
    unittest.main()
