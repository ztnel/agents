# Agents Repository Guidance

## Design principles

- Prefer executable code over prose when defining repeatable processes. Use prose to explain intent, interfaces, and constraints that code cannot express; keep it concise. Each skill must be a standalone capability and must not depend on another skill's files or implementation; invoking another skill by name is allowed.
- Use workflow skills (`developer`, `demystifier`, `mockup`) to compose capability skills by name. Keep workflow orchestration and cross-capability policy out of capability skills.
- Keep guardrails and process restrictions to the minimum required for safety and correctness. Otherwise, preserve agent flexibility and rely on best judgment.
- Maintain the source-controlled system megadrawing in `docs/INFRASTRUCTURE.md` whenever infrastructure changes. Keep skills, MCP servers, their relationships, and policy-enforcement boundaries current in the same change; distinguish implemented behavior from proposals and prose contracts from executable checks.
- Never keep backwards compatibility with older versions of external dependencies. When an upgrade breaks behavior, support only the new version. When an agent requests a feature the installed version lacks, emit a Python warning telling the human to upgrade that dependency instead of adding a fallback.
- Follow the Agent Plugins standard wherever every supported client loads it; otherwise use the simplest structure that works in all of them. Verify each deviation in every supported client, and record it in `docs/ARCH.md` with the rule it breaks and why.

## Sandbox feedback loop

Validate changes to skills, agents or feedback servers end to end, not only with unit tests:

1. Build a throwaway repository with a small feature request and a local bare remote.
2. Run the affected workflow skill there with a weaker model in a supported client, loading this checkout as a plugin (`copilot --plugin-dir <checkout>`, or `agent --plugin-dir <checkout>` for Cursor after moving aside `~/.cursor/plugins/local/agents`, which it would load as well). Weaker models expose ambiguous prose, hidden dependencies and missing next steps that stronger models work around.
3. Act as the human through the real review surfaces, and observe the run from outside it (session events, tool calls, processes).
4. Turn each failure into a fix, preferring code (tool results, checks, lint rules) over prose, and add a regression test where possible.
5. Reset the sandbox and its review state, then re-run until the fixes hold.

## Release workflow

1. Update `plugin.json.version`, and `version` and `ref` in `.github/plugin/marketplace.json` to match.
2. Validate the manifest and skills, and run `tests/smoke/run.py` for every supported client.
3. Commit the reviewed changes.
4. Tag the release, for example `v0.1.0`, and push the tag as soon as the commit is on `main`: Copilot installs fail until the tag exists.
5. Update to that release in Copilot (through the marketplace) and in Cursor (from the tag), as the README describes.
