#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.66.1"]
# ///
"""Render a document's figures offline, audit them and return screenshots. JSON in, JSON out."""

from __future__ import annotations

import json
import re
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
    if (a.r.height < 9) out.push(`text "${a.t}" renders under 9px tall and is hard to read`);
  });
  return out.slice(0, 8);
}"""


def locate(problem: dict, fence: int) -> dict:
    """Point a Mermaid syntax error at its document line and drop the parser's excerpt."""
    where = re.search(r"\bline (\d+)(?:, column \d+)?:?\s*", problem["message"])
    if not where:
        return problem
    detail = problem["message"][where.end():].strip().splitlines()
    return {**problem, "path": f"document line {fence + int(where.group(1))}",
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
            for figure in payload["figures"]:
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
                    page.wait_for_function("() => window.__mermaid?.done", timeout=20_000)
                    found.extend(locate(problem, figure["line"]) for problem in page.evaluate("() => window.__mermaid.problems"))
                else:
                    page.wait_for_timeout(700)
                for message in page.evaluate(f"() => ({TEXT_AUDIT})(document.body)"):
                    add("warning", "layout", message)
                stem = f"line-{figure['line']}"
                image = shots / f"{stem}.png"
                page.screenshot(path=image, full_page=True)
                shot = {"inline": str(image)}
                if figure["kind"] in ("scene", "mermaid") and not any(p["level"] == "error" for p in found):
                    page.set_viewport_size({"width": 1440, "height": 810})
                    page.evaluate("() => { document.body.classList.add('fullscreen'); }")
                    page.wait_for_timeout(400)
                    page.screenshot(path=shots / f"{stem}-fullscreen.png")
                    shot["fullscreen"] = str(shots / f"{stem}-fullscreen.png")
                unique = list({json.dumps(p, sort_keys=True): p for p in found}.values())
                results.append({"line": figure["line"], "kind": figure["kind"], "caption": figure["caption"],
                                "errors": [f"{p['path']}: {p['message']}" for p in unique if p["level"] == "error"],
                                "warnings": [f"{p['path']}: {p['message']}" for p in unique if p["level"] != "error"],
                                "screenshots": shot})
                page.close()
        finally:
            browser.close()
    return results


if __name__ == "__main__":
    json.dump(check(json.loads(sys.stdin.read())), sys.stdout)
