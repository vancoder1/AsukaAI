import re
from typing import List, Optional, Tuple

MOODS = ['happy', 'teasing', 'soft', 'annoyed', 'flustered']
# Where an action she made up starts, a bracket inside a sentence can be real
NEW_SENTENCE = r'(?:^|(?<=[\n\]])|(?<=[.!?…"”\]\s]\s))'
# A mood tag like [teasing], or an action she made up like [pausing Spotify]
TAG = re.compile(rf'(?:\[(?=[a-zA-Z]{{1,12}}\])|{NEW_SENTENCE}\[)([^\[\]\n]{{1,200}})\]\s*')
# The end of a reply that could still turn into one of those
OPEN_TAG = re.compile(rf'(?:\[[a-zA-Z]{{0,12}}|{NEW_SENTENCE}\[[^\[\]\n]{{0,200}})\Z')
# Where a sentence starts, past the spaces
STARTS = re.compile(r'(?:^|[.!?…]["\'”’)\]*]*\s+|\n)\s*')
# The mood as a plain word like "Soft Hey, you okay?", which the voice reads out
WORD = re.compile(r'(\*{1,2}|\()?([a-zA-Z]+)(\s*(?:[-—–]+|[.:,…]+))?(\*{1,2}|\))?(\s*(?:[-—–]+|[.:,…]+))?(\s+|$)'
                  r'([\w\']*)')
# A sentence start that could still turn into one of those once more of it comes
OPEN_WORD = re.compile(rf'(\*{{1,2}}|\()?([a-zA-Z]{{0,{max(map(len, MOODS))}}})(\s*(?:[-—–]+|[.:,…]+))?(\*{{1,2}}|\))?'
                       r'(\s*(?:[-—–]+|[.:,…]+))?\s*[\w\']*')
PAIRS = {'': '', '*': '*', '**': '**', '(': ')'}
# Only ever how her slips start, "Soft hey" and "Annoyed whatever" aren't real sentences
INTERJECTIONS = {'hey', 'oh', 'ooh', 'ugh', 'ok', 'okay', 'whatever', 'wow', 'yeah', 'yep', 'nope', 'hmm', 'ah', 'aw',
                 'aww', 'um', 'uh', 'ha', 'haha', 'oops', 'yay', 'geez', 'jeez', 'pfft', 'eh', 'huh', 'seriously',
                 'congrats'}
# Happy Monday is real, Happy That's great isn't
HAPPY_STARTS = {'i', "i'm", 'you', "you're", 'that', "that's", 'we', 'this', "it's", 'yes', 'no', 'finally', 'great',
                'congratulations'}


def _is_label(found: re.Match, text: str) -> bool:
    mood, after = found.group(2).lower(), found.group(7)
    separator = ((found.group(3) or '') + (found.group(5) or '')).strip()
    if found.group(1):
        return True
    if not after:
        # Alone on its line, but "Annoyed." is a real answer and an emoji can follow Happy
        return found.end() == len(text) and not separator
    if separator.startswith((':', '-', '—', '–')) or after.lower() in INTERJECTIONS:
        return True
    return after[0].isupper() and (mood != 'happy' or after.lower() in HAPPY_STARTS)


def _mood_word(text: str, start: int) -> Optional[Tuple[str, int]]:
    found = WORD.match(text, start)
    if not found or found.group(2).lower() not in MOODS:
        return None
    # Like *Soft smile*, an action and not her mood
    if PAIRS[found.group(1) or ''] != (found.group(4) or ''):
        return None
    if not _is_label(found, text):
        return None
    return found.group(2).lower(), found.start(7) if found.group(7) else found.end()


def _mood_words(text: str) -> List[Tuple[int, int, str]]:
    found = []
    for start in STARTS.finditer(text):
        word = _mood_word(text, start.end())
        if word:
            found.append((start.end(), word[1], word[0]))
    return found


# Like "Soft." on its own, cut off from the sentence it starts
def is_mood_word(text: str) -> bool:
    found = WORD.fullmatch(TAG.sub('', text).strip())
    return bool(found) and found.group(2).lower() in MOODS and not found.group(7)


# What comes next still belongs to the mood word or the tag at the end
def is_unfinished(text: str) -> bool:
    return is_mood_word(text) or bool(OPEN_TAG.search(text))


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
        starts = [start.end() for start in STARTS.finditer(text)]
        for i, start in enumerate(starts):
            rest = OPEN_WORD.fullmatch(text, start)
            if rest and any(mood.startswith(rest.group(2).lower()) for mood in MOODS):
                # "Soft. " waits for the word after it, even when that one is still open too, like So
                while i and is_mood_word(text[starts[i - 1]:starts[i]]):
                    i -= 1
                return starts[i]
        return len(text)

    def _show(self, text: str) -> str:
        shown = strip(text)
        new = shown[len(self._shown):]
        self._shown = shown
        return new
