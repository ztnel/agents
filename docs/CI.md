# CI and validation

The [`ci` workflow](../.github/workflows/ci.yml) runs on pushes to `main` and
pull requests. Jobs use Ubuntu; newer runs cancel older runs for the same ref.
Workflow permissions are limited to `contents: read`.

## Regression

The `regression` job installs tmux, uses Python 3.14, and runs [`tests/run_ci.py`](../tests/run_ci.py)
inside the `skills/_lib` uv environment, which provides `mcp` for the feedback servers:

- Compile Python sources and validate the workflow, plugin, and MCP manifests.
- Run every Python `test_*.py` and the tuicr shell suites. `test_host_neutral.py`
  keeps client names and client tool names out of `skills/` and `agents/`. The `tmux` skill
  tests drive a private tmux server and skip when tmux is not installed.
- Lint all skills, with strict linting for `github-issue`.
- Check whitespace errors with `git diff --check`.

Run the same harness locally from the repository root:

```console
uv run --frozen --project skills/_lib python tests/run_ci.py
```

## Package smoke

After regression succeeds, `smoke` runs one job per host. Each installs `uv` and
the host's pinned CLI, then runs `tests/smoke/<host>.py`, which installs the checkout
as a plugin into an isolated home and checks discovery with no model calls:

- [`copilot.py`](../tests/smoke/copilot.py): plugin version, skills and MCP servers.
  Copilot cannot list custom agents without a model call.
- [`grok.py`](../tests/smoke/grok.py): `plugin validate`, then skills, agents and
  MCP servers from `inspect`, and server health from `mcp doctor`. Every server
  must be healthy; the `github` server authenticates with `GH_TOKEN`.

Run every installed host locally:

```console
GH_TOKEN=$(gh auth token) python3 tests/smoke/run.py
```

The CLI versions are pinned in the workflow. Change one deliberately and rerun its
smoke test before accepting a new baseline. Live model runs belong to the nightly
[`e2e-live`](../.github/workflows/e2e-live.yml) workflow.
