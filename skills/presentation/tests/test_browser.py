#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.66.1"]
# ///
"""Real-browser regressions: uv run --script skills/presentation/tests/test_browser.py."""

import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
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
        self.srv = server.serve(self.doc, self.directory / "annotations.json", "test-token")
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

    def test_print_keeps_figure_background(self):
        self.page.emulate_media(media="print")
        figure = self.page.locator(".u-widget")
        self.assertEqual(figure.evaluate("(node) => getComputedStyle(node).backgroundColor"),
                         "rgb(22, 27, 34)")

    def test_native_print_works_offline_without_closing_the_session(self):
        for browser in (self.browser, self.webkit):
            context = browser.new_context(viewport={"width": 1200, "height": 900})
            self.addCleanup(context.close)
            page = context.new_page()
            page.add_init_script("window.printCalls = 0; window.print = () => { window.printCalls++; };")
            page.goto(f"{self.srv.origin}/#t=test-token")
            page.frame_locator(".u-widget iframe").locator("#position").wait_for()
            context.set_offline(True)
            self.srv.session.claim("poll-again")
            page.wait_for_selector("#error:not([hidden])")
            for command in (":w", ":wq"):
                page.keyboard.type(command)
                page.keyboard.press("Enter")
            self.assertEqual(page.evaluate("window.printCalls"), 2)
            self.assertFalse(self.srv.session.closed)
            self.assertEqual(page.locator("#message").text_content(), "Use :q to close after printing")
            context.close()

    def test_native_pdf_print_preserves_authorship_and_live_widgets(self):
        self.srv.session.claim("model-1")
        self.page.get_by_text("authored by model-1", exact=True).first.wait_for()
        self.page.emulate_media(media="print")
        self.assertTrue(self.page.locator("#print-authors").is_visible())
        self.assertTrue(self.widget.locator("#dot").is_visible())
        pdf = self.page.pdf(print_background=True)
        self.assertTrue(pdf.startswith(b"%PDF-"))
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

    def test_fullscreen_fits_every_figure_with_and_without_the_panel(self):
        params = ",".join(f'p{i}: {{ label: "Parameter {i}", min: 0, max: 9, value: 5 }}' for i in range(10))
        charts = ",".join(f'{{ title: "Chart {i}", series: {{ A: s => s.p{i} }} }}' for i in range(4))
        busy = f"""{{ title: "Busy", params: {{ {params} }}, charts: [{charts}],
          parts: {{ a: {{ kind: "pump", temp: 30 }}, b: {{ kind: "tank" }}, c: {{ kind: "chip" }}, d: {{ kind: "fan" }} }},
          links: [{{ from: "a", to: "b" }}, {{ from: "b", to: "c" }}, {{ from: "c", to: "d" }}, {{ from: "d", to: "a" }}],
          steps: [{{ title: "A step", text: "{'Words that need room in the sidebar. ' * 5}" }}] }}"""
        single = """{ title: "One chart", charts: [{ title: "Time", series: { T: s => s.t } }],
          parts: { a: { kind: "pump" }, b: { kind: "tank" } }, links: [{ from: "a", to: "b" }] }"""
        bare = """```widget No stage
<div id="plot"></div><svg viewBox="0 0 640 400"><rect class="box" width="640" height="400"/></svg>
<div class="controls"><label class="control">Gain <input name="gain" type="range"></label></div>
<script>dm.plot("#plot", { x: [0, 9], series: [{ f: Math.sin }] });</script>
```"""
        lost = """() => {
          const drawings = 'body > svg, #plot svg, .scene, .scene-plot svg';
          const problems = [...document.querySelectorAll(`${drawings}, .scene-key, .scene-story, button, input`)].flatMap((node) => {
            const box = node.getBoundingClientRect(), name = node.getAttribute('class') || node.name || node.tagName;
            if (node.matches(drawings) && (box.width < 60 || box.height < 30)) return [`${name} is ${box.width}x${box.height}`];
            for (let up = node.parentElement; up; up = up.parentElement) {
              const clip = up === document.documentElement ? new DOMRect(-scrollX, -scrollY, innerWidth, document.body.matches('.flow') ? up.scrollHeight : innerHeight)
                : getComputedStyle(up).overflow === 'visible' ? null : up.getBoundingClientRect();
              if (clip && (box.top < clip.top - 1 || box.left < clip.left - 1 || box.bottom > clip.bottom + 1 || box.right > clip.right + 1))
                return [`${name} is cut off by ${up.className || up.tagName}`];
            }
            return [];
          });
          const cards = [...document.querySelectorAll('.s-card')].map((node) => node.getBoundingClientRect());
          cards.forEach((a, i) => cards.slice(i + 1).forEach((b) => {
            if (a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom) problems.push('parts overlap');
          }));
          for (const text of document.querySelectorAll('.scene text, .scene-plot text')) {
            const m = text.getScreenCTM(), px = parseFloat(getComputedStyle(text).fontSize) * Math.hypot(m.a, m.b);
            if (text.textContent.trim() && px < 7.9) problems.push(`${text.textContent} is ${px.toFixed(1)}px`);
          }
          return problems;
        }"""
        stages = ",".join(f'p{i}: {{ kind: "pump", label: "Stage {i}", sub: "a note" }}' for i in range(6))
        joins = ",".join(f'{{ from: "p{i}", to: "p{i + 1}" }}' for i in range(5))
        row = f'{{ title: "Long row", layout: "row", parts: {{ {stages} }}, links: [{joins}] }}'
        sizes = [(390, 640), (844, 390), (740, 520), (768, 1024), (1024, 600), (1280, 720), (2560, 1440)]
        for name, source in {"Busy": scene(busy, "Busy"), "One chart": scene(single, "One chart"), "Long row": scene(row, "Long row"), "No stage": bare}.items():
            self.doc.write_text(f"# {name}\n\n{source}\n")
            for browser in (self.browser, self.webkit):
                context = browser.new_context(viewport={"width": 1200, "height": 900})
                self.addCleanup(context.close)
                page = context.new_page()
                page.goto(f"{self.srv.origin}/#t=test-token")
                page.locator("figcaption", has_text=name).click()
                page.keyboard.press("o")
                page.frame_locator("iframe").locator("body.fullscreen").wait_for()
                frame = page.query_selector("iframe").content_frame()
                for panel in (False, True):
                    if panel:
                        page.keyboard.press("c")
                        page.locator("#composer-input").wait_for()
                    for width, height in sizes:
                        page.set_viewport_size({"width": width, "height": height})
                        page.wait_for_timeout(250)
                        with self.subTest(figure=name, browser=browser.browser_type.name, panel=panel, size=(width, height)):
                            deadline = time.monotonic() + 5  # a slow machine needs a while to lay out again
                            while (problems := frame.evaluate(lost)) and time.monotonic() < deadline:
                                page.wait_for_timeout(100)
                            self.assertEqual(problems, [])
                            if name == "Busy" and (width, height) == (844, 390) and not panel:
                                # Measured at once: the drawing must follow its container before the next layout.
                                view, drawing = frame.evaluate("""() => {
                                  document.body.style.width = '600px';
                                  const widths = ['.scene-view', '.scene'].map((s) => document.querySelector(s).getBoundingClientRect().width);
                                  document.body.style.width = '';
                                  return widths;
                                }""")
                                self.assertLessEqual(drawing, view)
                            if width >= 1280 or (height >= 520 and width >= 740 and not panel):
                                self.assertLessEqual(*frame.evaluate("[document.documentElement.scrollHeight, innerHeight + 1]"))
                            if panel:
                                figure, notes = page.locator(".expanded-diagram").bounding_box(), page.locator("#panel").bounding_box()
                                self.assertTrue(figure["x"] + figure["width"] <= notes["x"] or figure["y"] + figure["height"] <= notes["y"])
                context.close()

    def test_revision_keeps_the_figure_fullscreen(self):
        self.page.locator(".u-diagram").click()
        self.page.keyboard.press("o")
        self.doc.write_text(SOURCE.replace("An assumption", "New line. [!derived]\nAn assumption"))
        self.page.locator(".u", has_text="New line.").wait_for(state="attached")
        self.assertEqual(self.page.locator(".u-diagram.expanded-diagram").count(), 1)
        self.page.keyboard.press("Escape")
        self.assertEqual(self.page.locator(".expanded-diagram, [inert]").count(), 0)
        self.assertEqual(self.errors, [])

    def test_a_fullscreen_widget_can_be_annotated(self):
        self.widget.locator("#position").click()
        self.page.keyboard.press("o")
        self.widget.locator("body.fullscreen").wait_for()
        self.widget.locator("#enabled").check()
        self.page.keyboard.press("c")
        self.page.wait_for_function("() => document.activeElement.id === 'composer-input'")
        self.page.keyboard.type("too slow")
        self.page.keyboard.press("Enter")
        self.assertEqual(self.page.locator(".annotation .note").text_content(), "too slow")
        self.assertIn("enabled=true", self.page.locator(".annotation .where").text_content())
        self.assertEqual(self.page.locator(".expanded-diagram").count(), 1)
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

    def test_terminal_type_badges_comment_decoration_zoom_and_quiet_disconnect(self):
        self.assertNotIn("/session-state/", self.page.locator("header").inner_text())
        self.assertEqual(self.page.locator(".claim-status[data-missing]").count(), 1)
        self.assertIn("monospace", self.page.locator("#doc").evaluate("(el) => getComputedStyle(el).fontFamily"))
        self.assertEqual(self.page.evaluate(
            """() => getComputedStyle(document.querySelector('[data-layer="dm-cursor"] > div')).animationName"""), "cursor-blink")
        self.page.emulate_media(reduced_motion="reduce")
        self.assertEqual(self.page.evaluate(
            """() => getComputedStyle(document.querySelector('[data-layer="dm-cursor"] > div')).animationName"""), "none")
        self.page.keyboard.type("jcExplain")
        self.page.keyboard.press("Enter")
        self.page.locator(".u.has-note").wait_for()
        self.assertEqual(self.page.locator(".u[data-count]").count(), 0)
        for width in (1600, 800, 400):
            self.page.set_viewport_size({"width": width, "height": 700})
            self.assertTrue(self.page.locator("#doc").is_visible())
            self.assertTrue(self.page.evaluate("document.body.scrollWidth <= innerWidth"))
        self.page.route("**/api/state?*", lambda route: route.abort())
        self.srv.session.claim("poll-again")
        self.page.wait_for_selector("#error:not([hidden])")
        self.assertLess(self.page.locator("#error").bounding_box()["height"], 110)
        self.assertEqual(self.errors, [])

    def test_annotations_and_clip_work_without_the_server_and_sync_when_it_returns(self):
        stored = lambda: [a["note"] for a in self.srv.session.annotations]  # noqa: E731

        def ex(command):
            self.page.keyboard.type(f":{command}")
            self.page.keyboard.press("Enter")

        self.context.grant_permissions(["clipboard-read", "clipboard-write"])
        self.context.set_offline(True)
        self.srv.session.claim("poll-again")
        self.page.wait_for_selector("#error:not([hidden])")
        self.page.keyboard.type("jcWritten offline")
        self.page.keyboard.press("Enter")
        self.page.keyboard.press("Escape")
        ex("clip")
        self.page.wait_for_function("async () => (await navigator.clipboard.readText()).includes('Written offline')")
        copied = self.page.evaluate("navigator.clipboard.readText()")
        self.assertTrue(copied.startswith(f"## Presentation: {self.doc}\n\nI reviewed this document"))
        self.assertRegex(copied, r'1\. `live\.md:3` ".+" - Written offline\n')
        self.assertEqual(stored(), [])

        self.context.set_offline(False)
        self.page.wait_for_selector("#error", state="hidden")
        deadline = time.monotonic() + 5
        while not stored() and time.monotonic() < deadline:
            self.page.wait_for_timeout(50)
        self.assertEqual(stored(), ["Written offline"])

        self.page.keyboard.type("i, then edited")
        self.page.keyboard.press("Enter")
        self.page.wait_for_function("() => document.querySelector('.note').textContent === 'Written offline, then edited'")
        self.page.reload()
        self.page.locator(".u.has-note").wait_for()
        self.page.keyboard.type("jdd")
        self.page.locator(".u.has-note").wait_for(state="detached")
        self.page.keyboard.type("CWhole page")
        self.page.keyboard.press("Enter")
        ex("clear")
        self.page.wait_for_timeout(300)
        self.assertEqual(stored(), [])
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

    def scene_frame(self, spec, **options):
        self.doc.write_text(f"# Scene\n\n{scene(spec)}\n")
        context = self.browser.new_context(viewport={"width": 1400, "height": 1000}, **options)
        self.addCleanup(context.close)
        page = context.new_page()
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.goto(f"{self.srv.origin}/#t=test-token")
        iframe = page.locator("figure", has_text="Example").locator("iframe")
        iframe.scroll_into_view_if_needed()
        frame = iframe.element_handle().content_frame()
        frame.wait_for_function("() => window.__scene?.goto")
        frame.locator(".scene-story-text").click()  # keys go to the focused frame
        return page, frame

    def test_a_step_zooms_into_its_event_slows_it_down_and_stops(self):
        _, frame = self.scene_frame(EVENTS)
        view = "() => document.querySelector('.scene-view svg').getAttribute('viewBox').split(' ').map(Number)"
        time_now = "() => __scene.state.t"
        whole = frame.evaluate(view)
        self.assertEqual(frame.locator(".scene-plot .s-window").count(), 2)
        frame.locator("body").press("ArrowRight")
        frame.wait_for_function("() => __scene.state.t > 4.01")
        zoomed = frame.evaluate(view)
        self.assertLess(zoomed[2], whole[2] * 0.75)
        self.assertEqual(frame.locator(".scene-map.on").count(), 1)
        self.assertEqual(frame.locator(".scene-plot .s-window").count(), 1)
        # A tenth of the speed takes ten times as long, and pausing freezes the event.
        for _ in range(3):
            frame.get_by_role("button", name="Slower").click()
        self.assertEqual(frame.locator(".scene-tempo output").text_content(), "0.1×")
        frame.get_by_role("button", name="Pause").click()
        paused = frame.evaluate(time_now)
        frame.wait_for_timeout(300)
        self.assertEqual(frame.evaluate(time_now), paused)
        frame.get_by_role("button", name="Play", exact=True).click()
        for _ in range(5):
            frame.get_by_role("button", name="Faster").click()
        frame.wait_for_function("() => document.querySelector('.scene-story-pace').textContent.includes('finished')")
        end = frame.evaluate("() => ({ ...__scene.state })")
        self.assertAlmostEqual(end["t"], 4.2)
        frame.wait_for_timeout(200)
        self.assertEqual(frame.evaluate(time_now), end["t"])
        frame.get_by_role("button", name="Replay").click()
        self.assertLess(frame.evaluate(time_now), 4.2)
        frame.wait_for_function("() => document.querySelector('.scene-story-pace').textContent.includes('finished')")
        self.assertEqual(frame.evaluate("() => __scene.state.v"), end["v"])
        frame.locator("body").press("ArrowLeft")
        frame.wait_for_function(f"(whole) => String(({view})()) === String(whole)", arg=whole)
        self.assertEqual(self.errors, [])

    def test_a_step_without_motion_shows_the_end_of_its_event(self):
        _, frame = self.scene_frame(EVENTS, reduced_motion="reduce")
        frame.locator("body").press("ArrowRight")
        self.assertAlmostEqual(frame.evaluate("() => __scene.state.t"), 4.2)
        frame.get_by_role("button", name="Play", exact=True).click()
        self.assertLess(frame.evaluate("() => __scene.state.t"), 4.2)
        self.assertEqual(self.errors, [])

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

    def test_mermaid_is_themed_and_fills_fullscreen(self):
        self.doc.write_text("# Sequence\n\n```mermaid Handshake\nsequenceDiagram\n  autonumber\n"
                            "  A->>B: SYN\n  Note over A,B: a note\n```\n")
        for browser in (self.browser, self.webkit):
            with self.subTest(browser=browser.browser_type.name):
                page = self.open_page(browser)
                svg = page.locator("figure[data-mermaid=ready] > svg")
                svg.wait_for()
                self.assertEqual(page.locator("foreignObject").count(), 0)
                fill = "(node) => getComputedStyle(node).fill"
                self.assertEqual(page.locator("text.noteText").evaluate(fill), "rgb(230, 237, 243)")
                self.assertEqual(page.locator("text.sequenceNumber").first.evaluate(fill), "rgb(13, 17, 23)")
                inline = svg.bounding_box()["height"]
                page.locator("figure figcaption").click()
                page.keyboard.press("o")
                self.assertGreater(svg.bounding_box()["height"], inline * 1.3)
        self.assertEqual(self.errors, [])

    def open_page(self, browser):
        context = browser.new_context(viewport={"width": 1400, "height": 900})
        self.addCleanup(context.close)
        page = context.new_page()
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.goto(f"{self.srv.origin}/#t=test-token")
        return page

    def annotate(self, page, text):
        page.keyboard.press("c")
        page.keyboard.type(text)
        page.keyboard.press("Enter")

    def test_math_in_a_diagram_is_drawn_and_named(self):
        self.doc.write_text("# Flow\n\n```mermaid\nflowchart LR\n  A -->|$V_{out}$ now| B\n```\n")
        for browser in (self.browser, self.webkit):
            with self.subTest(browser=browser.browser_type.name):
                page = self.open_page(browser)
                edge = page.locator("figure[data-mermaid=ready] [data-text='V_out now']").first
                edge.wait_for()
                heights = page.locator("figure text tspan").filter(has_text=re.compile("^(V|out|now)$")).evaluate_all(
                    "(all) => all.filter((t) => !t.childElementCount).map((t) => [t.textContent, t.getStartPositionOfChar(0).y])")
                at = {text: y for text, y in heights}
                self.assertGreater(at["out"], at["V"] + 1)

    def test_every_mermaid_component_takes_its_own_annotation(self):
        flow = "flowchart LR\n  A[Start here] -->|yes| B{Check}\n  subgraph S[Group]\n    B --> C\n  end\n"
        self.doc.write_text(f"# Flow\n\n```mermaid Plan\n{flow}```\n")
        for browser in (self.browser, self.webkit):
            with self.subTest(browser=browser.browser_type.name):
                page = self.open_page(browser)
                figure = page.locator("figure[data-mermaid=ready]")
                figure.wait_for()
                # Inline: click a node, then the bare line of an edge.
                figure.locator(".node[data-label='node A'] text").click()
                self.annotate(page, "rename this")
                page.keyboard.press("Escape")
                figure.hover()  # waits until the closing panel no longer moves the figure
                spot = figure.locator("[data-label='edge B>C'] .hit, [data-label='edge B>C'] + .hit").first.evaluate(
                    "(line) => { const p = line.getPointAtLength(line.getTotalLength() / 2).matrixTransform(line.getScreenCTM()); return [p.x, p.y + 4]; }")
                page.mouse.click(*spot)
                self.assertIn("edge B>C", page.locator("#position").text_content())
                self.annotate(page, "why this way?")
                # Fullscreen: move between parts with the keyboard, and annotate without leaving.
                page.keyboard.press("Escape")
                figure.locator("figcaption").click()
                page.keyboard.press("o")
                figure.locator("[data-label='node A'] text").click()
                self.assertEqual(page.locator(".annotation.active .note").text_content(), "rename this")
                page.keyboard.press("l")
                self.assertIn("edge A>B “yes”", page.locator("#position").text_content())
                self.annotate(page, "what about no?")
                self.assertEqual(page.locator(".expanded-diagram").count(), 1)
                panel, open_figure = page.locator("#panel").bounding_box(), figure.bounding_box()
                self.assertLessEqual(open_figure["x"] + open_figure["width"], panel["x"])
                page.wait_for_function("() => document.querySelectorAll('.annotation').length === 3")
                self.assertGreaterEqual(figure.locator(".noted").count(), 3)
                # dd deletes the note of the selected part only.
                page.keyboard.press("l")
                self.assertIn("node B", page.locator("#position").text_content())
                page.keyboard.press("d"); page.keyboard.press("d")
                self.assertEqual(page.locator(".annotation").count(), 3)
                page.keyboard.press("h")
                page.keyboard.press("d"); page.keyboard.press("d")
                self.assertEqual(page.locator(".annotation").count(), 2)
                page.keyboard.type(":clear"); page.keyboard.press("Enter")
                page.wait_for_function("() => !document.querySelector('.annotation')")
                page.wait_for_timeout(300)
        self.assertEqual(self.errors, [])

    def test_a_selected_mermaid_part_is_filled_and_restored(self):
        self.doc.write_text("# Flow\n\n```mermaid Plan\nflowchart LR\n  A[Start] -->|go| B[Stop]\n```\n")
        paint = """(parts) => parts.flatMap((part) => [part, ...part.querySelectorAll('*')]).filter((node) => node.matches('rect, polygon, path:not(.hit), text')).map((node) => {
          const { fill, stroke, strokeWidth } = getComputedStyle(node); return [node.localName, fill, stroke, strokeWidth]; })"""
        for browser in (self.browser, self.webkit):
            with self.subTest(browser=browser.browser_type.name):
                page = self.open_page(browser)
                figure = page.locator("figure[data-mermaid=ready]")
                figure.wait_for()
                node, edge = (figure.locator(f"[data-label='{label}']") for label in ("node A", "edge A>B"))
                plain = node.evaluate_all(paint), edge.evaluate_all(paint)
                node.locator("text").click()
                page.wait_for_timeout(300)
                shapes = {name: fill for name, fill, *_ in node.evaluate_all(paint)}
                self.assertEqual(shapes["rect"], "rgb(57, 197, 207)")
                self.assertEqual(shapes["text"], "rgb(6, 21, 26)")
                figure.get_by_text("go", exact=True).click()
                page.wait_for_timeout(300)
                self.assertEqual(node.evaluate_all(paint), plain[0])
                self.assertIn("4px", [width for *_, width in edge.evaluate_all(paint)])
                node.locator("text").click()
                page.wait_for_timeout(300)
                self.assertEqual(edge.evaluate_all(paint), plain[1])
        self.assertEqual(self.errors, [])

    def test_a_component_note_survives_a_new_label_and_reports_a_removed_part(self):
        self.doc.write_text("# Flow\n\n```mermaid Plan\nflowchart LR\n  A[Start] --> B[Stop]\n```\n")
        self.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=self.srv.origin)
        figure = self.page.locator("figure[data-mermaid=ready]")
        figure.locator("[data-label='node B'] text").click()
        self.annotate(self.page, "too early")
        self.doc.write_text("# Flow\n\n```mermaid Plan\nflowchart LR\n  A[Start] --> B[Finish]\n```\n")
        figure.locator("[data-label='node B'].noted", has_text="Finish").wait_for()
        self.assertEqual(self.page.locator(".annotation.outdated").count(), 0)
        self.doc.write_text("# Flow\n\n```mermaid Plan\nflowchart LR\n  A[Start] --> C[Other]\n```\n")
        self.page.locator(".annotation.outdated").wait_for()
        self.page.keyboard.type(":clip"); self.page.keyboard.press("Enter")
        self.page.locator("#message", has_text="copied").wait_for()
        self.assertIn('(text since changed; diagram element: node B "Stop") - too early',
                      self.page.evaluate("navigator.clipboard.readText()"))
        self.assertEqual(self.errors, [])

    def test_fullscreen_zooms_pans_and_resets(self):
        self.doc.write_text("# Flow\n\n```mermaid Plan\nflowchart LR\n  A[Start] --> B[Stop]\n```\n")
        figure = self.page.locator("figure[data-mermaid=ready]")
        figure.locator("figcaption").click()
        self.page.keyboard.press("o")
        node = figure.locator("[data-label='node A'] rect").first
        before = node.bounding_box()
        for _ in range(3):
            self.page.keyboard.press("+")
        self.assertGreater(node.bounding_box()["width"], before["width"] * 1.8)
        zoomed = figure.locator("svg").evaluate("(svg) => svg.style.transform")
        self.page.mouse.move(600, 400); self.page.mouse.down(); self.page.mouse.move(640, 430, steps=4); self.page.mouse.up()
        self.assertNotEqual(figure.locator("svg").evaluate("(svg) => svg.style.transform"), zoomed)
        self.assertEqual(self.page.locator("figure .element").count(), 0)
        self.page.keyboard.press("0")
        self.assertAlmostEqual(node.bounding_box()["x"], before["x"], delta=1)
        self.assertEqual(self.errors, [])


    def test_an_image_is_annotated_whole_and_zooms_in_fullscreen(self):
        self.page.screenshot(path=self.directory / "shot.png")
        self.doc.write_text("# Options\n\nBefore.\n\n![Option A](shot.png)\n")
        image = self.page.locator("figure img")
        image.wait_for()
        self.assertGreater(image.evaluate("(img) => img.decode().then(() => img.naturalWidth)"), 0)
        image.click()
        self.page.keyboard.press("o")
        before = image.bounding_box()
        self.assertGreater(before["height"], 600)
        self.page.keyboard.press("+")
        self.assertGreater(image.bounding_box()["width"], before["width"] * 1.2)
        self.page.keyboard.press("0")
        self.page.keyboard.press("c")
        self.page.locator("#composer-input").fill("This one")
        self.page.keyboard.press("Enter")
        self.page.locator("figure.has-note img").wait_for()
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
EVENTS = """{
  title: "Step response", duration: 10,
  params: { load: { label: "Load", min: 1, max: 10, value: 5 } },
  init: { v: 0 },
  update(s, dt) { s.v += ((s.t < 4 ? 0 : s.load) - s.v) / 0.5 * dt; },
  parts: { a: { kind: "source" }, b: { kind: "controller" }, c: { kind: "motor" }, d: { kind: "gauge", value: s => s.v.toFixed(2) } },
  links: [{ from: "a", to: "b", rate: s => s.v / 10 }, { from: "b", to: "c", rate: s => s.v / 10 }, { from: "c", to: "d", rate: s => s.v / 10 }],
  charts: [{ title: "Speed", series: { v: s => s.v } }],
  layout: "row",
  steps: [
    { title: "All", text: "The whole run." },
    { title: "Kick", text: "The load arrives.", focus: ["a", "b"], play: [4, 4.2], takes: 1 },
    { title: "Settle", text: "It settles.", focus: ["c", "d"], play: [4.2, 7] },
  ],
}"""

