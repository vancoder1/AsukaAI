#!/usr/bin/env bash

# Settings Header
echo "┌──────────────────────────────────┐"
echo "│          Asuka Settings          │"
echo "└──────────────────────────────────┘"

# Verify working directory
cd "$(dirname "$0")" || {
    echo "[ERROR] Failed to locate project directory"
    exit 1
}

# uv may already be installed but not on PATH in this shell yet
command -v uv >/dev/null 2>&1 || export PATH="$HOME/.local/bin:$PATH"
command -v uv >/dev/null 2>&1 || {
    echo "[ERROR] uv not found - run install.sh first"
    exit 1
}

# Open Settings
echo "Opening her settings..."
uv run -q --locked asuka --setup "$@" || {
    code=$?
    echo "[ERROR] Settings stopped, see above"
    exit $code
}
