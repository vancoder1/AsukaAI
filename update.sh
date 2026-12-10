#!/usr/bin/env bash

# Update Header
echo "┌─────────────────────────────────┐"
echo "│          Asuka Updater          │"
echo "└─────────────────────────────────┘"

# Git Validation
command -v git >/dev/null 2>&1 || {
    echo "[ERROR] Git not found"
    echo "Install from: https://git-scm.com/"
    exit 1
}

# Repository Checks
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

BRANCH=$(git rev-parse --abbrev-ref HEAD)

# git pull can replace this file while it runs, so the rest is one block that bash reads in full first
{
    echo "Pulling latest changes from $BRANCH..."
    git pull --ff-only origin "$BRANCH" || {
        echo "[ERROR] Update failed"
        echo "[HELP] Undo your changes to the project's own files, your settings go in config/config.toml"
        exit 1
    }
    echo "Updating dependencies..."
    uv sync --locked || {
        echo "[ERROR] Dependency update failed"
        exit 1
    }
    echo "Update complete!"
    exit 0
}
