#!/usr/bin/env bash

# Launch Header
echo "┌──────────────────────────────────┐"
echo "│          Asuka Launcher          │"
echo "└──────────────────────────────────┘"

# Verify Conda installation
command -v conda >/dev/null 2>&1 || {
    echo "[ERROR] Conda not found - run install.sh first"
    exit 1
}

# Environment Activation
ENV_NAME=asuka
eval "$(conda shell.bash hook)"
conda activate "$ENV_NAME" || {
    echo "[ERROR] Failed to activate environment"
    echo "[HELP] Run install.sh to setup"
    exit 1
}

# Verify working directory
cd "$(dirname "$0")" || {
    echo "[ERROR] Failed to locate project directory"
    exit 1
}

# Dependency Check
echo "Verifying dependencies..."
python -c "import moonshine_voice, onnxruntime, ollama" 2>/dev/null || {
    echo "[ERROR] Missing dependencies - run install.sh"
    exit 1
}

# Launch Application
echo "Starting Asuka..."
python src/AsukaAI/main.py "$@" || {
    code=$?
    echo "[ERROR] Application crashed with code $code"
    echo "[HELP] Check requirements and environment setup"
}