FLOW = """{
  title: "Load", params: { load: { label: "Load", min: 0, max: 1, value: 0.5 } },
  parts: { a: { kind: "user" }, b: { kind: "server", level: s => s.load } },
  links: [{ from: "a", to: "b", rate: s => s.load }],
  steps: [{ title: "Full", text: "Full load.", set: { load: 1 } }],
}"""


def scene(spec, caption="Example"):
    return f"```scene {caption}\n{spec}\n```"


@unittest.skipUnless(importlib.util.find_spec("playwright"), "run this test with uv run --script")
class SceneCheckTest(unittest.TestCase):
    def check(self, source, name="scenes.md"):
        with tempfile.TemporaryDirectory() as temp:
            doc = Path(temp) / name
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
            (EVENTS, "takes: 1", "takes: 0", "steps[1].takes"),
            (EVENTS, "duration: 10", "duration: 3", "steps[1].play"),
            (FLOW, "params: {", "duration: -1, params: {", "duration"),
            (EVENTS, "{ v: s => s.v }", "{ v: s => 5 + s.v / 1e4 }", "sees a flat line"),
            (EVENTS, "duration: 10", "duration: 10, timeScale: 1e-5", "delete timeScale"),
            (FLOW, 'kind: "user"', 'kind: "battery", label: "Output cap"', "draws a battery, but nothing in"),
            (FLOW, 'kind: "user"', 'kind: "battery", label: "Battery"', None),
            (FLOW, 'kind: "user"', 'label: "V_out"', "write $V_{out}$"),
            (FLOW, 'kind: "user"', 'label: "$V_{out}$", level: s => s.load', None),
            (FLOW, 'kind: "user"', 'color: s => s.load > 0 ? "warn" : "muted"', '"warn" is not a colour'),
            (FLOW, 'kind: "user"', 'color: "accent"', '"accent" is not a colour'),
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

    def test_a_script_that_never_ends_is_an_error_not_a_hang(self):
        import presentation

        with tempfile.TemporaryDirectory() as temp, patch.object(presentation, "FIGURE_SECONDS", 5):
            doc = Path(temp) / "page.md"
            doc.write_text("# Page\n\n" + scene(FLOW) + "\n\n" + scene(FLOW.replace("params: {", "update(s) { while (true) s.x = 1; }, params: {")))
            checked = presentation.audit(doc, Path(temp))
        good, endless = checked["figures"]
        self.assertEqual(good["errors"], [])
        self.assertIn("endless loop", endless["errors"][0])

    def test_a_raw_subscript_in_mermaid_is_reported(self):
        raw, drawn = self.check("# M\n\n```mermaid\nflowchart LR\n  A -->|V_out| B\n```\n\n```mermaid\nflowchart LR\n  A[user_id] -->|$V_{out}$| B\n```\n")["figures"]
        self.assertIn("write $V_{out}$", " ".join(raw["warnings"]))
        self.assertEqual(drawn["warnings"], [])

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

    def test_a_mermaid_file_is_checked_for_errors_and_contrast(self):
        for source, level, expected in (
            ("flowchart LR\n  A --> --> B\n", "errors", "document line 2: Expected a node id"),
            ("flowchart LR\n  A[Faint] --> B\n  style A fill:#eeeeee,color:#cccccc\n", "warnings", 'text "Faint" has low contrast'),
        ):
            [figure] = self.check(source, "flow.mmd")["figures"]
            self.assertIn(expected, " ".join(figure[level]))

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
