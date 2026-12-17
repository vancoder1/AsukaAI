import io
import re
from typing import Any, Dict, Optional, Tuple

import mss
from PIL import Image

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# Kept narrow, so 'did you see that movie' or 'I broke my screen' don't count
LOOK = re.compile(r"\b(look at|see|check|read|on) (my|the|this|your) screen\b(?! time)|\bon screen\b(?! time)|"
                  r"\blook(ing)? at (this|these|my)\b|\bwhat am i looking at\b|\brate my (desktop|wallpaper)\b|"
                  r"\bwhat (am i|game am i) (doing|playing|watching)( right now| now)?\W*$|\bwhat (do|can) you see\W*$|"
                  r"\byou (tell|guess|know|see) what i'?m (doing|playing|watching)( right now| now)?\W*$|"
                  r"\b(see|read|rate|check out|check) (this|these)( for me| out)?\W*$|"
                  r"\bwhat do you think (of|about) (this|these)\b|^what('s| is) this( \w+)?\W*$|"
                  r"\b(at|on|of|about|out) this (website|site|page|picture|photo|video|post|error|meme|image)\b", re.I)
# Big enough to read text, small enough that she still answers quickly
SIZE = 1280


def wanted(text: str) -> bool:
    return bool(LOOK.search(text.strip()))


def _screen_at(grab: mss.MSS, spot: Optional[Tuple[int, int]]) -> Dict[str, Any]:
    # Number 0 is all of them together
    for screen in grab.monitors[1:]:
        if spot and 0 <= spot[0] - screen['left'] < screen['width'] and 0 <= spot[1] - screen['top'] < screen['height']:
            return screen
    return grab.primary_monitor


# Only the screen with that spot, with two in the picture she mixes them up
def capture(spot: Optional[Tuple[int, int]] = None) -> Optional[bytes]:
    try:
        with mss.MSS() as grab:
            shot = grab.grab(_screen_at(grab, spot))
    # Wayland doesn't allow it, and macOS until the terminal gets Screen Recording
    except mss.exception.ScreenShotError as e:
        logger.error(f'Failed to take a screenshot: {e}')
        return None
    return shrink(Image.frombytes('RGB', shot.size, shot.rgb))


def shrink(image: Image.Image) -> bytes:
    image.thumbnail((SIZE, SIZE))
    buffer = io.BytesIO()
    image.save(buffer, 'JPEG', quality=80)
    return buffer.getvalue()
