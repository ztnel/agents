#!/usr/bin/env python3
"""Pin the developer agent's review and delivery contract."""

from __future__ import annotations

import unittest
from pathlib import Path

AGENTS = Path(__file__).resolve().parents[1]


class DeliveryContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.text = " ".join((AGENTS / "developer.agent.md").read_text(encoding="utf-8").split())

    def test_only_the_human_moves_review_comments(self) -> None:
        self.assertIn("Never poll or watch a review session", self.text)
        self.assertIn("Never add comments or replies to a review", self.text)

    def test_human_edits_are_kept_and_committed(self) -> None:
        self.assertIn("build on their edits and never revert them", self.text)
        self.assertIn("The human's own edits are part of the approved change", self.text)

    def test_approval_is_explicit_and_stages_named_paths(self) -> None:
        self.assertIn("Commit only after a message from the human in the conversation approves the change", self.text)
        self.assertIn("A finished review is not approval, even with every file marked reviewed", self.text)
        self.assertIn("Never run `git commit` yourself", self.text)
        self.assertIn("never `git add -A` or `git add .`", self.text)

    def test_push_uses_only_configured_upstream(self) -> None:
        self.assertIn("Push to the branch's configured upstream", self.text)
        self.assertIn("without undoing the local commit", self.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
