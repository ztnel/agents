#!/usr/bin/env python3
"""HTTP contract between the page and the server."""

import json
import socket
import sys
import tempfile
import threading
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
        self.srv = server.serve(self.doc, self.dir / "annotations.json", "tok")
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

    def annotate(self, **entry):
        return self.call("/api/annotations", {"changes": [{"id": "a1", "note": "why?", **entry}]})

    def refused(self, changes):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.call("/api/annotations", {"changes": changes})
        self.assertEqual(ctx.exception.code, 400)

    def test_token_required(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.call("/api/state", token="wrong")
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

    def test_annotations_are_stored_edited_and_deleted(self):
        anchor = {"start": 3, "end": 4, "quote": ["Line one.", "Line two."]}
        first = self.annotate(anchor=anchor)["annotations"]
        self.assertEqual([(a["id"], a["note"]) for a in first], [("a1", "why?")])
        self.annotate(anchor=anchor, note="really why?")
        reopened = server.Session(self.doc, self.dir / "annotations.json")
        self.assertEqual([a["note"] for a in reopened.annotations], ["really why?"])
        self.assertEqual(self.annotate(note=None)["annotations"], [])
        self.assertEqual(self.annotate(note=None)["annotations"], [], "a repeated delete is harmless")

    def test_annotation_follows_text_that_moved_while_the_page_was_offline(self):
        self.edit("# T\n\nNew first line.\n\nLine one.\nLine two.\n")
        stored = self.annotate(anchor={"start": 3, "end": 4, "quote": ["Line one.", "Line two."]})["annotations"][0]
        self.assertEqual((stored["anchor"]["start"], stored["anchor"]["outdated"]), (5, False))
        self.edit("# T\n\nRewritten.\n")
        self.assertTrue(self.call("/api/state")["annotations"][0]["anchor"]["outdated"])

    def test_malformed_changes_are_refused_whole(self):
        good = {"id": "ok", "note": "x", "anchor": {"start": 0, "end": 0, "quote": []}}
        for bad in ({"note": "x"}, {"id": "b", "note": " "}, {"id": "b", "note": "x"},
                    {"id": "b", "note": "x", "anchor": {"start": "3", "end": 3, "quote": []}},
                    {"id": "b", "note": "x", "anchor": {"start": 3, "end": 3}}):
            self.refused([good, bad])
        self.assertEqual(self.call("/api/state")["annotations"], [])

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
        self.call("/agent/author", {"model": "reader-1"})
        self.assertEqual(self.authors(), ["weak-1"], "opening an unchanged document is not authorship")
        self.assertEqual(server.Session(self.doc, self.dir / "annotations.json").authors, ["weak-1"])

    def test_edits_made_while_no_server_ran_belong_to_the_next_opener(self):
        self.call("/agent/author", {"model": "first"})
        self.doc.write_text("# T\n\nOffline edit.\n")
        store = self.dir / "copy.json"
        store.write_text((self.dir / "annotations.json").read_text())
        session = server.Session(self.doc, store)
        self.assertEqual(session.claim("second")["authors"], ["first", "second"])

    def test_existing_authorship_comment_is_retained_when_opening_a_document(self):
        self.doc.write_text("# T\n\nText.\n\n[//]: # (authors: earlier-model)\n")
        session = server.Session(self.doc, self.dir / "existing.json")
        self.assertEqual(session.claim("reader")["authors"], ["earlier-model", "reader"])
        self.assertNotIn("authors:", session.rendered.html)

    def test_unattached_server_exits_without_closing_the_session(self):
        srv = server.serve(self.doc, self.dir / "idle.json", "tok", idle=0.4)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.stop.set)
        request = urllib.request.Request(f"{srv.origin}/api/state?since={srv.session.version}", headers={"X-Token": "tok"})
        with patch.object(server, "STATE_WAIT", 1), urllib.request.urlopen(request, timeout=10) as response:
            self.assertTrue(json.loads(response.read())["unchanged"])
        self.assertTrue(thread.is_alive(), "an attached tab keeps the server up")
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertFalse(srv.session.closed)

    def test_close_persists_and_refuses_further_changes(self):
        self.call("/api/close", {})
        self.assertTrue(json.loads((self.dir / "annotations.json").read_text())["closed"])
        self.refused([{"id": "a", "note": None}])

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

    def test_an_image_is_served_and_replaced_without_touching_the_document(self):
        def served():
            key = next(iter(self.srv.session.rendered.images))
            with urllib.request.urlopen(f"{self.srv.origin}/image/{key}", timeout=10) as response:
                return response.headers["Content-Type"], response.read()

        shot = self.dir / "a.png"
        first, second = (b"\x89PNG\r\n\x1a\n" + tail * 16 for tail in (b"a", b"bb"))
        shot.write_bytes(first)
        self.doc.write_text("# T\n\n![Shot](a.png)\n")
        self.srv.session.reload()
        self.assertEqual(served(), ("image/png", first))
        shot.unlink()
        self.srv.session.reload()
        self.assertIn("cannot be read", self.srv.session.error)
        shot.write_bytes(second)
        self.srv.session.reload()
        self.assertEqual((self.srv.session.error, served()), ("", ("image/png", second)))

    def test_widget_is_served_sandboxed(self):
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


if __name__ == "__main__":
    unittest.main()
