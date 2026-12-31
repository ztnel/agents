#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.66.1"]
# ///
"""Render a document's figures offline, audit them and return screenshots. JSON in, JSON out."""

from __future__ import annotations

import json
import os
import re
import signal
import sys
from pathlib import Path

ORIGIN = "http://presentation.check"
TEXT_AUDIT = """(root) => {
  const texts = [...root.querySelectorAll('svg text')].filter((t) => t.textContent.trim() && t.getClientRects().length
    && getComputedStyle(t).visibility !== 'hidden' && +getComputedStyle(t).opacity > 0.05);
  const boxes = texts.map((t) => ({ t: t.textContent.trim().slice(0, 40), r: t.getBoundingClientRect(), s: t.ownerSVGElement.getBoundingClientRect() }));
  const out = [];
  boxes.forEach((a, i) => {
    if (a.r.left < a.s.left - 2 || a.r.right > a.s.right + 2 || a.r.top < a.s.top - 2 || a.r.bottom > a.s.bottom + 2) out.push(`text "${a.t}" is cut off by the drawing's edge`);
    boxes.slice(i + 1).forEach((b) => {
      const w = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left), h = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
      if (w > 3 && h > 4) out.push(`text "${a.t}" overlaps "${b.t}"`);
    });
    if (a.r.height < 9) out.push(`text "${a.t}" renders under 9px tall and is hard to read; the drawing is too wide, so keep its parts and lay it out top to bottom or in rows`);
  });
  return out.slice(0, 8);
}"""

# A name such as V_out is one letter and a subscript; longer names, like user_id, are code.
MATH_AUDIT = """(root) => {
  if (root.querySelector('svg[aria-roledescription="class"], svg[aria-roledescription="er"]')) return [];
  const words = [...root.querySelectorAll('svg text, .scene-story-text > *, .scene-chart-title, .control label')].map((t) => t.textContent).join(' ');
  return [...new Set(words.match(/(?<![\\w.])[A-Za-zα-ωΑ-Ω]_\\{?[A-Za-z0-9]+\\}?(?![\\w(])/g) || [])].slice(0, 8)
    .map((t) => `"${t}" prints as typed; write $${t.replace(/_\\{?(\\w+)\\}?/, '_{$1}')}$ to draw the subscript`);
}"""

# Colours come from the author's style and classDef lines; the page's own theme always passes.
DIAGRAM_AUDIT = """(svg) => {
  const parse = (value) => {
    const n = (value || '').match(/[\\d.]+(e-?\\d+)?/g)?.map(Number), scale = /^color\\(srgb/.test(value) ? 255 : 1;
    return n?.length >= 3 ? [n[0] * scale, n[1] * scale, n[2] * scale, n[3] ?? 1] : null;
  };
  const over = (top, under) => [0, 1, 2].map((i) => top[i] * top[3] + under[i] * (1 - top[3]));
  const light = (rgb) => rgb.slice(0, 3).map((v) => v / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
  const shapes = [...svg.querySelectorAll('rect, path, polygon, circle, ellipse')].filter((s) => !s.closest('defs, marker') && !s.matches('.hit'));
  const texts = [...svg.querySelectorAll('text')].filter((t) => t.textContent.trim() && t.getClientRects().length);
  const out = [];
  for (const text of texts) {
    const colour = parse(getComputedStyle(text.querySelector('tspan') || text).fill), box = text.getBoundingClientRect();
    if (!colour) continue;
    const x = box.x + box.width / 2, y = box.y + box.height / 2;
    let under = parse(getComputedStyle(svg.parentElement).backgroundColor);
    for (const shape of shapes) {
      const area = shape.getBoundingClientRect(), style = getComputedStyle(shape), fill = parse(style.fill);
      if (!fill || !(shape.compareDocumentPosition(text) & 4) || x < area.left || x > area.right || y < area.top || y > area.bottom) continue;
      if (!shape.isPointInFill(new DOMPoint(x, y).matrixTransform(shape.getScreenCTM().inverse()))) continue;
      fill[3] *= +style.fillOpacity * +style.opacity;
      under = over(fill, under);
    }
    const [a, b] = [light(over(colour, under)), light(under)].sort((p, q) => q - p), ratio = (a + 0.05) / (b + 0.05);
    if (ratio < 4.5) out.push(`text "${text.textContent.trim().slice(0, 40)}" has low contrast (${ratio.toFixed(1)}:1, needs 4.5:1)`);
  }
  const nodes = svg.querySelectorAll('.node').length, { width, height } = svg.viewBox.baseVal;
  if (nodes > 25 || texts.length > 60 || width > 2400 || height > 2400)
    out.push(`is crowded (${nodes} nodes, ${texts.length} labels, ${Math.round(width)}x${Math.round(height)}); split it into smaller diagrams`);
  return out.slice(0, 8);
}"""


def locate(problem: dict, above: int) -> dict:
    """Point a Mermaid syntax error at its document line and drop the parser's excerpt."""
    where = re.search(r"\bline (\d+)(?:, column \d+)?:?\s*", problem["message"])
    if not where:
        return problem
    detail = problem["message"][where.end():].strip().splitlines()
    return {**problem, "path": f"document line {above + int(where.group(1))}",
            "message": detail[0] if detail else problem["message"]}


