#!/usr/bin/env python3
"""presentation — show the human a document they can annotate.

    presentation.py open  <doc.md|diagram.mmd> --model M [--no-browser | --browser] [--restart]
    presentation.py check <doc.md> [--shots DIR]
    presentation.py close <doc.md>
    presentation.py list

Outputs JSON on stdout. ``open`` checks every figure and refuses the page while one has an error.
It reuses a running server for the same document; a browser tab opens only when it starts a server,
and ``--browser`` opens another. Annotations reach the agent when the human pastes ``:clip``.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_lib"))

from skillkit import paths, proc  # noqa: E402
from skillkit.cli import run_main  # noqa: E402
from skillkit.errors import SkillError, UsageError  # noqa: E402

import document  # noqa: E402
import server  # noqa: E402

STATE = ("demystify",)
FIGURE_SECONDS = 60  # longest check of one figure


def session_dir(doc: Path, create: bool = False) -> Path:
    return paths.state_dir(*STATE, paths.short_hash(str(doc)), create=create)


def resolve(doc: str) -> Path:
    path = Path(doc).expanduser().resolve()
    if path.suffix.lower() not in (".md", ".markdown", *document.MERMAID_SUFFIXES):
        raise UsageError(f"{path} is not a Markdown (.md) or Mermaid (.mmd) file")
    return path


def load(doc: Path) -> dict | None:
    meta = paths.read_json(session_dir(doc) / "session.json")
    return meta if isinstance(meta, dict) and meta.get("port") else None


def call(meta: dict, route: str, body: dict | None = None, timeout: float = 10) -> dict:
    request = urllib.request.Request(
        f"http://127.0.0.1:{meta['port']}{route}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"X-Token": meta["token"], "Content-Type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - loopback only
            return json.loads(response.read())
    except urllib.error.HTTPError as exc:
        detail = json.loads(exc.read() or b"{}").get("error", exc.reason)
        raise SkillError(f"server rejected {route}: {detail}") from None
    except (urllib.error.URLError, OSError) as exc:
        raise SkillError(f"no presentation server for this document ({exc})",
                         code=4, hint="run: presentation.py open <doc.md> --model <model-id>") from None


def healthy(meta: dict | None) -> bool:
    if not meta:
        return False
    try:
        call(meta, "/health", timeout=2)
        return True
    except SkillError:
        return False


def running(doc: Path) -> dict:
    meta = load(doc)
    if not healthy(meta):
        raise SkillError(f"no presentation server for {doc}", code=4,
                         hint="run: presentation.py open <doc.md> --model <model-id>")
    return meta


def url(meta: dict) -> str:
    return f"http://127.0.0.1:{meta['port']}/#t={meta['token']}"


def cmd_open(args) -> dict:
    doc = resolve(args.doc)
    if not doc.is_file():
        raise UsageError(f"{doc} does not exist")
    directory = session_dir(doc, create=True)
    try:
        checked = audit(doc, directory / "check")
    except SkillError as exc:  # a missing renderer must not keep the human from the page
        checked = {"ok": None, "skipped": str(exc), "next": exc.hint, "figures": []}
    if "document" in checked or any(f["errors"] for f in checked["figures"]):
        return {"opened": False, "check": checked}
    with open(directory / "open.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        meta = load(doc)
        reused = healthy(meta)
        previous = None
        if reused and args.restart:
            # Hand the port and token to the new server privately so open tabs reconnect.
            previous = {"port": meta["port"], "token": meta["token"]}
            if not proc.terminate(meta["pid"]):
                raise SkillError(f"cannot stop server pid {meta['pid']}")
            handoff = directory / "resume.json"
            handoff.write_text(json.dumps(previous))
            os.chmod(handoff, 0o600)
            reused = False
        if not reused:
            (directory / "session.json").unlink(missing_ok=True)
            pid = proc.detach([sys.executable, str(Path(__file__).resolve()), "serve", str(doc)],
                              directory / "server.log")
            deadline = time.monotonic() + 10
            while not ((meta := load(doc)) and meta.get("pid") == pid and healthy(meta)):
                if time.monotonic() > deadline or not proc.pid_alive(pid):
                    proc.terminate(pid)
                    raise SkillError(f"server failed to start; see {directory / 'server.log'}")
                time.sleep(0.1)
    try:
        authors = call(meta, "/agent/author", {"model": args.model})["authors"]
    except SkillError as exc:
        raise SkillError(str(exc), hint="the running server may predate this version; add --restart") from None
    reconnects = previous is not None and previous["port"] == meta["port"]
    tab = bool(args.browser or not (reused or reconnects or args.no_browser))
    if tab:
        webbrowser.open(url(meta))
    return {"opened": True, "doc": str(doc), "url": url(meta), "reused": reused, "pid": meta["pid"],
            "authors": authors, "tab": tab, "check": checked}


def cmd_serve(args) -> None:
    doc = resolve(args.doc)
    directory = session_dir(doc, create=True)
    token, port = server.new_token(), 0
    handoff = directory / "resume.json"
    if handoff.is_file():
        resume = json.loads(handoff.read_text())
        handoff.unlink()
        token, port = resume["token"], resume["port"]

    def ready(srv: server.Server) -> None:
        meta = {"doc": str(doc), "port": srv.server_port, "token": token, "pid": os.getpid()}
        target = directory / "session.json"
        tmp = directory / f"session.json.{os.getpid()}.tmp"
        tmp.write_text(json.dumps(meta))
        os.chmod(tmp, 0o600)
        tmp.replace(target)

    try:
        srv = server.serve(doc, directory / "annotations.json", token, port, ready=ready)
    except OSError:  # the old port was taken meanwhile; open will start a new tab
        token = server.new_token()
        srv = server.serve(doc, directory / "annotations.json", token, ready=ready)
    try:
        srv.serve_forever()
    finally:
        meta = load(doc)
        if meta and meta.get("pid") == os.getpid():
            (directory / "session.json").unlink(missing_ok=True)


def cmd_check(args) -> dict:
    doc = resolve(args.doc)
    if not doc.is_file():
        raise UsageError(f"{doc} does not exist")
    return audit(doc, Path(args.shots).expanduser().resolve() if args.shots else session_dir(doc, create=True) / "check")


def audit(doc: Path, shots: Path) -> dict:
    """Render every figure offline and report what the author should fix."""
    try:
        rendered = document.render_file(doc, doc.read_text(encoding="utf-8"))
    except ValueError as exc:
        return {"ok": False, "document": str(exc), "figures": []}
    shots.mkdir(parents=True, exist_ok=True)
    css = '<link rel="stylesheet" href="/style.css"><style>html,body{height:auto;overflow:visible}#doc{padding:12px}</style>'
    draw = ('<script src="/mermaid.min.js"></script><script src="/math-text.js"></script>'
            '<script src="/mermaid-view.js"></script>'
            '<script>drawMermaid(document.querySelector("figure"), "diagram").then((error) => { window.__mermaid = { error }; })</script>')
    figures, pages = [], {}
    for unit, markup in document.figures(rendered):
        widget = document.WIDGET_SRC.search(markup)
        page = f"/figure/{unit.line}"
        if widget:
            source = rendered.widgets[widget.group(1)]
            pages[page] = server.WIDGET_PAGE.replace("{body}", source)
        else:
            script = draw if unit.text.startswith("[mermaid]") else ""
            pages[page] = (f'<!doctype html><html><head><meta charset="utf-8">{css}</head>'
                           f'<body><article id="doc">{document.embed_images(rendered, markup)}</article>{script}</body></html>')
        named = unit.text[1:].split("]", 1)[0]
        figures.append({"line": unit.line, "kind": named if named in ("scene", "mermaid", "image") else unit.kind,
                        "caption": unit.text.split("] ", 1)[-1], "page": page,
                        # Lines of the document above the figure's own first line.
                        "above": 0 if doc.suffix.lower() in document.MERMAID_SUFFIXES else unit.line})
    source = "" if doc.suffix.lower() in document.MERMAID_SUFFIXES else doc.read_text(encoding="utf-8")
    text = document.missing_animation(source) + document.raw_math(source)
    if not figures:
        return {"ok": False, "next": "Fix every line in text unless it is deliberate.", "text": text, "figures": []} if text else {"ok": True, "figures": []}
    payload = {"assets": str(server.ASSETS), "static": server.STATIC, "shots": str(shots), "pages": pages, "figures": figures,
               "limit": FIGURE_SECONDS}
    script = Path(__file__).with_name("check_page.py")
    try:
        result = proc.run_bytes(["uv", "run", "--quiet", "--script", str(script)],
                                input_bytes=json.dumps(payload).encode(), timeout=120 + FIGURE_SECONDS * len(figures))
        failure = None if result.ok else result.stderr.decode(errors="replace")[-1500:]
    except (OSError, subprocess.TimeoutExpired) as exc:
        failure = str(exc)[-1500:]
    if failure is not None:
        raise SkillError(f"cannot render the figures: {failure}",
                         hint="install Chromium once: uv run --with playwright==1.66.1 python -m playwright install chromium")
    checked = json.loads(result.stdout)
    ok = not any(f["errors"] or f["warnings"] for f in checked) and not text
    if ok:
        return {"ok": True, "next": "View every screenshot; each step's drawing and plots must show what its text says, numbers included. "
                                     "An open page reloads when you save.", "figures": checked}
    # Ahead of the figures, so an agent that reads only the first lines still sees it.
    step = "Fix every error, then every warning unless it is deliberate; view the screenshots; run the same command again."
    if any(f["kind"] == "scene" for f in checked):
        reference = Path(__file__).resolve().parents[1] / "references" / "scene.md"
        step += f" Keep the scene and repair it: every field and a working example of each shape are in {reference}; read all of it."
    return {"ok": False, "next": step, **({"text": text} if text else {}), "figures": checked}


def cmd_close(args) -> dict:
    return call(running(resolve(args.doc)), "/agent/close", {})


def cmd_list(_args) -> dict:
    sessions = []
    root = paths.state_dir(*STATE)
    for meta_file in sorted(root.glob("*/session.json")) if root.is_dir() else []:
        meta = paths.read_json(meta_file)
        if isinstance(meta, dict) and healthy(meta):
            sessions.append({"doc": meta["doc"], "url": url(meta), "pid": meta["pid"]})
    return {"sessions": sessions}


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="presentation.py", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("open", "serve", "check", "close"):
        s = sub.add_parser(name)
        s.add_argument("doc")
        if name == "open":
            browser = s.add_mutually_exclusive_group()
            browser.add_argument("--no-browser", action="store_true")
            browser.add_argument("--browser", action="store_true", help="open a tab even if the server is already running")
            s.add_argument("--restart", action="store_true",
                           help="replace a running server on the same port and token, so open tabs reconnect")
        if name == "open":
            s.add_argument("--model", required=True, help="your concrete model id, e.g. claude-opus-4.8")
        if name == "check":
            s.add_argument("--shots", help="directory for screenshots")
    sub.add_parser("list")
    return p


def main(argv) -> int:
    args = parser().parse_args(argv)
    result = globals()[f"cmd_{args.command}"](args)
    if result is not None:
        print(json.dumps(result, indent=1))
    return int(result is not None and result.get("opened") is False)


if __name__ == "__main__":
    run_main(main)
