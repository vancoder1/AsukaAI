import configparser
import glob
import os
import re
import subprocess
from typing import Dict, List, Optional

from asuka import actions
from asuka.utils import linux_desktop as desktop
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

APP_FOLDERS = ['/usr/share/applications', '/var/lib/flatpak/exports/share/applications',
               '~/.local/share/applications', '~/.local/share/flatpak/exports/share/applications']
# Menu name to the .desktop file's name, which gtk-launch takes
_apps: Dict[str, str] = {}


def _ran(command: List[str]) -> bool:
    try:
        return subprocess.run(command, capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError) as e:
        logger.error(f'Failed to run {command[0]}: {e}')
        return False


def apps() -> Dict[str, str]:
    global _apps
    found = {}
    for folder in APP_FOLDERS:
        for path in glob.glob(os.path.join(os.path.expanduser(folder), '*.desktop')):
            entry = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                entry.read(path, encoding='utf-8')
            except (configparser.Error, UnicodeDecodeError):
                continue
            if entry.has_option('Desktop Entry', 'Name') and entry.get('Desktop Entry', 'NoDisplay',
                                                                       fallback='') != 'true':
                found[entry.get('Desktop Entry', 'Name')] = os.path.basename(path)
    _apps = found
    return _apps


def media(action: str) -> bool:
    playing = 'Playing' in desktop._run(['playerctl', '--all-players', 'status']) if desktop.PLAYERCTL else False
    if action == 'pause':
        return playing and _ran(['playerctl', '--all-players', 'pause'])
    if action == 'play':
        return desktop.PLAYERCTL and _ran(['playerctl', 'play'])
    return playing and _ran(['playerctl', 'next' if action == 'next' else 'previous'])


def set_volume(level: Optional[int], step: int) -> Optional[int]:
    if level is None:
        found = re.search(r'(\d+)%', desktop._run(['pactl', 'get-sink-volume', '@DEFAULT_SINK@']))
        if not found:
            return None
        level = max(0, min(100, int(found.group(1)) + step))
    if not _ran(['pactl', 'set-sink-volume', '@DEFAULT_SINK@', f'{level}%']):
        return None
    _ran(['pactl', 'set-sink-mute', '@DEFAULT_SINK@', '0'])
    return level


def set_mute(muted: bool) -> bool:
    return _ran(['pactl', 'set-sink-mute', '@DEFAULT_SINK@', '1' if muted else '0'])


def set_brightness(level: Optional[int], step: int) -> Optional[int]:
    # Like intel_backlight,backlight,400,40%,1000
    found = re.search(r',(\d+)%,', desktop._run(['brightnessctl', '-m']))
    if not found:
        return None
    level = max(0, min(100, int(found.group(1)) + step)) if level is None else level
    return level if _ran(['brightnessctl', 'set', f'{level}%']) else None


def open_path(path: str) -> bool:
    return _ran(['xdg-open', path])


def open_app(name: str) -> Optional[str]:
    found = actions.best_match(name, list(_apps)) or actions.best_match(name, list(apps()))
    if not found:
        return None
    try:
        subprocess.Popen(['gtk-launch', _apps[found]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        logger.error(f'Failed to open {found}: {e}')
        return None
    return found


# Only on X11, through wmctrl, Wayland doesn't let one app close another's windows
def close_app(name: Optional[str]) -> Optional[str]:
    if name is None:
        front = desktop.front_app()
        name = front[0] if front else None
    windows = {}
    # Like 0x03a00003  0 navigator.firefox  host Title
    for line in desktop._run(['wmctrl', '-lx']).splitlines():
        parts = line.split(None, 4)
        if len(parts) >= 3:
            windows.setdefault(parts[2].split('.')[-1], []).append(parts[0])
    found = actions.best_match(name, list(windows)) if name else None
    if not found:
        return None
    for window in windows[found]:
        _ran(['wmctrl', '-i', '-c', window])
    return found


# Only on Windows for now
def arrange(name: Optional[str], how: str) -> Optional[str]:
    return None


def lock() -> None:
    _ran(['loginctl', 'lock-session'])


def sleep() -> None:
    _ran(['systemctl', 'suspend'])


def show_desktop() -> bool:
    return _ran(['wmctrl', '-k', 'on'])
