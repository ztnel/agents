# Agents

[![CI](https://img.shields.io/github/actions/workflow/status/ztnel/agents/ci.yml?branch=main)](https://github.com/ztnel/agents/actions/workflows/ci.yml?query=branch%3Amain)
[![Latest release](https://img.shields.io/github/v/release/ztnel/agents?display_name=tag)](https://github.com/ztnel/agents/releases/latest)

Agent plugin for personal agent infrastructure for GitHub Copilot CLI and Cursor CLI.

## Layout

The package follows [Agent Plugins 1.1.0](https://agent-plugins.org/specification).

- `plugin.json` is the plugin manifest.
- `mcp.json` configures the GitHub MCP endpoint.
- `skills/` contains Agent Skills discovered as immediate child directories with `SKILL.md`.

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

Cursor CLI loads a checkout of the tag for one session:

```console
git clone --branch <version> --depth 1 https://github.com/ztnel/agents.git
agent --plugin-dir ./agents
```

To load it in every session, copy the checkout to `~/.cursor/plugins/local/agents`; replace that folder to update and delete it to uninstall. Cursor skips symlinks to other folders, and loads both copies if you also pass `--plugin-dir`.

Both clients load the skills and `mcp.json`.

### GitHub access in Cursor

`github-issue` needs a GitHub MCP server. Copilot signs in to the plugin's own. Cursor cannot: its Login reports "Authentication URL unavailable", because GitHub requires a registered client ID. Use a GitHub server already set up in Cursor, such as one your organization provides, and check it under `/mcp`.

## Workflows

Two skills run a whole workflow in the main conversation. Start one by name:

| Workflow | Copilot | Cursor |
| --- | --- | --- |
| Take a feature from idea to a reviewed, pushed change | `/agents:developer <feature>` | `/developer <feature>` |
| Explain a topic on a page you annotate | `/agents:demystifier <topic>` | `/demystifier <topic>` |

## Requirements

The presentation figure check requires `uv`.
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
