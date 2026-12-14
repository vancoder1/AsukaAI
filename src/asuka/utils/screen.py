import io
import re
from typing import Optional

import mss
from PIL import Image

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# Ways people ask someone next to them to look, kept narrow so 'did you see that movie' doesn't count
LOOK = re.compile(r"\b(my|the|this|on) screen\b|\blook(ing)? at (this|that|these|it|my)\b|\bwhat am i looking at\b|"
                  r"\b(see|read|rate|check out|check) (this|these)( for me| out)?\W*$|\brate my (desktop|wallpaper)\b|"
                  r"\bwhat do you think (of|about) (this|these)\b|^what('s| is) (this|that)\W*$|"
                  r"\bthis (website|site|page|picture|photo|video|post|error|meme|image)\b", re.I)
# Big enough to read text, small enough that she still answers quickly
SIZE = 1280


def wanted(text: str) -> bool:
    return bool(LOOK.search(text.strip()))


def capture() -> Optional[bytes]:
    try:
        with mss.MSS() as grab:
            # shortcut: only the main screen, a second one needs knowing where the user is looking
            shot = grab.grab(grab.monitors[1])
    # Wayland doesn't allow it, and macOS until the terminal gets Screen Recording
    except mss.exception.ScreenShotError as e:
        logger.error(f'Failed to take a screenshot: {e}')
        return None
    image = Image.frombytes('RGB', shot.size, shot.rgb)
    image.thumbnail((SIZE, SIZE))
    buffer = io.BytesIO()
    image.save(buffer, 'JPEG', quality=80)
    return buffer.getvalue()
