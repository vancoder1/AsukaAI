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
set "TORCH_VERSION=2.11.0"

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

:: PyTorch goes in first, requirements.txt pins the plain CPU build and would replace the CUDA one
echo Select PyTorch version to install:
echo 1. CUDA 12.8 (NVIDIA RTX 20 series or newer)
echo 2. CUDA 12.6 (Older NVIDIA GPUs, like the GTX 10 series)
echo 3. CPU Only
set /p TORCH_CHOICE="Enter choice (1, 2, or 3): "

if "%TORCH_CHOICE%"=="1" (
    echo Installing PyTorch for CUDA 12.8...
    call pip install torch==%TORCH_VERSION% --index-url https://download.pytorch.org/whl/cu128 || (
        echo [ERROR] PyTorch CUDA 12.8 installation failed
        goto end
    )
) else if "%TORCH_CHOICE%"=="2" (
    echo Installing PyTorch for CUDA 12.6...
    call pip install torch==%TORCH_VERSION% --index-url https://download.pytorch.org/whl/cu126 || (
        echo [ERROR] PyTorch CUDA 12.6 installation failed
        goto end
    )
) else if "%TORCH_CHOICE%"=="3" (
    echo Installing CPU version of PyTorch...
    call pip install torch==%TORCH_VERSION% || (
        echo [ERROR] PyTorch CPU installation failed
        goto end
    )
) else (
    echo Invalid choice. Please run the installer again.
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
python -c "import torch; print('PyTorch version:', torch.__version__, '- GPU available:', torch.cuda.is_available())"
python -c "import faster_whisper, kokoro; print('faster-whisper and Kokoro verified')"

:: Ollama Check
ollama --version >nul 2>&1 || (
    echo [WARNING] Ollama not detected - some features may not work
    echo Download from: https://ollama.com/download
)

echo Installation complete! Run start.bat to launch

:end
pause
