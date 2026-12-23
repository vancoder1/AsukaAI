@echo off
setlocal
if not defined in_subprocess (cmd /d /k set in_subprocess=y ^& %0 %*) & exit

:: Set UTF-8 code page
chcp 65001 >nul

:: Launch Header
echo ┌──────────────────────────────────┐
echo │          Asuka Launcher          │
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

:: Launch Application
echo Starting Asuka...
uv run -q --locked asuka %*
if %errorlevel% neq 0 (
    echo [ERROR] Asuka stopped, see above
    goto end
)

:: Started with Windows, nobody is there to press a key
echo %* | "%SystemRoot%\System32\find.exe" "--hidden" >nul && exit

:end
:: Hidden, a killed run would wait here forever without a window
echo %* | "%SystemRoot%\System32\find.exe" "--hidden" >nul && (timeout /t 300 & exit)
pause
