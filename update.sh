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

# Verify Conda installation
command -v conda >/dev/null 2>&1 || {
    echo "[ERROR] Conda not found - run install.sh first"
    exit 1
}

# Environment Activation
ENV_NAME=asuka
PYTHON_VERSION=3.12.16
eval "$(conda shell.bash hook)"
conda activate "$ENV_NAME" || {
    echo "[ERROR] Failed to activate environment"
    echo "[HELP] Run install.sh to setup"
    exit 1
}

# Repository Checks
cd "$(dirname "$0")" || {
    echo "[ERROR] Failed to locate project directory"
    exit 1
}

# Update Process
echo "Checking for updates..."
git fetch origin
BRANCH=$(git rev-parse --abbrev-ref HEAD)

if git status -uno | grep -q "up to date"; then
    echo "Already up to date"
else
    echo "Pulling latest changes from $BRANCH..."
    git pull origin "$BRANCH" || {
        echo "[ERROR] Update failed"
        exit 1
    }

    # Dependency Update
    if [ -f requirements.txt ]; then
        echo "Updating dependencies..."
        pip install -r requirements.txt --upgrade
    fi

    # Environment Check
    conda list python | grep -q "$PYTHON_VERSION" || {
        echo "[WARNING] Python version changed"
        echo "Run install.sh to update environment"
    }
fi
