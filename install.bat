@echo off
setlocal enabledelayedexpansion
if not defined in_subprocess (cmd /k set in_subprocess=y ^& %0 %*) & exit

:: Set UTF-8 code page
chcp 65001 >nul

:: Install Header
echo ┌───────────────────────────────────┐
echo │          Asuka Installer          │
echo └───────────────────────────────────┘

:: Verify Conda installation
where conda >nul 2>nul || (
    echo [ERROR] Conda not found in PATH
    echo [HELP] Download Miniforge from:
    echo https://conda-forge.org/download/
    goto end
)

:: Environment Setup
set "ENV_NAME=asuka"
set "PYTHON_VERSION=3.12.16"

:: Remove existing environment to ensure clean install
call conda deactivate 2>nul
call conda env remove -n %ENV_NAME% -y

:: Create environment
echo Creating environment with Python %PYTHON_VERSION%
call conda create -n %ENV_NAME% python=%PYTHON_VERSION% -y || (
    echo [ERROR] Environment creation failed
    goto end
)

:: Activate environment and install dependencies
call conda activate %ENV_NAME% || (
    echo [ERROR] Failed to activate environment
    goto end
)

:: Install base requirements
if exist "%~dp0requirements.txt" (
    echo Installing core dependencies...
    pip install -r "%~dp0requirements.txt" || (
        echo [ERROR] Core dependency installation failed
        goto end
    )
) else (
    echo [ERROR] requirements.txt not found
    goto end
)

:: Verify critical dependencies
echo Verifying installation...
python -c "import moonshine_voice, onnxruntime, ollama; print('Moonshine, ONNX Runtime and Ollama verified')"

:: Ollama Check
ollama --version >nul 2>&1 || (
    echo [WARNING] Ollama not detected - some features may not work
    echo Download from: https://ollama.com/download
)

echo Installation complete! Run start.bat to launch

:end
pause
