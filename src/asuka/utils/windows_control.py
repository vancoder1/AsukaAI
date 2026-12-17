import asyncio
import ctypes
import json
import os
import re
import subprocess
import time
from ctypes import wintypes
from typing import Dict, List, Optional, Tuple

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
VK_M = 0x4D
KEYEVENTF_KEYUP = 0x0002
SW_MAXIMIZE = 3
SW_MINIMIZE = 6
SW_RESTORE = 9
SWP_NOZORDER = 0x0004
MONITOR_DEFAULTTONEAREST = 2
# From dwmapi.h
DWMWA_CLOAKED = 14
STORE_WINDOWS = ('ApplicationFrameWindow', 'Windows.UI.Core.CoreWindow')
# From windef.h, positions in real pixels on every screen
PER_MONITOR_AWARE_V2 = -4
CREATE_NO_WINDOW = 0x08000000
# The @() keeps it a list when there's only one app
APPS_SCRIPT = ('[Console]::OutputEncoding = [Text.Encoding]::UTF8; '
               '$apps = (New-Object -ComObject Shell.Application).NameSpace("shell:AppsFolder").Items() | '
               'ForEach-Object { @{Name = $_.Name; AppID = $_.Path; '
               'Target = $_.ExtendedProperty("System.Link.TargetParsingPath"); '
               'Arguments = $_.ExtendedProperty("System.Link.Arguments")} }; ConvertTo-Json -Compress @($apps)')
# By its file too, the name can be in any language
UNINSTALLER = re.compile(r'\buninstall\b|\\unins[^\\]*$|msiexec\.exe /x', re.I)
# Fails with no output on screens Windows can't dim, like most desktop monitors
BRIGHTNESS_SCRIPT = ('$ErrorActionPreference = "Stop"; '
                     '$screen = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods; '
                     'if (-not $screen) {{ exit 1 }}; '
                     '$now = (Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness; '
                     '$new = [Math]::Max(0, [Math]::Min(100, {level})); '
                     '$screen | Invoke-CimMethod -MethodName WmiSetBrightness '
                     '-Arguments @{{Timeout = 0; Brightness = $new}} | Out-Null; $new')
# Seconds before an unknown name reads the list again, websites always miss
APPS_GAP = 5 * 60


class MonitorInfo(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('monitor', wintypes.RECT), ('work', wintypes.RECT), ('flags', wintypes.DWORD)]


user32 = desktop.user32
dwmapi = desktop.dwmapi
powrprof = ctypes.WinDLL('powrprof', use_last_error=True)
EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindow.restype = wintypes.HWND
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MonitorInfo)]
user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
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


def _is_uninstaller(app: Dict[str, Optional[str]]) -> bool:
    runs = f'{app["Target"] or ""} {app["Arguments"] or ""}'.strip()
    return bool(UNINSTALLER.search(app['Name']) or UNINSTALLER.search(runs))


def apps() -> Dict[str, str]:
    global _apps, _apps_read_at
    found = _powershell(APPS_SCRIPT)
    if found:
        _apps_read_at = time.time()
        _apps = {app['Name']: app['AppID'] for app in json.loads(found) if not _is_uninstaller(app)}
    return _apps


async def _media(action: str) -> bool:
    manager = await MediaManager.request_async()
    sessions = list(manager.get_sessions())
    # The current one can be a paused Spotify while YouTube plays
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
    # Installed since the list was read, a website never is
    if not found and '.' not in name and time.time() - _apps_read_at > APPS_GAP:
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
                and _class(window) not in desktop.SHELL_WINDOWS and not _is_cloaked(window)):
            found.append(window)
        return True

    user32.EnumWindows(EnumWindowsProc(add), 0)
    return found


