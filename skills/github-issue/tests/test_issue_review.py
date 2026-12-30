#!/usr/bin/env python3
"""``prepare`` refuses duplicates and invalid input, and keeps the provenance table."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"


def _load(name: str):
    path = LIB / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ModuleNotFoundError(f"cannot load {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


TARGET_REPO = "octo/widgets"


class DuplicateGuardTest(unittest.TestCase):
    """The mandatory fresh duplicate search performed right before publish."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = _load("issue_review")

    def test_no_matches_passes(self) -> None:
        self.mod.guard_duplicate_search([])

    def test_only_closed_matches_pass(self) -> None:
        self.mod.guard_duplicate_search([{"number": 42, "state": "closed"}])

    def test_open_match_raises_duplicate_error(self) -> None:
        with self.assertRaises(self.mod.DuplicateIssueError):
            self.mod.guard_duplicate_search([{"number": 7, "state": "open"}])

    def test_duplicate_error_names_the_issue(self) -> None:
        with self.assertRaises(self.mod.DuplicateIssueError) as ctx:
            self.mod.guard_duplicate_search([{"number": 7, "state": "open"}])
        self.assertIn("7", str(ctx.exception))


class PrepareIssuePayloadTest(unittest.TestCase):
    """Only reviewed body and validated metadata reach ``issue_write``."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.issue_review = _load("issue_review")
        cls.issue_draft = _load("issue_draft")

    def setUp(self) -> None:
        self.draft_markdown = self.issue_draft.render_draft(
            title="Flaky upload retries under load",
            body="## Summary\n\nUploads intermittently 500 under concurrent load.\n",
            identified_by="reporter@example.com",
            authored_by=["gpt-5.1", "claude-sonnet-5"],
            approved_by="approver@example.com",
        )

    def test_open_duplicate_blocks_publication(self) -> None:
        with self.assertRaises(self.issue_review.DuplicateIssueError):
            self.issue_review.prepare_issue_payload(
                draft_markdown=self.draft_markdown,
                metadata={"repo": TARGET_REPO},
                duplicate_matches=[{"number": 9, "state": "open"}],
            )

    def test_clean_draft_yields_title_and_body_with_provenance(self) -> None:
        """The human explicitly requires a small provenance table at the
        bottom of the published issue -- publication must retain it, not
        strip it. ``strip_provenance`` remains a separate utility for callers
        that want title+body only; it is not what ``issue_write`` receives.
        """
        payload = self.issue_review.prepare_issue_payload(
            draft_markdown=self.draft_markdown,
            metadata={"repo": TARGET_REPO},
            duplicate_matches=[],
        )
        self.assertEqual(payload["title"], "Flaky upload retries under load")
        self.assertIn("Uploads intermittently", payload["body"])
        self.assertIn("## Provenance", payload["body"])
        for label in ("Identified by", "Authored by", "Approved by"):
            self.assertIn(label, payload["body"])
        self.assertIn("reporter@example.com", payload["body"])
        self.assertEqual(payload["repo"], TARGET_REPO)

    def test_missing_required_metadata_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.issue_review.prepare_issue_payload(
                draft_markdown=self.draft_markdown,
                metadata={},
                duplicate_matches=[],
            )

    def test_placeholder_model_id_in_draft_is_rejected(self) -> None:
        bad_draft = self.draft_markdown.replace("gpt-5.1", "host-auto")
        with self.assertRaises(self.issue_draft.ProvenanceError):
            self.issue_review.prepare_issue_payload(
                draft_markdown=bad_draft,
                metadata={"repo": TARGET_REPO},
                duplicate_matches=[],
            )



if __name__ == "__main__":
    unittest.main(verbosity=2)
