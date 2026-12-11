import difflib
import re
from typing import List, Set

FILLERS = {'um', 'uh', 'hmm', 'hm', 'mm', 'mhm', 'ah', 'oh', 'huh', 'er', 'erm', 'em'}


def words(text: str) -> List[str]:
    # Letters in any language, numbers are left out since she says "1999" and it comes back as "1,999"
    return re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)*", text.lower())


def _real_words(text: str) -> List[str]:
    # Single letters are skipped since "Asuka" tends to come back as "a sucker"
    return [word for word in words(text) if len(word) > 1 and word not in FILLERS]


def _was_heard(word: str, heard: Set[str]) -> bool:
    # Her own voice coming back through the mic gets transcribed a bit off, so close matches count as heard
    return word in heard or bool(difflib.get_close_matches(word, heard, n=1, cutoff=0.8))


def new_words(text: str, heard: Set[str]) -> List[str]:
    return [word for word in _real_words(text) if not _was_heard(word, heard)]


def steady_words(text: str, previous: str, heard: Set[str]) -> Set[str]:
    # The end of a partial is often a guess that the next partial fixes, so a word has to show up in both
    return set(new_words(text, heard)) & set(new_words(previous, heard))


def strip_echo(text: str, heard: Set[str]) -> str:
    # Only her own words come off the front, an "I" or "um" after them is already the user's
    pieces = text.split()
    start = 0
    for i, piece in enumerate(pieces):
        if new_words(piece, heard):
            break
        if _real_words(piece):
            start = i + 1
    return ' '.join(pieces[start:])


def is_echo(text: str, heard: Set[str]) -> bool:
    # With nothing of hers to mix up with, a number on its own like "25" is still the user
    if not heard and re.search(r'\d', text):
        return False
    # A few of her words always come back misheard, like "which" as "witches", so a third of them have to be new
    found = new_words(text, heard)
    return not found or len(found) * 3 < len(_real_words(text))
