import asyncio
import ctypes
import glob
import os
import re
import winreg
from ctypes import wintypes
from typing import Dict, Optional, Tuple

import psutil
from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as MediaManager
from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# From winuser.h and dwmapi.h
GA_ROOTOWNER = 3
DWMWA_EXTENDED_FRAME_BOUNDS = 9
# The desktop and the taskbar
SHELL_WINDOWS = {'Progman', 'WorkerW', 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd'}
# Lines like "name"  "Ready or Not" in Steam's own files
PAIR = re.compile(r'"(\w+)"\s+"([^"]*)"')
GAME_FOLDER = re.compile(r'^(.*\\steamapps\\common\\[^\\]+)')


class LastInputInfo(ctypes.Structure):
    _fields_ = [('size', wintypes.UINT), ('time', wintypes.DWORD)]


user32 = ctypes.WinDLL('user32', use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
version = ctypes.WinDLL('version', use_last_error=True)
dwmapi = ctypes.WinDLL('dwmapi')
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
kernel32.GetConsoleWindow.restype = wintypes.HWND
kernel32.GetTickCount.restype = wintypes.DWORD
version.VerQueryValueW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p),
                                   ctypes.POINTER(wintypes.UINT)]

# In Windows Terminal the console window is a hidden one owned by the terminal's window
OWN_WINDOW = user32.GetAncestor(kernel32.GetConsoleWindow(), GA_ROOTOWNER)
_media_failed = False


def _steam_dir() -> Optional[str]:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as key:
            return winreg.QueryValueEx(key, 'SteamPath')[0]
    except OSError:
        return None


STEAM = _steam_dir()
# Game folder to game name, None for folders that aren't one
_games: Dict[str, Optional[str]] = {}


def _folder(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


def _steam_games(steam_dir: str) -> Dict[str, Optional[str]]:
    with open(os.path.join(steam_dir, 'steamapps', 'libraryfolders.vdf'), encoding='utf-8', errors='replace') as f:
        libraries = [value.replace('\\\\', '\\') for key, value in PAIR.findall(f.read()) if key == 'path']
    games = {}
    for library in libraries:
        for path in glob.glob(os.path.join(library, 'steamapps', 'appmanifest_*.acf')):
            with open(path, encoding='utf-8', errors='replace') as f:
                # Reversed so the top level name wins over any further down
                manifest = dict(reversed(PAIR.findall(f.read())))
            if 'name' in manifest and 'installdir' in manifest:
                games[_folder(os.path.join(library, 'steamapps', 'common', manifest['installdir']))] = manifest['name']
    return games


# Games show up as their engine, like ReadyOrNot-Win64-Shipping, so Steam names them
def _steam_game(exe: str) -> Optional[str]:
    global _games
    found = GAME_FOLDER.match(_folder(exe))
    if not STEAM or not found:
        return None
    folder = found.group(1)
    # A folder not seen before is most likely a game installed since the last read
    if folder not in _games:
        try:
            _games = _steam_games(STEAM)
        except OSError as e:
            logger.error(f'Failed to read the Steam games: {e}')
        _games.setdefault(folder, None)
    return _games[folder]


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


def app_name(window: int, title: str) -> Optional[Tuple[str, bool]]:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    try:
        exe = psutil.Process(pid.value).exe()
    # The window closed while she looked
    except psutil.Error:
        return None
    game = _steam_game(exe)
    if game:
        return game, True
    name = os.path.basename(exe)
    # Store apps like Settings all run inside this one, their title is the name
    if name.lower() == 'applicationframehost.exe':
        return title, False
    # Java games like Minecraft too, they all run as OpenJDK Platform binary
    if name.lower() in ('java.exe', 'javaw.exe'):
        return title, False
    return _description(exe) or os.path.splitext(name)[0], False


def _front_window() -> Optional[int]:
    window = user32.GetForegroundWindow()
    if not window or window == OWN_WINDOW:
        return None
    buffer = ctypes.create_unicode_buffer(512)
    user32.GetClassNameW(window, buffer, len(buffer))
    return None if buffer.value in SHELL_WINDOWS else window


# The middle of the window in front, in real pixels whatever the scaling is
def front_spot() -> Optional[Tuple[int, int]]:
    window = _front_window()
    area = wintypes.RECT()
    # It gives an error code back, 0 is fine
    if not window or dwmapi.DwmGetWindowAttribute(window, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(area),
                                                  ctypes.sizeof(area)):
        return None
    return (area.left + area.right) // 2, (area.top + area.bottom) // 2


def front_app() -> Optional[Tuple[str, str, bool]]:
    window = _front_window()
    if not window:
        return None
    buffer = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(window, buffer, len(buffer))
    if not buffer.value:
        return None
    app = app_name(window, buffer.value)
    return (app[0], buffer.value, app[1]) if app else None


def idle_seconds() -> Optional[float]:
    info = LastInputInfo(ctypes.sizeof(LastInputInfo), 0)
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return None
    # Both wrap around after 49 days, the difference still comes out right
    return ((kernel32.GetTickCount() - info.time) & 0xffffffff) / 1000


async def _media() -> Optional[Tuple[str, str]]:
    manager = await MediaManager.request_async()
    # The current one can be a paused Spotify while YouTube plays
    for session in manager.get_sessions():
        if session.get_playback_info().playback_status == PlaybackStatus.PLAYING:
            properties = await session.try_get_media_properties_async()
            if properties and properties.title:
                return properties.title, properties.artist
    return None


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
