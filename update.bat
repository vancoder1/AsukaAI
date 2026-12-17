@echo off
setlocal
if not defined in_subprocess (cmd /k set in_subprocess=y ^& %0 %*) & exit

:: Set UTF-8 code page
chcp 65001 >nul

:: Update Header
echo ┌─────────────────────────────────┐
echo │          Asuka Updater          │
echo └─────────────────────────────────┘

:: Repository Checks
cd /d "%~dp0" || (
    echo [ERROR] Failed to locate project directory
    goto end
)

:: uv may already be installed but not on PATH in this window yet
where uv >nul 2>nul || set "PATH=%USERPROFILE%\.local\bin;%PATH%"
where uv >nul 2>nul || (
    echo [ERROR] uv not found - run install.bat first
    goto end
)

:: A downloaded ZIP has no git history to pull into, it gets the new files as a download too
if not exist ".git" goto download

:: Git Validation
where git >nul 2>nul || (
    echo [ERROR] Git not found
    echo Install from: https://git-scm.com/
    goto end
)

for /f "tokens=*" %%b in ('git rev-parse --abbrev-ref HEAD') do set "BRANCH=%%b"

:: git pull can replace this file while it runs, so the rest is one block that cmd reads in full first
(
    echo Pulling latest changes from %BRANCH%...
    git pull --ff-only origin %BRANCH% || (
        echo [ERROR] Update failed
        echo [HELP] Check that you're online
        echo [HELP] If you changed the project's own files, undo that, your settings go in config/config.toml
        goto end
    )
    echo Updating dependencies...
    uv sync --locked || (
        echo [ERROR] Dependency update failed
        echo [HELP] Close Asuka if she's running, then run this again
        goto end
    )
    echo Update complete!
    goto end
)

:download
:: The tar from Windows, the one that comes with Git takes C: for another computer
set "TAR=%SystemRoot%\System32\tar.exe"
set "ARCHIVE=%TEMP%\AsukaAI-update.tar.gz"
echo Downloading the latest version...
curl -fL -o "%ARCHIVE%" https://github.com/vancoder1/AsukaAI/archive/refs/heads/main.tar.gz || (
    echo [ERROR] Update failed
    echo [HELP] Check that you're online
    goto end
)

:: This file gets replaced too, so the rest is one block again
:: tar reads the archive through <, it can't open a path with Cyrillic letters
(
    "%TAR%" -xf - --strip-components=1 < "%ARCHIVE%" || (
        echo [ERROR] Update failed
        echo [HELP] Close Asuka if she's running, then run this again
        goto end
    )
    del "%ARCHIVE%"
    echo Updating dependencies...
    uv sync --locked || (
        echo [ERROR] Dependency update failed
        echo [HELP] Close Asuka if she's running, then run this again
        goto end
    )
    echo Update complete!
    goto end
)

:end
pause
