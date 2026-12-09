"""Shared helpers for the per-host discovery smoke tests."""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Iterator, NoReturn

REPO_ROOT = Path(__file__).resolve().parents[2]
PLUGIN = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
MCP_SERVERS: dict[str, dict[str, Any]] = json.loads((REPO_ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]


def fail(message: str) -> NoReturn:
    raise SystemExit(f"SMOKE_FAIL: {message}")


def run(argv: list[str], *, env: dict[str, str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(argv, cwd=cwd, env=env, text=True, capture_output=True)
    if check and proc.returncode != 0:
        fail(f"{' '.join(argv)} exited {proc.returncode}\n{proc.stdout}{proc.stderr}")
    return proc


def run_json(argv: list[str], *, env: dict[str, str], cwd: Path, check: bool = True) -> Any:
    proc = run(argv, env=env, cwd=cwd, check=check)
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        fail(f"{' '.join(argv)} did not print JSON: {exc}\n{proc.stdout}{proc.stderr}")


@contextlib.contextmanager
def temp_home(prefix: str) -> Iterator[Path]:
    with tempfile.TemporaryDirectory(prefix=prefix, dir=os.environ.get("RUNNER_TEMP")) as path:
        yield Path(path)


def expected_skills() -> set[str]:
    return {path.parent.name for path in (REPO_ROOT / "skills").glob("*/SKILL.md")}


def expected_agents() -> set[str]:
    names: set[str] = set()
    for path in (REPO_ROOT / "agents").glob("*.agent.md"):
        for line in path.read_text(encoding="utf-8").split("\n---", 1)[0].splitlines():
            if line.startswith("name:"):
                names.add(line.split(":", 1)[1].strip().strip("\"'"))
                break
        else:
            fail(f"{path.name} has no frontmatter name")
    return names


def require(kind: str, expected: set[str], found: set[str]) -> None:
    missing = sorted(expected - found)
    if missing:
        fail(f"missing {kind}: {', '.join(missing)}")
    print(f"ok  {len(expected)} {kind}")
