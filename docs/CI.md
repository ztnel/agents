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

After regression succeeds, `smoke` installs the pinned Copilot CLI and Grok
Build in separate jobs. [`copilot.py`](../tests/smoke/copilot.py) and
[`grok.py`](../tests/smoke/grok.py) install the checkout into isolated homes and
check that each client discovers the skills and MCP servers. Copilot also
checks the plugin version; Grok validates the manifest and checks trust.

These tests need no login or model calls. They do not check skill behavior,
MCP authentication, connectivity or tools.

Run the smoke tests for every installed client:

```console
python3 tests/smoke/run.py
```

The CLI version is pinned in the workflow. Change it deliberately and rerun its
smoke test before accepting a new baseline. CI makes no live model calls.
