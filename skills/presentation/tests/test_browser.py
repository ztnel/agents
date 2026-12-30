#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.66.1"]
# ///
"""Real-browser regressions: uv run --script skills/presentation/tests/test_browser.py."""

import base64
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import server

SOURCE = """# A terminal-like presentation

A supported claim. [!verified] [^1]
An original result. [!derived]
An assumption. [!assumed]
Missing evidence. [!verified]

One sentence. Two sentences share this source line.
A final sentence includes café_name.

```svg [!derived]
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 120">
<animate attributeName="viewBox" values="0 0 640 120;40 0 640 120" dur="4s" repeatCount="indefinite"/>
<defs><linearGradient id="gradient" gradientUnits="userSpaceOnUse" x1="0" x2="640">
<stop offset="0" stop-color="#161b22"/><stop offset="1" stop-color="#a371f7"/></linearGradient>
<clipPath id="clip"><rect width="640" height="120"/></clipPath></defs>
<rect width="640" height="120" fill="url(#gradient)"/>
<g clip-path="url(#clip)"><circle cy="60" r="20" style="fill:#39c5cf">
<animate attributeName="cx" from="30" to="610" dur="4s" repeatCount="indefinite"/>
</circle><g><animateMotion dur="4s" path="M 20 20 L 580 20" repeatCount="indefinite"/>
<rect width="12" height="12" style="fill:#e3b341"/></g></g>
</svg>
```

```widget Controls [!assumed]
<div class="stage"><svg viewBox="0 0 640 100"><circle id="dot" cx="100" cy="50" r="25" style="fill:#3fb950"/></svg>
<canvas id="canvas" width="160" height="40"></canvas></div>
<div class="controls"><label class="control">Position <output id="value">100</output>
<input id="position" type="range" min="0" max="640" value="100"></label>
<label><input id="enabled" type="checkbox"> Enabled</label></div>
<div class="lamp"></div>
<style>
.lamp::before { content: "Animation state"; display: block; height: 40px; background: #e3b341;
  animation: glow 4s linear -2s infinite paused; }
@keyframes glow { from { opacity: .3; } to { opacity: 1; } }
</style>
<script>
position.oninput = () => {dot.setAttribute('cx', position.value); value.textContent = position.value;};
const ctx = canvas.getContext('2d'); ctx.fillStyle = '#a371f7'; ctx.fillRect(20, 0, 100, 40);
</script>
```

[^1]: [Supporting source](https://example.com)
"""

# Small text antialiases differently once rasterized: up to 0.94% of pixels on macOS and 1.1% on Linux.
# A drawing shifted by 3px differs by 1.6% or more.
RASTER_TOLERANCE = 0.015


