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

Both clients load the skills and `mcp.json`. `<version>` is a [release tag](https://github.com/ztnel/agents/releases) such as `v0.10.0`.

| | Copilot CLI | Cursor CLI |
| --- | --- | --- |
| Source | This repository's plugin marketplace, pinned to the latest release | A clone of a release tag |
| Installed version | `copilot plugin list` | `git -C ~/.cursor/plugins/local/agents describe --tags` |

### Copilot CLI

```console
copilot plugin marketplace add ztnel/agents
copilot plugin install agents@ztnel
```

| To | Run |
| --- | --- |
| Update | `copilot plugin marketplace update ztnel`, then `copilot plugin update agents@ztnel` |
| Uninstall | `copilot plugin uninstall agents@ztnel` |

If you installed with `copilot plugin install ztnel/agents`, run `copilot plugin uninstall agents` **before** installing from the marketplace. Otherwise both copies stay installed.

### Cursor CLI

```console
git clone --branch <version> --depth 1 https://github.com/ztnel/agents.git ~/.cursor/plugins/local/agents
```

If that folder already holds a manual copy, delete it first. Do not use a symlink: Cursor skips links to other folders.

| To | Run |
| --- | --- |
| Update | `git -C ~/.cursor/plugins/local/agents fetch --depth 1 origin tag <version>`, then `git -C ~/.cursor/plugins/local/agents checkout <version>` |
| Uninstall | `rm -rf ~/.cursor/plugins/local/agents` |

### Try a checkout for one session

```console
copilot --plugin-dir <checkout>
agent --plugin-dir <checkout>
```

Cursor loads both copies if the plugin is also installed.

### GitHub access in Cursor

`github-issue` needs a GitHub MCP server. Copilot signs in to the plugin's own. Cursor cannot: its Login reports "Authentication URL unavailable", because GitHub requires a registered client ID. Use a GitHub server already set up in Cursor, such as one your organization provides, and check it under `/mcp`.

## Workflows

Three skills run a whole workflow in the main conversation. Start one by name:

| Workflow | Copilot | Cursor |
| --- | --- | --- |
| Take a feature from idea to a reviewed, pushed change | `/agents:developer <feature>` | `/developer <feature>` |
| Explain a topic on a page you annotate | `/agents:demystifier <topic>` | `/demystifier <topic>` |
| Compare design options for something visual | `/agents:mockup <idea>` | `/mockup <idea>` |

## Requirements

The presentation figure check and `mockup` require `uv`.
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
