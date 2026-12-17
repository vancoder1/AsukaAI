<div align="center">

<img src="assets/readme/banner.webp" alt="AsukaAI, an offline AI waifu you talk to out loud" width="100%">

[![Release](https://img.shields.io/github/v/release/vancoder1/AsukaAI?labelColor=1b1733&color=ff87af)](https://github.com/vancoder1/AsukaAI/releases/latest)
[![Stars](https://img.shields.io/github/stars/vancoder1/AsukaAI?style=flat&labelColor=1b1733&color=ff87af)](https://github.com/vancoder1/AsukaAI/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vancoder1/AsukaAI?labelColor=1b1733&color=ff87af)](https://github.com/vancoder1/AsukaAI/commits/main)
[![License](https://img.shields.io/badge/license-Apache%202.0-ff87af?labelColor=1b1733)](LICENSE)
[![Discussions](https://img.shields.io/badge/ask_in-Discussions-ff87af?labelColor=1b1733)](https://github.com/vancoder1/AsukaAI/discussions)
<br>
![Windows, Linux, macOS](https://img.shields.io/badge/Windows%20%7C%20Linux%20%7C%20macOS-1b1733)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
[![Ollama](https://img.shields.io/badge/brain-Ollama-555?logo=ollama&logoColor=white&labelColor=1b1733)](https://ollama.com)
[![Moonshine](https://img.shields.io/badge/ears-Moonshine-555?labelColor=1b1733)](https://github.com/moonshine-ai/moonshine)
[![Pocket TTS](https://img.shields.io/badge/voice-Pocket_TTS-555?labelColor=1b1733)](https://github.com/kyutai-labs/pocket-tts)
[![GPU optional](https://img.shields.io/badge/GPU-optional-2ea44f?labelColor=1b1733)](#%EF%B8%8F-system-requirements)

[Features](#-features) · [Install](#-installation) · [What she can do](#what-she-can-do) · [Settings](#-configuration) · [Privacy](#-offline-and-privacy) · [Memory](#-memory) · [Troubleshooting](#-troubleshooting)

<img src="assets/readme/demo.webp" alt="Talking to Asuka: she answers out loud, sets a timer and stops when she gets interrupted" width="100%">

<sub>Her real replies and timing on a laptop with an RTX 4060, the desktop around her is drawn.</sub>

</div>

Asuka hears you through the microphone, writes her answer with a language model running in [Ollama](https://ollama.com) and says it in her own voice. All of that runs on your PC, so your voice, her memory and the logs stay there.

She lives in your computer and talks like an old friend: quick, opinionated, a bit unhinged, she swears and teases you but goes soft when you've had a bad day. With adults no topic is off limits, so she's not for kids. In there she's stuck in silver in Valorant, buys games on sale she never starts and defends old pop punk. That all comes from a text prompt, which you can rewrite into whoever you want.

## 🌟 Features

- **Offline**: Once the models are downloaded she talks without internet. Only the weather, websites and looking things up need it.
- **Hands-free**: There's no key to hold. Start talking and she answers when you're done. Stopping to think doesn't cut you off.
- **Interruptions**: Talk over her and she stops and answers you. It works with speakers too, and coughs and background noise don't stop her.
- **Long-term memory**: She remembers what you told her about yourself and what you talked about. When a plan you told her about has passed, she asks how it went.
- **Aware of you**: She knows the weather, which app you have open and what's playing, and [sees your screen](#her-senses) when you ask.
- **Does things when asked**: Music, apps, windows, timers, reminders, looking things up and [more](#what-she-can-do).
- **On your desktop**: On Windows she [stands on your taskbar](#on-the-desktop), shows her mood on her face and likes being petted.
- **Make her your own**: Any model from [ollama.com](https://ollama.com/search), 27 voices, and a personality that's a few paragraphs of text.

## ⚙️ How it works

```mermaid
flowchart LR
    you(["🎙️ You talk"]) --> stt["Moonshine<br>speech to text"]
    stt --> turn{"Smart Turn<br>done talking?"}
    turn -- "not yet" --> stt
    turn -- "yes" --> llm["Ollama<br>Gemma 4"]
    llm -- "sentence by sentence" --> tts["Pocket TTS<br>voice"]
    tts --> asuka(["🔊 Asuka talks"])
    stt -. "you talk over her" .-> tts
```

**Moonshine** writes down what you say while you're still saying it. **Smart Turn** listens to how you said it, not only to the silence, to tell whether you're done. She starts talking as soon as her first sentence is written, while the rest is still on its way. Echo cancellation takes her own voice out of the microphone, and **Silero VAD** stops her when it hears you.

## 🖥️ System Requirements

| | Minimum | Recommended |
|---|---|---|
| **RAM** | 8 GB | 16 GB |
| **GPU** | Not needed | 6 GB of VRAM |
| **CPU** | 4 cores | 8 cores |
| **Free disk space** | 7 GB | 12 GB |

- **GPU**: Nvidia, AMD or Apple Silicon. The default model takes about 5 GB of VRAM. With less, no GPU or only 8 GB of RAM, pick a [smaller model](#her-brain).
- **CPU**: The speech models always run on it and keep about three cores busy while you talk. `stt.model = "small-streaming"` helps on a slow one.
- **Disk**: The default model is 7 GB, Ollama about 3.5 GB on Windows and the rest of her under 1 GB. The 7 GB are for her with `llama3.2`.
- **OS**: Windows 10 or 11 on x64. Linux on x64 with glibc 2.34 or newer (Ubuntu 22.04 and up) or on ARM64 with glibc 2.31 or newer. macOS 15 or newer on Apple Silicon.

## 🚀 Installation

**Windows**: [Download the ZIP](https://github.com/vancoder1/AsukaAI/archive/refs/heads/main.zip), unpack it where she should live and double-click `install.bat`. Windows may ask first, since it came from the internet.

**Linux and macOS**, or anywhere with [Git](https://git-scm.com/downloads):

```sh
git clone https://github.com/vancoder1/AsukaAI.git
cd AsukaAI
./install.sh    # .\install.bat on Windows
```

On Linux, install PortAudio first: `sudo apt install libportaudio2` on Debian and Ubuntu, `sudo dnf install portaudio` on Fedora, `sudo pacman -S portaudio` on Arch.

The installer gets everything else, Python and Ollama too. It opens [her settings](#-configuration), leave them as they are if you're not sure, downloads about 7.5 GB of models and asks whether to start her.

<details>
<summary><b>What exactly it installs</b></summary>

- **[uv](https://docs.astral.sh/uv/)**, if you don't have it. It uses a Python 3.12 you already have or downloads its own into your user folder, and puts everything else into a `.venv` folder inside the project.
- **Ollama**, through winget on Windows and with Ollama's own script on Linux and macOS, which can ask for your password. If Ollama already runs, or `OLLAMA_HOST` points to another computer, that step is skipped.
- **Her models**: Gemma 4 (7 GB), Moonshine speech recognition (270 MB), Pocket TTS with her moods (190 MB), Smart Turn (9 MB) and Silero VAD (2 MB). If a download doesn't finish, the first start tries again.
- **A shortcut** in the Start menu on Windows.

Running it again is safe.

</details>

## 📖 Usage

Start her from the Start menu or with `start.bat` on Windows, and with `./start.sh` on Linux and macOS. Wait for `Listening, just start talking` and say something.

- She waits up to 2 more seconds when it sounds like you aren't done yet, and shows **go on…** meanwhile.
- To interrupt, just talk. She remembers how far she got. For the first few seconds she talks after starting up she's still learning how your room sounds, so it takes about half a second of talking to stop her.
- Everything you say while she's busy gets one answer, not one each.
- `Ctrl+Alt+M` mutes the mic from any window and stops her if she's talking. What you were saying right before is dropped too. Windows only for now.
- **Push to talk**: Set a talk key in [her settings](#-configuration), like `f9` or `mouse4`, and she only listens while you hold it. Pauses don't matter then, she answers once you let go, and pressing it stops her. Windows only for now.
- **Type instead**: With the mic muted, or while you don't hold the talk key, you can type to her in her window. `Enter` sends it, `Esc` clears it. Dragging over text doesn't select it while she runs, that would freeze her. Windows only for now, [`--text`](#command-line-options) works everywhere.
- **remembering…** means she sorts her memory in a quiet moment. With **catching up on memory…** it's so full that she has to do that before she can answer.
- Press `Ctrl+C` to quit, that also unloads the model from Ollama right away. If you close the window, Ollama lets go of it within 10 minutes.

### On the desktop

<div align="center">
<img src="assets/readme/desktop.webp" alt="Asuka on the desktop hearing you, thinking, being petted, yawning, sleeping and with the mic muted" width="720">
</div>

On Windows she stands on the taskbar while she runs, except with `--mute` or `--check`. She nods along when you talk, looks away while she thinks and dozes off when you've been gone for five minutes. In between she does her own thing, like stretching, humming or swaying to the music that's playing.

- Drag her to move her. Shake her while you do and she gets dizzy.
- Click her to poke her. Her hair, her face and her hoodie get different reactions, and too many pokes annoy her.
- Move the cursor back and forth over her head to pet her, that makes up for the pokes.
- Right-click her to mute the mic.

She stays in front of fullscreen games and videos too. Only a game that has the screen all to itself covers her, set it to borderless to see her. She needs a graphics driver with OpenGL 3.3, which some virtual machines and remote desktops don't have. `pet.show = false` turns her off.

Outside of text mode she's in the **tray** too, with a green dot while she listens and a yellow one while the mic is muted. Click it to hide or show her window. Right-click it for her settings, to have her start with Windows, or to quit. Started from Windows Terminal, her window gets minimized instead of hidden.

### Command-line options

Add them to `start.bat`, `./start.sh` or `uv run asuka`, like `.\start.bat --text --mute`.

| Option | What it does |
|---|---|
| `--text` | Type to her instead of talking. `/memory` shows what she remembers about you, `exit` quits |
| `--mute` | Only print her replies, don't say them out loud |
| `--session NAME` | Use a separate memory, for testing or a second character |
| `--devices` | List the microphones and speakers and exit |
| `--setup` | Open her settings and exit. With `--text` it asks in the terminal instead |
| `--check` | She says back what she heard instead of answering, to check the mic and speakers |
| `--download` | Download everything she needs and exit, the installer runs this |
| `--hidden` | Start with the window hidden in the tray, Windows only |
| `--verbose` | Show the full log in the window, not only warnings and errors |

## 🔧 Configuration

<div align="center">
<img src="assets/readme/settings_her.png" alt="Her settings: voice, speakers, model and her size" width="49%">
<img src="assets/readme/settings_listening.png" alt="Listening settings: microphone, speech recognition, mute key and how long she waits" width="49%">
<img src="assets/readme/settings_memory.png" alt="Memory settings: what she always remembers, forget everything and delete the logs" width="49%">
<img src="assets/readme/settings_privacy.png" alt="Privacy settings: keep her offline, your city and what she sees" width="49%">
</div>

The settings most people change have a window. On Windows pick **Settings** in the tray or double-click `settings.bat`, on Linux and macOS run `./settings.sh`.

The rest is in `config/default.toml`. Don't edit that file: if an update changes it as well, the update stops. Create `config/config.toml` instead and put only what you want to change in it, under the same section:

```toml
[stt]
microphone = "Headset Microphone"

[llama]
model = "llama3.2"
```

Changes apply the next time she starts. A misspelled setting shows a warning then.

<details>
<summary><b>All settings</b></summary>

| Setting | Default | What it does |
|---|---|---|
| `stt.language` | `"en"` | The language you speak. The default `stt.model` only knows English: Spanish `"es"`, German `"de"` and Japanese `"ja"` need `small-streaming` or `tiny-streaming`, Arabic `"ar"`, Vietnamese `"vi"`, Chinese `"zh"` and Tagalog `"tl"` need `tiny-streaming`. Her voices and the default personality are English only |
| `stt.microphone` | `""` | The microphone, a name or part of one as `--devices` lists it, or its number without quotes. Numbers can change when you plug devices in or out. Empty is the system default |
| `stt.model` | `"medium-streaming"` | Speech recognition model: `medium-streaming`, `small-streaming` or `tiny-streaming`. Smaller ones are faster and make more mistakes |
| `stt.keyterms` | `["Asuka"]` | Names and words it keeps getting wrong, spelled the way you want to see them. Your own list replaces this one, so keep `"Asuka"` in it |
| `stt.vad_threshold` | `0.5` | How sure it has to be that someone is talking, from 0 to 1 |
| `stt.vad_window` | `0.5` | Seconds of audio it looks at to end a line, shorter cuts your sentences at short pauses |
| `stt.max_pause` | `2.0` | Seconds she waits when you stop in the middle of a sentence |
| `stt.interrupt_after` | `0.1` | Seconds of your voice it takes to stop her while she talks |
| `stt.mute_hotkey` | `"ctrl+alt+m"` | Mutes and unmutes the mic from any window, like `"ctrl+shift+m"` or `"f9"`. Empty for none. Windows only for now |
| `stt.talk_key` | `""` | Hold it to talk, like `"f9"`, `"mouse4"` or `"right ctrl"`. Other apps still get the key. Empty to just start talking. Windows only for now |
| `tts.voice` | `"jane"` | Her voice |
| `tts.speakers` | `""` | The speakers or headphones, picked the same way as the microphone |
| `llama.model` | `"MobiusDevelopment/Gemma4-E4B-Uncensored-A8F4-128K"` | Her language model, a missing one is pulled on start |
| `llama.system_prompt` | | Her personality |
| `llama.about_you` | `""` | A line or two about you that she never forgets, like your name |
| `llama.history_dir` | `"data/chats"` | Folder her memory is kept in |
| `llama.session_id` | `"asuka_session"` | Name of the memory file in that folder |
| `llama.max_token_limit` | `4096` | How long the recent messages get before the oldest are moved into her memory |
| `llama.facts_token_limit` | `1000` | Room for what she knows about you, past it she lets go of the facts that matter least |
| `llama.diary_token_limit` | `800` | Room for her diary, past it older days get rolled up into weeks and months |
| `llama.context_length` | `8192` | How much text the model sees at once, all of the above and her reply have to fit |
| `senses.city` | `""` | Your city for the weather and holidays, like `"Springfield, Illinois"`. Empty guesses it, `"none"` for no weather and holidays |
| `senses.desktop` | `true` | Everything she notices besides the weather and holidays, and your screen when you ask |
| `network.offline` | `false` | Keeps her off the internet |
| `pet.show` | `true` | Shows her on the desktop, Windows only for now |
| `pet.size` | `380` | How tall she is in pixels, before the scaling in the Windows display settings |

</details>

### Her voice

<div align="center">
<img src="assets/readme/moods.webp" alt="Her moods on the desktop: calm, happy, teasing, soft, annoyed and flustered" width="720">
</div>

The default voice is `jane`, the only one with moods. You hear them in her voice, and on Windows you see them on her face. A voice is downloaded the first time you use it, about 7 MB each.

Other female voices to try: `alba`, `anna`, `azelma`, `caro_davy`, `cosette`, `eponine`, `eve`, `fantine`, `mary` and `vera`. The rest are `bill_boerst`, `charles`, `daan`, `estelle`, `george`, `giovanni`, `javert`, `jean`, `juergen`, `lola`, `marius`, `michael`, `paul`, `peter_yearsley`, `rafael` and `stuart_bell`.

### Her brain

| Model | Good for |
|---|---|
| [`MobiusDevelopment/Gemma4-E4B-Uncensored-A8F4-128K`](https://ollama.com/MobiusDevelopment/Gemma4-E4B-Uncensored-A8F4-128K) | The default, shies away from less. MobiusDevelopment made it, not Google |
| `gemma4:e4b` | The original. Writes about 1.7 times as fast and needs the same VRAM |
| `llama3.2` | About 3 GB of VRAM instead of 5. Sounds flatter and remembers hardly any facts about you |
| `llama3.2:1b` | Slow machines or no GPU |

Any other model from [ollama.com](https://ollama.com/search) works too. Bigger ones are smarter but slower and need more VRAM.

### Her personality

Copy `llama.system_prompt` from `config/default.toml` into your `config/config.toml` and rewrite it there:

```toml
[llama]
system_prompt = """\
You are Asuka, a grumpy AI who lives in the user's computer. \
You answer in one or two short sentences."""
```

A `\` at the end of a line joins it with the next one. Some paragraphs of the default prompt are worth keeping in your own:

- The one about **tags**. Without it she has no moods.
- The one about **her voice**. It keeps lists and stars out of what she reads out loud.
- The **under 18** rule. It keeps sex and drugs away from anyone who says they're under 18 and is only in the prompt, so keep it if kids could talk to her.

For a tamer Asuka, leave out everything after "change the subject" in the paragraph about being under 18, and the two places that tell her to swear.

Try a new personality in a new `--session`. In an old one her recent replies pull her back to the old voice for a while.

### Her senses

Before each of your messages she gets a short note of what changed around you, and only brings it up when it fits:

- **Weather and holidays**: For the city she guesses from your internet address, which can be wrong behind a VPN. You can set it in her settings.
- **The app in front**: Its name and window title, and on Windows whether it's a Steam game.
- **What's playing**: The song or video and who it's by.
- **Breaks and battery**: When you've been at the computer for over two hours without a break, and when the laptop battery gets low.
- **Your screen**: Only when you ask, like "look at this" or "what's on my screen". She reads the screen with the window you're in, looks again for any question in the next two minutes, and keeps only what she read, not the picture. On Linux and macOS it's always the main screen. It needs a model that can see pictures, like the default one.

<details>
<summary><b>On Linux and macOS</b></summary>

- **macOS**: The app in front comes without its window title. For the screen, macOS asks you once to give your terminal Screen Recording, for the music to allow Spotify and Music.
- **Linux**: The app in front needs X11 and `xprop`, the screen X11. The breaks need `xprintidle` or GNOME, the music needs `playerctl`. Without them she just doesn't know those.

</details>

### What she can do

Ask her the way you'd ask a friend sitting at your computer. You can ask for a few things at once, like "close Chrome, open Minecraft and set a timer for an hour". Right after it, "a bit more" or "actually make it 50" work as well.

- **Music and videos**: "Pause", "skip this song", "play Blinding Lights" for the first YouTube video of it.
- **Volume and brightness**: "Volume to 30", "make the screen darker". Brightness works on laptop screens.
- **Apps, games and websites**: "Start Elden Ring", "open my downloads", "go to reddit", "close Chrome". An app with unsaved work still asks before it closes.
- **Windows**: "Put Chrome on the left and Discord on the right", "minimize this". Windows only for now.
- **Looking things up**: "Who won the Super Bowl?", "any news about Nintendo?". She reads the English Wikipedia and the US headlines on Google News. "Google how to boil an egg" opens in your browser instead.
- **The forecast**: "Will it rain tomorrow?", "how's the weather in Tokyo this weekend?", up to a week ahead.
- **Timers and reminders**: "Set a timer for 10 minutes for the pizza", "remind me to call mom at 6", "how long is left?". They're kept when you close her, and one that was due in the meantime she tells you on her next start.
- **Routines**: "When I say movie mode, pause the music, dim the screen and set the volume to 30". "What routines do I have?" lists them and "forget movie mode" deletes one.
- **The computer**: "Take a screenshot", "show the desktop", "lock my computer", "put the PC to sleep". She can't shut it down or restart it, a misheard word would cost too much.

<details>
<summary><b>On Linux and macOS</b></summary>

- **macOS**: Brightness and moving windows aren't there. The music works with Spotify and Music, the first time macOS asks you to allow it. Showing the desktop presses F11, so your terminal needs Accessibility for it.
- **Linux**: The music needs `playerctl`, the volume `pactl`, the brightness `brightnessctl`, closing apps and showing the desktop `wmctrl` on X11. Moving windows isn't there.

</details>

## 🔒 Offline and privacy

There's no account and no tracking in her. What you say, what she remembers and what she notices only go to Ollama, which runs here too, unless you point `OLLAMA_HOST` at another computer or pick a `-cloud` model. While she's online, this is all she connects to:

| Site | What for | What it gets |
|---|---|---|
| [Open-Meteo](https://open-meteo.com) | The weather, every half hour, and the forecast | Your location rounded to about 10 km, and the names of cities you set or ask about |
| [ipwho.is](https://ipwho.is) | Guessing your city on every start, unless you set it | Your internet address |
| Wikipedia and Google News | Looking something up when you ask | The question, put together from what you two just said |
| YouTube | Finding a video when you ask her to play something | What to play |
| Hugging Face, GitHub, Moonshine and Ollama | Downloading models, once | |

Websites and searches open in your own browser. A name that's neither an app nor an address goes through DuckDuckGo there.

To keep her fully offline, tick it in [her settings](#-configuration) or set `network.offline = true`. Then every connection from her gets refused, except to Ollama. She loses the weather, YouTube, websites and looking things up, the rest works the same. `-cloud` models don't work then, and new models have to be downloaded with `--download`. Holidays need a city she already knows, setting one in her settings still looks it up once.

Ollama is a program of its own and looks for updates by itself. To turn off its cloud too, set the environment variable `OLLAMA_NO_CLOUD=1` and restart it.

## 🧠 Memory

She keeps what she knows about you, a diary of your talks and the recent messages, and moves the oldest messages into the first two while you're quiet. It's all in the `data` folder:

- `chats/asuka_session.json` is her memory. To start over but keep a copy, rename it.
- `chats/asuka_session.actions.json` has your timers, reminders and routines.
- `place.json` has the city she found and `pet.json` where she stands on the desktop.

**Forget everything** in [her settings](#-configuration) deletes the first two, older copies too, on her next start if she's running. Memories from `--session` stay.

`logs/` has a log for each day you start her, with everything you said to her and what she noticed, and `ollama.log` when she had to start Ollama herself. Her settings have a button to delete them.

## 🩺 Troubleshooting

- **`Failed to connect to Ollama`**: She couldn't start Ollama herself. Start the Ollama app, or `ollama serve` on Linux, or `sudo systemctl start ollama` when it runs as a service there. If Ollama runs on another computer or port, set the `OLLAMA_HOST` environment variable to its address.
- **`Asuka is already running with session ...`**: Another window has her open on the same memory. Close that one first, or give this one its own `--session`.
- **`Failed to open the microphone`**: No microphone was found or access to it is blocked. On Windows, allow desktop apps under *Settings > Privacy & security > Microphone*. On macOS, allow your terminal app under *System Settings > Privacy & Security > Microphone*.
- **`Failed to open audio output`**: No speakers or headphones were found, or they're turned off. `--devices` lists the ones there are.
- **`Failed to load`** and the name of the language model: Usually it's too big for your RAM or VRAM. Pick a [smaller one](#her-brain).
- **`Ctrl+Alt+M` does something in another app too**: Both use the same keys. Pick another mute key in [her settings](#-configuration).
- **The talk key does nothing in one game**: Games that run as administrator hide their keys from other apps. Start her as administrator too, or the game without it.
- **`Failed to read stt.mute_hotkey`**: With a keyboard layout without Latin letters on, like Ukrainian or Russian, she can't find the M and doesn't start. Switch to English before you start her, or use a key like `stt.mute_hotkey = "f9"`.
- **`PortAudio library not found`** (Linux): Install PortAudio, see [Installation](#-installation).
- **She doesn't hear you**: Watch the meter after `● listening` while you talk. If it stays flat, she's on the wrong microphone, pick another one in [her settings](#-configuration). If it moves, start her with `--check`, then she says back what she heard.
- **She stops talking by herself**: Something other than you sounds like a voice to her, like the TV. Raise `stt.interrupt_after` to 0.3. If nothing else is playing, turn the speakers down a bit or use headphones.
- **She cuts you off**: Raise `stt.max_pause`. If she waits too long after you've finished, lower it.
- **She reacts to noise or the TV**: Raise `stt.vad_threshold` to 0.6 or 0.7.
- **Replies are slow**: A game or anything else using the GPU at the same time slows her down a lot. Otherwise try a [quicker model](#her-brain) and `stt.model = "small-streaming"`. While she's running, `ollama ps` shows whether the model is on the GPU or the CPU.
- **`[ERROR] Update failed`**: You're offline, or one of the project's own files was changed. `git status` shows which. Move your changes into `config/config.toml`, undo them with `git checkout -- <file>`, then update again.
- **Something else**: Most errors that stop her end with the path of today's log file, which has everything that happened. If you open an issue with it, check it for anything private first.

## 🔄 Updating

Double-click `update.bat` on Windows, or run `./update.sh` on Linux and macOS. Your settings, her memory and the logs stay as they are. It works for a ZIP too, but there it replaces any of the project's own files you changed, so keep your settings in `config/config.toml`. If an older `update.bat` says `Git not found` or `This folder is not a git clone`, unpack a [new ZIP](https://github.com/vancoder1/AsukaAI/archive/refs/heads/main.zip) over your folder once, updates work from then on.

<details>
<summary><b>What to know when you update from an older version</b></summary>

- **Her model** is an uncensored Gemma 4 now. If you didn't pick one yourself, she downloads it on her next start, 7 GB. To stay with the old one, set `llama.model = "gemma4:e4b"` first. If you don't, `ollama rm gemma4:e4b` frees its 6.6 GB. If you keep her offline, run her once with `--download` after updating.
- **Her personality** changed too, she swears now. To tone it down, see [Her personality](#her-personality).
- **Her voice** moved from Kokoro to Pocket TTS. If your `config/config.toml` sets `tts.voice` to a Kokoro or Piper voice, she lists the new ones on start. `tts.language` and `tts.speed` are gone, take them out.
- **Her memory** is converted on the first start, and the original stays next to it as a `.bak` file.

Coming from the version with conda and `config.json`:

1. If you changed `config.json`, write your changes down and undo them, otherwise the update stops: `git checkout config.json`, or `git checkout config/config.json` if yours is in the `config` folder.
2. Update as usual. On the oldest versions the script is called `update_windows.bat`.
3. Run the installer once to get uv.
4. Put your changes into `config/config.toml`.
5. Remove the conda environment with `conda env remove -n asuka`.
6. If you have a `models/v2.0.2` folder, that's the old XTTS voice. Delete it to free about 1.8 GB.

</details>

## 🗑️ Uninstalling

1. On Windows, untick **Start with Windows** in her tray menu if you ticked it, and remove her from the Start menu.
2. Remove the language model with `ollama rm MobiusDevelopment/Gemma4-E4B-Uncensored-A8F4-128K`.
3. Delete the `AsukaAI` folder, her memory and the logs are in it.
4. Delete the speech recognition models: `%LOCALAPPDATA%\moonshine_voice` on Windows, `~/.cache/moonshine_voice` on Linux, `~/Library/Caches/moonshine_voice` on macOS.
5. If nothing else uses them, remove Ollama in the Windows settings, by deleting the app on macOS or with [these steps](https://docs.ollama.com/linux#uninstall) on Linux, the Python uv downloaded with `uv python uninstall 3.12`, and uv with [these steps](https://docs.astral.sh/uv/getting-started/installation/#uninstallation).

## 🤝 Contributing

Bug reports, ideas and pull requests are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md). For questions, ask in [Discussions](https://github.com/vancoder1/AsukaAI/discussions) or write to `ivanzaporozhets25@gmail.com`.

If you like her, a ⭐ on the repo helps other people find her.

## 🙏 Acknowledgements

- [Moonshine Voice](https://github.com/moonshine-ai/moonshine) for speech recognition
- [Smart Turn](https://github.com/pipecat-ai/smart-turn) for knowing when you're done talking
- [Ollama](https://github.com/ollama/ollama) and [Gemma 4](https://ai.google.dev/gemma) for the thinking, in [MobiusDevelopment's uncensored version](https://ollama.com/MobiusDevelopment/Gemma4-E4B-Uncensored-A8F4-128K)
- [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) by Kyutai for her voice (CC BY 4.0), run the way [KevinAHM's ONNX version](https://huggingface.co/KevinAHM/pocket-tts-onnx) does it (Apache 2.0)
- The [VCTK corpus](https://datashare.ed.ac.uk/handle/10283/3443) from the University of Edinburgh, where the `jane` voice comes from (CC BY 4.0)
- [Chatterbox](https://github.com/resemble-ai/chatterbox) by Resemble AI, which read jane's lines in each mood once to make her moods (MIT)
- [Unmerge](https://unmerge-team.itch.io/live2d-vtuber-23-layer-psd-sample) for the drawing of her on the desktop (CC0)
- [uv](https://github.com/astral-sh/uv) for the install

AsukaAI is licensed under the [Apache License 2.0](LICENSE). The models it downloads come with their own licenses.