@unittest.skipUnless(importlib.util.find_spec("playwright"), "run this test with uv run --script")
class BrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright

        cls.runtime = sync_playwright().start()
        cls.browser = cls.runtime.chromium.launch()
        cls.webkit = cls.runtime.webkit.launch()

    @classmethod
    def tearDownClass(cls):
        cls.webkit.close()
        cls.browser.close()
        cls.runtime.stop()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.doc = self.directory / "live.md"
        self.doc.write_text(SOURCE)
        self.srv = server.serve(self.doc, self.directory / "threads.json", "test-token")
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.addCleanup(self.srv.stop.set)
        self.context = self.browser.new_context(viewport={"width": 1200, "height": 900})
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.goto(f"{self.srv.origin}/#t=test-token")
        self.page.locator(".u-widget iframe").wait_for()
        self.widget = self.page.frame_locator(".u-widget iframe")
        self.widget.locator("#position").wait_for()

    def capture(self, stub=True):
        self.page.locator(".diagram-controls button").first.click()
        self.page.locator(".u-diagram > svg").evaluate("(svg) => svg.setCurrentTime(1.5)")
        self.widget.locator("#position").fill("450")
        self.widget.locator("#enabled").check()
        self.widget.locator("#enabled").press("Escape")
        self.page.wait_for_function("() => document.activeElement.tagName !== 'IFRAME'")
        target = self.directory / "exported.pdf"
        if stub:
            self.page.route("**/api/export", lambda route: route.fulfill(
                json={"pdf": str(target), "markdown": str(target.with_suffix(".md"))}))
        self.page.keyboard.type(":w")
        self.page.keyboard.press("Enter")
        self.page.locator("#save-path").fill(str(target))
        requests = []
        self.page.on("request", lambda request: requests.append(request)
                     if request.url.endswith("/api/export") else None)
        self.page.locator("#save-form button[type=submit]").click()
        self.page.wait_for_function("""() => !document.getElementById('save-dialog').open ||
            !document.getElementById('save-error').hidden""", timeout=120000)
        self.assertTrue(self.page.locator("#save-error").is_hidden(),
                        self.page.locator("#save-error").text_content())
        return requests[-1].post_data_json

    def assert_snapshot_matches(self, item, locator, tolerance=0.005, edge_tolerance=1):
        actual = locator.screenshot()
        rect = locator.bounding_box()
        context = self.browser.new_context(java_script_enabled=False)
        try:
            frozen = context.new_page()
            frozen.set_viewport_size({"width": item["width"], "height": item["height"]})
            frozen.set_content('<body style="margin:0;background:#161b22">' + item["html"])
            if frozen.locator("body > svg").count():
                geometry = """(svg) => {
                  const root = svg.getBoundingClientRect();
                  return [...svg.querySelectorAll('rect,circle,ellipse,path')]
                    .filter(n => !n.closest('defs')).map(n => {
                      const r = n.getBoundingClientRect();
                      return [(r.x-root.x)/root.width, (r.y-root.y)/root.height,
                        r.width/root.width, r.height/root.height];
                    });
                }"""
                live_geometry = locator.evaluate(geometry)
                frozen_geometry = frozen.locator("body > svg").evaluate(geometry)
                self.assertEqual(len(live_geometry), len(frozen_geometry))
                for live, saved in zip(live_geometry, frozen_geometry):
                    for a, b in zip(live, saved):
                        self.assertAlmostEqual(a, b, delta=0.0001)
            expected = frozen.screenshot()
            difference = self.page.evaluate("""async ([a, b, width, height, offsetX, offsetY, edge]) => {
              async function pixels(src, x = 0, y = 0) {
                const image = new Image(); image.src = 'data:image/png;base64,' + src; await image.decode();
                const canvas = document.createElement('canvas'); canvas.width = width; canvas.height = height;
                const ctx = canvas.getContext('2d'); ctx.drawImage(image, -x, -y);
                return ctx.getImageData(0, 0, width, height).data;
              }
              // Element screenshots round their clipping bounds outwards to whole pixels.
              const x = await pixels(a, offsetX, offsetY), y = await pixels(b);
              let changed = 0;
              for (let i = 0; i < x.length; i += 4) {
                const px = (i/4) % width, py = Math.floor(i/4/width);
                let nearest = Infinity;
                for (let dy=-edge; dy<=edge; dy++) for (let dx=-edge; dx<=edge; dx++) {
                  const nx=px+dx, ny=py+dy;
                  if (nx<0 || nx>=width || ny<0 || ny>=height) continue;
                  const j=(ny*width+nx)*4;
                  nearest=Math.min(nearest, Math.abs(x[i]-y[j])+Math.abs(x[i+1]-y[j+1])+Math.abs(x[i+2]-y[j+2]));
                }
                if (nearest>60) changed++;
              }
              return changed / (x.length / 4);
            }""", [base64.b64encode(actual).decode(), base64.b64encode(expected).decode(),
                   item["width"], item["height"], round(rect["x"] % 1), round(rect["y"] % 1),
                   edge_tolerance])
            self.assertLess(difference, tolerance, "snapshot differs from the displayed frame")
        finally:
            context.close()

    def test_freezes_smil_motion_canvas_and_widget_values_without_replaying_scripts(self):
        payload = self.capture()
        self.assertEqual(payload["source"], SOURCE)
        self.assertEqual(len(payload["snapshots"]), 2)
        self.assertNotIn("<iframe", payload["html"])
        self.assertNotIn("diagram-controls", payload["html"])
        svg, widget = payload["snapshots"]
        self.assertNotIn("<animate", svg["html"])
        self.assertIn("data:image/png", svg["html"])
        geometry = self.page.locator(".u-diagram > svg").evaluate("(svg) => presentationFreeze(svg)")
        self.assertIn('viewBox="15 0 640 120"', geometry["html"])
        self.assertIn('gradientUnits="userSpaceOnUse"', geometry["html"])
        self.assertNotIn("<script", widget["html"])
        self.assertNotIn("<svg", widget["html"])
        self.assertIn('value="450"', widget["html"])
        self.assertIn('checked=""', widget["html"])
        self.assertIn("data:image/png", widget["html"])

        for item, locator in zip(payload["snapshots"],
                                 [self.page.locator(".u-diagram > svg"), self.widget.locator("body")]):
            self.assert_snapshot_matches(item, locator)
        self.assertEqual(self.errors, [])

    def test_cooling_svg_keeps_geometry_css_overrides_and_motion_when_zoomed(self):
        drawing = (Path(__file__).parent / "fixtures" / "cooling-loop.svg").read_text()
        drawing = drawing.replace('<ellipse cx="450"', '<ellipse style="cx:480px;rx:42px" cx="450"')
        drawing = drawing.replace('style="fill:#e6edf3"', 'style="fill:#e6edf3;r:7px"')
        self.doc.write_text("# Cooling loop\n\n```svg\n" + drawing + "\n```\n")
        svg = self.page.locator('.u-diagram > svg[viewBox="0 0 900 470"]')
        svg.wait_for()
        svg.evaluate("(svg) => svg.pauseAnimations()")
        self.page.locator("#marks").evaluate("(node) => node.style.visibility = 'hidden'")
        self.assertEqual(svg.locator("ellipse").evaluate("(node) => node.getBBox().width"), 84)
        for zoom in (0.8, 1, 1.25, 2):
            self.page.evaluate("(zoom) => document.body.style.zoom = zoom", zoom)
            for time in (0.75, 2.4, 5.9):
                with self.subTest(zoom=zoom, time=time):
                    svg.evaluate("(svg, time) => svg.setCurrentTime(time)", time)
                    frozen = svg.evaluate("(svg) => presentationFreeze(svg)")
                    self.assert_snapshot_matches(frozen, svg)
                    item = svg.evaluate("(svg) => presentationSnapshot(svg)")
                    self.assert_snapshot_matches(item, svg, tolerance=RASTER_TOLERANCE)
        self.assertEqual(self.errors, [])

    def test_webkit_svg_is_rasterized_before_reaching_chromium(self):
        context = self.webkit.new_context(viewport={"width": 1200, "height": 900})
        self.addCleanup(context.close)
        self.page = context.new_page()
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.goto(f"{self.srv.origin}/#t=test-token")
        drawing = (Path(__file__).parent / "fixtures" / "cooling-loop.svg").read_text()
        self.doc.write_text("# Cooling loop\n\n```svg\n" + drawing + "\n```\n")
        svg = self.page.locator('.u-diagram > svg[viewBox="0 0 900 470"]')
        svg.wait_for()
        svg.evaluate("(svg) => svg.pauseAnimations()")
        self.page.locator("#marks").evaluate("(node) => node.style.visibility = 'hidden'")
        for zoom in (0.8, 1, 1.25, 2):
            self.page.evaluate("(zoom) => document.body.style.zoom = zoom", zoom)
            for time in (0.75, 2.4, 5.9):
                with self.subTest(zoom=zoom, time=time):
                    svg.evaluate("(svg, time) => svg.setCurrentTime(time)", time)
                    item = svg.evaluate("(svg) => presentationSnapshot(svg)")
                    self.assertIn("data:image/png", item["html"])
                    self.assertNotIn("<svg", item["html"])
                    self.assert_snapshot_matches(item, svg, tolerance=RASTER_TOLERANCE, edge_tolerance=2)
        self.assertEqual(self.errors, [])

    def test_writes_real_pdf_and_matching_markdown_through_save_dialog(self):
        authors = self.page.locator("#authors")
        self.assertTrue(authors.is_hidden())
        self.srv.session.claim("weak-1")
        authors.get_by_text("authored by weak-1", exact=True).wait_for()
        title, mark = self.page.locator("#title").bounding_box(), authors.bounding_box()
        self.assertGreaterEqual(mark["x"], title["x"] + title["width"])
        self.assertLess(mark["y"], title["y"] + title["height"])
        self.assertNotIn("authored by", self.page.locator("#doc").inner_text())
        self.capture(stub=False)
        target = self.directory / "exported.pdf"
        self.assertTrue(target.read_bytes().startswith(b"%PDF-"))
        self.assertIn(b"/Subtype /Image", target.read_bytes())
        self.assertEqual(target.with_suffix(".md").read_text(), server.document.sign(SOURCE, ["weak-1"]))
        self.assertEqual(self.errors, [])

    def test_o_expands_a_clicked_widget_without_leaving_it_first(self):
        for browser in (self.browser, self.webkit):
            context = browser.new_context(viewport={"width": 1200, "height": 900})
            self.addCleanup(context.close)
            page = context.new_page()
            page.goto(f"{self.srv.origin}/#t=test-token")
            frame = page.frame_locator(".u-widget iframe")
            frame.locator("#position").click()
            page.keyboard.press("o")
            frame.locator("body.fullscreen").wait_for()
            self.assertEqual(page.locator(".expanded-diagram").count(), 1)
            page.keyboard.press("Escape")
            self.assertEqual(page.locator(".expanded-diagram").count(), 0)
            frame.locator("body").evaluate("""body => {
              const input = document.createElement("input"); input.id = "free-text"; body.append(input);
            }""")
            frame.locator("#free-text").fill("o")
            self.assertEqual(page.locator(".expanded-diagram").count(), 0)
            context.close()

    def test_fullscreen_preserves_svg_and_widget_state_and_keeps_controls_visible(self):
        for browser in (self.browser, self.webkit):
            context = browser.new_context(viewport={"width": 1200, "height": 900})
            self.addCleanup(context.close)
            page = context.new_page()
            page.on("pageerror", lambda error: self.errors.append(str(error)))
            page.goto(f"{self.srv.origin}/#t=test-token")
            svg = page.locator(".u-diagram > svg")
            svg.wait_for()
            self.assertEqual(page.locator(".diagram-expand").count(), 0)
            svg.evaluate("(svg) => {svg.pauseAnimations(); svg.setCurrentTime(1.5); window.originalSVG = svg;}")
            for width, height in ((1200, 900), (740, 520), (390, 640)):
                with self.subTest(browser=browser.browser_type.name, width=width):
                    page.set_viewport_size({"width": width, "height": height})
                    page.locator(".u-diagram").click()
                    page.keyboard.press("o")
                    figure = page.locator(".expanded-diagram")
                    self.assertTrue(figure.evaluate("(node) => node.matches(':popover-open')"))
                    for target in (figure, figure.locator(".diagram-controls")):
                        bounds = target.bounding_box()
                        self.assertGreaterEqual(bounds["y"], 0)
                        self.assertLessEqual(bounds["x"] + bounds["width"], width)
                        self.assertLessEqual(bounds["y"] + bounds["height"], height)
                    page.keyboard.press("Tab")
                    self.assertTrue(figure.locator("button").first.evaluate("(node) => node === document.activeElement"))
                    page.keyboard.press("Escape")
                    self.assertEqual(page.locator(".expanded-diagram").count(), 0)
                    self.assertTrue(svg.evaluate("(svg) => svg === window.originalSVG && svg.animationsPaused() && svg.getCurrentTime() === 1.5"))
                    self.assertTrue(page.locator("#doc").evaluate("(node) => node === document.activeElement"))
                    self.assertEqual(page.locator("[inert]").count(), 0)
                    page.keyboard.press("o")
                    self.assertEqual(page.locator(".expanded-diagram").count(), 1)
                    page.keyboard.press("Escape")
            page.set_viewport_size({"width": 1200, "height": 900})
            frame = page.frame_locator(".u-widget iframe")
            position = frame.locator("#position")
            position.fill("450")
            marker = frame.locator("body").evaluate("() => window.identity = Math.random()")
            page.locator(".u-widget figcaption").click()
            page.keyboard.press("o")
            frame.locator("body.fullscreen").wait_for()
            page.keyboard.press("Tab")
            page.wait_for_function("() => document.activeElement.tagName === 'IFRAME'")
            position.press("Shift+Tab")
            page.wait_for_function("() => document.activeElement.id === 'doc'")
            page.keyboard.press("Shift+Tab")
            frame.locator("#enabled").press("Tab")
            page.wait_for_function("() => document.activeElement.id === 'doc'")
            position.fill("500")
            frame.locator("#enabled").check()
            position.press("Escape")
            page.locator(".expanded-diagram").wait_for(state="detached")
            frame.locator("body.fullscreen").wait_for(state="detached")
            self.assertEqual(position.input_value(), "500")
            self.assertTrue(frame.locator("#enabled").is_checked())
            self.assertEqual(frame.locator("body").evaluate("() => window.identity"), marker)
            self.assertEqual(page.locator("[inert]").count(), 0)
            context.close()
        self.assertEqual(self.errors, [])

    def test_revision_closes_fullscreen_without_leaving_the_page_inert(self):
        self.page.locator(".u-diagram").click()
        self.page.keyboard.press("o")
        self.doc.write_text(SOURCE + "\nA new revision.\n")
        self.page.get_by_text("A new revision.", exact=True).wait_for()
        self.assertEqual(self.page.locator(".expanded-diagram, [inert]").count(), 0)
        self.page.locator(".u-diagram").click()
        self.page.keyboard.press("o")
        self.assertEqual(self.page.locator(".expanded-diagram").count(), 1)
        self.page.keyboard.press("Escape")
        self.assertEqual(self.errors, [])

    def test_animation_toolbar_supports_keyboard_and_reduced_motion(self):
        self.page.emulate_media(reduced_motion="reduce")
        self.page.reload()
        controls = self.page.locator(".diagram-controls")
        toggle = controls.locator("button").first
        self.assertEqual(toggle.text_content(), "Play")
        toggle.focus()
        toggle.press("Space")
        self.assertEqual(toggle.text_content(), "Pause")
        toggle.press("Enter")
        self.assertEqual(toggle.text_content(), "Play")
        toggle.press("Tab")
        self.assertEqual(self.page.locator("button:focus").text_content(), "Restart")
        self.page.locator("button:focus").press("Enter")
        self.assertEqual(toggle.text_content(), "Play")
        self.assertEqual(self.page.locator(".u-diagram > svg").evaluate("(svg) => svg.getCurrentTime()"), 0)
        self.assertEqual(self.errors, [])

    def test_document_yanks_use_the_system_clipboard(self):
        self.context.grant_permissions(["clipboard-read", "clipboard-write"])
        self.page.bring_to_front()
        self.page.keyboard.type("/Two sentences")
        self.page.keyboard.press("Enter")
        for keys, expected in (
            ("yy", "Two sentences share this source line."),
            ("yap", "One sentence. Two sentences share this source line. A final sentence includes café_name."),
        ):
            self.page.keyboard.type(keys)
            self.page.wait_for_function(
                "async (text) => await navigator.clipboard.readText() === text", arg=expected)
        self.page.keyboard.type("/café_name")
        self.page.keyboard.press("Enter")
        self.page.keyboard.type("yiw")
        self.page.wait_for_function(
            "async () => await navigator.clipboard.readText() === 'café_name'")
        self.assertEqual(self.errors, [])

    def test_status_dot_stays_right_anchored_as_text_changes_at_different_zooms(self):
        for width in (1600, 800, 400):
            self.page.set_viewport_size({"width": width, "height": 700})
            for zoom in (1, 1.25, 2):
                self.page.evaluate("(zoom) => document.body.style.zoom = zoom", zoom)
                positions = []
                for text in ("idle", "no agent connection", "a much longer active agent model identifier"):
                    self.page.locator("#agent-text").evaluate("(el, text) => el.textContent = text", text)
                    dot = self.page.locator("#agent-dot").bounding_box()
                    label = self.page.locator("#agent-text").bounding_box()
                    positions.append((dot["x"], dot["y"]))
                    self.assertLessEqual(label["x"] + label["width"], dot["x"])
                    self.assertLessEqual(dot["x"] + dot["width"], width)
                for axis in (0, 1):
                    self.assertLess(max(p[axis] for p in positions) - min(p[axis] for p in positions), 0.1)
        self.assertEqual(self.errors, [])

    def test_terminal_type_badges_comment_decoration_zoom_and_quiet_disconnect(self):
        self.assertNotIn("/session-state/", self.page.locator("header").inner_text())
        self.assertEqual(self.page.locator(".claim-status[data-missing]").count(), 1)
        self.assertIn("monospace", self.page.locator("#doc").evaluate("(el) => getComputedStyle(el).fontFamily"))
        self.assertEqual(self.page.evaluate(
            """() => getComputedStyle(document.querySelector('[data-layer="dm-cursor"] > div')).animationName"""), "cursor-blink")
        self.page.emulate_media(reduced_motion="reduce")
        self.assertEqual(self.page.evaluate(
            """() => getComputedStyle(document.querySelector('[data-layer="dm-cursor"] > div')).animationName"""), "none")
        self.srv.session.post({"start": 3, "end": 3, "content": "Explain"}, "human")
        self.page.locator(".u.has-thread").wait_for()
        self.assertEqual(self.page.locator(".u[data-count]").count(), 0)
        for width in (1600, 800, 400):
            self.page.set_viewport_size({"width": width, "height": 700})
            self.assertTrue(self.page.locator("#agent-dot").is_visible())
            self.assertTrue(self.page.locator("#doc").is_visible())
            self.assertTrue(self.page.evaluate("document.body.scrollWidth <= innerWidth"))
        self.page.route("**/api/state?*", lambda route: route.abort())
        self.srv.session.post({"document": True, "content": "Poll again"}, "human")
        self.page.wait_for_selector("#error:not([hidden])")
        self.assertEqual(self.page.locator("#agent-dot").get_attribute("class"), "dot offline")
        self.assertLess(self.page.locator("#error").bounding_box()["height"], 110)
        self.assertEqual(self.errors, [])

    def test_split_layout_toggles_without_reloading_widgets_and_toc_closes_with_escape(self):
        def side_by_side():
            return self.page.evaluate("""() => {
              const pair = document.querySelector('.pair:has(.u-widget)');
              const text = pair.querySelector('.pair-text').getBoundingClientRect();
              const figure = pair.querySelector('figure').getBoundingClientRect();
              return text.right <= figure.left || figure.right <= text.left;
            }""")

        self.page.set_viewport_size({"width": 1600, "height": 900})
        self.assertFalse(side_by_side(), "inline is the default")
        self.widget.locator("#position").fill("450")
        for command, expected in ((":split", True), (":inline", False)):
            self.page.locator(".u").first.click()
            self.page.keyboard.type(command)
            self.page.keyboard.press("Enter")
            self.assertEqual(side_by_side(), expected)
            self.assertEqual(self.widget.locator("#position").input_value(), "450")
        self.page.keyboard.type(":toc")
        self.page.keyboard.press("Enter")
        self.assertTrue(self.page.locator("#toc").is_visible())
        self.page.keyboard.press("Escape")
        self.assertTrue(self.page.locator("#toc").is_hidden())
        self.assertEqual(self.errors, [])

    def test_scene_runs_on_the_page_and_a_broken_one_says_how_to_fix_it(self):
        self.doc.write_text(f"# Scenes\n\n{scene(CIRCUIT)}\n\n{scene(CIRCUIT.replace('resistor', 'resistr'))}\n")
        self.page.reload()
        good, bad = (self.page.frame_locator(".u-widget iframe >> nth=" + str(n)) for n in (0, 1))
        good.locator(".c-part").first.wait_for()
        self.assertEqual(good.locator(".c-part").count(), 3)
        bad.get_by_text('did you mean "resistor"?').wait_for()

    def test_chart_sampling_scales_with_its_display_width(self):
        self.page.set_viewport_size({"width": 450, "height": 900})
        chart = """{
          charts: [{ title: "Curve", x: [0, 10],
            series: { Curve: (x, s) => { window.samples = (window.samples || 0) + 1; return x * x; } } }]
        }"""
        self.doc.write_text("# Curve\n\n" + scene(chart) + "\n")
        frame = self.page.frame_locator(".u-widget iframe")
        plot = frame.locator(".scene-plot")
        plot.wait_for()
        frame.get_by_role("button", name="Pause").click()
        samples, width = plot.evaluate("""node => {
          window.samples = 0;
          node.dispatchEvent(new PointerEvent("pointermove", {clientX: 100}));
          return [window.samples, node.clientWidth];
        }""")
        self.assertGreater(samples, 100)
        self.assertLessEqual(samples, width + 1)

    def test_mermaid_is_themed_fills_fullscreen_and_reaches_the_pdf_snapshot(self):
        self.doc.write_text("# Sequence\n\n```mermaid Handshake\nsequenceDiagram\n  autonumber\n"
                            "  A->>B: SYN\n  Note over A,B: a note\n```\n")
        for browser in (self.browser, self.webkit):
            with self.subTest(browser=browser.browser_type.name):
                context = browser.new_context(viewport={"width": 1200, "height": 900})
                self.addCleanup(context.close)
                page = context.new_page()
                page.on("pageerror", lambda error: self.errors.append(str(error)))
                page.goto(f"{self.srv.origin}/#t=test-token")
                frame = page.frame_locator(".u-widget iframe")
                svg = frame.locator(".mermaid > svg")
                svg.wait_for()
                self.assertEqual(frame.locator("foreignObject").count(), 0)
                fill = "(node) => getComputedStyle(node).fill"
                self.assertEqual(frame.locator("text.noteText").evaluate(fill), "rgb(230, 237, 243)")
                self.assertEqual(frame.locator("text.sequenceNumber").evaluate(fill), "rgb(13, 17, 23)")
                item = frame.locator("body").evaluate("(body) => presentationSnapshot(body)")
                self.assert_snapshot_matches(item, frame.locator("body"), tolerance=RASTER_TOLERANCE)
                inline = svg.bounding_box()["height"]
                page.locator("figure.u-widget figcaption").click()
                page.keyboard.press("o")
                frame.locator("body.fullscreen").wait_for()
                self.assertGreater(svg.bounding_box()["height"], inline * 1.3)
        self.assertEqual(self.errors, [])


