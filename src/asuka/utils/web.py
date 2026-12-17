import datetime
import re
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Dict, List, Set
from xml.etree import ElementTree

import httpx

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

WIKIPEDIA_URL = 'https://en.wikipedia.org/w/api.php'
# Wikipedia is quicker to block programs that don't say where they're from
USER_AGENT = 'AsukaAI (https://github.com/vancoder1/AsukaAI)'
NEWS_URL = 'https://news.google.com/rss/search'
# Said in almost any question, so they don't tell what it's about
COMMON = set('a an the is are was were do does did how when who what where which why of in on to for and or much many long '
             'old tall far big it this that there has have had be been will latest last next about me my you your come came '
             'out get got now today'.split())
ARTICLES = 3
# Characters of each that go to the model
INTRO = 1800
PARAGRAPH = 600
PARAGRAPHS = 4
HEADLINES = 12


def _words(text: str) -> Set[str]:
    return {word.rstrip('s') for word in re.findall(r'\w+', text.lower()) if word not in COMMON}


def _get(url: str, **params: object) -> httpx.Response:
    response = httpx.get(url, params=params, headers={'User-Agent': USER_AGENT}, timeout=6, follow_redirects=True)
    response.raise_for_status()
    return response


def _search(question: str, limit: int, **params: object) -> List[Dict[str, Any]]:
    terms = ' '.join(word for word in re.findall(r"[\w'-]+", question) if word.lower() not in COMMON)
    found = _get(WIKIPEDIA_URL, action='query', format='json', formatversion=2, generator='search', gsrlimit=limit,
                 gsrsearch=terms or question, prop='extracts', explaintext=1, **params).json()
    return sorted(found.get('query', {}).get('pages', []), key=lambda page: page['index'])


# How the best articles start, The Hobbit can be the book or the movies
def _wikipedia(question: str) -> str:
    return '\n\n'.join(f"{page['title']}: {page.get('extract', '')[:INTRO]}" for page in _search(question, ARTICLES, exintro=1))


# The paragraphs of the best article that are the closest to the question
def _details(question: str) -> str:
    found = []
    for page in _search(question, 1):
        wanted = _words(question) - _words(page['title'])
        lines = sorted(page.get('extract', '').splitlines(), key=lambda line: len(wanted & _words(line)), reverse=True)
        found += [line[:PARAGRAPH] for line in lines[:PARAGRAPHS] if wanted & _words(line)]
    return '\n'.join(found)


def _news(question: str) -> str:
    feed = ElementTree.fromstring(_get(NEWS_URL, q=question, hl='en-US', gl='US', ceid='US:en').content)
    items = [(parsedate_to_datetime(item.findtext('pubDate')).astimezone(), item.findtext('title')) for item in feed.iter('item')]
    return '\n'.join(f'{day:%B %d, %Y}: {title}' for day, title in sorted(items[:HEADLINES], reverse=True))


def _try(source: Callable[[str], str], question: str) -> str:
    try:
        return source(question)
    # A broken answer comes back as one of the last three
    except (httpx.HTTPError, ElementTree.ParseError, ValueError, KeyError, TypeError) as e:
        logger.error(f'Failed to look it up with {source.__name__[1:]}: {e}')
        return ''


# What Wikipedia and the news say about it, empty when neither has anything
def read_up(question: str) -> str:
    with ThreadPoolExecutor() as pool:
        wikipedia, details, news = pool.map(lambda source: _try(source, question), (_wikipedia, _details, _news))
    if not wikipedia and not details and not news:
        return ''
    return (f'Today is {datetime.date.today():%A, %B %d, %Y}.\n\nWikipedia:\n{wikipedia or "nothing"}\n\n{details}\n\n'
            f'News headlines, newest first:\n{news or "nothing"}')
