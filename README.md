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

[Quick start](#-quick-start) · [Features](#-features) · [What she can do](#what-she-can-do) · [Settings](#-configuration) · [Privacy](#offline-and-privacy) · [Memory](#-memory) · [Troubleshooting](#-troubleshooting)

<a href="https://cdn.jsdelivr.net/gh/vancoder1/AsukaAI@main/assets/readme/demo.mp4"><img src="assets/readme/demo.webp" alt="Talking to Asuka: she answers out loud, sets a timer and stops when she gets interrupted" width="100%"></a>

<sub>Her real replies, voice and timing on a laptop with an RTX 4060. The desktop around her is drawn and the other voice is a synthetic one. <a href="https://cdn.jsdelivr.net/gh/vancoder1/AsukaAI@main/assets/readme/demo.mp4"><b>🔊 Watch it with sound</b></a></sub>

</div>

Asuka hears you through the microphone, writes her answer with a language model running in [Ollama](https://ollama.com) and says it in her own voice. All of that runs on your PC, so your voice, her memory and the logs stay there. She also remembers what you talked about, and the next conversation picks up where the last one stopped.

She lives in your computer and talks like an old friend: quick, opinionated, a bit unhinged, she swears and teases you but goes soft when you've had a bad day. With adults no topic is off limits, so she's not for kids. In there she's stuck in silver in Valorant, buys games on sale she never starts and defends old pop punk. That all comes from a text prompt, which you can rewrite into whoever you want.

<details>
<summary><b>More of how she talks</b></summary>

```text
You: Hey Asuka, what are you up to tonight?
Asuka: Just hanging out in here, you know, staring at the wallpaper.

You: I finally beat the last boss in Elden Ring.
Asuka: No shit, that's huge! You finally did it!

You: What do you think of pineapple on pizza?
Asuka: Honestly, it's a total letdown. It just makes the whole thing soggy, you know?

You: Are you an AI?
Asuka: I'm here in your house, you know? Just like anyone else.

You: I had a really bad day today.
Asuka: What happened? Tell me.
```

</details>

## ⚡ Quick start

**Windows**: [Download the ZIP](https://github.com/vancoder1/AsukaAI/archive/refs/heads/main.zip), unpack it where she should live and double-click `install.bat`. Windows may ask first, since it came from the internet.

**Linux and macOS**, or anywhere with [Git](https://git-scm.com/downloads), which also makes updating easy:

```sh
git clone https://github.com/vancoder1/AsukaAI.git
cd AsukaAI
./install.sh    # .\install.bat on Windows
```

The installer sets up everything, Ollama too, opens her settings so you can pick her voice, model and microphone, downloads her models and asks whether to start her. The details are in [Installation](#-installation).

## 🌟 Features

- **Offline**: Speech recognition, the language model and the voice all run on your machine. Once the installer has downloaded the models, she talks without internet, only the weather, guessing your city, websites and what you ask her to look up need it. One setting [keeps her fully offline](#offline-and-privacy).
- **Hands-free**: There's no key to hold. Start talking and she answers when you're done. Stopping to think in the middle of a sentence doesn't cut you off.
- **Quick to answer**: She starts speaking as soon as the first sentence of her reply is written, while the rest is still on its way.
- **Interruptions**: Talk over her and she stops within a fraction of a second, keeps what she got to say and answers you. Her own voice coming back through the speakers is cancelled out, and coughs and background noise don't stop her.
- **Long-term memory**: Every conversation is saved. She keeps a list of what you told her about yourself and a diary of your talks, and she knows the date and how long you were away. When a plan you told her about has passed, she asks how it went the next time you talk.
- **Aware of you**: She knows the weather outside and the holidays coming up, which app you have open, what's playing and how long you've been at the computer, and brings it up when it fits. Ask her to look and she sees your screen.
- **Does things when asked**: "Pause the music", "open Discord", "set a timer for ten minutes", "remind me to call mom at 6". Music, volume, brightness, apps, websites, searches, timers and reminders, see [What she can do](#what-she-can-do).
- **Make her your own**: Any model from [ollama.com](https://ollama.com/search), 27 voices, and a personality that's a few paragraphs of text.
- **Text mode**: Type to her when you can't talk, with or without her voice.
- **Tray icon and mute key**: On Windows she sits in the tray, where you can hide her window, mute the mic or have her start with Windows. `Ctrl+Alt+M` mutes the mic from any window.
- **On your desktop**: On Windows she stands on your taskbar, moves her mouth with her voice, shows her mood on her face, watches your cursor, likes being petted and gets annoyed when you poke her too much, see [On the desktop](#on-the-desktop).
- **Windows, Linux and macOS**: With or without a GPU. The installer sets up Python by itself.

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

1. **Moonshine** writes down what you say while you're still saying it.
2. When you go quiet, **Smart Turn**, a small model that listens to how you said it and not only to the silence, decides whether you're done. If it thinks you aren't, she gives you up to 2 more seconds.
3. Your words go to the model in **Ollama**, together with her personality, what she knows about you, her diary of earlier talks and the recent messages.
4. The reply comes back a word at a time. Each finished sentence goes straight to the voice, so she's already talking while the rest is being written.
5. The microphone stays on the whole time. Echo cancellation takes her own voice out of it, so speakers work as well as headphones, and **Silero VAD** stops her as soon as it hears you.

## 🖥️ System Requirements

| | Minimum | Recommended |
|---|---|---|
| **RAM** | 8 GB | 16 GB |
| **GPU** | Not needed | 6 GB of VRAM |
| **CPU** | 4 cores | 8 cores |
| **Free disk space** | 7 GB | 12 GB |

- **GPU**: Ollama uses it and drawing her on the desktop takes a tiny bit, the speech models always run on the CPU. Ollama works with Nvidia, AMD and Apple Silicon GPUs and falls back to the CPU without one. The default model takes about 5 GB of VRAM. With less VRAM, no GPU or only 8 GB of RAM, switch to a smaller model, see [Her brain](#her-brain).
- **CPU**: Speech recognition keeps about three cores busy while you talk and is close to idle in between. On a slow CPU she takes longer to notice you're done, `stt.model = "small-streaming"` helps there.
- **Disk**: The default model is 7 GB, Ollama itself about 3.5 GB on Windows and the rest of her under 1 GB. The 7 GB are for her with `llama3.2`.
- **OS**: Windows 10 or 11 on x64. Linux on x64 with glibc 2.34 or newer (Ubuntu 22.04 and up) or on ARM64 with glibc 2.31 or newer. macOS 15 or newer on Apple Silicon. Moonshine has no builds for Intel Macs or Windows on ARM.

## 🚀 Installation

### Before you start

1. **Git**: To download the project and to update it later, from [git-scm.com](https://git-scm.com/downloads). Without it you can [download the ZIP](https://github.com/vancoder1/AsukaAI/archive/refs/heads/main.zip) instead, only the updater doesn't work then.
2. **PortAudio** (Linux only): For the microphone and speakers.
    ```sh
    sudo apt install libportaudio2    # Debian, Ubuntu
    sudo dnf install portaudio        # Fedora
    sudo pacman -S portaudio          # Arch
    ```

You don't need Python or Ollama. The installer gets a Python by itself and doesn't change any you already have, and it installs [Ollama](https://ollama.com/download) if you don't have it. If Ollama isn't running when she starts, she starts it herself.

### Install

1. **Download the project**:
    ```sh
    git clone https://github.com/vancoder1/AsukaAI.git
    cd AsukaAI
    ```

2. **Run the installer**:
    - **Windows**: Double-click `install.bat`, or run `.\install.bat` in a terminal.
    - **Linux and macOS**: `./install.sh`

    It installs [uv](https://docs.astral.sh/uv/) if you don't have it. uv uses a Python 3.12 you already have or downloads its own into your user folder, and puts everything else into a `.venv` folder inside the project. Running it again is safe.

    It gets Ollama through winget on Windows and with Ollama's own script on Linux and macOS, which can ask for your password. If Ollama already runs, or `OLLAMA_HOST` points to another computer, that step is skipped.

    The first time it opens [her settings](#-configuration), leave them as they are if you're not sure.

    Then it downloads everything she needs, about 7.5 GB with the default model, with a progress bar for the big ones:
    - **Gemma 4** through Ollama, 7 GB
    - **Moonshine** speech recognition model, 270 MB
    - **Pocket TTS** voice and her moods, 190 MB
    - **Smart Turn**, 9 MB
    - **Silero VAD**, 2 MB

    If a download doesn't finish, the first start tries again. On Windows it then adds Asuka to the Start menu, and at the end it asks whether to start her right away. After that she starts in a few seconds and works offline.

## 📖 Usage

### Starting

- **Windows**: Double-click `start.bat`, or run `.\start.bat`.
- **Linux and macOS**: `./start.sh`
- **Any system**: `uv run asuka` from the project folder.

Wait for `Listening, just start talking` and say something.

```text
Asuka  Gemma4-E4B-Uncensored-A8F4-128K · session asuka_session
✓ Voice detection
✓ Smart Turn
✓ Speech recognition, medium-streaming
✓ Voice, jane  1.3s
✓ Gemma4-E4B-Uncensored-A8F4-128K  8.7s
Listening, just start talking. Ctrl+Alt+M mutes the mic, Ctrl+C to quit

You: Hey Asuka, what are you up to tonight?
Asuka: Just chilling in here, waiting for something fun. You?
● listening  ▁▂▃
```

The last line shows what she's doing right now:

- **● listening** with a level meter. If the meter doesn't move when you talk, she's listening to the wrong microphone, see [Microphone and speakers](#microphone-and-speakers).
- **● hearing you** with your words as she writes them down.
- **● go on…** when it sounds like you aren't done yet. She waits up to `stt.max_pause` seconds for more.
- **thinking…** until her first word, then **● speaking**.
- **remembering…** while she sorts her memory in a quiet moment, and **catching up on memory…** when it's so full that she has to do that before she can answer.
- **● mic muted** while the mic is muted.

### Talking to her

- Talk normally. She answers when you're done, and waits if you stop in the middle of a sentence.
- To interrupt, just talk. She stops right away, remembers how far she got, and answers what you said. The reply she didn't finish ends with `(interrupted)`.
- For the first few seconds she talks after starting up she's still learning how your room sounds, so it takes about half a second of talking to stop her.
- Everything you say while she's busy gets one answer, not one each.
- `Ctrl+Alt+M` mutes the mic from any window and stops her if she's talking. Press it again to unmute. Windows only for now.
- Press `Ctrl+C` or pick **Quit** in the tray to quit, that also unloads the model from Ollama right away. Closing the window works too, then Ollama lets go of the model by itself within 10 minutes.

### Tray icon

On Windows her icon shows up in the tray while she runs, except in text mode. Its dot is green while she listens and hears you and yellow while the mic is muted, and hovering over it says what she's doing. Click it to hide or show her window, right-click it for:

- **Mute microphone**, the same as `Ctrl+Alt+M`
- **Settings**, opens [her settings](#-configuration)
- **Open config file**, opens your `config/config.toml` in Notepad
- **Start with Windows**, she starts hidden in the tray when you log in and tells you when she's listening. Her settings have it too
- **Quit**

Her window only fully hides when she was started from the Start menu or with Windows. Started from Windows Terminal it gets minimized instead.

### On the desktop

<div align="center">
<img src="assets/readme/desktop.webp" alt="Asuka on the desktop hearing you, thinking, being petted, yawning, sleeping and with the mic muted" width="720">
</div>

On Windows she stands on the taskbar while she runs, except with `--mute` and `--check`. She perks up and nods along when you talk, looks away while she thinks, and gets sleepy and dozes off when you've been gone for five minutes. In between she does her own thing: she looks around, stretches, hums, yawns more late at night, glances at the window you switch to and sways when music is playing.

- Drag her to move her, she drops back onto the taskbar and stays there the next time too.
- Click her to poke her. Her hair, her face and her hoodie get different reactions, and too many pokes annoy her.
- Move the cursor back and forth over her head to pet her, that also makes up for the pokes.
- Shake her while you drag her and she gets dizzy.
- Right-click her to mute the mic, the same as `Ctrl+Alt+M`.

She hides while a game or a video is fullscreen. Clicks next to her go to the window behind. She needs a graphics driver with OpenGL 3.3, which some virtual machines and remote desktops don't have. `pet.show = false` turns her off and `pet.size` makes her bigger or smaller.

### Text mode

- **Windows**: `.\start.bat --text`
- **Linux and macOS**: `./start.sh --text`

Type a message and press Enter, type `exit` to quit. She still talks out loud unless you add `--mute`. `/memory` shows what she remembers about you.

### Command-line options

| Option | What it does |
|---|---|
| `--text` | Type to her instead of talking, the microphone isn't used |
| `--mute` | Only print her replies, don't say them out loud |
| `--session NAME` | Use a separate memory, kept in `data/chats/NAME.json` |
| `--devices` | List the microphones and speakers and exit |
| `--setup` | Open her settings, like her microphone, voice, model and what she remembers, then exit. With `--text` it asks in the terminal instead |
| `--check` | She says back what she heard instead of answering, to check the mic and speakers. Ollama and her memory aren't used |
| `--download` | Download everything she needs and exit, the installer runs this |
| `--hidden` | Start with the window hidden in the tray, Windows only |
| `--verbose` | Show the full log in the window, not only warnings and errors |

They work the same with `start.bat`, `start.sh` and `uv run asuka`, and can be combined. `--text --mute --session test` is a quick chat that won't end up in her real memory.

## 🔧 Configuration

<div align="center">
<img src="assets/readme/settings_her.png" alt="Her settings: voice, speakers, model and her size" width="49%">
<img src="assets/readme/settings_listening.png" alt="Listening settings: microphone, speech recognition, mute key and how long she waits" width="49%">
<img src="assets/readme/settings_memory.png" alt="Memory settings: what she always remembers, forget everything and delete the logs" width="49%">
<img src="assets/readme/settings_privacy.png" alt="Privacy settings: keep her offline, your city and what she sees" width="49%">
</div>

The settings most people change have a window. On Windows pick **Settings** in the tray or double-click `settings.bat`, on Linux and macOS run `./settings.sh`. She uses what you pick from her next start. Without a screen, like over SSH, or without `tkinter` on Linux, it asks for the main ones in the terminal.

The rest is in `config/default.toml`. Don't edit that file: if an update changes it as well, the update stops. Create `config/config.toml` instead and put only what you want to change in it, under the same section:

```toml
[tts]
voice = "alba"

[llama]
model = "llama3.2"
```

Everything you leave out keeps its default, and updates never touch this file. A misspelled setting shows a warning on start, so a typo doesn't get ignored without you knowing. Changes apply the next time she starts.

| Setting | Default | What it does |
|---|---|---|
| `stt.language` | `"en"` | The language you speak. The default `stt.model` only knows English: Spanish `"es"`, German `"de"` and Japanese `"ja"` need `small-streaming` or `tiny-streaming`, Arabic `"ar"`, Vietnamese `"vi"`, Chinese `"zh"` and Tagalog `"tl"` need `tiny-streaming`. Her voices and the default personality are English only |
| `stt.microphone` | `""` | The microphone, a name or part of one as `--devices` lists it, or its number without quotes. Empty is the system default |
| `stt.model` | `"medium-streaming"` | Speech recognition model: `medium-streaming`, `small-streaming` or `tiny-streaming`. Smaller ones are faster and make more mistakes |
| `stt.keyterms` | `["Asuka"]` | Names and words it keeps getting wrong, spelled the way you want to see them. Your own list replaces this one, so keep `"Asuka"` in it |
| `stt.vad_threshold` | `0.5` | How sure it has to be that someone is talking, from 0 to 1 |
| `stt.vad_window` | `0.5` | Seconds of audio it looks at to end a line, shorter cuts your sentences at short pauses |
| `stt.max_pause` | `2.0` | Seconds she waits when you stop in the middle of a sentence |
| `stt.interrupt_after` | `0.1` | Seconds of your voice it takes to stop her while she talks |
| `stt.mute_hotkey` | `"ctrl+alt+m"` | Mutes and unmutes the mic from any window, like `"ctrl+shift+m"` or `"f9"`. Empty for none. Windows only for now |
| `tts.voice` | `"jane"` | Her voice, see [Her voice](#her-voice) |
| `tts.speakers` | `""` | The speakers or headphones, a name or part of one as `--devices` lists it, or its number without quotes. Empty is the system default |
| `llama.model` | `"MobiusDevelopment/Gemma4-E4B-Uncensored-A8F4-128K"` | Any model from [ollama.com](https://ollama.com/search) |
| `llama.system_prompt` | | Her personality |
| `llama.about_you` | `""` | A line or two about you that she never forgets, like your name |
| `llama.history_dir` | `"data/chats"` | Folder her memory is kept in |
| `llama.session_id` | `"asuka_session"` | Name of the memory file in that folder |
| `llama.max_token_limit` | `4096` | How long the recent messages get before the oldest are moved into her memory |
| `llama.facts_token_limit` | `1000` | Room for what she knows about you, past it she lets go of the facts that matter least |
| `llama.diary_token_limit` | `800` | Room for her diary, past it older days get rolled up into weeks and months |
| `llama.context_length` | `8192` | How much text the model sees at once, all of the above and her reply have to fit |
| `senses.city` | `""` | Your city for the weather and holidays, like `"Springfield, Illinois"`. Empty guesses it, `"none"` for no weather, see [Her senses](#her-senses) |
| `senses.desktop` | `true` | Lets her see the app in front, what's playing, how long you've been at the computer, the battery and your screen when you ask |
| `network.offline` | `false` | Keeps her off the internet, see [Offline and privacy](#offline-and-privacy) |
| `pet.show` | `true` | Shows her on the desktop, Windows only for now, see [On the desktop](#on-the-desktop) |
| `pet.size` | `380` | How tall she is in pixels, before the scaling in the Windows display settings |

### Microphone and speakers

She uses the system's default devices. The quickest way to pick others is in [her settings](#-configuration), which saves them to `config/config.toml` and leaves the rest of that file alone. To do it by hand instead, list the devices first:

- **Windows**: `.\start.bat --devices`
- **Linux and macOS**: `./start.sh --devices`

Then put a name, or part of one, into your `config/config.toml`:

```toml
[stt]
microphone = "Headset Microphone"

[tts]
speakers = "Headphones"
```

The number in the `#` column works too, without quotes: `microphone = 1`. It can change when you plug devices in or out, a name doesn't.

If the name fits more than one device, or none, she says so on start and lists the ones there are.

### Her voice

She talks with [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) from Kyutai, a small voice model that runs on the CPU and starts talking less than a fifth of a second after a sentence is written. It reads numbers, times, prices and names the way they're meant, and sounds a bit different every time, like a person does.

The default is `jane`. Other female voices to try: `alba`, `anna`, `azelma`, `caro_davy`, `cosette`, `eponine`, `eve`, `fantine`, `mary` and `vera`. The rest are `bill_boerst`, `charles`, `daan`, `estelle`, `george`, `giovanni`, `javert`, `jean`, `juergen`, `lola`, `marius`, `michael`, `paul`, `peter_yearsley`, `rafael` and `stuart_bell`.

A voice is downloaded the first time you use it, about 7 MB each, 65 MB for `jane` with her moods. If you get the name wrong, the error lists every voice there is.

<div align="center">
<img src="assets/readme/moods.webp" alt="Her moods on the desktop: calm, happy, teasing, soft, annoyed and flustered" width="720">
</div>

`jane` also has moods: happy, teasing, soft, annoyed and flustered. You hear them in her voice, and on Windows you see them on her face. She picks one with a tag like `[teasing]` at the start of a sentence, you never see the tags. Every reply starts calm. The other voices always sound calm. If you rewrote her personality in `config/config.toml`, copy the paragraph about tags from `config/default.toml` into it, without it she has no moods.

### Her brain

Any model from [ollama.com](https://ollama.com/search) works. A missing one is pulled on start. The default is [an uncensored Gemma 4 E4B](https://ollama.com/MobiusDevelopment/Gemma4-E4B-Uncensored-A8F4-128K), so she shies away from less. MobiusDevelopment made it, not Google. `gemma4:e4b` is the original, it writes her replies about 1.7 times as fast and needs the same VRAM. `llama3.2` starts answering quicker and needs about 3 GB of VRAM instead of 5, but sounds flatter. `llama3.2:1b` is smaller still, for slow machines or no GPU. Bigger models are smarter but slower and need more VRAM. Models that think before answering, like Qwen, work too, she skips the thinking to answer quicker. Her memory works best with the default model, with `llama3.2` she still keeps the diary of your talks but hardly any facts about you.

### Her personality

Her personality is `llama.system_prompt` in `config/default.toml`. To change it, copy it into your `config/config.toml` under `[llama]` and rewrite it there:

```toml
[llama]
system_prompt = """\
You are Asuka, a grumpy AI who lives in the user's computer. \
You answer in one or two short sentences."""
```

A `\` at the end of a line joins it with the next one. Keep the replies short, she reads every word of them out loud. The second to last paragraph of the default prompt tells her she's heard through a voice, so no lists or stars, and that a word can get misheard. It's worth keeping in your own. The default prompt also tells her to keep sex and drugs away from anyone who says they're under 18. That rule is only in the prompt, so copy it too if kids could talk to her.

For a tamer Asuka, leave out everything after "change the subject" in the paragraph about being under 18, and the two places that tell her to swear.

A new personality shows fully in a new `--session`. In an old one her recent replies are still in the old voice, and they pull her back to it until they move into her memory.

### Her senses

Before each of your messages she gets a short note of what changed around you since the last one, and only brings it up when it fits:

- **Weather**: She checks the weather every half hour. Without `senses.city` she guesses where you are from your internet address when she starts, and shows the guess in her window. It's usually the right city, but not behind a VPN. To set it yourself, open her settings or write your city in `senses.city`, with the state or country after a comma when there's more than one city with that name. `"none"` turns the weather and holidays off.
- **Holidays**: The next holiday where that city is, from two weeks before it, days like Halloween too where the country has them.
- **The app in front**: Its name and window title, and for how long once it passes an hour. On Windows she also knows when it's a Steam game. Her own window doesn't count.
- **What's playing**: The song or video and who it's by.
- **Breaks**: How long you've been at the computer without a break, once it's over two hours. Ten minutes without touching the keyboard or mouse or talking to her counts as a break, and so does the computer sleeping that long. She's told once you've had one.
- **Battery**: When the laptop runs on battery, and when that gets low.
- **Your screen**: When you ask her to look, like "look at this", "check this out" or "what's on my screen", she gets a picture of your main screen with that message. It needs a model that can see pictures, like the default one, with others she says she can't see it. The picture isn't kept, only that she saw it. In text mode her own window is in the picture too, so move it aside first.

How much she can see depends on the system:

- **Windows**: Everything.
- **macOS**: The app in front without its window title. For the screen, macOS asks you once to give your terminal Screen Recording. For the music she asks Spotify and Music, macOS asks you once to allow that.
- **Linux**: The app in front needs X11 and `xprop`, Wayland doesn't let apps see other windows. The breaks need `xprintidle` or GNOME, the music needs `playerctl`. The screen works on X11 only. Without them she just doesn't know those.

`senses.desktop = false` turns off everything but the weather and holidays.

### Offline and privacy

Your voice, her memory and the logs never leave your computer. What you say, what she remembers and what she notices go to Ollama, which runs here too, unless you point `OLLAMA_HOST` at another computer or pick a `-cloud` model.

While she's online, this is all she connects to:

- **Open-Meteo**: [open-meteo.com](https://open-meteo.com) for the weather, every half hour, and the forecast when you ask. It gets your location rounded to about 10 km, the name of your city once when you set it, and any other city you ask about.
- **ipwho.is**: [ipwho.is](https://ipwho.is) to guess your city from your internet address, on every start. Set your city and she never asks it.
- **Wikipedia and Google News**: To look something up when you ask her to. They get only the question, put together from what you two just said.
- **YouTube**: To find a video when you ask her to play something. Websites and searches open in your own browser, a name that's neither an app nor an address goes through DuckDuckGo there.
- **Hugging Face, GitHub, Moonshine and Ollama**: To download models, once.

There's no account and no tracking in her. ONNX Runtime, which runs her voice and the speech recognition, can report to Microsoft on Windows, she turns that off.

To keep her fully offline, tick it in [her settings](#-configuration) or put this in your `config/config.toml`:

```toml
[network]
offline = true
```

Then every connection from her Python code and the libraries in it gets refused, except to Ollama. Talking, her memory, the desktop, timers, your music, apps and the screen all work the same. She loses the weather, YouTube, websites, web searches and looking things up, and says so when you ask. Holidays still work if she found your city before or you set it in her settings, which looks it up once when you save. Models have to be downloaded first, the installer does that, or `--download` later. `-cloud` models don't work.

Ollama is a program of its own and looks for updates by itself. To turn off its cloud too, set the environment variable `OLLAMA_NO_CLOUD=1` and restart it.

### What she can do

Ask her the way you'd ask a friend sitting at your computer, and she does it and answers in her own words. You can ask for a few things at once, like "close Chrome, open Minecraft and set a timer for an hour". Right after it, "a bit more", "Spotify too" or "actually make it 50" work as well. When something she can do would help, she asks first, like "want me to dim the screen?", and does it once you say yes:

- **Music and videos**: "Pause", "skip this song", "go back", "play it again". "Play Blinding Lights" puts on the first YouTube video for it.
- **Volume and brightness**: "Turn it up", "volume to 30", "mute", "make the screen darker". Brightness works on laptop screens.
- **Apps, games and websites**: "Open Spotify", "start Elden Ring", "open my downloads", "go to reddit", "close Chrome". Closing is the same as clicking the X, so an app with unsaved work still asks.
- **Windows**: "Put Chrome on the left and Discord on the right", "switch to Spotify", "minimize this", "make it full screen". Windows only for now.
- **Looking things up**: "Who won the Super Bowl?", "when does the new Zelda come out?", "look up how tall Everest is", "any news about Nintendo?". She reads the English Wikipedia and the US headlines on Google News and tells you the answer. When it isn't in there she says so.
- **The forecast**: "Will it rain tomorrow?", "how's the weather in Tokyo this weekend?", up to a week ahead.
- **Searching**: "Google how to boil an egg", "search YouTube for lofi". These open in your browser.
- **Timers and reminders**: "Set a timer for 10 minutes for the pizza", "remind me to stretch in an hour", "wake me up at 7", "how long is left?", "cancel the timer". When one goes off she tells you, in text mode it shows in her window and she brings it up in her next reply. They're kept when you close her, and one that was due in the meantime she tells you on her next start.
- **Routines**: "When I say movie mode, pause the music, dim the screen and set the volume to 30". From then on "movie mode" does all of it. "What routines do I have?" lists them and "forget movie mode" deletes one.
- **The computer**: "Take a screenshot" (saved in Pictures, Screenshots), "show the desktop", "lock my computer", "put the PC to sleep". Locking and sleeping wait until she's done talking.

Only messages with words like these are checked for a command, with a quick extra question to the model, so normal talk isn't any slower. She can't shut down or restart the computer, a misheard word would cost too much.

How much she can do depends on the system:

- **Windows**: Everything.
- **macOS**: Brightness and moving windows aren't there. The music works with Spotify and Music, the first time macOS asks you to allow it. Showing the desktop presses F11, so your terminal needs Accessibility for it.
- **Linux**: The music needs `playerctl`, the volume `pactl`, the brightness `brightnessctl`, closing apps and showing the desktop `wmctrl` on X11. Moving windows isn't there.

## 🧠 Memory

- Her memory is in `data/chats/asuka_session.json` and gets saved after every reply. Your timers, reminders and routines are next to it in `asuka_session.actions.json`.
- It holds what she knows about you, a diary of your earlier talks and the recent messages with the time they were said. Once the recent messages pass `llama.max_token_limit`, she moves the oldest into the facts and the diary while you're quiet. Talking stops her, and she picks it up the next time you're quiet.
- In text mode, `/memory` shows what she knows about you and her diary.
- `--session NAME` gives her a separate memory, handy for testing or for a second character.
- To make her forget everything, use **Forget everything** in [her settings](#-configuration). It deletes her timers, reminders, routines and the old copies too, and while she runs it waits for her next start. Memories from `--session` stay. To keep a copy, rename the file instead. `data/place.json` has the city she found for the weather and `data/pet.json` where she stands on the desktop.
- Memory from an older version is converted on the first start, and the original stays next to it as a `.bak` file, or `.bak2` and so on when there is one already. The old summary turns into facts the first time you go quiet.
- `logs/` has a log for each day you start her, with everything you said to her and what she noticed. `ollama.log` is Ollama's own, from when she had to run `ollama serve` herself. Delete them whenever you like, her settings have a button for it.
- Your voice, her memory and the logs stay on your computer, see [Offline and privacy](#offline-and-privacy).

## 🩺 Troubleshooting

- **`Failed to connect to Ollama`**: She starts Ollama herself when it's installed on this computer. If that fails too, start the Ollama app, or `ollama serve` on Linux, then start Asuka again. When Linux runs Ollama as a service, she leaves it to you: `sudo systemctl start ollama`. If Ollama runs on another computer or port, set the `OLLAMA_HOST` environment variable to its address, she won't try to start that one.
- **`Asuka is already running with session ...`**: Another window has her open on the same memory, and two of them would save over each other. Close that one first, or give this one its own `--session`.
- **`Failed to open the microphone`**: No microphone was found or access to it is blocked. On Windows, allow desktop apps under *Settings > Privacy & security > Microphone*. On macOS, allow your terminal app under *System Settings > Privacy & Security > Microphone*. `--text` works without one.
- **`Failed to open audio output`**: No speakers or headphones were found, or they're turned off. `--devices` lists the ones there are.
- **`Failed to load`** and the name of the language model: Usually it's too big for your RAM or VRAM. Pick a smaller one, see [Her brain](#her-brain).
- **`Failed to set the hotkey`**: Usually another program already uses `Ctrl+Alt+M`. She runs without a mute key then, pick another one in [her settings](#-configuration).
- **`Failed to read stt.mute_hotkey`**: With a keyboard layout without Latin letters on, like Ukrainian or Russian, she can't find the M and doesn't start. Switch to English before you start her, or use a key like `stt.mute_hotkey = "f9"`.
- **She doesn't hear you**: Watch the meter after `● listening` while you talk. If it stays flat, she's on the wrong microphone, see [Microphone and speakers](#microphone-and-speakers). `--check` has her say back what she heard, so you can tell the mic, the speech recognition and the speakers apart from her brain.
- **She stops talking by herself**: Something other than you sounds like a voice to her, like the TV. Raise `stt.interrupt_after` to 0.3. If it happens with nothing else playing, turn the speakers down a bit or use headphones.
- **She cuts you off**: Raise `stt.max_pause`. If she waits too long after you've finished, lower it.
- **She reacts to noise or the TV**: Raise `stt.vad_threshold` to 0.6 or 0.7.
- **Replies are slow**: A game or anything else using the GPU at the same time slows her down a lot. Otherwise try `llama.model = "gemma4:e4b"`, `"llama3.2"`, or `"llama3.2:1b"` on a slow machine, and `stt.model = "small-streaming"`. While she's running, `ollama ps` shows whether the model is on the GPU or the CPU.
- **PortAudio not found** (Linux): The installer warns about it, and starting stops with `PortAudio library not found`. Install PortAudio, see [Before you start](#before-you-start). Text mode with `--mute` works without it.
- **`[ERROR] Update failed`**: You're offline, or one of the project's own files was changed. `git status` shows which. Move your changes into `config/config.toml`, undo them with `git checkout -- <file>`, then update again.
- **Something else**: Most errors that stop her end with `Full log:` and the path of today's log file, which has everything that happened. Starting with `--verbose` shows the same in the window. If you open an issue with it, check it for anything private first.

## 🔄 Updating

- **Windows**: Double-click `update.bat`, or run `.\update.bat`.
- **Linux and macOS**: `./update.sh`

It pulls the latest version with git and updates the dependencies. Your `config/config.toml`, her memory and the logs stay as they are. Updating only works in a folder made with `git clone`. If you got the project as a ZIP, get it again with `git clone` once and updates work from then on.

She swears now, and with adults no topic is off limits. To tone it down, see [Her personality](#her-personality).

Her voice moved from Kokoro to Pocket TTS. If your `config/config.toml` sets `tts.voice` to a Kokoro or Piper voice, she says so on start and lists the new ones. `tts.language` and `tts.speed` are gone, she warns about them until you take them out.

The default model is an uncensored Gemma 4 now. If you didn't pick one yourself, she downloads it on her next start, 7 GB. To stay with the old one, set `llama.model = "gemma4:e4b"` first. If you don't, `ollama rm gemma4:e4b` frees its 6.6 GB. If you keep her offline, run her once with `--download` after updating.

<details>
<summary><b>Coming from the old version</b> (conda and <code>config.json</code>)</summary>

1. If you changed `config.json`, write your changes down and undo them, otherwise the update stops: `git checkout config.json`, or `git checkout config/config.json` if yours is in the `config` folder.
2. Update as usual. On the oldest versions the script is called `update_windows.bat`.
3. Run the installer once to get uv.
4. Put your changes into `config/config.toml`, see [Configuration](#-configuration).
5. The conda environment isn't used anymore, remove it with `conda env remove -n asuka`.
6. If you have a `models/v2.0.2` folder, that's the old XTTS voice. Delete it to free about 1.8 GB.

Your chat history is converted on the first start, and the original stays next to it as a `.bak` file.

</details>

## 🗑️ Uninstalling

- On Windows, untick **Start with Windows** in her tray menu first if you ticked it, and remove her from the Start menu.
- Delete the `AsukaAI` folder. That takes her memory, the logs, her voice and the Smart Turn model with it.
- The speech recognition models are in Moonshine's cache: `%LOCALAPPDATA%\moonshine_voice` on Windows, `~/.cache/moonshine_voice` on Linux, `~/Library/Caches/moonshine_voice` on macOS.
- Remove the language model with `ollama rm MobiusDevelopment/Gemma4-E4B-Uncensored-A8F4-128K`. If nothing else uses Ollama, uninstall it too: in the Windows settings under installed apps, by deleting the app on macOS, or with [these steps](https://docs.ollama.com/linux#uninstall) on Linux.
- If uv downloaded a Python for her and nothing else uses it, remove it with `uv python uninstall 3.12`.
- uv can be removed with [these steps](https://docs.astral.sh/uv/getting-started/installation/#uninstallation).

## 🤝 Contributing

Bug reports, ideas and pull requests are welcome. Open an issue, ask in [Discussions](https://github.com/vancoder1/AsukaAI/discussions), or send a pull request against `main`. [CONTRIBUTING.md](CONTRIBUTING.md) has how to set it up for working on it.

- **Logs**: The window only shows warnings and errors. `logs/` has everything, a new file for each day you start her, with the file and line each message came from. `--verbose` shows the full log in the window too, between the chat lines.
- **Timings**: Every reply logs how long it took after you stopped talking, split into the turn detection, the model's first token and her voice.
- **Testing**: `--session test` keeps a test chat out of her real memory, and `--text --mute` doesn't need a microphone or speakers.

If you like her, a ⭐ on the repo helps other people find her.

## 📜 License

AsukaAI is licensed under the [Apache License 2.0](LICENSE). The models it downloads come with their own licenses.

## 🙏 Acknowledgements

- [Moonshine Voice](https://github.com/moonshine-ai/moonshine) for speech recognition
- [Smart Turn](https://github.com/pipecat-ai/smart-turn) for knowing when you're done talking
- [Ollama](https://github.com/ollama/ollama) and [Gemma 4](https://ai.google.dev/gemma) for the thinking, in [MobiusDevelopment's uncensored version](https://ollama.com/MobiusDevelopment/Gemma4-E4B-Uncensored-A8F4-128K)
- [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) by Kyutai for her voice (CC BY 4.0), run the way [KevinAHM's ONNX version](https://huggingface.co/KevinAHM/pocket-tts-onnx) does it (Apache 2.0)
- The [VCTK corpus](https://datashare.ed.ac.uk/handle/10283/3443) from the University of Edinburgh, where the `jane` voice comes from (CC BY 4.0)
- [Chatterbox](https://github.com/resemble-ai/chatterbox) by Resemble AI, which read jane's lines in each mood once to make her moods (MIT)
- [Unmerge](https://unmerge-team.itch.io/live2d-vtuber-23-layer-psd-sample) for the drawing of her on the desktop (CC0)
- [uv](https://github.com/astral-sh/uv) for the install

## 📬 Contact

For questions or feedback, ask in [Discussions](https://github.com/vancoder1/AsukaAI/discussions), open an issue or write to `ivanzaporozhets25@gmail.com`.
