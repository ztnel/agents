# Agents

[![CI](https://img.shields.io/github/actions/workflow/status/ztnel/agents/ci.yml?branch=main)](https://github.com/ztnel/agents/actions/workflows/ci.yml?query=branch%3Amain)
[![Latest release](https://img.shields.io/github/v/release/ztnel/agents?display_name=tag)](https://github.com/ztnel/agents/releases/latest)

Agent plugin for personal agent infrastructure, supporting GitHub Copilot CLI and Grok Build.

## Layout

The package follows [Agent Plugins 1.0.0](https://agent-plugins.org/specification) except where a simpler structure loads in every supported client; see [spec deviations](docs/ARCH.md#spec-deviations).

- `plugin.json` is the plugin manifest.
- `.mcp.json` configures the GitHub MCP endpoint.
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
The presentation figure check requires `uv`.
Grok's GitHub MCP connection requires `gh auth login`.
Commits made through the `git-commit` skill record author models, the approver and reviewers, not the client, so a client's own commit-credit setting has no effect. See [commit provenance](docs/ARCH.md#commit-provenance).

## Review

You own every review. Agents leave work unstaged and stop; you can edit any file yourself.

1. Review the diff in `tuicr`, or the document on its presentation page.
2. Copy your comments with `:clip` and paste them into the conversation.
3. Start the next round without the old comments: `:clear` on the page; `:clear` then `:w` in tuicr, which also resets reviewed-file marks.
4. Say that you approve. Only then does the agent commit.

## Documentation

- [Infrastructure megadrawing](docs/INFRASTRUCTURE.md)
- [Architecture and design criteria](docs/ARCH.md)
- [CI and validation](docs/CI.md)
