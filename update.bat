@echo off
setlocal enabledelayedexpansion
if not defined in_subprocess (cmd /k set in_subprocess=y ^& %0 %*) & exit

:: Set UTF-8 code page
chcp 65001 >nul

:: Update Header
echo ┌─────────────────────────────────┐
echo │          Asuka Updater          │
echo └─────────────────────────────────┘

:: Git Validation
where git >nul 2>nul || (
    echo [ERROR] Git not found
    echo Install from: https://git-scm.com/
    goto end
)

:: Verify Conda installation
where conda >nul 2>nul || (
    echo [ERROR] Conda not found - run install.bat first
    goto end
)

:: Environment Activation
set "ENV_NAME=asuka"
set "PYTHON_VERSION=3.12.16"
call conda activate %ENV_NAME% || (
    echo [ERROR] Failed to activate environment
    echo [HELP] Run install.bat to setup
    goto end
)

:: Repository Checks
cd /d "%~dp0" || (
    echo [ERROR] Failed to locate project directory
    goto end
)

:: Update Process
echo Checking for updates...
git fetch origin
for /f "tokens=*" %%b in ('git rev-parse --abbrev-ref HEAD') do set BRANCH=%%b

git status -uno | find "up to date" >nul
if %errorlevel% neq 0 (
    echo Pulling latest changes from %BRANCH%...
    git pull origin %BRANCH% || (
        echo [ERROR] Update failed
        goto end
    )

    REM Dependency Update
    if exist requirements.txt (
        echo Updating dependencies...
        pip install -r requirements.txt --upgrade
    )

    REM Environment Check
    conda list python | find "%PYTHON_VERSION%" >nul || (
        echo [WARNING] Python version changed
        echo Run install.bat to update environment
    )
) else (
    echo Already up to date
)

:end
call conda deactivate
pause