def check(payload: dict) -> list[dict]:
    from playwright.sync_api import sync_playwright

    assets, shots = Path(payload["assets"]), Path(payload["shots"])
    results = []
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 900, "height": 900}, device_scale_factor=1.5)

            def serve(route) -> None:
                path = route.request.url.removeprefix(ORIGIN)
                if path in payload["pages"]:
                    route.fulfill(body=payload["pages"][path], content_type="text/html; charset=utf-8")
                elif path in payload["static"]:
                    route.fulfill(body=(assets / path[1:]).read_text(encoding="utf-8"), content_type=payload["static"][path])
                else:
                    route.abort()

            context.route("**/*", serve)
            context.add_init_script("window.__errors = []; addEventListener('error', (e) => __errors.push({ message: e.message,"
                                    " line: e.filename.includes('/figure/') ? e.lineno : 0 }))")

            def give_up(*_) -> None:
                """A script that never yields blocks every browser call, so report from here and leave."""
                results.append({"line": figure["line"], "kind": figure["kind"], "caption": figure["caption"], "warnings": [], "screenshots": {},
                                "errors": [f"script: did not finish in {payload['limit']} s; look for an endless loop or far too many steps"]})
                print(json.dumps(results), flush=True)
                os._exit(0)

            signal.signal(signal.SIGALRM, give_up)
            for figure in payload["figures"]:
                signal.alarm(payload["limit"])
                page = context.new_page()
                found: list[dict] = []
                add = lambda level, path, message: found.append({"level": level, "path": path, "message": message})  # noqa: E731
                page.goto(ORIGIN + figure["page"])
                page.wait_for_timeout(300)
                offset = 2 if figure["kind"] == "scene" else 1
                for error in page.evaluate("() => window.__errors"):
                    where = f"document line {figure['line'] + error['line'] - offset}" if error["line"] > offset else "script"
                    add("error", where, error["message"])
                if figure["kind"] == "scene":
                    ready = page.evaluate("() => !!window.__scene?.audit")
                    if ready:
                        page.evaluate("() => { window.__scene.audit(); window.__scene.skip(8); }")
                    problems = page.evaluate("() => window.__scene?.problems || []")
                    found.extend(problems)
                    if not problems and not ready and not found:
                        add("error", "scene", "did not start; the block must contain one JavaScript object")
                elif figure["kind"] == "mermaid":
                    page.wait_for_function("() => window.__mermaid", timeout=20_000)
                    if message := page.evaluate("() => window.__mermaid.error"):
                        found.append(locate({"level": "error", "path": "mermaid", "message": message}, figure["above"]))
                    else:
                        for message in page.evaluate(f"() => ({DIAGRAM_AUDIT})(document.querySelector('figure > svg'))"):
                            add("warning", "diagram", message)
                else:
                    page.wait_for_timeout(700)
                for message in page.evaluate(f"() => ({TEXT_AUDIT})(document.body)"):
                    add("warning", "layout", message)
                if figure["kind"] in ("scene", "mermaid"):
                    for message in page.evaluate(f"() => ({MATH_AUDIT})(document.body)"):
                        add("warning", "math", message)
                stem = f"line-{figure['line']}"
                image = shots / f"{stem}.png"
                page.screenshot(path=image, full_page=True)
                shot = {"inline": str(image)}
                if figure["kind"] == "scene" and not any(p["level"] == "error" for p in found):
                    # Later steps zoom in on their focus and event, so each needs its own look.
                    for step in range(1, page.evaluate("() => window.__scene.goto ? window.__scene.steps : 0")):
                        page.evaluate("(step) => { window.__scene.goto(step); window.__scene.skip(3); }", step)
                        page.wait_for_timeout(350)
                        page.screenshot(path=shots / f"{stem}-step-{step + 1}.png", full_page=True)
                        shot.setdefault("steps", []).append(str(shots / f"{stem}-step-{step + 1}.png"))
                if figure["kind"] in ("scene", "mermaid") and not any(p["level"] == "error" for p in found):
                    page.set_viewport_size({"width": 1440, "height": 810})
                    page.evaluate("() => { document.body.classList.add('fullscreen');"
                                  " document.querySelector('figure')?.classList.add('expanded-diagram');"
                                  " postMessage({ demystify: true, type: 'layout', expanded: true }); }")
                    page.wait_for_timeout(400)
                    page.screenshot(path=shots / f"{stem}-fullscreen.png")
                    shot["fullscreen"] = str(shots / f"{stem}-fullscreen.png")
                unique = list({json.dumps(p, sort_keys=True): p for p in found}.values())
                results.append({"line": figure["line"], "kind": figure["kind"], "caption": figure["caption"],
                                "errors": [f"{p['path']}: {p['message']}" for p in unique if p["level"] == "error"],
                                "warnings": [f"{p['path']}: {p['message']}" for p in unique if p["level"] != "error"],
                                "screenshots": shot})
                page.close()
            signal.alarm(0)
        finally:
            browser.close()
    return results


if __name__ == "__main__":
    json.dump(check(json.loads(sys.stdin.read())), sys.stdout)
