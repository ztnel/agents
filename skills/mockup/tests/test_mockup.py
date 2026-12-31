#!/usr/bin/env python3
"""Capture settings a mockup may declare."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import mockup  # noqa: E402


def declare(settings: str) -> str:
    return f'<title>T</title><script type="application/json" id="mockup">{settings}</script>'


class SpecTest(unittest.TestCase):
    def test_a_plain_page_is_a_still(self):
        self.assertEqual(mockup.read_spec("<p>Hi</p>")["seconds"], 0)

    def test_mistakes_are_refused_with_the_reason(self):
        for settings, reason in (
            ("{oops", "valid JSON"),
            ('{"duration": 3}', "unknown settings"),
            ('{"size": [5000, 100]}', "size must be"),
            ('{"seconds": 90}', "0 to 20"),
            ('{"seconds": 2, "steps": [{"at": 1}]}', "each step needs"),
            ('{"seconds": 2, "steps": [{"at": 3, "press": "a"}]}', "outside the capture"),
        ):
            with self.subTest(settings), self.assertRaisesRegex(ValueError, reason):
                mockup.read_spec(declare(settings))


if __name__ == "__main__":
    unittest.main()
