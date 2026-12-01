#!/usr/bin/env sh
# FACE Data Modeler - launcher
cd "$(dirname "$0")"
if command -v uv >/dev/null 2>&1; then exec uv run --no-dev python -m facemodeler "$@"; fi
PYTHONPATH="$(pwd)/src" exec python3 -m facemodeler "$@"
