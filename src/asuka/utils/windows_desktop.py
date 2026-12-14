import asyncio
import ctypes
import os
from ctypes import wintypes
from typing import Optional, Tuple

import psutil
from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as MediaManager
from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# From winuser.h
GA_ROOTOWNER = 3
# The desktop and the taskbar
SHELL_WINDOWS = {'Progman', 'WorkerW', 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd'}


class LastInputInfo(ctypes.Structure):
    _fields_ = [('size', wintypes.UINT), ('time', wintypes.DWORD)]


user32 = ctypes.WinDLL('user32', use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
version = ctypes.WinDLL('version', use_last_error=True)
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
kernel32.GetConsoleWindow.restype = wintypes.HWND
kernel32.GetTickCount.restype = wintypes.DWORD
version.VerQueryValueW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p),
                                   ctypes.POINTER(wintypes.UINT)]

# In Windows Terminal the console window is a hidden one owned by the terminal's window
OWN_WINDOW = user32.GetAncestor(kernel32.GetConsoleWindow(), GA_ROOTOWNER)
_media_failed = False


def _query(data: ctypes.Array, path: str) -> Optional[ctypes.c_void_p]:
    value = ctypes.c_void_p()
    size = wintypes.UINT()
    if not version.VerQueryValueW(data, path, ctypes.byref(value), ctypes.byref(size)) or not size.value:
        return None
    return value


# The name people know an app by, like Visual Studio Code instead of Code.exe
def _description(exe: str) -> Optional[str]:
    size = version.GetFileVersionInfoSizeW(exe, None)
    if not size:
        return None
    data = ctypes.create_string_buffer(size)
    if not version.GetFileVersionInfoW(exe, 0, size, data):
        return None
    language = _query(data, r'\VarFileInfo\Translation')
    if not language:
        return None
    code = ctypes.cast(language, ctypes.POINTER(wintypes.WORD * 2)).contents
    text = _query(data, rf'\StringFileInfo\{code[0]:04x}{code[1]:04x}\FileDescription')
    return ctypes.wstring_at(text).strip() if text else None


def _app_name(window: int, title: str) -> Optional[str]:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    try:
        exe = psutil.Process(pid.value).exe()
    # Apps run as admin don't let others look inside
    except psutil.Error:
        return None
    name = os.path.basename(exe)
    # Store apps like Settings all run inside this one, their title is the name
    if name.lower() == 'applicationframehost.exe':
        return title
    return _description(exe) or os.path.splitext(name)[0]


def front_app() -> Optional[Tuple[str, str]]:
    window = user32.GetForegroundWindow()
    if not window or window == OWN_WINDOW:
        return None
    buffer = ctypes.create_unicode_buffer(512)
    user32.GetClassNameW(window, buffer, len(buffer))
    if buffer.value in SHELL_WINDOWS:
        return None
    user32.GetWindowTextW(window, buffer, len(buffer))
    if not buffer.value:
        return None
    name = _app_name(window, buffer.value)
    return (name, buffer.value) if name else None


def idle_seconds() -> Optional[float]:
    info = LastInputInfo(ctypes.sizeof(LastInputInfo), 0)
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return None
    # Both wrap around after 49 days, the difference still comes out right
    return ((kernel32.GetTickCount() - info.time) & 0xffffffff) / 1000


async def _media() -> Optional[Tuple[str, str]]:
    manager = await MediaManager.request_async()
    session = manager.get_current_session()
    if not session or session.get_playback_info().playback_status != PlaybackStatus.PLAYING:
        return None
    properties = await session.try_get_media_properties_async()
    return properties.title, properties.artist


def now_playing() -> Optional[Tuple[str, str]]:
    global _media_failed
    try:
        return asyncio.run(_media())
    except OSError as e:
        # Once, it runs every few seconds
        if not _media_failed:
            logger.error(f'Failed to check what is playing: {e}')
        _media_failed = True
        return None
