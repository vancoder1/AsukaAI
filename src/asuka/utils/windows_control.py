import asyncio
import ctypes
import json
import os
import subprocess
import time
from ctypes import wintypes
from typing import Dict, List, Optional

from _ctypes import COMError
from pycaw.pycaw import AudioUtilities
from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as MediaManager
from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus

from asuka import actions
from asuka.utils import logging_config as lc
from asuka.utils import windows_desktop as desktop

logger = lc.configure_logger(__name__)

# From winuser.h
WM_CLOSE = 0x0010
GW_OWNER = 4
VK_LWIN = 0x5B
VK_D = 0x44
KEYEVENTF_KEYUP = 0x0002
CREATE_NO_WINDOW = 0x08000000
# The @() keeps it a list when there's only one app
APPS_SCRIPT = '[Console]::OutputEncoding = [Text.Encoding]::UTF8; ConvertTo-Json -Compress @(Get-StartApps)'
# Fails with no output on screens Windows can't dim, like most desktop monitors
BRIGHTNESS_SCRIPT = ('$ErrorActionPreference = "Stop"; '
                     '$screen = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods; '
                     'if (-not $screen) {{ exit 1 }}; '
                     '$now = (Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness; '
                     '$new = [Math]::Max(0, [Math]::Min(100, {level})); '
                     '$screen | Invoke-CimMethod -MethodName WmiSetBrightness '
                     '-Arguments @{{Timeout = 0; Brightness = $new}} | Out-Null; $new')
# Seconds before a name that isn't in the list reads it again, websites miss it every time
APPS_GAP = 5 * 60

user32 = desktop.user32
powrprof = ctypes.WinDLL('powrprof', use_last_error=True)
EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindow.restype = wintypes.HWND
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
# Start menu name to the id that opens it
_apps: Dict[str, str] = {}
_apps_read_at = 0.0


def _powershell(script: str) -> Optional[str]:
    try:
        result = subprocess.run(['powershell', '-NoProfile', '-Command', script], capture_output=True,
                                encoding='utf-8', errors='replace', timeout=15, creationflags=CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        logger.error(f'Failed to run PowerShell: {e}')
        return None
    if result.returncode:
        logger.error(f'Failed to run PowerShell: {result.stderr.strip()[:200]}')
        return None
    return result.stdout.strip()


def apps() -> Dict[str, str]:
    global _apps, _apps_read_at
    _apps_read_at = time.time()
    found = _powershell(APPS_SCRIPT)
    if found:
        _apps = {app['Name']: app['AppID'] for app in json.loads(found)}
    return _apps


async def _media(action: str) -> bool:
    manager = await MediaManager.request_async()
    sessions = list(manager.get_sessions())
    # Windows' current one can be a paused Spotify while YouTube plays, so it goes by what plays
    playing = [session for session in sessions
               if session.get_playback_info().playback_status == PlaybackStatus.PLAYING]
    if action == 'pause':
        return any([await session.try_pause_async() for session in playing])
    if action == 'play':
        session = manager.get_current_session() or (sessions[0] if sessions else None)
        return bool(session) and await session.try_play_async()
    if not playing:
        return False
    if action == 'next':
        return await playing[0].try_skip_next_async()
    return await playing[0].try_skip_previous_async()


def media(action: str) -> bool:
    try:
        return asyncio.run(_media(action))
    except OSError as e:
        logger.error(f'Failed to {action} the music: {e}')
        return False


def set_volume(level: Optional[int], step: int) -> Optional[int]:
    try:
        speakers = AudioUtilities.GetSpeakers().EndpointVolume
        if level is None:
            level = max(0, min(100, round(speakers.GetMasterVolumeLevelScalar() * 100) + step))
        speakers.SetMasterVolumeLevelScalar(level / 100, None)
        # Turning it up while muted would do nothing you can hear
        speakers.SetMute(False, None)
    except (COMError, OSError) as e:
        logger.error(f'Failed to change the volume: {e}')
        return None
    return level


def set_mute(muted: bool) -> bool:
    try:
        AudioUtilities.GetSpeakers().EndpointVolume.SetMute(muted, None)
    except (COMError, OSError) as e:
        logger.error(f'Failed to {"mute" if muted else "unmute"} the sound: {e}')
        return False
    return True


# Only laptop screens and some monitors let Windows change it
def set_brightness(level: Optional[int], step: int) -> Optional[int]:
    new = _powershell(BRIGHTNESS_SCRIPT.format(level=f'$now + {step}' if level is None else level))
    return int(new) if new and new.isdigit() else None


def open_path(path: str) -> bool:
    try:
        os.startfile(path)
    # A folder OneDrive moved somewhere else isn't there
    except OSError as e:
        logger.error(f'Failed to open {path}: {e}')
        return False
    return True


def open_app(name: str) -> Optional[str]:
    found = actions.best_match(name, list(_apps))
    if not found and time.time() - _apps_read_at > APPS_GAP:
        # Installed since the list was read
        found = actions.best_match(name, list(apps()))
    if not found:
        return None
    try:
        os.startfile(f'shell:AppsFolder\\{_apps[found]}')
    except OSError as e:
        logger.error(f'Failed to open {found}: {e}')
        return None
    return found


def _windows() -> List[int]:
    found = []

    def add(window: int, _: int) -> bool:
        if (user32.IsWindowVisible(window) and user32.GetWindowTextLengthW(window)
                and not user32.GetWindow(window, GW_OWNER) and window != desktop.OWN_WINDOW
                and _class(window) not in desktop.SHELL_WINDOWS):
            found.append(window)
        return True

    user32.EnumWindows(EnumWindowsProc(add), 0)
    return found


def _class(window: int) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(window, buffer, len(buffer))
    return buffer.value


def _title(window: int) -> str:
    buffer = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(window, buffer, len(buffer))
    return buffer.value


# The same as clicking the X, so an app with unsaved work still gets to ask
def close_app(name: Optional[str]) -> Optional[str]:
    # Only the window in front, not every window of that app
    if name is None:
        front = desktop.front_app()
        if not front:
            return None
        user32.PostMessageW(user32.GetForegroundWindow(), WM_CLOSE, 0, 0)
        return front[0]
    names = {}
    for window in _windows():
        app = desktop.app_name(window, _title(window))
        if app:
            names.setdefault(app[0], []).append(window)
    found = actions.best_match(name, list(names))
    if not found:
        return None
    for window in names[found]:
        user32.PostMessageW(window, WM_CLOSE, 0, 0)
    return found


def lock() -> None:
    if not user32.LockWorkStation():
        logger.error(f'Failed to lock the computer: {ctypes.get_last_error()}')


def sleep() -> None:
    # With hibernation turned on this hibernates instead, like the Start menu's Sleep does then
    if not powrprof.SetSuspendState(False, False, False):
        logger.error(f'Failed to put the computer to sleep: {ctypes.get_last_error()}')


def show_desktop() -> bool:
    for key, flags in ((VK_LWIN, 0), (VK_D, 0), (VK_D, KEYEVENTF_KEYUP), (VK_LWIN, KEYEVENTF_KEYUP)):
        user32.keybd_event(key, 0, flags, 0)
    return True
