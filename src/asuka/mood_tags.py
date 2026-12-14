import re
from typing import Tuple

MOODS = ['happy', 'teasing', 'soft', 'annoyed', 'flustered']
# A mood tag like [teasing] at the start of a sentence
TAG = re.compile(r'\[([a-zA-Z]{1,12})\]\s*')
# The end of a reply that could still turn into a tag
OPEN_TAG = re.compile(r'\[[a-zA-Z]{0,12}$')
# The mood written as a word, like "Soft Hey, you okay?", which the voice would read out
BARE = re.compile(r'(?:^\s*|(?<=[.!?]\s)|(?<=\n))[(*]?((?i:teasing|soft|annoyed|flustered|'
                  r'happy(?! (?:new|birthday|holidays|halloween|thanksgiving|easter|hanukkah|valentine|anniversary|'
                  r'mother|father|friday|canada|independence)\b)))[)*]?:?\s+(?=[A-Z])')
# A word starting a sentence that could still turn into one of those
OPEN_WORD = re.compile(r'(?:^\s*|(?<=[.!?]\s)|(?<=\n))[(*]?([a-zA-Z]{1,9})[)*]?:?\s?$')


def strip(text: str) -> str:
    return BARE.sub('', TAG.sub('', text))


def split(sentence: str, mood: str) -> Tuple[str, str]:
    for tag in TAG.findall(sentence) + BARE.findall(TAG.sub('', sentence)):
        if tag.lower() in MOODS:
            mood = tag.lower()
    return mood, strip(sentence).strip()


class TagFilter:
    def __init__(self):
        self._text = ''
        self._shown = ''

    def feed(self, piece: str) -> str:
        self._text += piece
        return self._show(self._text[:self._held_from()])

    def flush(self) -> str:
        return self._show(self._text)

    # Where the part that could still turn into a tag starts
    def _held_from(self) -> int:
        open_tag = OPEN_TAG.search(self._text)
        if open_tag:
            return open_tag.start()
        word = OPEN_WORD.search(self._text)
        if word and any(mood.startswith(word.group(1).lower()) for mood in MOODS):
            return word.start()
        return len(self._text)

    def _show(self, text: str) -> str:
        shown = strip(text)
        new = shown[len(self._shown):]
        self._shown = shown
        return new