# Store apps keep a hidden window after they close, the rest are cloaked on another desktop
def _is_cloaked(window: int) -> bool:
    if _class(window) not in STORE_WINDOWS:
        return False
    cloaked = wintypes.DWORD()
    dwmapi.DwmGetWindowAttribute(window, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    return bool(cloaked.value)


def _class(window: int) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(window, buffer, len(buffer))
    return buffer.value


def _title(window: int) -> str:
    buffer = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(window, buffer, len(buffer))
    return buffer.value


# The app and its windows, topmost first, without a name the one in front
def _find(name: Optional[str]) -> Optional[Tuple[str, List[int]]]:
    if name is None:
        front = desktop.front_app()
        return (front[0], [user32.GetForegroundWindow()]) if front else None
    names = {}
    for window in _windows():
        app = desktop.app_name(window, _title(window))
        if app:
            names.setdefault(app[0], []).append(window)
    found = actions.best_match(name, list(names))
    return (found, names[found]) if found else None


# The same as clicking the X, so an app with unsaved work still gets to ask
def close_app(name: Optional[str]) -> Optional[str]:
    found = _find(name)
    if not found:
        return None
    # Windows doesn't let her touch apps that run as admin
    if not any([user32.PostMessageW(window, WM_CLOSE, 0, 0) for window in found[1]]):
        logger.error(f'Failed to close {found[0]}: {ctypes.get_last_error()}')
        return None
    return found[0]


def _snap(window: int, side: str) -> bool:
    info = MonitorInfo(ctypes.sizeof(MonitorInfo))
    outer, seen = wintypes.RECT(), wintypes.RECT()
    before = user32.SetThreadDpiAwarenessContext(PER_MONITOR_AWARE_V2)
    try:
        screen = user32.MonitorFromWindow(window, MONITOR_DEFAULTTONEAREST)
        user32.GetWindowRect(window, ctypes.byref(outer))
        # It gives an error code back, 0 is fine
        failed = dwmapi.DwmGetWindowAttribute(window, desktop.DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(seen),
                                              ctypes.sizeof(seen))
        if failed or not user32.GetMonitorInfoW(screen, ctypes.byref(info)):
            return False
        middle = (info.work.left + info.work.right) // 2
        left, right = (info.work.left, middle) if side == 'left' else (middle, info.work.right)
        # Windows have an invisible border, without it there's a gap around them
        left, right = left - (seen.left - outer.left), right + (outer.right - seen.right)
        top, bottom = info.work.top - (seen.top - outer.top), info.work.bottom + (outer.bottom - seen.bottom)
        return bool(user32.SetWindowPos(window, None, left, top, right - left, bottom - top, SWP_NOZORDER))
    finally:
        user32.SetThreadDpiAwarenessContext(before)


# To the front, minimized, maximized, or on the left or right half of its screen
def arrange(name: Optional[str], how: str) -> Optional[str]:
    found = _find(name)
    if not found:
        return None
    app, (window, *_) = found
    if how == 'minimize':
        user32.ShowWindow(window, SW_MINIMIZE)
        return app if user32.IsIconic(window) else None
    if user32.IsIconic(window) or (how in ('left', 'right') and user32.IsZoomed(window)):
        user32.ShowWindow(window, SW_RESTORE)
    if how == 'maximize':
        user32.ShowWindow(window, SW_MAXIMIZE)
    elif how in ('left', 'right') and not _snap(window, how):
        logger.error(f'Failed to move {app}: {ctypes.get_last_error()}')
        return None
    # Without a key press first, Windows often only blinks it in the taskbar
    user32.keybd_event(0, 0, 0, 0)
    user32.SetForegroundWindow(window)
    return app


def lock() -> None:
    if not user32.LockWorkStation():
        logger.error(f'Failed to lock the computer: {ctypes.get_last_error()}')


def sleep() -> None:
    # With hibernation on this hibernates, like the Start menu's Sleep
    if not powrprof.SetSuspendState(False, False, False):
        logger.error(f'Failed to put the computer to sleep: {ctypes.get_last_error()}')


# Win+D would bring everything back the second time
def show_desktop() -> bool:
    for key, flags in ((VK_LWIN, 0), (VK_M, 0), (VK_M, KEYEVENTF_KEYUP), (VK_LWIN, KEYEVENTF_KEYUP)):
        user32.keybd_event(key, 0, flags, 0)
    return True
