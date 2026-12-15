import io
import re
from typing import Optional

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


def capture() -> Optional[bytes]:
    try:
        with mss.MSS() as grab:
            # Only the main screen, number 0 is all of them together
            shot = grab.grab(grab.monitors[1] if len(grab.monitors) > 1 else grab.monitors[0])
    # Wayland doesn't allow it, and macOS until the terminal gets Screen Recording
    except mss.exception.ScreenShotError as e:
        logger.error(f'Failed to take a screenshot: {e}')
        return None
    image = Image.frombytes('RGB', shot.size, shot.rgb)
    image.thumbnail((SIZE, SIZE))
    buffer = io.BytesIO()
    image.save(buffer, 'JPEG', quality=80)
    return buffer.getvalue()
