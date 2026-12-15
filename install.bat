@echo off
setlocal
if not defined in_subprocess (cmd /k set in_subprocess=y ^& %0 %*) & exit

:: Set UTF-8 code page
chcp 65001 >nul

:: Install Header
echo ┌───────────────────────────────────┐
echo │          Asuka Installer          │
echo └───────────────────────────────────┘

:: Verify working directory
cd /d "%~dp0" || (
    echo [ERROR] Failed to locate project directory
    goto end
)

:: uv may already be installed but not on PATH in this window yet
where uv >nul 2>nul || set "PATH=%USERPROFILE%\.local\bin;%PATH%"

:: Install uv, it gets the right Python by itself
where uv >nul 2>nul || (
    echo Installing uv...
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex" || (
        echo [ERROR] uv installation failed
        echo [HELP] Install it by hand from https://docs.astral.sh/uv/
        goto end
    )
)
where uv >nul 2>nul || (
    echo [ERROR] uv not found after installing it
    echo [HELP] Open a new window and run install.bat again
    goto end
)

:: Install Python and dependencies
echo Installing dependencies...
uv sync --locked || (
    echo [ERROR] Dependency installation failed
    goto end
)

:: Check the dependencies load
echo Verifying installation...
uv run --locked python -c "import moonshine_voice, onnxruntime, ollama; print('Moonshine, ONNX Runtime and Ollama verified')" || (
    echo [ERROR] Dependency check failed
    goto end
)

:: Ollama may already be installed but not on PATH in this window yet
where ollama >nul 2>nul || set "PATH=%LOCALAPPDATA%\Programs\Ollama;%PATH%"

:: Install Ollama, unless OLLAMA_HOST says it runs somewhere else
:: Not with its own PowerShell line, Defender takes that for a trojan
if not defined OLLAMA_HOST (
    where ollama >nul 2>nul || (
        echo Installing Ollama, it's a big download...
        winget install --id Ollama.Ollama -e --silent --accept-source-agreements --accept-package-agreements || (
            echo [WARNING] Ollama installation failed - Asuka needs it to talk
            echo [HELP] Install it by hand from https://ollama.com/download
        )
    )
)

:: Before the downloads, so the model and voice picked here are the ones downloaded
if not exist "config\config.toml" (
    echo Opening her settings, save or close them to go on...
    uv run --locked asuka --setup || (
        echo [WARNING] Nothing picked, she starts with the defaults
    )
)

:: Download the models so the first start doesn't have to
echo Downloading models...
uv run --locked asuka --download || (
    echo [WARNING] Some downloads didn't finish, the first start will try again
)

:: They open the old console window, Windows Terminal can't hide in the tray
echo Adding Asuka to the Start menu...
uv run --locked python -c "from asuka import tray; tray.add_to_start_menu()" || (
    echo [WARNING] Failed to add Asuka to the Start menu, start.bat still works
)

echo Installation complete! Run start.bat to launch
echo To change her microphone, speakers, voice or model later, run start.bat --setup

:: Nothing gets typed when a script runs this, so it goes on to the pause
set "START="
set /p START=Start Asuka now? [Y/N] 
if /i "%START%"=="yes" set "START=y"
if /i "%START%"=="y" "%~dp0start.bat"

:end
pause
