# Contributing

Thank you for your interest in contributing to LogScope.

## Development setup

```bash
uv sync --extra dev
```

## Running tests

Run pytest directly for fast feedback during development:

```bash
uv run pytest
```

The unittest runner remains available when you prefer the standard-library
discovery mode:

```bash
uv run python -m unittest discover -s tests
```

The complete CI-equivalent sequence is also available when you want to reproduce
every guardrail:

```bash
uvx pre-commit run actionlint --all-files
uv run python packaging/qt_smoke.py
uv run pytest
uv run python packaging/release_version.py check
```

The Qt smoke check verifies in an isolated command that PySide6 can create an
offscreen application. The test runner remains a separate command, so developers
can run `pytest` directly without invoking the other CI checks.

On Ubuntu or another Debian-based Linux distribution, install Qt's EGL runtime
dependency before running the check:

```bash
sudo apt-get update
sudo apt-get install --yes libegl1
```

Install the repository's commit hooks with either `pre-commit install` or
`prek install`. The shared hook configuration validates GitHub Actions workflows,
checks the Qt runtime, runs the tests, and checks release version metadata.

## Guidelines

- Keep `core/` Qt-free and testable without a window.
- Run the tests relevant to your change; run the CI-equivalent checks before
  submitting a pull request when you want to mirror CI locally.
- Use `tempfile` and `pathlib` for file handling; avoid hard-coded paths.
- Do not include personal paths, machine names or secrets in code or tests.