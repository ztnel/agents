#!/usr/bin/env python3
"""Copilot CLI discovery smoke: install the plugin into an isolated home and
check that its skills and MCP servers load. Makes no model calls."""

from __future__ import annotations

import os
import shutil

from common import MCP_SERVERS, PLUGIN, REPO_ROOT, expected_skills, fail, require, run, run_json, temp_home


def main() -> int:
    copilot = shutil.which("copilot") or fail("copilot is not on PATH")
    with temp_home("copilot-home-") as home:
        env = {**os.environ, "COPILOT_HOME": str(home)}
        cli = [copilot, "--no-auto-update"]
        # Run from the isolated home so a workspace .mcp.json is never read.
        run([*cli, "plugin", "install", str(REPO_ROOT)], env=env, cwd=home)

        plugins = run_json([*cli, "plugin", "list", "--json"], env=env, cwd=home)
        plugin = next((item for item in plugins if item.get("name") == PLUGIN["name"]), {})
        if not plugin.get("enabled") or plugin.get("version") != PLUGIN["version"]:
            fail(f"plugin {PLUGIN['name']} {PLUGIN['version']} is not installed and enabled: {plugin}")
        print(f"ok  plugin {PLUGIN['name']} {PLUGIN['version']}")

        skills = run_json([*cli, "skill", "list", "--json"], env=env, cwd=home)
        require("skills", expected_skills(),
                {item["name"] for item in skills if item.get("source") == "plugin" and item.get("enabled")})

        servers = run_json([*cli, "mcp", "list", "--json"], env=env, cwd=home)["mcpServers"]
        require("MCP servers", set(MCP_SERVERS),
                {name for name, item in servers.items()
                 if item.get("sourcePlugin") == PLUGIN["name"] and item.get("enabled")})
    # Copilot has no command that lists custom agents without a model call.
    print("SMOKE_OK copilot")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
