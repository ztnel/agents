#!/usr/bin/env python3
"""Exercise the entry point and preservation of saved annotations."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import presentation  # noqa: E402


class PresentationCliTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        env = patch.dict(os.environ, {"XDG_STATE_HOME": str(self.directory / "state")})
        env.start()
        self.addCleanup(env.stop)
        self.doc = (self.directory / "brief.md").resolve()
        self.doc.write_text("# Alignment\n\nProposed outcome.\n")
        self.entry = Path(presentation.__file__)

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, str(self.entry), *args],
            capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def open(self):
        opened = self.cli("open", str(self.doc), "--model", "test-model", "--no-browser")
        self.addCleanup(presentation.proc.terminate, opened["pid"])
        self.assertTrue(presentation.healthy(presentation.load(self.doc)))
        return opened

    def test_open_shows_the_tab_once(self):
        opened_log = self.directory / "opened.txt"
        browser = self.directory / "browser.sh"
        browser.write_text(f'#!/bin/sh\necho "$1" >> "{opened_log}"\n')
        browser.chmod(0o755)
        with patch.dict(os.environ, {"BROWSER": str(browser)}):
            opened = self.cli("open", str(self.doc), "--model", "test-model")
            self.addCleanup(presentation.proc.terminate, opened["pid"])
            self.assertTrue(opened["tab"])
            self.assertFalse(self.cli("open", str(self.doc), "--model", "test-model")["tab"])
        self.assertEqual(opened_log.read_text().split(), [opened["url"]])

    def test_reopening_resumes_saved_annotations(self):
        opened = self.open()
        reused = self.cli("open", str(self.doc), "--model", "test-model", "--no-browser")
        self.assertTrue(reused["reused"])
        self.assertEqual(opened["url"], reused["url"])
        presentation.call(presentation.load(self.doc), "/api/annotations", {"changes": [
            {"id": "a1", "note": "Clarify.", "anchor": {"start": 3, "end": 3, "quote": ["Proposed outcome."]}}]})
        self.cli("close", str(self.doc))
        presentation.proc.terminate(opened["pid"])
        self.open()
        state = presentation.call(presentation.load(self.doc), "/api/state")
        self.assertEqual([a["note"] for a in state["annotations"]], ["Clarify."])
        self.assertFalse(state["closed"])
        self.cli("close", str(self.doc))

    def test_open_refuses_an_invalid_document_without_starting_a_server(self):
        self.doc.write_text("# A\n\nClaim.[^1]\n\n[^1]: [A](https://a.example)\n[^1]: [B](https://b.example)\n")
        result = subprocess.run([sys.executable, str(self.entry), "open", str(self.doc), "--model", "m", "--no-browser"],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 1)
        refused = json.loads(result.stdout)
        self.assertFalse(refused["opened"])
        self.assertTrue(refused["check"]["document"])
        self.assertIsNone(presentation.load(self.doc))

    def test_open_still_shows_figures_when_the_renderer_is_missing(self):
        self.doc.write_text("# A\n\n```svg\n<svg viewBox='0 0 9 9'></svg>\n```\n")
        with patch.dict(os.environ, {"PATH": str(self.directory)}):
            opened = self.open()
        self.assertTrue(opened["opened"])
        self.assertIsNone(opened["check"]["ok"])
        self.assertIn("cannot render", opened["check"]["skipped"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
