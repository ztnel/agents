#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.66.1"]
# ///
"""Render inert browser snapshots locally; never execute document code or fetch URLs."""

from __future__ import annotations

import base64
import html
import json
import sys
from pathlib import Path


def render(payload: dict) -> bytes:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as runtime:
        browser = runtime.chromium.launch()
        try:
            context = browser.new_context(java_script_enabled=False, device_scale_factor=2)
            context.route("**/*", lambda route: route.abort())
            page = context.new_page()
            images = {}
            for item in payload["snapshots"]:
                width = max(1, min(4096, int(item["width"])))
                height = max(1, min(12000, int(item["height"])))
                page.set_viewport_size({"width": width, "height": height})
                page.set_content('<html><body style="margin:0;background:#161b22">'
                                 + item["html"] + "</body></html>")
                images[item["id"]] = base64.b64encode(page.screenshot()).decode()
            markup = payload["html"]
            for key, image in images.items():
                markup = markup.replace(f"presentation-snapshot:{key}", f"data:image/png;base64,{image}")
            authors = ", ".join(payload.get("authors") or [])
            # A fixed element repeats on every printed page.
            mark = f'<div class="authored">authored by {html.escape(authors)}</div>' if authors else ""
            page.emulate_media(media="print")
            page.set_content('<!doctype html><html><head><meta charset="utf-8"><style>'
                             + payload["css"] + '</style></head><body><main><article id="doc">'
                             + markup + "</article></main>" + mark + "</body></html>")
            return page.pdf(format="A4", print_background=True, prefer_css_page_size=True)
        finally:
            browser.close()


def main() -> None:
    payload = json.loads(sys.stdin.read())
    try:
        pdf = render(payload)
    except Exception as exc:
        raise SystemExit(
            f"PDF rendering failed: {exc}\n"
            "Install the local renderer: uv run --script "
            f"{Path(__file__).resolve()} --install"
        ) from exc
    sys.stdout.buffer.write(pdf)


if __name__ == "__main__":
    if sys.argv[1:] == ["--install"]:
        from playwright.__main__ import main as playwright_main

        sys.argv = ["playwright", "install", "chromium"]
        playwright_main()
    else:
        main()
