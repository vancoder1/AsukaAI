#!/usr/bin/env bash

# Install Header
echo "┌───────────────────────────────────┐"
echo "│          Asuka Installer          │"
echo "└───────────────────────────────────┘"

# Verify Conda installation
command -v conda >/dev/null 2>&1 || {
    echo "[ERROR] Conda not found in PATH"
    echo "[HELP] Download Miniforge from:"
    echo "https://conda-forge.org/download/"
    exit 1
}

# Environment Setup
ENV_NAME=asuka
PYTHON_VERSION=3.12.16
eval "$(conda shell.bash hook)"
cd "$(dirname "$0")" || {
    echo "[ERROR] Failed to locate project directory"
    exit 1
}

# Remove existing environment to ensure clean install
conda deactivate 2>/dev/null
conda env remove -n "$ENV_NAME" -y

# Create environment
echo "Creating environment with Python $PYTHON_VERSION"
conda create -n "$ENV_NAME" python="$PYTHON_VERSION" -y || {
    echo "[ERROR] Environment creation failed"
    exit 1
}

# Activate environment and install dependencies
conda activate "$ENV_NAME" || {
    echo "[ERROR] Failed to activate environment"
    exit 1
}

# Install base requirements
if [ -f requirements.txt ]; then
    echo "Installing core dependencies..."
    pip install -r requirements.txt || {
        echo "[ERROR] Core dependency installation failed"
        exit 1
    }
else
    echo "[ERROR] requirements.txt not found"
    exit 1
fi

# Verify critical dependencies
echo "Verifying installation..."
python -c "import moonshine_voice, onnxruntime, ollama; print('Moonshine, ONNX Runtime and Ollama verified')"

# sounddevice needs PortAudio, which Linux doesn't always come with
python -c "import sounddevice" 2>/dev/null || {
    echo "[WARNING] PortAudio not found - only text mode with --mute will work"
    echo "On Debian or Ubuntu run: sudo apt install libportaudio2"
}

# Ollama Check
command -v ollama >/dev/null 2>&1 || {
    echo "[WARNING] Ollama not detected - some features may not work"
    echo "Download from: https://ollama.com/download"
}

echo "Installation complete! Run ./start.sh to launch"
