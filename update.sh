#!/usr/bin/env bash

# Update Header
echo "┌─────────────────────────────────┐"
echo "│          Asuka Updater          │"
echo "└─────────────────────────────────┘"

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

# A downloaded ZIP has no git history to pull into, it gets the new files as a download too
download() {
    echo "Downloading the latest version..."
    ARCHIVE=$(mktemp)
    curl -fL https://github.com/vancoder1/AsukaAI/archive/refs/heads/main.tar.gz > "$ARCHIVE" &&
        tar -xzf "$ARCHIVE" --strip-components=1 || {
        echo "[ERROR] Update failed"
        echo "[HELP] Check that you're online and have curl"
        exit 1
    }
    rm "$ARCHIVE"
}

pull() {
    command -v git >/dev/null 2>&1 || {
        echo "[ERROR] Git not found"
        echo "Install from: https://git-scm.com/"
        exit 1
    }
    BRANCH=$(git rev-parse --abbrev-ref HEAD)
    echo "Pulling latest changes from $BRANCH..."
    git pull --ff-only origin "$BRANCH" || {
        echo "[ERROR] Update failed"
        echo "[HELP] Check that you're online"
        echo "[HELP] If you changed the project's own files, undo that, your settings go in config/config.toml"
        exit 1
    }
}

# The update can replace this file while it runs, so the rest is one block that bash reads in full first
{
    if [ -e .git ]; then pull; else download; fi
    echo "Updating dependencies..."
    uv sync --locked || {
        echo "[ERROR] Dependency update failed"
        exit 1
    }
    echo "Update complete!"
    exit 0
}
