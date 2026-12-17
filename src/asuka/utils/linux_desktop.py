import os
import re
import shutil
import subprocess
from typing import List, Optional, Tuple

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

_failed = set()

# Wayland doesn't let apps see other windows, only X11 does
X11 = os.environ.get('XDG_SESSION_TYPE') != 'wayland' and bool(os.environ.get('DISPLAY')) and bool(shutil.which('xprop'))
XPRINTIDLE = bool(shutil.which('xprintidle'))
# GNOME's idle time works on Wayland too
GDBUS = bool(shutil.which('gdbus'))
PLAYERCTL = bool(shutil.which('playerctl'))
IDLE_CALL = ['gdbus', 'call', '--session', '--dest', 'org.gnome.Mutter.IdleMonitor', '--object-path',
             '/org/gnome/Mutter/IdleMonitor/Core', '--method', 'org.gnome.Mutter.IdleMonitor.GetIdletime']


def _run(command: List[str]) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, encoding='utf-8', errors='replace',
                              timeout=2).stdout
    except (OSError, subprocess.SubprocessError) as e:
        # Once, it runs every few seconds
        if command[0] not in _failed:
            logger.error(f'Failed to run {command[0]}: {e}')
        _failed.add(command[0])
        return ''


def _front_window() -> Optional[str]:
    found = re.search(r'window id # (0x[0-9a-f]+)', _run(['xprop', '-root', '_NET_ACTIVE_WINDOW']))
    # 0x0 is the desktop
    return found.group(1) if found and int(found.group(1), 16) else None


# Most terminals say which window is theirs, else it's the one in front now
OWN_WINDOW = hex(int(os.environ['WINDOWID'])) if os.environ.get('WINDOWID', '').isdigit() else (
    _front_window() if X11 else None)


def front_app() -> Optional[Tuple[str, str, bool]]:
    window = _front_window() if X11 else None
    if not window or window == OWN_WINDOW:
        return None
    text = _run(['xprop', '-id', window, 'WM_CLASS', '_NET_WM_NAME'])
    # Like WM_CLASS(STRING) = "navigator", "firefox", the second one is the app
    name = re.search(r'WM_CLASS\(\w+\) = ".*", "(.*)"', text)
    title = re.search(r'_NET_WM_NAME\(\w+\) = "(.*)"', text)
    return (name.group(1), title.group(1) if title else '', False) if name else None


# Not known here, so she looks at the main screen
def front_spot() -> Optional[Tuple[int, int]]:
    return None


def idle_seconds() -> Optional[float]:
    if X11 and XPRINTIDLE:
        text = _run(['xprintidle'])
    elif GDBUS:
        text = _run(IDLE_CALL)
    else:
        return None
    # Milliseconds, the last number in both, gdbus says it like (uint64 1234,)
    found = re.search(r'(\d+)\D*$', text)
    return int(found.group(1)) / 1000 if found else None


def now_playing() -> Optional[Tuple[str, str]]:
    if not PLAYERCTL:
        return None
    lines = _run(['playerctl', 'metadata', '--format', '{{status}}\n{{title}}\n{{artist}}']).split('\n')
    return (lines[1], lines[2]) if len(lines) >= 3 and lines[0] == 'Playing' and lines[1] else None
