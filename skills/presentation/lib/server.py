"""Loopback, token-protected HTTP server for one presentation session.

One process serves one Markdown document. The browser long-polls ``/api/state``
for document changes and stores the human's annotations, which persist as JSON
beside the session metadata so reopening the document resumes them.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import document

ASSETS = Path(__file__).resolve().parents[1] / "assets"
STATIC = {"/app.js": "text/javascript", "/style.css": "text/css", "/favicon.svg": "image/svg+xml",
          "/highlight.min.js": "text/javascript",
          "/widget.js": "text/javascript", "/widget.css": "text/css",
          "/math-text.js": "text/javascript", "/glyphs.js": "text/javascript", "/schematic.js": "text/javascript",
          "/scene.js": "text/javascript",
          "/mermaid.min.js": "text/javascript", "/mermaid-view.js": "text/javascript"}
MAX_BODY = 4 * 1024 * 1024  # an offline page sends its backlog, with quotes, in one request
MAX_NOTE = 8000
STATE_WAIT = 25
#: Exit after this long with no open tab; annotations persist, `open` resumes.
IDLE_EXIT = 900
CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
# Widgets run agent-authored scripts in an opaque-origin sandbox: no network, no access to the page,
# its token or the API. Origins are explicit because 'self' is ambiguous inside a sandbox.
WIDGET_CSP = ("default-src 'none'; script-src {o} 'unsafe-inline'; style-src {o} 'unsafe-inline'; "
              "img-src data: blob:; frame-ancestors {o}; base-uri 'none'; form-action 'none'; sandbox allow-scripts")
WIDGET_PAGE = ('<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="/widget.css">'
               '<script src="/widget.js"></script>'
               '<script src="/math-text.js"></script><script src="/glyphs.js"></script><script src="/schematic.js"></script>'
               '<script src="/scene.js"></script></head><body>\n{body}\n</body></html>')


class RequestError(Exception):
    pass


def _annotation(entry) -> dict:
    """Validate one annotation from the page. A null note deletes it."""
    if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"]:
        raise RequestError("each change needs an id")
    note = entry.get("note")
    if note is None:
        return {"id": entry["id"], "note": None}
    if not isinstance(note, str) or not note.strip() or len(note) > MAX_NOTE:
        raise RequestError(f"note must be a non-empty string of at most {MAX_NOTE} characters")
    anchor = entry.get("anchor")
    if not isinstance(anchor, dict):
        raise RequestError("annotation needs an anchor")
    if not all(isinstance(anchor.get(key), int) for key in ("start", "end")):
        raise RequestError("anchor needs integer start and end source lines")
    quote = anchor.get("quote")
    if not isinstance(quote, list) or not all(isinstance(text, str) for text in quote):
        raise RequestError("anchor needs the quoted source lines")
    return {"id": entry["id"], "note": note, "anchor": anchor}


def author_id(model: str) -> str:
    """A model id that is safe inside the authors comment."""
    return re.sub(r"[^\w.:/@+-]+", "-", model.strip())[:80]


class Session:
    """Document and annotations, guarded by one condition variable."""

    def __init__(self, doc: Path, store: Path) -> None:
        self.doc, self.store = doc, store
        self.cond = threading.Condition()
        self.version = 0
        self.mtime: int | None = None
        self.rendered = document.Rendered("", "", [])
        self.source = ""
        self.error = ""
        data = json.loads(store.read_text()) if store.exists() else {}
        self.annotations: list[dict] = data.get("annotations", [])
        #: Models credited with the document, in order of first contribution.
        self.authors: list[str] = data.get("authors", [])
        self.editor: str | None = data.get("editor")
        #: Source hash when an agent last identified itself; a later difference is unclaimed work.
        self.claimed: str | None = data.get("claimed")
        self.closed = False
        self.reload()

    # -- persistence -------------------------------------------------------
    def _save(self) -> None:
        tmp = self.store.with_suffix(".tmp")
        tmp.write_text(json.dumps({
            "annotations": self.annotations, "closed": self.closed, "authors": self.authors,
            "editor": self.editor, "claimed": self.claimed}, indent=1))
        tmp.replace(self.store)

    def _bump(self) -> None:
        self.version += 1
        self.cond.notify_all()

    # -- authorship --------------------------------------------------------
    def _digest(self) -> str:
        return hashlib.sha256(self.source.encode()).hexdigest()

    def _credit(self, model: str | None) -> None:
        if model and model not in self.authors:
            self.authors.append(model)

    def claim(self, model: str) -> dict:
        """Credit *model* with every change since an agent last identified itself."""
        with self.cond:
            self.editor = author_id(model)
        self.reload()
        with self.cond:
            if self._digest() != self.claimed:
                self._credit(author_id(model))
            self.claimed = self._digest()
            self._save()
            self._bump()
            return {"authors": self.authors}

    # -- document ----------------------------------------------------------
    def reload(self) -> bool:
        """Re-render when the document or one of its images changes. Returns whether it did."""
        try:
            mtime = self.doc.stat().st_mtime_ns
            if mtime == self.mtime and not self._images_changed():
                return False
            source = self.doc.read_text(encoding="utf-8")
            rendered = document.render_file(self.doc, source)
            error = ""
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            mtime, rendered, error = None, self.rendered, f"cannot read {self.doc}: {exc}"
            if error == self.error:
                return False
        with self.cond:
            self.mtime, self.rendered, self.error = mtime, rendered, error
            if not error:
                changed = self.version and source != self.source
                self.source = source
                for name in document.split_authors(source)[1]:
                    self._credit(author_id(name))
                if changed and self.editor:
                    self._credit(self.editor)
                    self.claimed = self._digest()
            for annotation in self.annotations:
                annotation["anchor"] = document.relocate(annotation["anchor"], rendered.units)
            self._save()
            self._bump()
        return True

    def _images_changed(self) -> bool:
        return any(not path.is_file() or path.stat().st_mtime_ns != mtime for path, mtime in self.rendered.files.items())

    def watch(self, stop: threading.Event) -> None:
        while not stop.wait(0.4):
            self.reload()

    # -- annotations -------------------------------------------------------
    def annotate(self, changes) -> dict:
        """Store the page's changes, moving each anchor to where its text is now."""
        if not isinstance(changes, list):
            raise RequestError("changes must be a list")
        entries = [_annotation(entry) for entry in changes]
        with self.cond:
            if self.closed:
                raise RequestError("session is closed")
            stored = {a["id"]: a for a in self.annotations}
            for entry in entries:
                if entry["note"] is None:
                    stored.pop(entry["id"], None)
                else:
                    entry["anchor"] = document.relocate(entry["anchor"], self.rendered.units)
                    stored[entry["id"]] = entry
            self.annotations = list(stored.values())
            self._save()
            self._bump()
            return {"version": self.version, "annotations": self.annotations}

    def snapshot(self) -> dict:
        return {
            "version": self.version, "doc": str(self.doc), "title": self.rendered.title or self.doc.stem,
            "source": self.source, "authors": self.authors,
            "html": self.rendered.html, "units": [u.as_dict() for u in self.rendered.units],
            "annotations": self.annotations, "closed": self.closed, "error": self.error,
        }

    def state(self, since: int | None) -> dict:
        deadline = time.monotonic() + STATE_WAIT
        with self.cond:
            while since == self.version and not self.closed:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return {"version": self.version, "unchanged": True}
                self.cond.wait(remaining)
            return self.snapshot()

    def close(self) -> None:
        with self.cond:
            self.closed = True
            self._save()
            self._bump()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128  # Each figure frame loads its scripts at once; the default of 5 drops some.

    def __init__(self, session: Session, token: str, port: int = 0) -> None:
        self.session, self.token = session, token
        super().__init__(("127.0.0.1", port), Handler)
        self.origin = f"http://127.0.0.1:{self.server_port}"
        self.stop = threading.Event()
        self.activity = threading.Lock()
        self.in_flight = 0
        self.last_request = time.monotonic()

    def finish_request(self, request, client_address) -> None:
        with self.activity:
            self.in_flight += 1
        try:
            super().finish_request(request, client_address)
        finally:
            with self.activity:
                self.in_flight -= 1
                self.last_request = time.monotonic()

    def reap_when_idle(self, idle: float) -> None:
        """Stop once nothing has been attached for *idle* seconds; never marks the session closed."""
        while not self.stop.wait(min(idle, 30) / 4):
            with self.activity:
                quiet = not self.in_flight and time.monotonic() - self.last_request >= idle
            if quiet:
                self.stop.set()
                self.shutdown()
                return

    def shutdown_soon(self, delay: float = 1.5) -> None:
        def later() -> None:
            time.sleep(delay)
            self.stop.set()
            self.shutdown()
        threading.Thread(target=later, daemon=True).start()


