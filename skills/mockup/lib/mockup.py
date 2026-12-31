#!/usr/bin/env python3
"""mockup — render HTML mockups to PNG stills or GIF recordings.

    mockup.py render <mockup.html>... [--out DIR]

Each file sets its own capture in <script type="application/json" id="mockup">. Outputs JSON on stdout;
exits 1 if any mockup has an error.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_lib"))

from skillkit import proc  # noqa: E402
from skillkit.cli import run_main  # noqa: E402
from skillkit.errors import SkillError, UsageError  # noqa: E402

DEFAULTS = {"size": [960, 600], "seconds": 0, "start": 0, "scheme": "dark", "steps": [], "standalone": False}
MAX_SECONDS = 20
INTERFACE = ("css", "scss", "less", "html", "tsx", "jsx", "vue", "svelte")
ACTIONS = ("press", "click", "hover")
CONFIG = re.compile(r"<script\b(?=[^>]*\bid=[\"']?mockup\b)[^>]*>(.*?)</script>", re.I | re.S)
TITLE = re.compile(r"<title>(.*?)</title>", re.I | re.S)


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def read_spec(source: str) -> dict:
    """The capture settings a mockup declares, checked, with defaults filled in."""
    found = CONFIG.search(source)
    try:
        given = json.loads(found[1]) if found else {}
    except json.JSONDecodeError as exc:
        raise ValueError(f"settings are not valid JSON: {exc}") from None
    if not isinstance(given, dict):
        raise ValueError("settings must be a JSON object")
    if unknown := sorted(given.keys() - DEFAULTS.keys()):
        raise ValueError(f"unknown settings {unknown}; use {list(DEFAULTS)}")
    spec = DEFAULTS | given
    size = spec["size"]
    if not (isinstance(size, list) and len(size) == 2 and all(type(v) is int and 40 <= v <= 2000 for v in size)):
        raise ValueError("size must be [width, height], each 40 to 2000")
    if not all(_number(spec[key]) and 0 <= spec[key] <= MAX_SECONDS for key in ("seconds", "start")):
        raise ValueError(f"seconds and start must be 0 to {MAX_SECONDS}")
    if spec["scheme"] not in ("dark", "light"):
        raise ValueError('scheme must be "dark" or "light"')
    if type(spec["standalone"]) is not bool:
        raise ValueError("standalone must be true or false")
    end = spec["start"] + spec["seconds"]
    for step in spec["steps"] if isinstance(spec["steps"], list) else [None]:
        actions = [key for key in ACTIONS if isinstance(step, dict) and isinstance(step.get(key), str)]
        if len(actions) != 1 or set(step) != {"at", actions[0]} or not _number(step["at"]):
            raise ValueError(f"each step needs a numeric \"at\" and one of {list(ACTIONS)}: {step}")
        if not 0 <= step["at"] <= end:
            raise ValueError(f"step at {step['at']}s is outside the capture, which ends at {end}s")
    return spec


def borrow_hint() -> str:
    """What the mockup should have used, naming the interface files of the project in the working directory."""
    try:
        listed = proc.run(["git", "ls-files", "--full-name", "--", *(f":(top,glob)**/*.{kind}" for kind in INTERFACE)], timeout=10)
        top = proc.run(["git", "rev-parse", "--show-toplevel"], timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        listed = None
    files = sorted(listed.stdout.splitlines(), key=lambda f: (INTERFACE.index(f.rsplit(".", 1)[1]), f.count("/"), f)) if listed and listed.ok else []
    if files:
        return (f"This project has an interface: {', '.join(f'{top}/{f}' for f in files[:6])}. Link its stylesheet by absolute file:// URL "
                "and copy its real markup and content")
    return "Link the project's stylesheet by absolute file:// URL and copy its real markup. If it has no interface yet, set \"standalone\": true"


def cmd_render(args) -> dict:
    items, results = [], []
    seen: set[Path] = set()
    for name in args.mockups:
        path = Path(name).expanduser().resolve()
        if not path.is_file():
            raise UsageError(f"{path} does not exist")
        out = (Path(args.out).expanduser().resolve() if args.out else path.parent) / path.stem
        if out in seen:
            raise UsageError(f"two mockups would both write {out}")
        seen.add(out)
        source = path.read_text(encoding="utf-8")
        title = TITLE.search(source)
        try:
            spec = read_spec(source)
        except ValueError as exc:
            results.append({"mockup": str(path), "errors": [str(exc)]})
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        caption = " ".join(unescape(title[1]).split()) if title else path.stem
        items.append({"source": str(path), "out": str(out), "spec": spec, "title": re.sub(r"[\[\]]", "", caption)})
    if items:
        hint = borrow_hint()
        for item in items:
            item["borrow"] = hint
        script = Path(__file__).with_name("capture.py")
        try:
            done = proc.run_bytes(["uv", "run", "--quiet", "--script", str(script)],
                                  input_bytes=json.dumps(items).encode(), timeout=120 + 90 * len(items))
            failure = None if done.ok else done.stderr.decode(errors="replace")[-1500:]
        except (OSError, subprocess.TimeoutExpired) as exc:
            failure = str(exc)[-1500:]
        if failure is not None:
            raise SkillError(f"cannot render the mockups: {failure}",
                             hint="needs uv, and Chromium once: uv run --with playwright==1.66.1 python -m playwright install chromium")
        results += json.loads(done.stdout)
    ok = not any(r["errors"] for r in results)
    if not ok:
        step = "Fix every error and run the same command again."
    elif any(r.get("warnings") for r in results):
        step = "Resolve every warning and run the same command again, then view every image and frames sheet."
    else:
        step = "View every image, and the frames sheet of every GIF, before showing them."
    return {"ok": ok, "next": step, "mockups": results}


def main(argv) -> int:
    p = argparse.ArgumentParser(prog="mockup.py", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    render = sub.add_parser("render")
    render.add_argument("mockups", nargs="+")
    render.add_argument("--out", help="directory for the images; default: beside each mockup")
    result = cmd_render(p.parse_args(argv))
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return int(not result["ok"])


if __name__ == "__main__":
    run_main(main)
