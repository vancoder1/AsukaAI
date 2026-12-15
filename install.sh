#!/usr/bin/env bash

# Install Header
echo "┌───────────────────────────────────┐"
echo "│          Asuka Installer          │"
echo "└───────────────────────────────────┘"

# Verify working directory
cd "$(dirname "$0")" || {
    echo "[ERROR] Failed to locate project directory"
    exit 1
}

# uv may already be installed but not on PATH in this shell yet
command -v uv >/dev/null 2>&1 || export PATH="$HOME/.local/bin:$PATH"

# Install uv, it gets the right Python by itself
command -v uv >/dev/null 2>&1 || {
    echo "Installing uv..."
    if command -v curl >/dev/null 2>&1; then
        curl -LsSf https://astral.sh/uv/install.sh | sh
    else
        wget -qO- https://astral.sh/uv/install.sh | sh
    fi
}
command -v uv >/dev/null 2>&1 || {
    echo "[ERROR] uv installation failed"
    echo "[HELP] Install it by hand from https://docs.astral.sh/uv/"
    exit 1
}

# Install Python and dependencies
echo "Installing dependencies..."
uv sync --locked || {
    echo "[ERROR] Dependency installation failed"
    exit 1
}

# Check the dependencies load
echo "Verifying installation..."
uv run --locked python -c "import moonshine_voice, onnxruntime, ollama; print('Moonshine, ONNX Runtime and Ollama verified')" || {
    echo "[ERROR] Dependency check failed"
    exit 1
}

# sounddevice needs PortAudio, which Linux doesn't always come with
uv run --locked python -c "import sounddevice" 2>/dev/null || {
    echo "[WARNING] PortAudio not found - only text mode with --mute will work"
    echo "On Debian or Ubuntu run: sudo apt install libportaudio2"
}

# Install Ollama, unless OLLAMA_HOST says it runs somewhere else
[ -n "$OLLAMA_HOST" ] || [ -d /Applications/Ollama.app ] || command -v ollama >/dev/null 2>&1 || {
    echo "Installing Ollama, it's a big download and may ask for your password..."
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL https://ollama.com/install.sh | sh
    fi
    command -v ollama >/dev/null 2>&1 || {
        echo "[WARNING] Ollama installation failed - Asuka needs it to talk"
        echo "[HELP] Install it by hand from https://ollama.com/download"
    }
}

# Before the downloads, so the model and voice picked here are the ones downloaded
if [ -t 0 ] && [ ! -e config/config.toml ]; then
    echo "Opening her settings, save or close them to go on..."
    uv run --locked asuka --setup || echo "[WARNING] Nothing picked, she starts with the defaults"
fi

# Download the models so the first start doesn't have to
echo "Downloading models..."
uv run --locked asuka --download || echo "[WARNING] Some downloads didn't finish, the first start will try again"

echo "Installation complete! Run ./start.sh to launch"
echo "To change her microphone, speakers, voice or model later, run ./start.sh --setup"

# Only asked when someone is there to answer, not when another script runs this
if [ -t 0 ]; then
    printf "Start Asuka now? [Y/N] "
    read -r answer && case "$answer" in [Yy] | [Yy][Ee][Ss]) exec ./start.sh ;; esac
    echo
fi
