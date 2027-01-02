# Agents

[![CI](https://img.shields.io/github/actions/workflow/status/ztnel/agents/ci.yml?branch=main)](https://github.com/ztnel/agents/actions/workflows/ci.yml?query=branch%3Amain)
[![Latest release](https://img.shields.io/github/v/release/ztnel/agents?display_name=tag)](https://github.com/ztnel/agents/releases/latest)

Agent plugin for personal agent infrastructure for GitHub Copilot CLI and Grok Build.

## Layout

The package follows [Agent Plugins 1.1.0](https://agent-plugins.org/specification), with a [Grok MCP configuration](docs/ARCH.md#spec-deviations).

- `plugin.json` is the plugin manifest.
- `mcp.json` and `.mcp.json` configure the GitHub MCP endpoint for Copilot and Grok, respectively.
- `skills/` contains Agent Skills discovered as immediate child directories with `SKILL.md`.

## Install

Both clients load the skills and GitHub MCP server. `<version>` is a [release tag](https://github.com/ztnel/agents/releases).

| | Copilot CLI | Grok Build |
| --- | --- | --- |
| Source | This repository's plugin marketplace, pinned to the latest release | A release tag |
| Installed version | `copilot plugin list` | `grok plugin list` |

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

### Grok Build

```console
grok plugin install ztnel/agents@<version> --trust
```

| To | Run |
| --- | --- |
| Update | `grok plugin uninstall agents --keep-data`, then install the new release tag |
| Uninstall | `grok plugin uninstall agents` |

### Try a checkout

```console
copilot --plugin-dir <checkout>
grok plugin install <checkout> --trust
```

Grok installs the checkout persistently and rejects an already installed copy.
Uninstall that copy with `--keep-data` first; uninstall the checkout when finished.

### GitHub access in Grok

`github-issue` needs the GitHub MCP server. Copilot signs in itself. Grok uses `gh auth token --hostname github.com`; first run `gh auth login --hostname github.com`.

## Workflows

Three skills run a whole workflow in the main conversation. Start one by name:

| Workflow | Copilot | Grok |
| --- | --- | --- |
| Take a feature from idea to a reviewed, pushed change | `/agents:developer <feature>` | `developer` |
| Explain a topic on a page you annotate | `/agents:demystifier <topic>` | `demystifier` |
| Compare design options for something visual | `/agents:mockup <idea>` | `mockup` |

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
