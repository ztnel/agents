#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.66.1", "pillow==12.0.0"]
# ///
"""Capture HTML mockups as PNG or GIF on a virtual clock. JSON in, JSON out."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

FPS = 20
HOLD_MS = 1200  # the last frame rests before the loop restarts
STRIP = 6  # frames in the contact sheet
# A file has no charset header, so the browser would guess and break scripts that hold Unicode.
TEXT = {".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css"}
LOCAL = ("127.0.0.1", "localhost", "[::1]", "::1")

# Timers and requestAnimationFrame follow Playwright's clock. CSS, Web and SMIL animations do not,
# so each one is held and moved by hand; a finite one is finished at its end so its events fire.
ADVANCE = """({ now, dt }) => {
  const held = window.__mockupHeld ??= new WeakSet();
  for (const a of document.getAnimations()) {
    if (a.playState === 'finished') continue;
    if (!held.has(a)) { held.add(a); if (a.playState === 'running') { a.pause(); a.currentTime = 0; } else held.delete(a); continue; }
    const next = a.currentTime + dt;
    if (next >= a.effect.getComputedTiming().endTime) { held.delete(a); a.finish(); } else a.currentTime = next;
  }
  for (const svg of document.querySelectorAll('svg')) if (!svg.ownerSVGElement) { svg.pauseAnimations(); svg.setCurrentTime(now / 1000); }
}"""

# What the viewer cannot otherwise see in a recording: the key pressed and where the pointer is.
OVERLAY = """({ key, x, y, down }) => {
  let host = document.getElementById('__mockup');
  if (!host) {
    host = document.createElement('div');
    host.id = '__mockup';
    host.style.cssText = 'all:initial;position:fixed;inset:0;pointer-events:none;z-index:2147483647';
    host.attachShadow({ mode: 'open' }).innerHTML = `<style>
      kbd { position: absolute; right: 12px; top: 12px; padding: 6px 14px; border-radius: 8px;
        font: 600 16px/1.2 system-ui, sans-serif; color: #fff; background: #000c; border: 1px solid #fff8; }
      i { position: absolute; width: 22px; height: 22px; margin: -12px; border-radius: 50%; border: 2px solid #fff; background: #fff4; box-shadow: 0 0 0 1px #0008; }
      i.down { background: #fffc; } [hidden] { display: none; }</style><kbd hidden></kbd><i hidden></i>`;
    document.documentElement.append(host);
  }
  const [kbd, dot] = ['kbd', 'i'].map((name) => host.shadowRoot.querySelector(name));
  kbd.hidden = !key; kbd.textContent = key || '';
  dot.hidden = x === null; dot.className = down ? 'down' : '';
  if (x !== null) { dot.style.left = x + 'px'; dot.style.top = y + 'px'; }
}"""
KEYS = {"ArrowRight": "→", "ArrowLeft": "←", "ArrowUp": "↑", "ArrowDown": "↓", " ": "Space"}


class MockupError(Exception):
    """A fault the author can fix, reported without its type."""


class Recording:
    """One open mockup, moved through time by hand."""

    def __init__(self, page, steps: list[dict]) -> None:
        self.page, self.steps, self.now = page, sorted(steps, key=lambda s: s["at"]), 0
        self.key, self.key_until, self.point, self.down_until = "", 0, None, 0

    def tick(self, dt: int) -> None:
        self.page.clock.run_for(dt)
        self.now += dt
        self._animate(dt)

    def _animate(self, dt: int) -> None:
        for frame in self.page.frames:
            frame.evaluate(ADVANCE, {"now": self.now, "dt": dt})

    def act(self) -> None:
        """Perform every step that is due."""
        acted = False
        while self.steps and self.steps[0]["at"] * 1000 <= self.now:
            step = self.steps.pop(0)
            acted = True
            if "press" in step:
                self.page.keyboard.press(step["press"])
                self.key, self.key_until = KEYS.get(step["press"], step["press"]), self.now + 800
                continue
            selector = step.get("click") or step["hover"]
            target = self.page.locator(selector)
            count = target.count()
            box = target.first.bounding_box() if count else None
            if not box:
                raise MockupError(f"step at {step['at']}s: {selector!r} matches {'no visible' if count else 'no'} element")
            self.point = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            self.page.mouse.move(*self.point)
            if "click" in step:
                self.page.mouse.click(*self.point)
                self.down_until = self.now + 300
        if acted:
            self._animate(0)  # hold transitions the step just started

    def advance(self, until: int, frame: int) -> None:
        while self.now < until:
            self.act()
            self.tick(min(frame, until - self.now))
        self.act()

    def frame(self, overlay: bool) -> bytes:
        if overlay:
            x, y = self.point or (None, None)
            self.page.evaluate(OVERLAY, {"key": self.key if self.now < self.key_until else "", "x": x, "y": y,
                                         "down": self.now < self.down_until})
        return self.page.screenshot()


def save_gif(shots: list[bytes], target: Path, frame: int) -> None:
    from PIL import Image

    frames = [Image.open(io.BytesIO(shot)).convert("RGB") for shot in shots]
    # One palette for the whole loop: per-frame palettes make flat areas shimmer.
    sample = frames[:: max(1, len(frames) // 8)]
    width, height = frames[0].size
    sheet = Image.new("RGB", (width, height * len(sample)))
    for i, image in enumerate(sample):
        sheet.paste(image, (0, i * height))
    palette = sheet.quantize(255, method=Image.Quantize.MEDIANCUT, kmeans=1)
    indexed = [image.quantize(palette=palette, dither=Image.Dither.NONE) for image in frames]
    indexed[0].save(target, format="GIF", save_all=True, append_images=indexed[1:], loop=0,
                    duration=[frame] * (len(frames) - 1) + [HOLD_MS], optimize=False)


def save_strip(shots: list[bytes], target: Path, frame: int) -> list[float]:
    """A contact sheet, because an image viewer may show only a GIF's first frame."""
    from PIL import Image

    count = min(STRIP, len(shots))
    picks = [round(i * (len(shots) - 1) / max(1, count - 1)) for i in range(count)]
    images = [Image.open(io.BytesIO(shots[i])).convert("RGB") for i in picks]
    for image in images:
        image.thumbnail((720, 720))
    width, height = images[0].size
    sheet = Image.new("RGB", (2 * width + 8, (count + 1) // 2 * (height + 8) - 8), "white")
    for i, image in enumerate(images):
        sheet.paste(image, (i % 2 * (width + 8), i // 2 * (height + 8)))
    sheet.save(target, format="PNG")
    return [round(i * frame / 1000, 2) for i in picks]


def capture(browser, item: dict) -> dict:
    spec, source, stem = item["spec"], Path(item["source"]), Path(item["out"])
    seconds, frame = spec["seconds"], 1000 // FPS
    problems: list[str] = []
    warnings: list[str] = []
    borrowed = False  # whether anything comes from the project rather than the mockup's own folder
    context = browser.new_context(viewport=dict(zip(("width", "height"), spec["size"])), color_scheme=spec["scheme"],
                                  device_scale_factor=1.5 if seconds else 2)

    def route(request_route) -> None:
        nonlocal borrowed
        url = urlsplit(request_route.request.url)
        borrowed |= url.hostname in LOCAL or (url.scheme == "file" and source.parent not in Path(unquote(url.path)).parents)
        if url.scheme in ("http", "https") and url.hostname not in LOCAL:
            problems.append(f"blocked {request_route.request.url}: mockups load only local files and local servers")
            request_route.abort()
        elif url.scheme == "file" and (kind := TEXT.get(Path(url.path).suffix)) and (path := Path(unquote(url.path))).is_file():
            request_route.fulfill(body=path.read_bytes(), content_type=f"{kind}; charset=utf-8")
        else:
            request_route.continue_()

    context.route("**/*", route)
    result = {"mockup": str(source)}
    try:
        page = context.new_page()
        page.on("pageerror", lambda error: problems.append(f"script: {error}"))
        page.on("requestfailed", lambda request: None if request.url.startswith("http") else
                problems.append(f"cannot load {request.url}"))
        page.clock.install(time=0)
        page.clock.pause_at(1)
        page.goto(source.as_uri())
        page.evaluate("() => document.fonts.ready.then(() => 0)")
        recording = Recording(page, spec["steps"])
        recording.tick(0)
        recording.advance(round(spec["start"] * 1000), frame)
        spill = page.evaluate("() => { const d = document.scrollingElement; return [d.scrollWidth - innerWidth, d.scrollHeight - innerHeight]; }")
        if max(spill) > 1:
            warnings.append(f"content is cut off by {max(0, spill[0])}px across and {max(0, spill[1])}px down; raise size or shrink it")
        if not borrowed and not spec["standalone"]:
            raise MockupError("not rendered: it loads nothing from the project, so it shows an invented interface. " + item["borrow"])
        if seconds:
            shots = [recording.frame(True)]
            while recording.now < round((spec["start"] + seconds) * 1000):
                recording.advance(recording.now + frame, frame)
                shots.append(recording.frame(True))
            image, strip = stem.with_suffix(".gif"), stem.with_name(stem.name + ".frames.png")
            save_gif(shots, image, frame)
            result["frames"] = str(strip)
            result["frames_at"] = save_strip(shots, strip, frame)
        else:
            image = stem.with_suffix(".png")
            image.write_bytes(recording.frame(False))
        result |= {"image": str(image), "kb": image.stat().st_size // 1024, "markdown": f"![{item['title']}](<{image}>)"}
    except Exception as exc:  # noqa: BLE001 - one broken mockup must not hide the others
        problems.append(str(exc).splitlines()[0] if isinstance(exc, MockupError) else f"{type(exc).__name__}: {exc}"[:400])
    finally:
        context.close()
    return result | {"errors": list(dict.fromkeys(problems)), "warnings": warnings}


def main() -> None:
    from playwright.sync_api import sync_playwright

    items = json.loads(sys.stdin.read())
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch()
        try:
            json.dump([capture(browser, item) for item in items], sys.stdout)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
