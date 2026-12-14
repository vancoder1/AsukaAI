import re
from typing import List, Optional, Tuple

MOODS = ['happy', 'teasing', 'soft', 'annoyed', 'flustered']
# A mood tag like [teasing] at the start of a sentence
TAG = re.compile(r'\[([a-zA-Z]{1,12})\]\s*')
# The end of a reply that could still turn into a tag
OPEN_TAG = re.compile(r'\[[a-zA-Z]{0,12}$')
# Where a sentence starts, past the spaces
STARTS = re.compile(r'(?:^|[.!?…]["\'”’)\]*]*\s+|\n)\s*')
# The mood as a plain word, like "Soft Hey, you okay?", which the voice would read out
WORD = re.compile(r'(\*{1,2}|\()?([a-zA-Z]+)(\*{1,2}|\))?(\s*[-—–]|[.:,…]+)?(\s+|$)([\w\']*)')
# A sentence start that could still turn into one of those once more of it comes
OPEN_WORD = re.compile(r'(\*{1,2}|\()?([a-zA-Z]{0,9})(\*{1,2}|\))?(\s*[-—–]|[.:,…]+)?\s*[\w\']*')
# How her slips start, "Annoyed whatever" and "Soft hey" are never real sentences
INTERJECTIONS = {'hey', 'oh', 'ooh', 'ugh', 'ok', 'okay', 'whatever', 'wow', 'well', 'yeah', 'yes', 'yep', 'no', 'nope',
                 'hmm', 'ah', 'aw', 'aww', 'seriously', 'fine', 'look', 'listen', 'um', 'uh', 'ha', 'haha', 'oops',
                 'sorry', 'honestly', 'really', 'wait', 'congrats', 'congratulations', 'yay', 'finally', 'geez', 'jeez',
                 'alright', 'dude', 'pfft', 'eh', 'huh'}


def _mood_word(text: str, start: int) -> Optional[Tuple[str, int]]:
    found = WORD.match(text, start)
    if not found or found.group(2).lower() not in MOODS:
        return None
    mood, after = found.group(2).lower(), found.group(6)
    if not after:
        is_label = True
    elif found.group(1) or found.group(3) or found.group(4) or after.lower() in INTERJECTIONS:
        is_label = True
    else:
        # Happy Monday and Happy Gilmore are real, Soft Hey isn't
        is_label = after[0].isupper() and mood != 'happy'
    return (mood, found.start(6) if after else found.end()) if is_label else None


def _mood_words(text: str) -> List[Tuple[int, int, str]]:
    found = []
    for start in STARTS.finditer(text):
        word = _mood_word(text, start.end())
        if word:
            found.append((start.end(), word[1], word[0]))
    return found


def strip(text: str) -> str:
    text = TAG.sub('', text)
    for start, end, _ in reversed(_mood_words(text)):
        # 'Soft hey' leaves a sentence starting with hey
        text = text[:start] + text[end:end + 1].upper() + text[end + 1:]
    return text


def split(sentence: str, mood: str) -> Tuple[str, str]:
    for tag in TAG.findall(sentence) + [word for _, _, word in _mood_words(TAG.sub('', sentence))]:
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
        text = TAG.sub('', self._text[:open_tag.start()] if open_tag else self._text)
        return self._show(text[:self._undecided_from(text)])

    def flush(self) -> str:
        return self._show(TAG.sub('', self._text))

    # Shown only once it's sure, or a mood word would flash up and then go away
    def _undecided_from(self, text: str) -> int:
        start = list(STARTS.finditer(text))[-1].end()
        rest = OPEN_WORD.fullmatch(text, start)
        if rest and any(mood.startswith(rest.group(2).lower()) for mood in MOODS):
            return start
        return len(text)

    def _show(self, text: str) -> str:
        shown = strip(text)
        new = shown[len(self._shown):]
        self._shown = shown
        return new
