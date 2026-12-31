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

Cursor has no smoke test yet ([#37](https://github.com/ztnel/agents/issues/37)).

Run the smoke test locally:

```console
python3 tests/smoke/run.py
```

The CLI version is pinned in the workflow. Change it deliberately and rerun its
smoke test before accepting a new baseline. CI makes no live model calls.
