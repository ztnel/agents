#!/usr/bin/env python3
"""Pin the developer skill's review and delivery contract."""

from __future__ import annotations

import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]


class DeliveryContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.text = " ".join((SKILL / "SKILL.md").read_text(encoding="utf-8").split())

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

    def test_push_never_lands_on_another_branch(self) -> None:
        self.assertIn("Push to the branch's configured upstream if it has the branch's own name", self.text)
        self.assertIn("If the names differ, stop and ask", " ".join(self.text.split()))
        self.assertIn("without undoing the local commit", self.text)

    def test_three_build_paths_state_their_cost(self) -> None:
        offer = self.text.split("## 2.")[1].split("## 3.")[0]
        for path, cost in (("Direct", "no independent check"),
                           ("Developer as adversary", "roughly twice the cost of direct"),
                           ("TDD loop", "roughly three times the cost of direct")):
            bullet = offer.split(f"- **{path}**")[1].split(" - **")[0]
            self.assertIn(cost, bullet)
        self.assertIn("Offer all three", offer)

    def test_developer_as_adversary_shares_the_loop_gates(self) -> None:
        rules = self.text.split("## 3.")[1].split("## 4.")[0]
        for rule in ("These rules govern both paths",
                     "write the tests, observe RED, then hand the implementation to one generator",
                     "Never edit an implementation file",
                     "the generator's vendor must differ from yours",
                     "See each new test fail on its own",
                     "it implements until they pass",
                     "compare checksums of the test files"):
            self.assertIn(rule, rules)


if __name__ == "__main__":
    unittest.main(verbosity=2)
