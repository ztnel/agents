#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.66.1", "pillow==12.0.0"]
# ///
"""Real-browser captures: uv run --script skills/mockup/tests/test_capture.py."""

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLOCK = """<!doctype html><title>Clock</title>
<script type="application/json" id="mockup">
{"size": [200, 80], "seconds": 1, "standalone": true, "steps": [{"at": 0.2, "press": "a"}, {"at": 0.6, "click": "#b"}]}</script>
<style>body { margin: 0; background: #000; } div { position: absolute; width: 20px; height: 20px; }
#a { background: #f00; transition: transform 400ms linear; } #b { top: 30px; width: 60px; background: #00f; }</style>
<div id="a"></div><div id="b"></div>
<script>addEventListener("keydown", () => { a.style.transform = "translateX(100px)"; });
a.ontransitionend = () => { a.style.background = "#0f0"; }; b.onclick = () => { b.style.background = "#ff0"; };</script>"""

ALONE = '<script type="application/json" id="mockup">{"standalone": true}</script>'


@unittest.skipUnless(importlib.util.find_spec("playwright") and importlib.util.find_spec("PIL"), "run this test with uv run --script")
class CaptureTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name).resolve()

    def render(self, **pages):
        for name, source in pages.items():
            (self.dir / f"{name}.html").write_text(source)
        done = subprocess.run([sys.executable, str(ROOT / "lib" / "mockup.py"), "render", *(str(self.dir / f"{n}.html") for n in pages)],
                              capture_output=True, text=True, cwd=self.dir)
        self.assertTrue(done.stdout, done.stderr)
        return done.returncode, {Path(m["mockup"]).stem: m for m in json.loads(done.stdout)["mockups"]}

    def test_steps_and_transitions_land_on_exact_frames(self):
        from PIL import Image

        code, results = self.render(clock=CLOCK)
        self.assertEqual((code, results["clock"]["errors"]), (0, []))
        first = Path(results["clock"]["image"]).read_bytes()
        frames, at = {}, 0
        with Image.open(results["clock"]["image"]) as gif:
            for index in range(gif.n_frames):
                gif.seek(index)
                frames[at] = gif.convert("RGB")
                at += gif.info["duration"]
        self.assertEqual(at, 1000 + 1200)
        shown = lambda t, x, y: frames[max(k for k in frames if k <= t)].getpixel((int(x * 1.5), int(y * 1.5)))  # noqa: E731
        near = lambda got, want: self.assertLess(max(abs(p - q) for p, q in zip(got, want)), 40, (got, want))  # noqa: E731
        near(shown(150, 10, 10), (255, 0, 0))
        near(shown(400, 60, 10), (255, 0, 0))  # halfway through the 400 ms transition
        near(shown(700, 110, 10), (0, 255, 0))  # its end event fired
        near(shown(500, 2, 32), (0, 0, 255))
        near(shown(1000, 2, 32), (255, 255, 0))
        self.render(clock=CLOCK)
        self.assertEqual(Path(results["clock"]["image"]).read_bytes(), first)

    def test_one_broken_mockup_does_not_hide_the_others(self):
        steps = '<script type="application/json" id="mockup">{"seconds": 1, "standalone": true, "steps": [{"at": 0.1, "click": "#gone"}]}</script>'
        code, results = self.render(good=ALONE + "<p>Hi</p>", missing=steps, remote=ALONE + '<img src="https://example.com/a.png">',
                                    throws=ALONE + "<script>nope()</script>", wide=ALONE + '<div style="width:3000px">x</div>')
        self.assertEqual(code, 1)
        self.assertEqual(results["good"]["errors"], [])
        self.assertTrue(Path(results["good"]["image"]).is_file())
        self.assertIn("matches no element", results["missing"]["errors"][0])
        self.assertIn("blocked https://example.com", results["remote"]["errors"][0])
        self.assertIn("nope", results["throws"]["errors"][0])
        self.assertIn("cut off", results["wide"]["warnings"][0])

    def test_local_scripts_are_read_as_utf8(self):
        (self.dir / "my lib.js").write_text('if ("é→".length !== 2) throw new Error("mangled");')
        code, results = self.render(page=ALONE + '<script src="my lib.js"></script>')
        self.assertEqual((code, results["page"]["errors"]), (0, []))

    def test_the_error_names_the_interface_of_the_project(self):
        subprocess.run(["git", "init", "-q", str(self.dir)], check=True)
        (self.dir / "style.css").write_text("p { color: red }")
        subprocess.run(["git", "add", "style.css"], cwd=self.dir, check=True)
        _, results = self.render(invented="<p>Hi</p>")
        self.assertIn(f"{self.dir}/style.css", results["invented"]["errors"][0])

    def test_the_example_agents_copy_renders(self):
        example = re.search(r"```html\n(.*?)```", (ROOT / "SKILL.md").read_text(), re.S)[1]
        code, results = self.render(example=example)
        self.assertEqual((code, results["example"]["errors"]), (0, []))
        self.assertEqual(results["example"]["warnings"], [])

    def test_a_mockup_that_ignores_the_project_is_flagged(self):
        project = self.dir / "project"
        project.mkdir()
        (project / "style.css").write_text("p { color: red }")
        (self.dir / "out").mkdir()
        link = f'<link rel="stylesheet" href="{(project / "style.css").as_uri()}"><p>Hi</p>'
        _, results = self.render(**{"out/real": link, "out/invented": "<p>Hi</p>"})
        self.assertEqual(results["real"]["errors"], [])
        self.assertIn("nothing from the project", results["invented"]["errors"][0])
        self.assertNotIn("image", results["invented"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
