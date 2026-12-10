import difflib
import re
from typing import List, Set

FILLERS = {'um', 'uh', 'hmm', 'hm', 'mm', 'mhm', 'ah', 'oh', 'huh', 'er', 'erm', 'em'}


def new_words(text: str, heard: Set[str]) -> List[str]:
    # Her own voice coming back through the mic gets transcribed a bit off, so close matches count as heard
    # Single letters are skipped since "Asuka" tends to come back as "a sucker"
    return [word for word in re.findall(r"[a-z]+(?:'[a-z]+)*", text.lower())
            if len(word) > 1 and word not in FILLERS and word not in heard
            and not difflib.get_close_matches(word, heard, n=1, cutoff=0.8)]


def steady_words(text: str, previous: str, heard: Set[str]) -> Set[str]:
    # The end of a partial is often a guess that the next partial fixes, so a word has to show up in both
    return set(new_words(text, heard)) & set(new_words(previous, heard))


def strip_echo(text: str, heard: Set[str]) -> str:
    words = text.split()
    while words and not new_words(words[0], heard):
        words.pop(0)
    return ' '.join(words)


def is_echo(text: str, heard: Set[str]) -> bool:
    # A few of her words always come back misheard, like "which" as "witches", so a third of them have to be new
    found = new_words(text, heard)
    return not found or len(found) * 3 < len(new_words(text, set()))
