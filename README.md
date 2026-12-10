# AsukaAI

AsukaAI is your personal offline AI companion, ensuring privacy while offering powerful features. This local AI waifu seamlessly integrates speech-to-text, text generation, and text-to-speech functionalities:
- **faster-whisper** with push-to-talk for speech-to-text
- **Ollama** with Llama 3.2 under the hood for text generation, through LangChain
- **Kokoro** for text-to-speech

## 🌟 Features

- **Privacy**: All processing is done locally on your machine, ensuring your data never leaves your device.
- **Customizability**: Pick your own Ollama model, system prompt and voice in one config file.
- **Modular Design**: Each component (STT, text generation, TTS) can be independently configured and customized.
- **User-friendly**: Easy to set up and use with straightforward installation and configuration.
- **Real-time processing**: The reply streams in as it is generated and is spoken right after, enabling almost seamless interaction with AI.
- **Long-term memory**: AI remembers and recalls information across sessions, enabling personalized and context-aware interactions, all while keeping data stored locally.
- **Text mode**: Type to Asuka instead of talking when you can't use a microphone.

## 🖥️ System Requirements

### Minimum Requirements:
- **VRAM**: 0GB (GPU not required)
- **RAM**: 16GB
- **Free Disk Space**: 10GB

### Recommended Requirements:
- **VRAM**: 12GB
- **RAM**: 16GB
- **Free Disk Space**: 10GB

#### Notes:
- **GPU**: Nvidia GPU recommended; CPU can be used if Nvidia GPU is not available.
- **AMD GPUs** Not supported yet.
- **OS**: Windows is preferable; Linux and macOS have not been tested yet.

## 🚀 Installation

### Prerequisites

1. **Miniforge** (or Miniconda): The installer creates a conda environment with Python 3.12.16 for you. Don't forget to add conda to `PATH`. Download it here [Miniforge](https://conda-forge.org/download/).

2. **Ollama**: Ensure Ollama is installed and running. Download it here [Ollama](https://ollama.com/).

3. **Nvidia driver** (if using GPU): The CUDA build of PyTorch brings its own CUDA libraries, an up to date driver is enough.

### Steps

1. **Clone the Repository**:
    ```sh
    git clone https://github.com/vancoder1/AsukaAI.git
    cd AsukaAI
    ```

2. **Install everything using install.bat**:
    ```sh
    .\install.bat
    ```
    - Pick the PyTorch build when asked: CUDA 12.8 for RTX 20 series and newer, CUDA 12.6 for older Nvidia GPUs like the GTX 10 series, or CPU only.

3. **Wait for the installation to complete**. The first launch also downloads the Llama model, the Whisper model and the Kokoro voice model.

## 📖 Usage

1. **Start the Application**:
    ```sh
    .\start.bat
    ```

2. **Speech-to-Text**:
    - Hold `X` while you speak and release it when you are done.
    - faster-whisper transcribes your recording and sends it to Asuka.

3. **Text Generation**:
    - Llama 3.2 provides human-like interaction. If you prefer a different model, change `llama.model` in `config/config.json`.
    - Check the [Ollama library](https://ollama.com/library) for available models. A missing model is pulled automatically on start.
    - Asuka's personality lives in `llama.system_prompt` in the same file.

4. **Text-to-Speech**:
    - The reply is spoken with Kokoro as soon as it is generated.
    - To change the voice, set `tts.voice` to any voice from the [Kokoro voice list](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md).

5. **Text Mode**:
    - Type instead of talking:
      ```sh
      .\start.bat --text
      ```
    - Type `exit` to quit.
    - `--mute` turns the voice off and `--session NAME` keeps the chat in a separate history, so it doesn't end up in Asuka's memory.

6. **Updating**:
    ```sh
    .\update.bat
    ```
    - If an update changes the Python or PyTorch version, run `.\install.bat` again, otherwise a GPU setup ends up with the CPU build of PyTorch.

7. **Configuration**:
    - You can customize various settings in the `config/config.json` file:
    ```json
    {
        "stt": {
            "model_size": "base.en",
            "device": "cpu",
            "compute_type": "int8",
            "ptt_key": "x",
            "language": "en",
            "beam_size": 5
        },

        "tts": {
            "lang_code": "a",
            "voice": "af_heart",
            "device": "cuda"
        },

        "llama": {
            "model": "llama3.2",
            "system_prompt": "You are a female AI. User is your creator. Your name is Asuka. ...",
            "history_dir": "data/chats",
            "session_id": "asuka_session",
            "max_token_limit": 8192
        }
    }
    ```
    - **stt.model_size**: Whisper model for speech-to-text, such as `"base.en"`, `"small.en"` or `"distil-large-v3"`.
    - **stt.device**: `"cpu"` or `"cuda"`. On the GPU Whisper uses the CUDA libraries that come with PyTorch, set `compute_type` to `"float16"` there.
    - **stt.ptt_key**: The push-to-talk key.
    - **tts.voice**: Kokoro voice, `lang_code` has to match it (`"a"` for American English voices).
    - **llama.model**: Any model from the Ollama library.
    - **llama.history_dir** and **llama.session_id**: Where the long-term memory is stored, `data/chats/asuka_session.json` by default.
    - **llama.max_token_limit**: Once the chat history grows past this, older messages are summarized.

## 🤝 Contributing

Contributions are welcome! If you have any ideas, suggestions, or bug reports, feel free to open an issue or submit a pull request.

## 📜 License

This project is licensed under the [Apache License 2.0](LICENSE).

## 🙏 Acknowledgements

- [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
- [Ollama](https://github.com/ollama/ollama)
- [Kokoro](https://github.com/hexgrad/kokoro)
- [LangChain](https://github.com/langchain-ai/langchain)

## 📬 Contact

For any questions or feedback, please open an issue on this repository or reach out to `ivanzaporozhets25@gmail.com`.