def new_token() -> str:
    return secrets.token_urlsafe(32)


class Handler(BaseHTTPRequestHandler):
    server: Server

    def log_message(self, fmt, *args):  # quiet: the log file is for errors only
        if len(args) > 1 and str(args[1])[:1] in "45":
            super().log_message(fmt, *args)

    def _send(self, code: int, data: bytes, kind: str = "application/json", csp: str = CSP) -> None:
        self.send_response(code)
        for key, value in (("Content-Type", kind), ("Content-Length", str(len(data))),
                           ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                           ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy", csp)):
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, code: int, payload: dict) -> None:
        self._send(code, json.dumps(payload).encode())

    def _allowed(self, auth: bool) -> bool:
        host_ok = self.headers.get("Host") == urlsplit(self.server.origin).netloc
        origin = self.headers.get("Origin")
        if not host_ok or (origin and origin != self.server.origin):
            self._json(403, {"error": "invalid Host or Origin"})
            return False
        if auth and not hmac.compare_digest(self.headers.get("X-Token", ""), self.server.token):
            self._json(403, {"error": "invalid token"})
            return False
        return True

    def _body(self, limit: int = MAX_BODY) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= limit or self.headers.get("Content-Type") != "application/json":
            raise RequestError("expected a JSON body")
        body = json.loads(self.rfile.read(length))
        if not isinstance(body, dict):
            raise RequestError("JSON body must be an object")
        return body

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        route, query = url.path, parse_qs(url.query)
        if not self._allowed(auth=route.startswith(("/api/", "/agent/"))):
            return
        session = self.server.session
        try:
            if route == "/":
                self._send(200, (ASSETS / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif route in STATIC:
                self._send(200, (ASSETS / route[1:]).read_bytes(), f"{STATIC[route]}; charset=utf-8")
            elif route.startswith("/widget/") and route[8:] in session.rendered.widgets:
                page = WIDGET_PAGE.format(body=session.rendered.widgets[route[8:]])
                self._send(200, page.encode(), "text/html; charset=utf-8", WIDGET_CSP.format(o=self.server.origin))
            elif route.startswith("/image/") and route[7:] in session.rendered.images:
                kind, data = session.rendered.images[route[7:]]
                self._send(200, data, kind)
            elif route == "/health":
                self._json(200, {"ok": True, "doc": str(session.doc)})
            elif route == "/api/state":
                since = query.get("since", [None])[0]
                self._json(200, session.state(int(since) if since not in (None, "") else None))
            else:
                self._json(404, {"error": "not found"})
        except (RequestError, ValueError) as exc:
            self._json(400, {"error": str(exc)})

    def do_POST(self) -> None:
        route = urlsplit(self.path).path
        if not self._allowed(auth=True):
            return
        session = self.server.session
        try:
            body = self._body()
            if route == "/api/annotations":
                self._json(200, session.annotate(body.get("changes")))
            elif route == "/agent/author":
                model = body.get("model")
                if not isinstance(model, str) or not model.strip():
                    raise RequestError("model must be a non-empty string")
                self._json(200, session.claim(model))
            elif route in ("/api/close", "/agent/close"):
                session.close()
                self.server.shutdown_soon()
                self._json(200, {"closed": True})
            else:
                self._json(404, {"error": "not found"})
        except (RequestError, ValueError, OSError) as exc:
            self._json(400, {"error": str(exc)})


def serve(doc: Path, store: Path, token: str, port: int = 0, ready=None,
          idle: float = IDLE_EXIT) -> Server:
    """Build a server, its document watcher and idle reaper; the caller runs ``serve_forever``."""
    session = Session(doc, store)
    server = Server(session, token, port)
    threading.Thread(target=session.watch, args=(server.stop,), daemon=True).start()
    threading.Thread(target=server.reap_when_idle, args=(idle,), daemon=True).start()
    if ready:
        ready(server)
    return server
