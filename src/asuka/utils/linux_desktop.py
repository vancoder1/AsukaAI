import os
import re
import shutil
from typing import Optional, Tuple

from asuka.utils import shell

# Wayland doesn't let apps see other windows, only X11 does
X11 = os.environ.get('XDG_SESSION_TYPE') != 'wayland' and bool(os.environ.get('DISPLAY')) and bool(shutil.which('xprop'))
XPRINTIDLE = bool(shutil.which('xprintidle'))
# GNOME's idle time works on Wayland too
GDBUS = bool(shutil.which('gdbus'))
PLAYERCTL = bool(shutil.which('playerctl'))
IDLE_CALL = ['gdbus', 'call', '--session', '--dest', 'org.gnome.Mutter.IdleMonitor', '--object-path',
             '/org/gnome/Mutter/IdleMonitor/Core', '--method', 'org.gnome.Mutter.IdleMonitor.GetIdletime']


def _front_window() -> Optional[str]:
    found = re.search(r'window id # (0x[0-9a-f]+)', shell.read(['xprop', '-root', '_NET_ACTIVE_WINDOW']))
    # 0x0 is the desktop
    return found.group(1) if found and int(found.group(1), 16) else None


# Most terminals say which window is theirs, else it's the one in front now
OWN_WINDOW = hex(int(os.environ['WINDOWID'])) if os.environ.get('WINDOWID', '').isdigit() else (
    _front_window() if X11 else None)


def front_app() -> Optional[Tuple[str, str, bool]]:
    window = _front_window() if X11 else None
    if not window or window == OWN_WINDOW:
        return None
    text = shell.read(['xprop', '-id', window, 'WM_CLASS', '_NET_WM_NAME'])
    # Like WM_CLASS(STRING) = "navigator", "firefox", the second one is the app
    name = re.search(r'WM_CLASS\(\w+\) = ".*", "(.*)"', text)
    title = re.search(r'_NET_WM_NAME\(\w+\) = "(.*)"', text)
    return (name.group(1), title.group(1) if title else '', False) if name else None


# Not known here, so she looks at the main screen
def front_spot() -> Optional[Tuple[int, int]]:
    return None


def idle_seconds() -> Optional[float]:
    if X11 and XPRINTIDLE:
        text = shell.read(['xprintidle'])
    elif GDBUS:
        text = shell.read(IDLE_CALL)
    else:
        return None
    # Milliseconds, the last number in both, gdbus says it like (uint64 1234,)
    found = re.search(r'(\d+)\D*$', text)
    return int(found.group(1)) / 1000 if found else None


# The player, the title and the artist. With more players open the first one is often paused
def playing() -> Optional[Tuple[str, str, str]]:
    if not PLAYERCTL:
        return None
    players = shell.read(['playerctl', '--all-players', 'metadata', '--format',
                          '{{status}}\t{{playerName}}\t{{title}}\t{{artist}}'])
    for line in players.splitlines():
        status, *player = line.split('\t')
        if status == 'Playing' and len(player) == 3:
            return tuple(player)
    return None


def now_playing() -> Optional[Tuple[str, str]]:
    player = playing()
    return player[1:] if player and player[1] else None
