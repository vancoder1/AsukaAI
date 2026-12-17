import glob
import os
from typing import Dict, Optional

from asuka import actions
from asuka.utils import macos_desktop as desktop
from asuka.utils import shell

APP_FOLDERS = ['/Applications', '/System/Applications', '/System/Applications/Utilities', '~/Applications']
# Spotify first, then Apple Music, the same order she notices them in
PLAYERS = ['Spotify', 'Music']
COMMANDS = {'pause': 'pause', 'play': 'play', 'next': 'next track', 'previous': 'previous track'}
# App name to its folder
_apps: Dict[str, str] = {}


def _script(text: str) -> str:
    return shell.read(['osascript', '-e', text]).strip()


def apps() -> Dict[str, str]:
    global _apps
    _apps = {os.path.basename(path)[:-4]: path for folder in APP_FOLDERS
             for path in glob.glob(os.path.join(os.path.expanduser(folder), '*.app'))}
    return _apps


def media(action: str) -> bool:
    for player in PLAYERS:
        if _script(f'application "{player}" is running') != 'true':
            continue
        # In run script, so a player that isn't installed doesn't break it
        state = _script(f'run script "tell application \\"{player}\\" to return player state as text"')
        if action == 'play' or state == 'playing':
            return shell.run(['osascript', '-e', f'tell application "{player}" to {COMMANDS[action]}'])
    return False


def set_volume(level: Optional[int], step: int) -> Optional[int]:
    if level is None:
        now = _script('output volume of (get volume settings)')
        if not now.isdigit():
            return None
        level = max(0, min(100, int(now) + step))
    return level if shell.run(['osascript', '-e', f'set volume output volume {level} without output muted']) else None


def set_mute(muted: bool) -> bool:
    return shell.run(['osascript', '-e', f'set volume output muted {"true" if muted else "false"}'])


# macOS has no command for it without extra tools, an old routine can still ask
def set_brightness(level: Optional[int], step: int) -> Optional[int]:
    return None


def open_path(path: str) -> bool:
    return shell.run(['open', path])


def open_app(name: str) -> Optional[str]:
    found = actions.best_match(name, list(_apps)) or actions.best_match(name, list(apps()))
    if not found or not shell.run(['open', _apps[found]]):
        return None
    return found


def close_app(name: Optional[str]) -> Optional[str]:
    if name is None:
        front = desktop.front_app()
        name = front[0] if front else None
    running = _script('tell application "System Events" to get name of every process whose background only is false')
    # Not the terminal she runs in
    others = [app for app in running.split(', ') if app != desktop.OWN_APP]
    found = actions.best_match(name, others) if name else None
    if not found or not shell.run(['osascript', '-e', f'tell application "{found}" to quit']):
        return None
    return found


# Locks too when the password is asked right after the screen goes off, the default
def lock() -> None:
    shell.run(['pmset', 'displaysleepnow'])


def sleep() -> None:
    shell.run(['pmset', 'sleepnow'])


def show_desktop() -> bool:
    # F11 is Show Desktop in a default macOS
    return shell.run(['osascript', '-e', 'tell application "System Events" to key code 103'])
