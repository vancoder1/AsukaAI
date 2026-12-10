# AsukaAI

AsukaAI is your personal offline AI companion, ensuring privacy while offering powerful features. This local AI waifu seamlessly integrates speech-to-text, text generation, and text-to-speech functionalities:
- **Moonshine** for streaming speech-to-text, hands-free, with **Smart Turn** to tell when you're done talking
- **Ollama** with Llama 3.2 by default for text generation, any other Ollama model works too
- **Kokoro** voices through Moonshine for text-to-speech

## 🌟 Features

- **Privacy**: All processing is done locally on your machine, ensuring your data never leaves your device.
- **Hands-free**: Just talk. Asuka answers when you finish, and a pause in the middle of a sentence doesn't cut you off.
- **Interruptions**: Talk over her and she stops. Coughs, background noise and her own voice coming back through the speakers don't.
- **Real-time processing**: Everything streams. Your words are transcribed while you speak, and she starts talking while the rest of the reply is still being written.
- **Long-term memory**: AI remembers and recalls information across sessions, enabling personalized and context-aware interactions, all while keeping data stored locally.
- **Runs anywhere**: Windows, Linux and macOS, with or without a GPU.
- **Customizability**: Pick your own Ollama model, system prompt and voice in one config file.
- **Text mode**: Type to Asuka instead of talking when you can't use a microphone.

## 🖥️ System Requirements

### Minimum Requirements:
- **VRAM**: 0GB (GPU not required)
- **RAM**: 8GB
- **Free Disk Space**: 5GB

### Recommended Requirements:
- **VRAM**: 4GB
- **RAM**: 16GB
- **Free Disk Space**: 5GB

#### Notes:
- **GPU**: Only Ollama uses it, the voice always runs on the CPU. Ollama works with Nvidia, AMD and Apple Silicon GPUs, and falls back to the CPU without one.
- **CPU**: Speech recognition keeps about two cores busy while it listens, so a 4 core CPU or better is best.
- **OS**: Windows 10 or 11 (x64), Linux on x64 or ARM64 with glibc 2.34 or newer (Ubuntu 22.04 and up), and macOS 15 or newer on Apple Silicon. Intel Macs and Windows on ARM are not supported by Moonshine.

## 🚀 Installation

### Prerequisites

1. **Miniforge** (or Miniconda): The installer creates a conda environment with Python 3.12.16 for you. Don't forget to add conda to `PATH`. Download it here [Miniforge](https://conda-forge.org/download/).

2. **Ollama**: Ensure Ollama is installed and running. Download it here [Ollama](https://ollama.com/).

3. **PortAudio** (Linux only): Needed for the microphone and speakers. On Debian or Ubuntu:
    ```sh
    sudo apt install libportaudio2
    ```

### Steps

1. **Clone the Repository**:
    ```sh
    git clone https://github.com/vancoder1/AsukaAI.git
    cd AsukaAI
    ```

2. **Install everything**:
    - Windows:
      ```sh
      .\install.bat
      ```
    - Linux and macOS:
      ```sh
      ./install.sh
      ```

3. **Wait for the installation to complete**. The first launch also downloads the Llama model, the Moonshine speech model, the voice and Smart Turn.

## 📖 Usage

1. **Start the Application**:
    - Windows:
      ```sh
      .\start.bat
      ```
    - Linux and macOS:
      ```sh
      ./start.sh
      ```

2. **Talking**:
    - Just start talking once it says it's listening, there is no key to hold.
    - Asuka answers as soon as you finish. If you stop to think in the middle of a sentence she waits for you.
    - To interrupt her, just talk. It takes two words she hasn't just said herself, so "wait, stop" works but a lone "stop" doesn't. That one gets an answer once she's done instead.
    - Headphones work best. On speakers her own voice can drown out a short word said over it.

3. **Text Generation**:
    - Llama 3.2 provides human-like interaction. If you prefer a different model, change `llama.model` in `config/config.json`.
    - Check the [Ollama library](https://ollama.com/library) for available models. A missing model is pulled automatically on start.
    - Asuka's personality lives in `llama.system_prompt` in the same file.

4. **Text-to-Speech**:
    - She starts speaking as soon as the first sentence of the reply is ready.
    - To change the voice, set `tts.voice` to another voice, like `"kokoro_af_bella"` or `"piper_en_US-amy-medium"`. A missing voice is downloaded on start, and the error lists every voice there is.

5. **Text Mode**:
    - Type instead of talking:
      ```sh
      .\start.bat --text
      ```
    - Type `exit` to quit.
    - `--mute` turns the voice off and `--session NAME` keeps the chat in a separate history, so it doesn't end up in Asuka's memory.

6. **Updating**:
    - Windows:
      ```sh
      .\update.bat
      ```
    - Linux and macOS:
      ```sh
      ./update.sh
      ```
    - If an update changes the Python version, run the installer again.
    - Chat history from older versions is converted on the first start, and the original stays next to it as a `.bak` file.

7. **Configuration**:
    - You can customize various settings in the `config/config.json` file:
    ```json
    {
        "stt": {
            "language": "en",
            "model": "medium-streaming",
            "vad_threshold": 0.5,
            "vad_window": 0.25,
            "max_pause": 2.0,
            "interrupt_words": 2
        },

        "tts": {
            "language": "en_us",
            "voice": "kokoro_af_heart",
            "speed": 1.0
        },

        "llama": {
            "model": "llama3.2",
            "system_prompt": "You are a female AI. User is your creator. Your name is Asuka. ...",
            "history_dir": "data/chats",
            "session_id": "asuka_session",
            "max_token_limit": 6144,
            "context_length": 8192
        }
    }
    ```
    - **stt.model**: Moonshine model for speech-to-text, `"medium-streaming"`, `"small-streaming"` or `"tiny-streaming"`.
    - **stt.vad_threshold**: How sure it has to be that someone is talking, from 0 to 1. Raise it in a noisy room.
    - **stt.vad_window**: How many seconds of audio the voice detection looks at. Shorter reacts quicker.
    - **stt.max_pause**: How many seconds she waits when you stop in the middle of a sentence.
    - **stt.interrupt_words**: How many new words it takes to interrupt her while she talks.
    - **tts.voice**: Kokoro or Piper voice, `tts.language` has to match it.
    - **tts.speed**: How fast she talks.
    - **llama.model**: Any model from the Ollama library.
    - **llama.history_dir** and **llama.session_id**: Where the long-term memory is stored, `data/chats/asuka_session.json` by default.
    - **llama.max_token_limit**: Once the chat history grows past this, older messages are summarized.
    - **llama.context_length**: How much text the model sees at once. Keep it above `max_token_limit`.

#### Tip for slower machines:
- Set `stt.model` to `"small-streaming"` and `llama.model` to `"llama3.2:1b"`.

## 🤝 Contributing

Contributions are welcome! If you have any ideas, suggestions, or bug reports, feel free to open an issue or submit a pull request.

## 📜 License

This project is licensed under the [Apache License 2.0](LICENSE).

## 🙏 Acknowledgements

- [Moonshine Voice](https://github.com/moonshine-ai/moonshine)
- [Smart Turn](https://github.com/pipecat-ai/smart-turn)
- [Ollama](https://github.com/ollama/ollama)
- [Kokoro](https://github.com/hexgrad/kokoro)

## 📬 Contact

For any questions or feedback, please open an issue on this repository or reach out to `ivanzaporozhets25@gmail.com`.
