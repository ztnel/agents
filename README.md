# Agents

[![CI](https://img.shields.io/github/actions/workflow/status/ztnel/agents/ci.yml?branch=main)](https://github.com/ztnel/agents/actions/workflows/ci.yml?query=branch%3Amain)
[![Latest release](https://img.shields.io/github/v/release/ztnel/agents?display_name=tag)](https://github.com/ztnel/agents/releases/latest)

Agent plugin for personal agent infrastructure, supporting GitHub Copilot CLI and Grok Build.

## Layout

The package follows [Agent Plugins 1.0.0](https://agent-plugins.org/specification) except where a simpler structure loads in every supported client; see [spec deviations](docs/ARCH.md#spec-deviations).

- `plugin.json` is the plugin manifest.
- `.mcp.json` configures the GitHub MCP endpoint and the skill-owned review-feedback servers.
- `skills/` contains Agent Skills discovered as immediate child directories with `SKILL.md`.
- `agents/` contains custom agents.

## Install

The commands below assume the repository has been published as `ztnel/agents`. Replace `<version>` with a release tag such as `v0.2.0`.

Copilot CLI can install the repository as a plugin:

```console
copilot plugin install ztnel/agents
```

The installer does not expose a tag option. To load an exact release without installing it globally, check out the tag and pass the plugin root:

```console
git clone --branch <version> --depth 1 https://github.com/ztnel/agents.git
copilot --plugin-dir ./agents
```

Grok Build installs a tagged release directly; reinstall after updating:

```console
grok plugin install ztnel/agents@<version> --trust
```

Both clients load the skills, the custom agents under `agents/`, and `.mcp.json`.
Start a custom agent as the main agent with `copilot --agent agents:<name>` (or `/agent agents:<name>`) or `grok --agent agents:<name>`.
The review-feedback servers require `uv`; see the [shared feedback contract](skills/_lib/README.md).
Grok's GitHub MCP connection requires `gh auth login`.
Commits made through the `git-commit` skill are credited by the client through its own setting: `includeCoAuthoredBy` in Copilot CLI and `attribution.attributeCommitsToAgent` in Grok Build, both on by default. See [commit attribution](docs/ARCH.md#commit-attribution).

## Documentation

- [Infrastructure megadrawing](docs/INFRASTRUCTURE.md)
- [Architecture and design criteria](docs/ARCH.md)
- [CI and validation](docs/CI.md)
