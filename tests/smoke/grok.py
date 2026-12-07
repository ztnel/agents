#!/usr/bin/env python3
"""Grok Build discovery smoke: validate and install the plugin into an
isolated home, then check that its skills, agents and MCP servers load.
Makes no model calls and needs no Grok login."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from common import (MCP_SERVERS, PLUGIN, REPO_ROOT, expected_agents, expected_skills, fail, require, run,
                    run_json, temp_home)


def _plugin_items(items: list[dict]) -> set[str]:
    return {item["name"] for item in items if item.get("source", {}).get("plugin_name") == PLUGIN["name"]}


def main() -> int:
    grok = shutil.which("grok") or str(Path.home() / ".grok" / "bin" / "grok")
    if not Path(grok).is_file():
        fail("grok is not on PATH or in ~/.grok/bin")
    with temp_home("grok-home-") as home:
        env = {**os.environ, "HOME": str(home), "GROK_HOME": str(home / ".grok")}
        run([grok, "plugin", "validate", str(REPO_ROOT)], env=env, cwd=home)
        run([grok, "plugin", "install", str(REPO_ROOT), "--trust"], env=env, cwd=home)

        # Run from the isolated home so a workspace .mcp.json is never read.
        inspect = run_json([grok, "inspect", "--json"], env=env, cwd=home)
        plugin = next((item for item in inspect["plugins"] if item.get("name") == PLUGIN["name"]), {})
        if not (plugin.get("enabled") and plugin.get("trusted")):
            fail(f"plugin {PLUGIN['name']} is not installed, enabled and trusted: {plugin}")
        print(f"ok  plugin {PLUGIN['name']}")
        require("skills", expected_skills(), _plugin_items(inspect["skills"]))
        require("agents", {f"{PLUGIN['name']}:{name}" for name in expected_agents()},
                _plugin_items(inspect["agents"]))
        require("MCP servers", set(MCP_SERVERS), _plugin_items(inspect["mcpServers"]))

        # doctor exits 1 when any server is unhealthy; parse it to name the failing server.
        doctor = run_json([grok, "mcp", "doctor", "--json"], env=env, cwd=home, check=False)
        health = {item["name"]: item for item in doctor["servers"]}
        for name in MCP_SERVERS:
            item = health.get(name)
            if item is None:
                fail(f"mcp doctor did not check {name}")
            checks = "; ".join(f"{check['label']}={check['passed']} {check.get('detail', '')}".strip()
                               for check in item["checks"])
            if not item["healthy"]:
                fail(f"{name} unhealthy: {checks}")
            print(f"ok  {name} healthy")
    print("SMOKE_OK grok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
