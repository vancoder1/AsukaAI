import re
import subprocess
from typing import List, Optional, Tuple

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# Run script, so a player that isn't installed doesn't break it. macOS asks once to let it ask each player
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
        return subprocess.run(command, capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError) as e:
        logger.error(f'Failed to run {command[0]}: {e}')
        return ''


def _front_name() -> Optional[str]:
    front = _run(['lsappinfo', 'front']).strip()
    found = re.search(r'"LSDisplayName"="(.*)"', _run(['lsappinfo', 'info', '-only', 'name', front])) if front else None
    return found.group(1) if found else None


# She starts from a terminal, so the app in front now is hers. Her terminal's other windows count as hers too
OWN_APP = _front_name()


# Window titles need the accessibility permission, so it's only the app
def front_app() -> Optional[Tuple[str, str]]:
    name = _front_name()
    return (name, '') if name and name != OWN_APP else None


def idle_seconds() -> Optional[float]:
    found = re.search(r'"HIDIdleTime" = (\d+)', _run(['ioreg', '-c', 'IOHIDSystem', '-d', '4']))
    # In nanoseconds
    return int(found.group(1)) / 1e9 if found else None


def now_playing() -> Optional[Tuple[str, str]]:
    lines = _run(['osascript', '-e', MEDIA_SCRIPT]).strip().split('\n')
    return (lines[0], lines[1]) if len(lines) == 2 else None
