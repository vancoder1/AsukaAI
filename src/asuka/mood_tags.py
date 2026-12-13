import re
from typing import Tuple

MOODS = ['happy', 'teasing', 'soft', 'annoyed', 'flustered']
# A mood tag like [teasing] at the start of a sentence
TAG = re.compile(r'\[([a-zA-Z]{1,12})\]\s*')
# The end of a reply that could still turn into a tag
OPEN_TAG = re.compile(r'\[[a-zA-Z]{0,12}$')


def strip(text: str) -> str:
    return TAG.sub('', text)


def split(sentence: str, mood: str) -> Tuple[str, str]:
    for tag in TAG.findall(sentence):
        if tag.lower() in MOODS:
            mood = tag.lower()
    return mood, strip(sentence).strip()


class TagFilter:
    def __init__(self):
        self._text = ''
        self._shown = ''

    def feed(self, piece: str) -> str:
        self._text += piece
        open_tag = OPEN_TAG.search(self._text)
        return self._show(self._text[:open_tag.start()] if open_tag else self._text)

    def flush(self) -> str:
        return self._show(self._text)

    def _show(self, text: str) -> str:
        shown = strip(text)
        new = shown[len(self._shown):]
        self._shown = shown
        return new
