#!/usr/bin/env python3
"""Cursor CLI discovery smoke: load the checkout with --plugin-dir in an isolated
home and check that its skills and MCP servers load.

`agent mcp list` omits plugin servers and no command lists plugin skills, so this
opens the interactive /skills and /mcp menus on a pseudo-terminal. A local server
stands in for Cursor's backend, so it needs no login and makes no model calls."""

from __future__ import annotations

import contextlib
import fcntl
import http.server
import json
import os
import pty
import re
import select
import shutil
import signal
import struct
import subprocess
import termios
import threading
import time
from pathlib import Path
from typing import Iterator

from common import MCP_SERVERS, REPO_ROOT, expected_skills, fail, require, run, temp_home

STARTUP_SECONDS = 60
MENU_SECONDS = 10
MENU_ATTEMPTS = 3
ESCAPES = re.compile(r"\x1b(?:\][^\x07\x1b]*(?:\x07|\x1b\\)|[P_^][^\x1b]*\x1b\\|\[[0-?]*[ -/]*[@-~]|[@-Z\\=>78])")
PLUGIN_ENTRY = re.compile(r"^[ →]*(\S.*?) \(plugin\)", re.MULTILINE)
# Without a remembered model, Cursor exits when the backend offers none.
CONFIG = {
    "version": 1,
    "editor": {"vimMode": False},
    "permissions": {"allow": [], "deny": []},
    "model": {"modelId": "default", "displayModelId": "auto", "displayName": "Auto", "displayNameShort": "Auto",
              "aliases": ["auto"], "maxMode": False},
}


class EmptyBackend(http.server.BaseHTTPRequestHandler):
    """Answer every request with an empty message, including the updater's, and
    refuse to proxy requests for other hosts."""

    protocol_version = "HTTP/1.1"

    def do_POST(self) -> None:
        self.close_connection = "Transfer-Encoding" in self.headers
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        content_type = self.headers.get("Content-Type", "application/json")
        body = b"{}" if "json" in content_type else b""
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST

    def do_CONNECT(self) -> None:
        self.send_error(502)

    def log_message(self, *args: object) -> None:
        pass


class QuietServer(http.server.ThreadingHTTPServer):
    def handle_error(self, request: object, client_address: object) -> None:
        """Ignore connections that Cursor drops."""


@contextlib.contextmanager
def empty_backend() -> Iterator[str]:
    server = QuietServer(("127.0.0.1", 0), EmptyBackend)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


class Terminal:
    def __init__(self, argv: list[str], *, env: dict[str, str], cwd: Path) -> None:
        self.fd, child = pty.openpty()
        # Tall enough that no menu scrolls.
        fcntl.ioctl(child, termios.TIOCSWINSZ, struct.pack("HHHH", 200, 160, 0, 0))
        self.proc = subprocess.Popen(argv, env=env, cwd=cwd, stdin=child, stdout=child, stderr=child,
                                     start_new_session=True)
        os.close(child)
        self.output = b""

    def text(self) -> str:
        return ESCAPES.sub("", self.output.decode("utf-8", "replace")).replace("\r", "")

    def send(self, keys: str) -> None:
        with contextlib.suppress(OSError):
            os.write(self.fd, keys.encode())

    def read(self, seconds: float) -> bool:
        """Collect output for up to `seconds`; return False once the terminal closes."""
        deadline = time.monotonic() + seconds
        while (remaining := deadline - time.monotonic()) > 0:
            if select.select([self.fd], [], [], remaining)[0]:
                try:
                    chunk = os.read(self.fd, 65536)
                except OSError:
                    chunk = b""
                if not chunk:
                    return False
                self.output += chunk
        return True

    def wait(self, pattern: str, seconds: float) -> bool:
        deadline = time.monotonic() + seconds
        while not re.search(pattern, self.text()):
            if time.monotonic() >= deadline or not self.read(0.2):
                return bool(re.search(pattern, self.text()))
        return True

    def close(self) -> None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(self.proc.pid, signal.SIGKILL)
        self.proc.wait()
        os.close(self.fd)


def plugin_entries(terminal: Terminal, command: str, title: str, expected: set[str]) -> set[str]:
    """Open a menu and return the names it marks as coming from a plugin."""
    opened, found = False, set()
    for _ in range(MENU_ATTEMPTS):
        # Escape closes a menu left open; Ctrl-U clears the prompt. Cursor reads
        # keys sent together as one key.
        for keys in ("\x1b", "\x15", command):
            terminal.send(keys)
            terminal.read(1)
        terminal.output = b""
        terminal.send("\r")
        if not terminal.wait(title, MENU_SECONDS):
            continue
        opened = True
        deadline = time.monotonic() + MENU_SECONDS
        while not expected <= found and time.monotonic() < deadline:
            # Cursor title-cases server names.
            found |= {name.casefold() for name in PLUGIN_ENTRY.findall(terminal.text())}
            # The menu shows ten rows at a time; Down scrolls it.
            terminal.send("\x1b[B")
            if not terminal.read(0.2):
                break
        if expected <= found:
            break
    if not opened:
        fail(f"Cursor's {command} menu did not open; its interface may have changed\n{terminal.text()}")
    return found


def main() -> int:
    agent = shutil.which("agent") or fail("agent is not on PATH")
    with temp_home("cursor-home-") as home, empty_backend() as backend:
        workspace = home / "workspace"
        config = home / ".cursor"
        workspace.mkdir()
        config.mkdir()
        (config / "cli-config.json").write_text(json.dumps(CONFIG), encoding="utf-8")
        # Built from scratch: inherited CURSOR_* or XDG_* paths would break the isolation.
        env = {
            "PATH": os.environ["PATH"],
            "HOME": str(home),
            "TERM": "xterm-256color",
            "LANG": "en_US.UTF-8",
            "AGENT_CLI_CREDENTIAL_STORE": "memory",
            "CURSOR_AUTH_TOKEN": "smoke-placeholder",
            "HTTP_PROXY": backend,
            "HTTPS_PROXY": backend,
            "NO_PROXY": "127.0.0.1",
        }

        version = run([agent, "--version"], env=env, cwd=workspace).stdout.strip()
        if not re.fullmatch(r"\d{4}\.\d{2}\.\d{2}-\w+", version):
            fail(f"{agent} is not Cursor CLI: --version printed {version!r}. Cursor's updater can switch `agent` to "
                 "Grok Build; `cursor-agent update --channel cursor` switches back.")
        print(f"ok  Cursor CLI {version}")

        terminal = Terminal([agent, "--endpoint", backend, "--plugin-dir", str(REPO_ROOT)], env=env, cwd=workspace)
        try:
            if not terminal.wait("Trust this workspace", STARTUP_SECONDS):
                fail(f"Cursor did not ask for workspace trust\n{terminal.text()}")
            terminal.send("a")
            if not terminal.wait(re.escape(f"v{version}"), STARTUP_SECONDS):
                fail(f"Cursor did not start\n{terminal.text()}")
            skills = expected_skills()
            require("skills", skills, plugin_entries(terminal, "/skills", r"Skills \(", skills))
            servers = {name.casefold() for name in MCP_SERVERS}
            require("MCP servers", servers, plugin_entries(terminal, "/mcp", r"MCP Servers \(", servers))
        finally:
            terminal.close()
    print("SMOKE_OK cursor")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
