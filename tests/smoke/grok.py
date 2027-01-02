#!/usr/bin/env python3
"""Grok Build discovery smoke in an isolated home, without model calls."""

from __future__ import annotations

import os
import shutil

from common import MCP_SERVERS, PLUGIN, REPO_ROOT, expected_skills, fail, require, run, run_json, temp_home


def plugin_items(items: list[dict]) -> set[str]:
    return {item["name"] for item in items if item.get("source", {}).get("plugin_name") == PLUGIN["name"]}


def main() -> int:
    grok = shutil.which("grok") or fail("grok is not on PATH")
    with temp_home("grok-home-") as home:
        env = {
            "PATH": os.environ["PATH"],
            "HOME": str(home),
            "GROK_HOME": str(home / ".grok"),
            "LANG": "en_US.UTF-8",
        }
        run([grok, "plugin", "validate", str(REPO_ROOT)], env=env, cwd=home)
        run([grok, "plugin", "install", str(REPO_ROOT), "--trust"], env=env, cwd=home)
        inspect = run_json([grok, "inspect", "--json"], env=env, cwd=home)
        plugin = next((item for item in inspect["plugins"] if item.get("name") == PLUGIN["name"]), {})
        if not (plugin.get("enabled") and plugin.get("trusted")):
            fail(f"plugin {PLUGIN['name']} is not installed, enabled and trusted: {plugin}")
        print(f"ok  plugin {PLUGIN['name']}")
        require("skills", expected_skills(), plugin_items(inspect["skills"]))
        require("MCP servers", set(MCP_SERVERS), plugin_items(inspect["mcpServers"]))
    print("SMOKE_OK grok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
