#!/usr/bin/env bash
# Builds a LogScope executable (no console window where supported).
# Run from anywhere: ./packaging/build_exe.sh
set -euo pipefail

cd "$(dirname "$0")/.."

version="$(sed -n 's/^__version__ = "\([^"]*\)"/\1/p' src/logscope/_version.py | tr -d '\r' | head -n 1)"
expected_tag="v${version}"
tag="$(git describe --tags --exact-match HEAD 2>/dev/null || true)"
if [[ -n "$tag" && "$tag" != "$expected_tag" ]]; then
    echo "HEAD tag '$tag' does not match src/logscope/_version.py version '$version' (expected '$expected_tag')." >&2
    exit 1
fi
safe_tag="$(printf '%s' "$expected_tag" | tr '/\\:*?"<>|' '-')"

uv sync
uv run python packaging/release_version.py check
uv run python packaging/release_version.py write-resource
uv run python -m unittest discover -s tests
uv run --with pyinstaller pyinstaller packaging/logscope.spec --noconfirm --clean

zip="dist/LogScope-${safe_tag}-linux.zip"
zip -r "$zip" dist/LogScope

echo ""
echo "Done: dist/LogScope/LogScope (or LogScope.exe on Windows)"
echo "Zip:  $zip"
echo "Copy the whole dist/LogScope folder, or upload the zip to a GitHub Release."