CIRCUIT = """{
  title: "Lamp current", params: { r: { label: "R", min: 1, max: 10, value: 5 } },
  parts: {
    v: { kind: "battery", from: [0, 1], to: [0, 0] },
    r1: { kind: "resistor", from: [0, 0], to: [1, 0], current: s => 10 / s.r },
    d: { kind: "led", from: [1, 0], to: [1, 1] },
  },
  wires: [[[0, 1], [1, 1]]],
  steps: [{ title: "Low", text: "Less resistance.", set: { r: 1 } }],
}"""
TRANSFORMER = """{
  title: "Step-down", params: { r: { label: "R", min: 1, max: 10, value: 5 } },
  update(s) { s.v = 20 * Math.sin(s.t); }, init: { v: 0 },
  parts: {
    v: { kind: "source", from: [0, 1], to: [0, 0] },
    t: { kind: "transformer", from: [1, 0], to: [1, 1], secondary: { from: [2, 1], to: [2, 0] }, ratio: 0.1 },
    r1: { kind: "resistor", from: [3, 0], to: [3, 1], current: s => s.v / s.r },
  },
  wires: [[[0, 0], [1, 0]], [[0, 1], [1, 1]], [[2, 0], [3, 0]], [[2, 1], [3, 1]]],
  steps: [{ title: "Heavy", text: "More current.", focus: ["t", "r1"], set: { r: 1 } }],
}"""
FLOW = """{
  title: "Load", params: { load: { label: "Load", min: 0, max: 1, value: 0.5 } },
  parts: { a: { kind: "user" }, b: { kind: "server", level: s => s.load } },
  links: [{ from: "a", to: "b", rate: s => s.load }],
  steps: [{ title: "Full", text: "Full load.", set: { load: 1 } }],
}"""


