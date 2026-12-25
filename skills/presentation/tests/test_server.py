#!/usr/bin/env python3
"""HTTP contract between the page, the server and waiting agents."""

import json
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import server  # noqa: E402


class ServerTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.doc = self.dir / "doc.md"
        self.doc.write_text("# T\n\nLine one.\nLine two.\n\n```svg\n<svg><g data-label=\"sw\"><text>Switch node</text></g></svg>\n```\n")
        self.srv = server.serve(self.doc, self.dir / "threads.json", "tok")
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.addCleanup(self.srv.stop.set)

    def call(self, route, body=None, token="tok"):
        request = urllib.request.Request(
            f"{self.srv.origin}{route}", data=json.dumps(body).encode() if body is not None else None,
            headers={"X-Token": token, "Content-Type": "application/json"},
            method="POST" if body is not None else "GET")
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read())

    def wait_async(self, timeout=10):
        result = {}
        thread = threading.Thread(target=lambda: result.update(
            self.call(f"/agent/wait?model=m-1&timeout={timeout}")))
        thread.start()
        deadline = time.monotonic() + 5
        while not self.srv.session.waiters and time.monotonic() < deadline:
            time.sleep(0.02)
        return thread, result

    def test_token_required(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.call("/agent/read", token="wrong")
        self.assertEqual(ctx.exception.code, 403)

    def test_a_page_full_of_figures_can_connect_at_once(self):
        busy = server.Server(self.srv.session, "tok")
        self.addCleanup(busy.server_close)
        clients = []
        for _ in range(60):  # nothing is accepted yet, so every connection has to queue
            client = socket.create_connection(("127.0.0.1", busy.server_port), timeout=2)
            self.addCleanup(client.close)
            client.sendall(b"GET / HTTP/1.0\r\n\r\n")
            clients.append(client)
        threading.Thread(target=busy.serve_forever, daemon=True).start()
        self.addCleanup(busy.shutdown)
        self.assertTrue(all(client.recv(8) == b"HTTP/1.0" for client in clients))

    def test_waiting_agent_is_shown_and_receives_comment_until_answered(self):
        thread, result = self.wait_async()
        self.assertEqual(self.call("/api/state")["agent"], {"state": "waiting", "models": ["m-1"]})
        posted = self.call("/api/comment", {"start": 3, "end": 4, "content": "why?"})
        thread.join(5)
        self.assertEqual(result["status"], "feedback")
        pending = result["pending"][0]
        self.assertEqual(pending["context"], "Line one.\nLine two.")
        self.assertEqual(self.call("/api/state")["agent"]["state"], "offline")
        self.call("/agent/post", {"thread": posted["thread"], "model": "m-1", "content": "because"})
        self.assertEqual(self.call("/api/state")["agent"]["state"], "offline")
        self.assertEqual(self.call("/agent/read")["pending"], [])
        self.assertEqual(self.call("/agent/wait?model=m-1&timeout=1")["status"], "timeout")
        self.assertEqual(self.call("/api/state")["agent"]["state"], "offline")

    def test_disconnected_wait_does_not_leave_a_green_agent(self):
        connection = socket.create_connection(("127.0.0.1", self.srv.server_port))
        connection.sendall((f"GET /agent/wait?model=gone&timeout=300 HTTP/1.1\r\n"
                            f"Host: 127.0.0.1:{self.srv.server_port}\r\nX-Token: tok\r\n\r\n").encode())
        deadline = time.monotonic() + 3
        while not self.srv.session.waiters and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(self.srv.session.waiters)
        connection.close()
        deadline = time.monotonic() + 3
        while self.srv.session.waiters and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(self.call("/api/state")["agent"]["state"], "offline")

    def test_presence_tracks_active_calls_and_expires_after_a_crash(self):
        body = {"model": "listener", "request": "call-1"}
        self.call("/agent/presence", {**body, "active": True})
        self.assertEqual(self.call("/api/state")["agent"], {"state": "waiting", "models": ["listener"]})
        self.call("/agent/presence", {**body, "active": False})
        self.assertEqual(self.call("/api/state")["agent"]["state"], "offline")
        self.call("/agent/presence", {**body, "active": True})
        with self.srv.session.cond:
            self.srv.session.listeners["call-1"]["expires"] = time.monotonic() - 1
        self.assertEqual(self.call("/api/state")["agent"]["state"], "offline")

    def test_export_saves_displayed_source_and_pdf_as_a_pair_with_overwrite_gate(self):
        target = self.dir / "saved.pdf"
        body = {"path": str(target), "source": "# Displayed version\n",
                "html": "<h1>Displayed version</h1>", "snapshots": []}
        rendered = server.proc.BinaryCommandResult([], 0, b"%PDF-test", b"")
        with patch.object(server.proc, "run_bytes", return_value=rendered) as run:
            result = self.call("/api/export", body)
            self.assertEqual(Path(result["markdown"]).read_text(), body["source"])
            self.assertEqual(target.read_bytes(), b"%PDF-test")
            self.assertIn(body["html"], run.call_args.kwargs["input_bytes"].decode())
            self.assertTrue(self.call("/api/export", body)["exists"])
            self.assertEqual(run.call_count, 1)
            self.call("/api/export", {**body, "overwrite": True, "source": "Updated"})
            self.assertEqual(target.with_suffix(".md").read_text(), "Updated")

    def edit(self, text):
        self.doc.write_text(text)
        self.srv.session.reload()

    def authors(self):
        return self.call("/api/state")["authors"]

    def test_each_revision_is_credited_to_the_model_that_made_it(self):
        self.assertEqual(self.authors(), [])
        self.call("/agent/author", {"model": "weak-1"})
        self.edit("# T\n\nRevised by the opener.\n")
        self.assertEqual(self.authors(), ["weak-1"])
        thread = self.call("/api/comment", {"document": True, "content": "Why?"})["thread"]
        self.call("/agent/post", {"model": "strong-1", "thread": thread, "content": "Because."})
        self.assertEqual(self.authors(), ["weak-1"], "answering is not authorship")
        self.call("/agent/author", {"model": "reader-1"})
        self.assertEqual(self.authors(), ["weak-1"], "opening an unchanged document is not authorship")
        self.call("/agent/post", {"model": "strong-1", "thread": thread, "content": "Fixing it."})
        self.edit("# T\n\nRevised after answering.\n")
        self.assertEqual(self.authors(), ["weak-1", "strong-1"])
        self.assertEqual(server.Session(self.doc, self.dir / "threads.json").authors, ["weak-1", "strong-1"])

    def test_edits_made_while_no_server_ran_belong_to_the_next_opener(self):
        self.call("/agent/author", {"model": "first"})
        self.doc.write_text("# T\n\nOffline edit.\n")
        store = self.dir / "copy.json"
        store.write_text((self.dir / "threads.json").read_text())
        session = server.Session(self.doc, store)
        self.assertEqual(session.claim("second")["authors"], ["first", "second"])

    def test_documents_from_before_authorship_stay_unattributed_until_edited(self):
        store = self.dir / "legacy.json"
        store.write_text(json.dumps({"threads": [], "closed": False}))
        server.Session(self.doc, store)
        session = server.Session(self.doc, store)
        self.assertEqual(session.claim("reopener")["authors"], [])
        self.doc.write_text("# T\n\nNow edited.\n")
        self.assertEqual(session.claim("reopener")["authors"], ["reopener"])

    def test_saved_markdown_carries_its_authors_into_a_new_session(self):
        self.call("/agent/author", {"model": "Weak Model (v1), beta"})
        source = self.call("/api/state")["source"]
        rendered = server.proc.BinaryCommandResult([], 0, b"%PDF-test", b"")
        body = {"path": str(self.dir / "saved.pdf"), "source": source, "html": "<p>x</p>", "snapshots": []}
        with patch.object(server.proc, "run_bytes", return_value=rendered) as run:
            self.call("/api/export", body)
        self.assertEqual(json.loads(run.call_args.kwargs["input_bytes"])["authors"], ["Weak-Model-v1-beta"])
        saved = self.dir / "saved.md"
        self.assertEqual(saved.read_text(), source + "\n[//]: # (authors: Weak-Model-v1-beta)\n")
        session = server.Session(saved, self.dir / "saved.json")
        self.assertEqual(session.claim("strong-1")["authors"], ["Weak-Model-v1-beta", "strong-1"])
        self.assertEqual(session.rendered.html, server.document.render(source).html)
        self.assertEqual(server.document.sign(saved.read_text(), ["b"]).count("(authors:"), 1)

    def test_export_failure_preserves_existing_files_and_rejects_bad_destinations(self):
        target = self.dir / "saved.pdf"
        target.write_bytes(b"old PDF")
        target.with_suffix(".md").write_text("old Markdown")
        body = {"path": str(target), "source": "new", "html": "<p>new</p>", "snapshots": [], "overwrite": True}
        failed = server.proc.BinaryCommandResult([], 1, b"", b"renderer unavailable")
        with patch.object(server.proc, "run_bytes", return_value=failed):
            with self.assertRaises(urllib.error.HTTPError):
                self.call("/api/export", body)
        self.assertEqual(target.read_bytes(), b"old PDF")
        self.assertEqual(target.with_suffix(".md").read_text(), "old Markdown")
        for path in ("relative.pdf", str(self.dir / "bad.txt"), str(self.doc.with_suffix(".pdf"))):
            with self.assertRaises(urllib.error.HTTPError):
                self.call("/api/export", {**body, "path": path})

    def test_unattached_server_exits_without_closing_the_session(self):
        srv = server.serve(self.doc, self.dir / "idle.json", "tok", idle=0.4)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.stop.set)
        request = urllib.request.Request(
            f"{srv.origin}/agent/wait?model=m-1&timeout=1", headers={"X-Token": "tok"})
        with urllib.request.urlopen(request, timeout=10) as response:
            self.assertEqual(json.loads(response.read())["status"], "timeout")
        self.assertTrue(thread.is_alive(), "a request in flight keeps the server up")
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertFalse(srv.session.closed)

    def test_close_ends_waits_and_persists(self):
        thread, result = self.wait_async()
        self.call("/api/close", {})
        thread.join(5)
        self.assertEqual(result["status"], "closed")
        self.assertTrue(json.loads((self.dir / "threads.json").read_text())["closed"])

    def test_agent_reply_requires_model(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.call("/agent/post", {"document": True, "content": "hi"})
        self.assertEqual(ctx.exception.code, 400)

    def test_bad_source_revision_keeps_last_page_and_recovers(self):
        before = self.call("/api/state")["html"]
        self.doc.write_text("Claim [^1].\n\n[^1]: First\n[^1]: Duplicate\n")
        self.srv.session.mtime = None
        self.srv.session.reload()
        state = self.call("/api/state")
        self.assertIn("duplicate source definition", state["error"])
        self.assertEqual(state["html"], before)
        self.assertEqual(state["source"], self.srv.session.source)
        self.doc.write_text("Claim [^1].\n\n[^1]: Correct source\n")
        self.srv.session.reload()
        state = self.call("/api/state")
        self.assertEqual(state["error"], "")
        self.assertIn('id="source-1"', state["html"])

    def test_excerpt_anchor_must_match_selected_lines(self):
        self.call("/api/comment", {"start": 3, "end": 4, "excerpt": "one.  Line", "col": 5, "content": "?"})
        pending = self.call("/agent/read")["pending"][0]
        self.assertIn('(selected text: "one. Line")', pending["context"])
        for bad in ({"excerpt": "Line three"}, {"excerpt": "one", "element": "x"}):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self.call("/api/comment", {"start": 3, "end": 4, "content": "?", **bad})
            self.assertEqual(ctx.exception.code, 400)

    def test_excerpt_can_select_diagram_text_within_its_element(self):
        self.call("/api/comment", {"start": 6, "end": 6, "excerpt": "node", "element": "sw", "content": "?"})
        context = self.call("/agent/read")["pending"][0]["context"]
        self.assertIn("(diagram element: sw)", context)
        self.assertIn('(selected text: "node")', context)


    def test_math_comment_context_includes_latex_source(self):
        self.doc.write_text("# T\n\n$$\n\\frac{a}{b}\n$$\n")
        self.srv.session.mtime = None
        self.srv.session.reload()
        self.call("/api/comment", {"start": 3, "end": 3, "content": "?"})
        context = self.call("/agent/read")["pending"][0]["context"]
        self.assertIn("(LaTeX source, line 3: \\frac{a}{b})", context)

    def test_widget_is_served_sandboxed_and_reports_state(self):
        self.doc.write_text("# T\n\n```widget Duty\n<input id=\"D\"><script>go()</script>\n```\n")
        self.srv.session.mtime = None
        self.srv.session.reload()
        key = next(iter(self.srv.session.rendered.widgets))
        with urllib.request.urlopen(f"{self.srv.origin}/widget/{key}", timeout=10) as response:
            csp = response.headers["Content-Security-Policy"]
            self.assertIn("<script>go()</script>", response.read().decode())
        self.assertIn("sandbox allow-scripts", csp)
        self.assertNotIn("connect-src", csp)  # default-src 'none': no network from widget code
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(f"{self.srv.origin}/widget/0000", timeout=10)
        self.call("/api/comment", {"start": 3, "end": 3, "state": {"D": "0.4", "on": True}, "content": "?"})
        self.assertIn("(widget state when commented: D=0.4, on=true)", self.call("/agent/read")["pending"][0]["context"])
        with self.assertRaises(urllib.error.HTTPError):
            self.call("/api/comment", {"start": 1, "end": 1, "state": {"D": 1}, "content": "?"})


if __name__ == "__main__":
    unittest.main()
