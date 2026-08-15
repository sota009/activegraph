# AGENTS.md

## Cursor Cloud specific instructions

Active Graph is a single Python 3.11+ library + CLI (`activegraph`). There is no
long-running service, database, or web UI to start — the runtime executes
in-process and the CLI reads/writes a local SQLite event-log file by default.

### Environment / how to run commands

- System Python is externally managed (PEP 668), so dependencies live in a
  virtualenv at `.venv/` (git-ignored). The startup update script creates it and
  installs the editable package with dev + `falkordb-embedded` extras.
- Run everything through the venv without activating it, e.g.
  `.venv/bin/pytest`, `.venv/bin/mypy`, `.venv/bin/activegraph quickstart`,
  `.venv/bin/python examples/diligence_real_run.py`.
- Creating the venv requires the system package `python3.12-venv` (installed
  during environment setup / baked into the snapshot, not in the update script).

### Lint / type / docstring gates

- There is **no formatter or linter** (no ruff/black/flake8). "Lint" is the
  strict-mypy gate plus the docstring coverage gate:
  - Types: `.venv/bin/mypy` (allowlist-driven `--strict`, config in
    `pyproject.toml` `[tool.mypy]`; running bare `mypy` checks exactly the
    allowlisted files).
  - Docstrings: `.venv/bin/python scripts/gate_docstrings.py` (baseline in
    `docstring_gaps.toml`).

### Tests

- Main suite: `.venv/bin/pytest -m "not slow"` (~1000 tests, a couple of
  minutes). `slow`-marked tests (wheel-completeness, doc-site reachability) and
  `postgres`-marked tests are opt-in.
- `postgres` tests are **skipped** unless `ACTIVEGRAPH_TEST_POSTGRES_URL` points
  at a running Postgres. `slow` tests that hit the live doc site need network.

### Running the product

- `.venv/bin/activegraph quickstart` runs the bundled Diligence pack against
  recorded fixtures — fully offline, deterministic, no API key. It writes a run
  to `sqlite:////tmp/activegraph_quickstart/quickstart_demo_run.db`, which you can
  then `activegraph inspect <url> <run_id>`.
- `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` are only needed for live `@llm_behavior`
  runs; the default experience and the test suite never require them.
- Standard install/run/build commands are documented in `README.md`, the
  extras in `pyproject.toml`, and the CI recipes in `.github/workflows/`.