def scene(spec):
    return f"```scene Example\n{spec}\n```"


@unittest.skipUnless(importlib.util.find_spec("playwright"), "run this test with uv run --script")
class SceneCheckTest(unittest.TestCase):
    def check(self, source):
        with tempfile.TemporaryDirectory() as temp:
            doc = Path(temp) / "scenes.md"
            doc.write_text(source)
            result = subprocess.run(
                [sys.executable, str(Path(server.__file__).with_name("presentation.py")), "check", str(doc), "--shots", temp],
                capture_output=True, text=True, timeout=200)
            self.assertEqual(result.returncode, 0, result.stderr)
            checked = json.loads(result.stdout)
            for figure in checked["figures"]:
                self.assertTrue(Path(figure["screenshots"]["inline"]).stat().st_size)
            return checked

    def test_every_example_agents_copy_from_the_reference_passes(self):
        reference = (Path(server.__file__).parents[1] / "references" / "scene.md").read_text()
        examples = re.findall(r"^```scene.*?^```$", reference, re.S | re.M)
        self.assertGreaterEqual(len(examples), 3)
        checked = self.check("# Reference\n\n" + "\n\n".join([*examples, scene(CIRCUIT), scene(TRANSFORMER), scene(FLOW)]))
        self.assertTrue(checked["ok"], json.dumps(checked, indent=1))

    def test_faults_are_named_with_their_path(self):
        cases = [
            (CIRCUIT, 'from: [1, 0], to: [1, 1] }', 'from: [1, 0], to: [1, 1], current: s => 1 }', "do not balance"),
            (CIRCUIT, "[[0, 1], [1, 1]]", "[[0, 1], [0.5, 1]]", "loose end"),
            (CIRCUIT, "from: [1, 0], to: [1, 1]", "from: [1, 0], to: [2, 1]", "parts.d: runs diagonally"),
            (CIRCUIT, "wires: [", "wires: [[[0, 0], [0, -1]], ", "wires[0]"),
            (CIRCUIT, ", current: s => 10 / s.r", "", "no part has a current"),
            (TRANSFORMER, "ratio: 0.1", "ratio: 0.1, current: s => s.v", "parts.t.ratio: needs a secondary"),
            (TRANSFORMER, "secondary: { from: [2, 1], to: [2, 0] }, ", "", "parts.t.secondary: needs from and to"),
            (TRANSFORMER, "to: [2, 0] }", "to: [2, 0], polarity: 1 }", "parts.t.secondary.polarity: is not a field"),
            (TRANSFORMER, "from: [2, 1], to: [2, 0]", "from: [1, 2], to: [2, 2]", "two vertical windings"),
            (TRANSFORMER, "ratio: 0.1", "ratio: 0", "parts.t.ratio: must be"),
            (TRANSFORMER, 'kind: "transformer"', 'kind: "inductor"', "belongs to a transformer only"),
            (FLOW, 'to: "b"', 'to: "c"', "links[0]"),
            (FLOW, "level: s => s.load", "level: s => s.laod", "did you mean s.load?"),
            (FLOW, "rate: s => s.load", "rate: s => 3 * s.load", "links[0].rate"),
            (FLOW, "level: s => s.load", "level: 0.5", None),
            (FLOW, "params: {", "params: { idle: { min: 0, max: 1, value: 0 }, ", "params.idle: changing it alters nothing"),
        ]
        specs = []
        for spec, old, new, _ in cases:
            self.assertEqual(spec.count(old), 1, old)
            specs.append(scene(spec.replace(old, new)))
        checked = self.check("# Faults\n\n" + "\n\n".join(specs))
        self.assertFalse(checked["ok"])
        self.assertIn("references/scene.md", checked["next"])
        for (_, _, new, expected), figure in zip(cases, checked["figures"], strict=True):
            found = " | ".join(figure["errors"] + figure["warnings"])
            with self.subTest(new):
                self.assertIn(expected, found) if expected else self.assertEqual(found, "")

    def test_mermaid_errors_name_their_document_line(self):
        diagrams = ["flowchart LR\n  A -->|\"ok & <fast>\"| B", "flowchart LR\n  A --> --> B", "flowchrt LR\n  A --> B"]
        checked = self.check("# Diagrams\n\n" + "\n\n".join(f"```mermaid\n{d}\n```" for d in diagrams))
        self.assertFalse(checked["ok"])
        self.assertNotIn("scene.md", checked["next"])
        good, syntax, unknown = checked["figures"]
        self.assertEqual((good["kind"], good["errors"], good["warnings"]), ("mermaid", [], []))
        self.assertIn("fullscreen", good["screenshots"])
        self.assertIn("document line 10: Expected a node id", syntax["errors"][0])
        self.assertIn('Unknown diagram type "flowchrt"', unknown["errors"][0])

    def test_open_refuses_errors_and_shows_a_page_with_warnings(self):
        entry = Path(server.__file__).with_name("presentation.py")
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"XDG_STATE_HOME": temp}):
            doc = Path(temp) / "page.md"

            def run(source, code):
                doc.write_text(f"# Page\n\n{scene(source)}\n")
                result = subprocess.run([sys.executable, str(entry), "open", str(doc), "--model", "m", "--no-browser"],
                                        capture_output=True, text=True, timeout=200)
                self.assertEqual(result.returncode, code, result.stderr)
                return json.loads(result.stdout)

            refused = run(FLOW.replace('to: "b"', 'to: "c"'), 1)
            self.assertFalse(refused["opened"])
            self.assertNotIn("url", refused)
            self.assertIn("links[0]", " ".join(refused["check"]["figures"][0]["errors"]))
            opened = run(FLOW.replace("rate: s => s.load", "rate: s => 3 * s.load"), 0)
            try:
                self.assertTrue(opened["opened"])
                self.assertFalse(opened["check"]["ok"])
                self.assertEqual(opened["pending"], [])
            finally:
                os.kill(opened["pid"], signal.SIGTERM)

    def test_choices_walked_in_order_are_rejected_as_a_slide_show(self):
        slides = """{
  title: "Phases", params: { phase: { label: "Phase", options: ["one", "two", "three"], value: "one" } },
  parts: { a: { kind: "user" }, b: { kind: "server", value: s => s.phase } },
  links: [{ from: "a", to: "b", rate: s => s.phase === "one" ? 0.2 : 1 }],
  steps: [{ title: "1", text: "One.", set: { phase: "one" } }, { title: "2", text: "Two.", set: { phase: "two" } },
          { title: "3", text: "Three.", set: { phase: "three" } }],
}"""
        [figure] = self.check(f"# Slides\n\n{scene(slides)}\n")["figures"]
        self.assertIn("slide show", " ".join(figure["warnings"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
