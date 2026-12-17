import re
from typing import Optional, Tuple

from asuka.utils import shell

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


def _front_name() -> Optional[str]:
    front = shell.read(['lsappinfo', 'front']).strip()
    found = re.search(r'"LSDisplayName"="(.*)"', shell.read(['lsappinfo', 'info', '-only', 'name', front])) if front else None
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
    found = re.search(r'"HIDIdleTime" = (\d+)', shell.read(['ioreg', '-c', 'IOHIDSystem', '-d', '4']))
    # In nanoseconds
    return int(found.group(1)) / 1e9 if found else None


def now_playing() -> Optional[Tuple[str, str]]:
    # A podcast has no artist, so the second line can be empty
    lines = shell.read(['osascript', '-e', MEDIA_SCRIPT]).removesuffix('\n').split('\n')
    return (lines[0], lines[1]) if len(lines) == 2 and lines[0] else None
