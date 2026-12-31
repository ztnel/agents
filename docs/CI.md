# CI and validation

The [`ci` workflow](../.github/workflows/ci.yml) runs on pushes to `main` and
pull requests. Jobs use Ubuntu; newer runs cancel older runs for the same ref.
Workflow permissions are limited to `contents: read`.

## Regression

The `regression` job uses Python 3.14 and runs [`tests/run_ci.py`](../tests/run_ci.py):

- Compile Python sources and validate the workflow, plugin, MCP and marketplace manifests.
- Run every Python `test_*.py`. `test_host_neutral.py`
  keeps client names and client tool names out of `skills/`.
- Lint all skills, with strict linting for `github-issue`.
- Check whitespace errors with `git diff --check`.

Run the same harness locally from the repository root:

```console
python3 tests/run_ci.py
```

## Package smoke

After regression succeeds, `smoke` installs the pinned Copilot CLI, then runs
[`copilot.py`](../tests/smoke/copilot.py). It installs the checkout as a plugin into an
isolated home and checks the plugin version, skills and MCP servers with no model calls.

CI does not run [`cursor.py`](../tests/smoke/cursor.py); run it before each release.
It needs the Cursor CLI (`agent`) but no login, model call or network access:

- It starts `agent --plugin-dir <checkout>` with a temporary home, so your Cursor
  settings, login and installed plugins are neither used nor changed.
- A local server answers Cursor's backend requests with empty responses. This also
  stops Cursor from updating itself during the test.
- It opens the `/skills` and `/mcp` menus, because no Cursor command lists what a
  plugin loaded, and fails if a skill or MCP server is missing.
- It fails if `agent` is not Cursor. Cursor's updater can switch it to Grok Build.

It does not check:

- whether skills work, or whether a model can use them;
- MCP sign-in, connection or tools;
- `plugin.json` or skill frontmatter: Cursor loads the plugin even when they are
  missing or invalid. Regression checks both;
- installation into `~/.cursor/plugins/local`.

The menus are not a stable interface, so a Cursor update can break the test. It then
reports that a menu did not open.

Run the smoke tests for every installed client:

```console
python3 tests/smoke/run.py
```

The CLI version is pinned in the workflow. Change it deliberately and rerun its
smoke test before accepting a new baseline. CI makes no live model calls.
