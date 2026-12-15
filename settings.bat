@echo off
setlocal

:: Set UTF-8 code page
chcp 65001 >nul

:: Settings Header
echo ┌──────────────────────────────────┐
echo │          Asuka Settings          │
echo └──────────────────────────────────┘

:: Verify working directory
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

:: Open Settings
echo Opening her settings...
uv run -q --locked asuka --setup %* || (
    echo [ERROR] Settings didn't open, see above
    goto end
)
exit /b

:end
pause
