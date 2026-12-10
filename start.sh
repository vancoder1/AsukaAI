#!/usr/bin/env bash

# Launch Header
echo "┌──────────────────────────────────┐"
echo "│          Asuka Launcher          │"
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

# Launch Application
echo "Starting Asuka..."
uv run --locked asuka "$@" || {
    code=$?
    echo "[ERROR] Application crashed with code $code"
    echo "[HELP] Check that Ollama is running, or run install.sh again"
    exit $code
}
