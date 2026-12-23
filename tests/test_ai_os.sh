#!/usr/bin/env bash
# Runs the Python tests for scripts/ai_os.py and the dependency parsers
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="python3"
command -v python3 >/dev/null 2>&1 || PY="python"
exec "$PY" -B "$SCRIPT_DIR/test_ai_os.py"
