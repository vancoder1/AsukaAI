import re
import subprocess
from typing import List, Optional, Tuple

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

_failed = set()

# In run script, so a player that isn't installed doesn't break it
MEDIA_SCRIPT = r'''
on playing(player)
    if application player is running then
        return run script "tell application \"" & player & "\"" & linefeed & ¬
            "if player state is playing then return (name of current track) & linefeed & (artist of current track)" & ¬
            linefeed & "end tell" & linefeed & "return \"\""
    end if
    return ""
end playing
set found to playing("Spotify")
if found is "" then set found to playing("Music")
return found
'''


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


def _front_name() -> Optional[str]:
    front = _run(['lsappinfo', 'front']).strip()
    found = re.search(r'"LSDisplayName"="(.*)"', _run(['lsappinfo', 'info', '-only', 'name', front])) if front else None
    return found.group(1) if found else None


# She starts from a terminal, so the app in front now is hers, all of its windows
OWN_APP = _front_name()


# Window titles need the accessibility permission, so it's only the app
def front_app() -> Optional[Tuple[str, str, bool]]:
    name = _front_name()
    return (name, '', False) if name and name != OWN_APP else None


# Not known here, so she looks at the main screen
def front_spot() -> Optional[Tuple[int, int]]:
    return None


def idle_seconds() -> Optional[float]:
    found = re.search(r'"HIDIdleTime" = (\d+)', _run(['ioreg', '-c', 'IOHIDSystem', '-d', '4']))
    # In nanoseconds
    return int(found.group(1)) / 1e9 if found else None


def now_playing() -> Optional[Tuple[str, str]]:
    # A podcast has no artist, so the second line can be empty
    lines = _run(['osascript', '-e', MEDIA_SCRIPT]).removesuffix('\n').split('\n')
    return (lines[0], lines[1]) if len(lines) == 2 and lines[0] else None
