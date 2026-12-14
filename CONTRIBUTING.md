# Contributing

Thanks for wanting to help with Asuka. Bug reports and ideas go in [issues](https://github.com/vancoder1/AsukaAI/issues), questions in [Discussions](https://github.com/vancoder1/AsukaAI/discussions).

## Setting it up

1. Install her like the [README](README.md#-installation) says. That gives you a `.venv` with everything in it.
2. Talk to her in text mode, without a mic and without touching your real chat history:
    ```sh
    uv run asuka --text --mute --session test
    ```
3. `--verbose` shows the full log in the window, and `logs/` has a file a day with everything.

## Pull requests

- Branch off `main` and send the pull request against `main`, one topic per pull request.
- Commit messages are one short line starting with a verb, like `Add device selection to TTS` or `Fix CUDA check in install.bat`.
- Follow the code around what you change. A new setting goes into its section of `config/default.toml` and is read once at the top of the module.
- Comments only where the reason isn't clear from the code, one short line.
- A new dependency goes into `pyproject.toml`, then run `uv lock` and commit `uv.lock` with it.
- Say in the pull request what you tried it on: your OS, and voice or text mode.
