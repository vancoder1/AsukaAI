import datetime
import difflib
import json
import os
import re
import sys
import threading
import time
import webbrowser
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
from urllib.parse import quote_plus, unquote

import httpx
import mss
import mss.tools

from asuka import console
from asuka import memory
from asuka.memory import Chat
from asuka.utils import config
from asuka.utils import logging_config as lc
from asuka.utils import offline
from asuka.utils import weather
from asuka.utils import web

logger = lc.configure_logger(__name__)

CITY = config.get('senses.city')

# What they said last, the actions in it and what she answered
Exchange = Tuple[str, List[Dict[str, Any]], str]

# These move a window, so it has to be open already
PLACES = ('front', 'minimize', 'maximize', 'left', 'right')
BRIGHTNESS = ('brightness_up', 'brightness_down', 'set_brightness')
ACTIONS = {
    'pause': 'pause the music or video that is playing',
    'play': 'resume playing, or play a song, artist or video they name, on YouTube too (its name in what)',
    'next': 'skip to the next song',
    'previous': 'go back to the previous song',
    'volume_up': 'make the sound louder',
    'volume_down': 'make the sound quieter',
    'set_volume': 'set the volume to a number (put it in level)',
    'mute': 'mute the sound',
    'unmute': 'unmute the sound',
    'open': 'open an app, game, folder or website (its name in what)',
    'close': 'close an app or game (its name in what)',
    'look_up': 'find out something online and tell them, like news, prices, scores, release dates or anything they want looked '
               'up (the full question in what)',
    'forecast': 'tell them the weather of a later day or another city (the city in what if they name one, the day in when)',
    'search': 'open a web search in their browser (the search words in what)',
    'search_youtube': 'search YouTube without playing anything (the search words in what)',
    'timer': 'start a timer (how long in when, a name for it in what)',
    'reminder': 'remind them of something later (what to remind in what, the time or delay in when)',
    'cancel_timer': 'cancel a timer, reminder or alarm',
    'timers': 'tell them what timers and reminders are set and how long is left',
    'lock': 'lock the computer',
    'sleep': 'put the computer to sleep',
    'screenshot': 'take a screenshot',
    'show_desktop': 'minimize all windows to show the desktop',
    'front': 'bring the window of an app that is already open to the front, or switch to it (its name in what)',
    'minimize': 'minimize the window of an app (its name in what)',
    'maximize': 'make the window of an app full size (its name in what)',
    'left': 'put the window of an app on the left half of the screen (its name in what)',
    'right': 'put the window of an app on the right half of the screen (its name in what)',
    'brightness_up': 'make the screen brighter',
    'brightness_down': 'make the screen darker',
    'set_brightness': 'set the screen brightness to a number (put it in level)',
    'save_routine': 'remember what to do when they say a name from now on (the name in what), followed by the actions it does',
    'routine': 'start a routine they saved before (its name in what)',
    'delete_routine': 'forget a routine they saved (its name in what)',
    'routines': 'tell them what routines they have or what one does',
}
# Only works on Windows so far
if sys.platform != 'win32':
    ACTIONS = {name: meaning for name, meaning in ACTIONS.items() if name not in PLACES}
# macOS has no command for it without extra tools
if sys.platform == 'darwin':
    ACTIONS = {name: meaning for name, meaning in ACTIONS.items() if name not in BRIGHTNESS}
EXAMPLES = [
    ('could you pause it', {'action': 'pause'}),
    ('I paused my show earlier',),
    ('open notepad please', {'action': 'open', 'what': 'Notepad'}),
    ("I'm heading to bed",),
    ('start Hades', {'action': 'open', 'what': 'Hades'}),
    ('remind me to call Sam at 5', {'action': 'reminder', 'what': 'call Sam', 'when': 'at 5'}),
    ('remind me of your favorite movie',),
    ('turn it up to 70', {'action': 'set_volume', 'level': 70}),
    ('the movie was way too loud',),
    ("stop it, you're so mean",),
    ('turn the heating up, I am cold',),
    ('open Word, dim the screen and set a timer for 5 minutes', {'action': 'open', 'what': 'Word'},
     {'action': 'brightness_down'}, {'action': 'timer', 'when': '5 minutes'}),
    ('when I say nap time, mute the sound and lock the screen', {'action': 'save_routine', 'what': 'nap time'},
     {'action': 'mute'}, {'action': 'lock'}),
    ('open Maps and put it on the right', {'action': 'open', 'what': 'Maps'}, {'action': 'right', 'what': 'Maps'}),
    ('did the new Zelda get a release date?', {'action': 'look_up', 'what': 'release date of the new Zelda'}),
    ('is it going to rain on friday', {'action': 'forecast', 'when': 'friday'}),
    ('how warm is it in Rome', {'action': 'forecast', 'what': 'Rome'}),
    ('want to play chess with me?',),
]


def _example(said: str, *commands: Dict[str, Any]) -> str:
    filled = [{'action': '', 'what': '', 'when': '', 'level': None, **command} for command in commands]
    return f'"{said}" -> {json.dumps({"actions": filled})}'


COMMAND_PROMPT = (
    "You sort what the user just said to Asuka, the companion who lives on their computer. Pick an action only "
    "when they ask or tell her to do it on the computer now. When they ask for more than one, list them all in the "
    "order they said them. Leave the list empty when they talk about themselves or the past, say how something is or "
    "was, ask her to do something herself like sing or talk, ask something she can just answer, like the weather or "
    "the time, or use the word in another sense.\n\nActions:\n"
    + '\n'.join(f'{name}: {meaning}' for name, meaning in ACTIONS.items()) +
    '\n\nExamples:\n' + '\n'.join(_example(said, *commands) for said, *commands in EXAMPLES
                                if all(command['action'] in ACTIONS for command in commands)) +
    '\n\n{known}The user said: "{text}"')
# Goes in right before what they said, when it could be about the last thing
FOLLOW_UP = ('Just before this the user said "{said}", these were the actions: {did}, and Asuka answered "{reply}". When they '
             'say yes to something she offered to do on the computer, pick that action. When they want more of the same, or '
             'the same for something else, pick the same action again. When they say no, only thank her or just talk, '
             'leave the list empty.\n\n')
COMMAND_SCHEMA = {
    'type': 'object',
    'properties': {'actions': {'type': 'array', 'maxItems': 8, 'items': {
        'type': 'object',
        'properties': {
            'action': {'type': 'string', 'enum': list(ACTIONS)},
            'what': {'type': 'string'},
            'when': {'type': 'string'},
            'level': {'type': ['integer', 'null']},
        },
        'required': ['action', 'what', 'when', 'level'],
    }}},
    'required': ['actions'],
}
LOOK_UP = (r"look (it |that |this )?up|find out|(look|check) online|news|headlines?|price|costs?|"
           r"how much (is|are|does|do)|score|who won|did \w+( \w+)? win|release date|(come|comes|coming) out|latest")
FORECAST = (r"forecast|(will|going to|gonna) (it )?(rain|snow)|umbrella|"
            r"(weather|cold|hot|warm)\b.*\b(tomorrow|tonight|weekend|week|\w+day|in \w+)")
DAY = re.compile(r'\b((this|next|on|the|day|after) )*(today|tonight|tomorrow|week|weekend|(mon|tues|wednes|thurs|fri|satur|sun)day|here|outside)\b', re.I)
# Only what gets past this goes to the model, so plain chat isn't any slower
WORDS = re.compile(
    r"\b(pause|unpause|put on|reminders|resume|stop|play|skip|next|previous|last song|go back|volume|loud|louder|"
    r"quiet|quieter|turn (it|the \w+|that|this) (up|down)|turn (up|down)|mute|unmute|sound|open|launch|start|"
    rf"fire up|run|go to|close|quit|exit|kill|shut|search|google|youtube|timers?|remind|reminder|alarms?|{LOOK_UP}|{FORECAST}|"
    r"music back on|(continue|keep playing) (the |my )?music|"
    r"how long is left|time left|how much time|turn ((it|that|this|the \w+) )?off|dim|"
    r"routines?|(when|whenever|if|time) i say|\w+ mode|wake me|cancel|never mind|lock|sleep|"
    r"screenshot|desktop|minimize|maximize|full ?screen|(left|right) (side|half)|(on|to) the (left|right)|"
    r"side by side|switch|in front|to the front|bring (up|back)|brightness|brighter|darker|dimmer)\b", re.I)
# The model sometimes takes 'lock in', 'going to sleep' or 'stop it' to her for these
SURE = {'look_up': re.compile(rf'\b({LOOK_UP})\b', re.I),
        'forecast': re.compile(rf'\b({FORECAST})\b', re.I),
        'save_routine': re.compile(r'\b(i say|routine|mode|means?|call it)\b', re.I),
        'lock': re.compile(r'\block\b.*\b(computer|pc|laptop|screen|it|everything)\b|^\W*lock\W*$', re.I),
        'cancel_timer': re.compile(r'\b(cancel|timers?|remind\w*|alarms?|wake me)\b', re.I),
        'sleep': re.compile(r'\b(computer|pc|laptop|sleep mode|hibernate)\b', re.I),
        'pause': re.compile(r'\bpause\b|\b(stop|turn off|shut off|kill)\b.*\b(music|song|video|track|this|that|'
                           r'playing|spotify|youtube|sound|it off)\b', re.I)}
OFFER = re.compile(r"\b(want me to|should i|shall i|i (could|can)|let me|want (a|some)|need me to|like me to)\b", re.I)
# The model takes the thanks in 'yes, thanks' for the end of it
YES_THANKS = re.compile(r'^(\W*(?:yes|yeah|yep|yup|sure|ok|okay)\b.*)\b(?:thanks|thank you)\b', re.I)
# Longer ones are about something else, or say all of it again
FOLLOW_UP_WORDS = 8
# Playing with her, not the music, when they name no song
TOGETHER = re.compile(r'\b(we|us|let.?s)\b.*\bplay\b|\bgames?\b', re.I)
# Which timers they mean, what's left without these is its name
KIND = re.compile(r'\b(all|both|every|everything|timers?|reminders?|alarms?)\b', re.I)
SEVERAL = re.compile(r'\b(all|both|every|everything|timers|reminders|alarms)\b', re.I)
EVERYTHING = re.compile(r'\bminimize (everything|all)\b', re.I)
# Names too vague to open or close anything by
VAGUE = {'', 'me', 'it', 'this', 'that', 'game', 'the game', 'app', 'the app', 'something', 'window', 'this window',
         'the window', 'program', 'this app', 'this game', 'page', 'website', 'site', 'tab', 'link'}
# Only what she found goes into the chat, the pages themselves would fill it up
ANSWER_PROMPT = ('{found}\n\nAnswer the question in one or two short sentences, only from what is above and never from '
                 'memory. The newest wins when they disagree. Say the names, dates and numbers, but not where they are from. '
                 'Only a direct answer counts, a headline that is only related does not. When there is none, the answer is '
                 'unknown.\n\nQuestion: {question}')
ANSWER_SCHEMA = {'type': 'object', 'properties': {'answer': {'type': 'string'}}, 'required': ['answer']}
UNKNOWN = re.compile(r'\bunknown\b|\bnot (state|specif|mention|say)|provided text', re.I)
# What they call the music that was already on
MUSIC = {'', 'music', 'the music', 'my music', 'some music'}
# Without 'the' in front, 'close the game' means whatever is in front
THIS = {'', 'it', 'this', 'that', 'window', 'this window', 'game', 'this game', 'app', 'this app', 'everything'}
FOLDERS = {'downloads': 'Downloads', 'download': 'Downloads', 'documents': 'Documents', 'pictures': 'Pictures',
           'photos': 'Pictures', 'music': 'Music', 'videos': 'Videos', 'desktop': 'Desktop', 'home': ''}
# Steps of 10% feel like one press of the volume keys, only bigger
STEP = 10
# Seconds an app gets to show up before its window can be moved, and between looks for it
OPEN_WAIT = 5
OPEN_GAP = 0.25
# Seconds after which one that went off counts as late, like after the computer slept
LATE = 60
NUMBERS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9,
           'ten': 10, 'eleven': 11, 'twelve': 12, 'thirteen': 13, 'fourteen': 14, 'fifteen': 15, 'sixteen': 16,
           'seventeen': 17, 'eighteen': 18, 'nineteen': 19, 'twenty': 20, 'thirty': 30, 'forty': 40, 'fifty': 50,
           'sixty': 60, 'seventy': 70, 'eighty': 80, 'ninety': 90}
UNITS = {'h': 3600, 'm': 60, 's': 1}
LENGTH = re.compile(r'(\d+(?:\.\d+)?)[\s-]*(hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b( and a half)?')
DAYS = re.compile(r'(\d+(?:\.\d+)?)[\s-]*(day|week)s?\b( and a half)?')
LOOSE_TIME = re.compile(r'\d|\b(morning|afternoon|evening|night|tonight)\b')
# She can't read real dates or thousands, so she asks instead of taking it for today
DATE = re.compile(r'\b(\d+(st|nd|rd|th)|\d+/\d+|(jan|feb|apr|jun|jul|aug|sep|oct|nov|dec)[a-z]*|mar(ch)?|may|'
                  r'months?|years?|weekend|next week|thousand)\b')
CLOCK = re.compile(r'(?:\bat\s+|^\s*)(\d{1,2})(?:[:.]([0-5]\d))?\s*(a\.?\s?m\b\.?|p\.?\s?m\b\.?|o\'?clock)?|'
                   r'\b(noon|midnight)\b')
WEEKDAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
ABOUT = ("When they ask, you can also do things on their computer: play, pause and skip their music, change the "
         "volume and the screen brightness, open and close apps, games and websites, "
         + ('move windows around, ' if 'front' in ACTIONS else '') +
         "search the web, look things up and check the forecast, set timers and reminders, take a screenshot, show the "
         "desktop, lock the computer or put it to sleep, and save a few of these as a routine with its own name. You never "
         "do these on your own. When one would clearly help with what they just said, ask first, like \"Want me to dim the "
         "screen?\"")
if 'set_brightness' not in ACTIONS:
    ABOUT = ABOUT.replace(' and the screen brightness', '').replace('dim the screen', 'pause the music')
ABOUT_OFFLINE = (ABOUT.replace('apps, games and websites', 'apps and games')
                 .replace(' search the web, look things up and check the forecast,', '') +
                 " You're kept offline, so you can't open websites, look things up or check the weather or the news. If "
                 "they want that, tell them you're offline instead of making it up.")


def _words_to_digits(text: str) -> str:
    def number(found: re.Match) -> str:
        return str(sum(NUMBERS[word] for word in re.split('[ -]', found.group(0))))

    def hundreds(found: re.Match) -> str:
        return str((1 if found.group(1) == 'a' else int(found.group(1))) * 100 + int(found.group(2) or 0))
    text = re.sub(rf"\b({'|'.join(NUMBERS)})([ -]({'|'.join(list(NUMBERS)[:9])}))?\b", number, text)
    # At nine hundred and eighteen hundred hours are times
    text = re.sub(r'(?<!\bat )\b(\d+|a) hundred\b(?! hours)(?:(?: and)? (\d+)\b)?', hundreds, text)
    text = re.sub(r"\b12(:00)?( o'?clock)? (?=(noon|midday|midnight)\b)", 'at ', text).replace('at midday', 'at noon')
    text = re.sub(r'\bhalf an? hour\b', '30 minutes', text)
    text = re.sub(r'\bhalf an? day\b', '12 hours', text)
    text = re.sub(r'\b3 quarters of an hour\b', '45 minutes', text)
    text = re.sub(r'\b(a )?quarter of an hour\b', '15 minutes', text)
    text = re.sub(r'\b((the|a) )?day after tomorrow\b', '2 days', text)
    text = re.sub(r'\b(\d+) and a half (?=hour|minute|day|week)', r'\1.5 ', text)
    return re.sub(r'\ban? (hour|minute|second|day|week)', r'1 \1', text)


def _clock(found: re.Match, text: str, now: datetime.datetime, day: datetime.date) -> datetime.datetime:
    if found.group(4):
        hour, minute = (12 if found.group(4) == 'noon' else 0), 0
    else:
        hour, minute = int(found.group(1)) % 24, int(found.group(2) or 0)
    # o'clock says nothing about am or pm
    half = (found.group(3) or '').replace('.', '').replace(' ', '').removesuffix("o'clock").removesuffix('oclock')
    if half == 'pm' and hour < 12:
        hour += 12
    elif half == 'am' and hour == 12:
        hour = 0
    morning = re.search(r'\bmorning\b', text)
    twelve = hour == 12 and not half and not found.group(4)
    named_day = "tomorrow|" + "|".join(WEEKDAYS)
    evening_midnight = twelve and not morning and re.search(rf'\b(?:this|in the|{named_day}) evening\b', text)
    if twelve and (morning or evening_midnight):
        hour = 0
    # Without am or pm, 3 is most likely the afternoon, 9 and 12 whichever comes next
    guess = not half and 0 < hour <= 12 and not found.group(4) and not morning
    night = re.search(r'\b(tonight|night)\b(?! shift)', text)
    past_midnight = night and half != 'pm' and found.group(4) != 'noon' and hour in (0, 1, 2, 3, 12)
    if past_midnight:
        hour, guess = hour % 12, False
    elif guess and (hour < 7 or night or re.search(r'\b(evening|afternoon)\b', text)):
        # Late in the evening, 4 tonight is the early morning
        hour, guess = hour % 12 + 12, bool(night) and hour < 7
    days = re.search(rf"\b({named_day})\b", text)
    if days:
        ahead = 1 if days.group(1) == 'tomorrow' else (WEEKDAYS.index(days.group(1)) - now.weekday()) % 7 or 7
        # Friday night at 1 is already Saturday
        if past_midnight and not evening_midnight and f'{days.group(1)} night' in text:
            ahead += 1
        day += datetime.timedelta(days=ahead)
    tonight_midnight = past_midnight and hour == 0 and day == now.date() and re.search(r'\btonight\b', text)
    if evening_midnight or tonight_midnight:
        day += datetime.timedelta(days=1)
    due = datetime.datetime.combine(day, datetime.time(hour, minute))
    while due <= now:
        due += datetime.timedelta(hours=12 if guess else 24)
    return due


# In seconds, 0 when there is none
def _length(text: str) -> float:
    return sum((float(number) + (0.5 if half else 0)) * UNITS[unit[0]] for number, unit, half in LENGTH.findall(text))


def due_time(when: str, now: datetime.datetime) -> Optional[datetime.datetime]:
    text = _words_to_digits(when.lower())
    text = re.sub(r"\bhalf past midnight\b", "at 00:30", text)
    text = re.sub(r"\bhalf past noon\b", "at 12:30 pm", text)
    if DATE.search(text):
        return None
    days = sum((float(number) + (0.5 if half else 0)) * (7 if unit == 'week' else 1)
               for number, unit, half in DAYS.findall(text))
    text = DAYS.sub('', text)
    seconds = _length(text)
    # Like in 2 days in the morning, there she has to ask when
    if days and not seconds and not CLOCK.search(text) and LOOSE_TIME.search(text):
        return None
    try:
        later = now + datetime.timedelta(days=days, seconds=seconds)
    except OverflowError:
        return None
    found = None if seconds else CLOCK.search(text)
    if found:
        return _clock(found, text, now, later.date())
    return later if later > now else None


# Like 10 minutes, or 10 minute when it goes before a word like timer
def length_text(seconds: float, before_word: bool = False) -> str:
    seconds = round(seconds)
    parts = [(seconds // 3600, 'hour'), (seconds % 3600 // 60, 'minute'), (seconds % 60, 'second')]
    said = [f"{count} {unit}{'s' if count != 1 and not before_word else ''}" for count, unit in parts if count]
    return ' and '.join(said) or '0 seconds'


def clock_text(due: datetime.datetime, now: datetime.datetime) -> str:
    clock = due.strftime('%I:%M %p').lstrip('0')
    if due.date() == now.date():
        return clock
    if due.date() == now.date() + datetime.timedelta(days=1):
        return f'tomorrow at {clock}'
    if due.date() > now.date() + datetime.timedelta(days=6):
        return f'{due:%A, %B} {due.day} at {clock}'
    return f"{due.strftime('%A')} at {clock}"


def _simple(text: str) -> str:
    return re.sub(r'[^a-z0-9]', '', text.lower())


# The closest name, by whole words first, then letters close enough for a misheard word
def best_match(name: str, names: List[str]) -> Optional[str]:
    wanted = _simple(name)
    if len(wanted) < 3:
        return None
    words = re.findall(r'[a-z0-9]+', name.lower())
    best, best_score = None, 0.0
    for candidate in names:
        simple = _simple(candidate)
        if simple == wanted:
            return candidate
        own = re.findall(r'[a-z0-9]+', candidate.lower())
        inside = any(own[i:i + len(words)] == words for i in range(len(own)))
        # Shorter names win, Minecraft is more likely the launcher than Minecraft Dungeons II
        # google.com is the website, not Google Chrome
        close = 0.0 if '.' in name else difflib.SequenceMatcher(None, wanted, simple).ratio()
        score = 1 + len(words) / len(own) if inside else close
        if score > best_score:
            best, best_score = candidate, score
    # Teams and Steam are exactly this close
    return best if best_score > 0.8 else None


def _url(name: str) -> Optional[str]:
    name = re.sub(' dot ', '.', name.strip(), flags=re.I)
    if re.fullmatch(r'(https?://)?[\w-]+(\.[\w-]+)+(/\S*)?', name, re.I):
        return name if re.match('https?://', name, re.I) else f'https://{name}'
    return None


# DuckDuckGo always finds something, only a front page or the name in the address counts
def _site(name: str) -> Optional[str]:
    try:
        page = httpx.get('https://duckduckgo.com/', params={'q': f'!ducky {name}'}, timeout=5,
                         headers={'User-Agent': 'Mozilla/5.0'}).text
    except httpx.HTTPError as e:
        logger.error(f'Failed to look for the website: {e}')
        return None
    found = re.search(r'url=(?:/l/\?uddg=)?([^&"\']+)', page)
    if not found:
        return None
    url = unquote(found.group(1))
    host, _, path = re.sub(r'^https?://', '', url.lower()).partition('/')
    host = host.split('.')
    words = re.findall(r'[a-z0-9]+', name.lower())
    named = _simple(name) in host or (set(words) & set(host) and set(words) <= {*host, *re.findall(r'[a-z0-9]+', path)})
    # Gmail is mail.google.com/mail
    return url if named or not path or 'google' in host else None


def _folder(name: str) -> str:
    if sys.platform == 'win32':
        from asuka.utils import windows_folders
        if name in windows_folders.CSIDL:
            return windows_folders.find(windows_folders.CSIDL[name])
    return os.path.join(os.path.expanduser('~'), name)


def _first_video(query: str) -> Optional[str]:
    try:
        page = httpx.get('https://www.youtube.com/results', params={'search_query': query}, timeout=5,
                         headers={'Accept-Language': 'en'}).text
    except httpx.HTTPError as e:
        logger.error(f'Failed to search YouTube: {e}')
        return None
    found = re.search(r'"videoId":"([\w-]{11})"', page)
    return f'https://www.youtube.com/watch?v={found.group(1)}' if found else None


def _meant(command: Dict[str, Any], text: str) -> bool:
    action = command['action']
    if action in SURE and not SURE[action].search(text):
        return False
    return action != 'play' or bool(command['what'].strip()) or not TOGETHER.search(text)


def _timer_name(what: str) -> str:
    return re.sub(r'\b(the|my|of|them|one|for|and|to)\b', '', KIND.sub('', what.lower())).strip()


# 'Turn the brightness up to 80' comes back as brightness_up with level 80
def _corrected(command: Dict[str, Any], text: str) -> Dict[str, Any]:
    if command['action'] == 'minimize' and EVERYTHING.search(f"minimize {command['what'] or text}"):
        return {**command, 'action': 'show_desktop'}
    if command['action'] == 'cancel_timer' and not _timer_name(command['what']):
        return {**command, 'what': ' '.join(KIND.findall(text)) or command['what']}
    name = re.sub('_(up|down)$', '', command['action'])
    if name == command['action'] or not re.search(rf"\bto {command['level']}\b", _words_to_digits(text.lower())):
        return command
    return {**command, 'action': f'set_{name}'}


# A model in the cloud can leave parts out or write the level as text
def _filled_in(command: Dict[str, Any]) -> Dict[str, Any]:
    level = re.search(r'-?\d+', str(command.get('level')))
    return {'action': command['action'], 'what': str(command.get('what') or ''), 'when': str(command.get('when') or ''),
            'level': int(level.group()) if level else None}


def follows_up(text: str, before: Exchange) -> bool:
    _, did, reply = before
    return 0 < len(text.split()) <= FOLLOW_UP_WORDS and bool(did or OFFER.search(reply) and WORDS.search(reply))


def find_commands(chat: Chat, text: str, routines: Iterable[str] = (), before: Optional[Exchange] = None) -> List[Dict[str, Any]]:
    known = f"Their routines: {', '.join(routines)}\n\n" if routines else ''
    heard = text
    if before:
        said, did, reply = before
        known += FOLLOW_UP.format(said=said.replace('"', "'"), did=json.dumps(did), reply=reply.replace('"', "'"))
        # A yes has none of the words itself
        heard = f'{said} {reply} {text}'
        if OFFER.search(reply):
            text = YES_THANKS.sub(r'\1please', text)
    prompt = COMMAND_PROMPT.replace('{known}', known).replace('{text}', text.replace('"', "'"))
    answer = json.loads(chat(prompt, COMMAND_SCHEMA, 400))
    commands = [_filled_in(command) for command in answer['actions'] if command['action'] in ACTIONS]
    return [_corrected(command, text) for command in commands if _meant(command, heard)]


def about() -> str:
    return ABOUT_OFFLINE if offline.active else ABOUT


def _routine_name(what: str) -> str:
    return re.sub(r'\b(the|my|a|routine)\b|[^\w\s]', '', what.lower()).strip()


def _step_text(step: Dict[str, Any]) -> str:
    parts = (step['action'].replace('_', ' '), step['what'], step['level'], step['when'])
    return ' '.join(str(part) for part in parts if part not in ('', None))


# The days they asked about, from a list that starts today
def _wanted_days(days: List[str], when: str) -> List[str]:
    when = when.lower()
    named = [day for day in (days[1:] if 'next' in when else days[:7]) if day.split()[0].lower() in when]
    if 'weekend' in when:
        named = [day for day in days if day.startswith(('Saturday', 'Sunday'))]
    if 'tomorrow' in when:
        named = [days[2] if 'after tomorrow' in when else f'tomorrow, {days[1]}']
    if re.search(r'\b(today|tonight|now)\b', when):
        named = [f'today, {days[0]}']
    return named or (days[:7] if when else days[:3])


# The window in front, not an app by its name
def _is_this(what: str) -> bool:
    return what.lower().removeprefix('the ') in THIS


# 'Close this' is about what's in front now, not what she is about to open
def _turn(command: Dict[str, Any]) -> int:
    if command['action'] == 'show_desktop':
        return 0
    if command['action'] in PLACES:
        return 0 if _is_this(command['what']) else 2
    return 0 if command['action'] == 'close' and _is_this(command['what']) else 1


class Timer:
    def __init__(self, what: str, due: datetime.datetime, reminder: bool, length: float):
        self.what = what
        self.due = due
        self.reminder = reminder
        self.length = length
        self.thread: Optional[threading.Timer] = None

    def done_text(self, now: datetime.datetime) -> str:
        late = (now - self.due).total_seconds() > LATE
        meant = f', it was meant for {clock_text(self.due, now)}' if late else ''
        if self.reminder:
            return (f'Reminder: {self.what}' if self.what else 'A reminder is due now') + meant
        name = f' for {self.what}' if self.what else ''
        return f"The {length_text(self.length, True)} timer{name} {'is over' if late else 'just went off'}{meant}"

    def left_text(self, now: datetime.datetime) -> str:
        if self.reminder:
            return f"a reminder to {self.what or 'something'} {clock_text(self.due, now)}"
        name = f' for {self.what}' if self.what else ''
        return f'a timer{name} with {length_text((self.due - now).total_seconds())} left'


class Actions:
    def __init__(self, on_alarm: Callable[[str], None], path: str):
        self.on_alarm = on_alarm
        self.path = path
        self.control = self._initialize_control()
        self.timers: List[Timer] = []
        self.routines: Dict[str, List[Dict[str, Any]]] = {}
        self._later: Optional[Callable[[], None]] = None
        self._did: List[Dict[str, Any]] = []
        self._chat: Optional[Chat] = None
        self._timers_lock = threading.Lock()

    def _initialize_control(self) -> Any:
        if sys.platform == 'win32':
            from asuka.utils import windows_control as control
        elif sys.platform == 'darwin':
            from asuka.utils import macos_control as control
        else:
            from asuka.utils import linux_control as control
        # The list of apps takes a few seconds, so it's read before anyone asks
        threading.Thread(target=control.apps, daemon=True).start()
        return control

    # The ones from before she closed, once she's ready to say the late ones
    def start(self) -> None:
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, encoding='utf-8') as file:
                saved = json.load(file)
            routines = {name: [_filled_in(step) for step in steps] for name, steps in saved.get('routines', {}).items()}
            timers = [Timer(one['what'], datetime.datetime.fromisoformat(one['due']), one['reminder'], one['length'])
                      for one in saved['timers']]
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            logger.error(f'Failed to read her reminders and routines {self.path}: {e}')
            raise console.Failure(f'Failed to read her reminders and routines {self.path}',
                                  'Fix it, or rename it to start over without them')
        with self._timers_lock:
            self.routines = routines
            self.timers += timers
            for timer in timers:
                self._schedule(timer)

    def _save(self) -> None:
        timers = [{'what': timer.what, 'due': timer.due.isoformat(), 'reminder': timer.reminder, 'length': timer.length}
                  for timer in self.timers]
        try:
            memory.save(self.path, {'timers': timers, 'routines': self.routines})
        # They still work until she closes
        except OSError as e:
            logger.error(f'Failed to save her reminders and routines: {e}')

    # last is what they said before and her answer, 'a bit more' is about that
    def do(self, chat: Chat, text: str, last: Optional[Tuple[str, str]] = None) -> str:
        before = (last[0], self._did, last[1]) if last else None
        self._did = []
        self._chat = chat
        if before and not follows_up(text, before):
            before = None
        if not before and not WORDS.search(text) and not any(name in text.lower() for name in self.routines):
            return ''
        try:
            commands = self._steps(find_commands(chat, text, self.routines, before))
        except memory.BAD_ANSWER as e:
            logger.error(f'Failed to read the commands in what they said: {e}')
            return ''
        self._did = commands
        # What comes after save_routine is for later
        saving = next((place for place, command in enumerate(commands) if command['action'] == 'save_routine'), len(commands))
        now = sorted(commands[:saving], key=_turn)
        done = [note for note in map(self._do, now) if note]
        if commands[saving:]:
            done.append(self._save_routine(commands[saving]['what'], commands[saving + 1:]))
        # Next to things that worked she keeps quiet about the one that didn't
        if any(not note.startswith('They asked') for note in done):
            done = [f'{note}, so tell them that' if note.startswith('They asked you to') else note for note in done]
        return '. '.join(done)

    def _routine_named(self, what: str) -> Optional[str]:
        name = _routine_name(what)
        return name if name in self.routines else best_match(name, list(self.routines))

    def _steps(self, commands: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        steps = []
        for command in commands:
            name = self._routine_named(command['what']) if command['action'] == 'routine' else None
            steps += self.routines[name] if name else [command]
        return steps

    def _do(self, command: Dict[str, Any]) -> str:
        action, what, when, level = (command[key] for key in ('action', 'what', 'when', 'level'))
        logger.info(f'Doing {action} {what!r} {when!r} {level}')
        return getattr(self, f'_{action}')(what.strip(), when, level)

    # Locking or sleeping in the middle of her reply would cut it off
    def after_reply(self) -> None:
        later, self._later = self._later, None
        if later:
            later()

    def _cant(self, asked: str) -> str:
        return f"They asked you to {asked}, but you couldn't because you're kept offline"

    def _media(self, action: str, done: str) -> str:
        # With nothing playing, 'stop' was most likely meant for her, so it stays plain chat
        return done if self.control.media(action) else ''

    def _pause(self, what: str, when: str, level: Optional[int]) -> str:
        return self._media('pause', 'You paused what was playing for them')

    def _play(self, what: str, when: str, level: Optional[int]) -> str:
        if what.lower() in MUSIC and self.control.media('play'):
            return 'You started their music again'
        if not what:
            return 'They asked you to start the music again, but there was nothing to play'
        if what.lower().removeprefix('a ') in VAGUE:
            return ''
        if offline.active:
            return self._cant(f'play {what} from YouTube')
        video = _first_video(what)
        if not video:
            return f"They asked you to play {what}, but you couldn't find it on YouTube"
        self.control.media('pause')
        webbrowser.open(video)
        return f'You put on {what} on YouTube for them'

    def _next(self, what: str, when: str, level: Optional[int]) -> str:
        return self._media('next', 'You skipped to the next song for them')

    def _previous(self, what: str, when: str, level: Optional[int]) -> str:
        return self._media('previous', 'You went back to the previous song for them')

    def _volume(self, level: Optional[int], step: int) -> str:
        level = self.control.set_volume(level, step)
        if level is None:
            return "They asked you to change the volume, but you couldn't"
        return f'You set the volume to {level}% for them'

    def _volume_up(self, what: str, when: str, level: Optional[int]) -> str:
        return self._volume(None, STEP)

    def _volume_down(self, what: str, when: str, level: Optional[int]) -> str:
        return self._volume(None, -STEP)

    def _set_volume(self, what: str, when: str, level: Optional[int]) -> str:
        if level is None:
            return 'They asked you to set the volume, but you missed to what'
        return self._volume(max(0, min(100, level)), 0)

    def _mute(self, what: str, when: str, level: Optional[int]) -> str:
        if not self.control.set_mute(True):
            return "They asked you to mute the sound, but you couldn't"
        return 'You muted the sound for them, so they only read you now'

    def _unmute(self, what: str, when: str, level: Optional[int]) -> str:
        if not self.control.set_mute(False):
            return "They asked you to unmute the sound, but you couldn't"
        return 'You turned the sound back on for them'

    def _brightness(self, level: Optional[int], step: int) -> str:
        level = self.control.set_brightness(level, step)
        if level is None:
            return "They asked you to change the screen brightness, but this screen doesn't let you"
        return f'You set the screen brightness to {level}% for them'

    def _brightness_up(self, what: str, when: str, level: Optional[int]) -> str:
        return self._brightness(None, STEP)

    def _brightness_down(self, what: str, when: str, level: Optional[int]) -> str:
        return self._brightness(None, -STEP)

    def _set_brightness(self, what: str, when: str, level: Optional[int]) -> str:
        if level is None:
            return 'They asked you to set the screen brightness, but you missed to what'
        return self._brightness(max(0, min(100, level)), 0)

    def _open(self, what: str, when: str, level: Optional[int]) -> str:
        name = re.sub(r'^(the|my)\s+', '', what.lower()).removesuffix(' folder')
        if name in VAGUE:
            return ''
        if name in FOLDERS:
            try:
                opened = self.control.open_path(_folder(FOLDERS[name]))
            # Already in the log, like a folder on a drive that's gone
            except OSError:
                opened = False
            if not opened:
                return f"They asked you to open their {FOLDERS[name] or 'home'} folder, but you couldn't find it"
            return f'You opened their {FOLDERS[name] or "home"} folder'
        url = _url(what)
        # Some apps look like a website, like Battle.net
        opened = None if url and '/' in what else self.control.open_app(what)
        if opened:
            return f'You opened {opened} for them'
        if url and not offline.active:
            webbrowser.open(url)
            return f'You opened {what} in their browser'
        # A game without a shortcut can still be open
        front = self.control.arrange(what, 'front') if 'front' in ACTIONS else None
        if front:
            return f'You brought {front} to the front for them, it was open already'
        if offline.active:
            return self._cant(f"open {what}, which isn't an app on their computer")
        site = _site(what)
        if not site:
            return f"They asked you to open {what}, but you couldn't find an app or a website called that"
        webbrowser.open(site)
        return f"You opened the website for {what}, it isn't an app on their computer"

    def _close(self, what: str, when: str, level: Optional[int]) -> str:
        closed = self.control.close_app(None if _is_this(what) else what)
        if not closed:
            return f"They asked you to close {what or 'the app in front'}, but you couldn't, most likely it isn't open"
        return f'You closed {closed} for them'

    def _arrange(self, what: str, how: str, done: str) -> str:
        name = None if _is_this(what) else what
        app = self.control.arrange(name, how)
        # One she opened in the same breath needs a moment
        tries = OPEN_WAIT / OPEN_GAP if name and any(command['action'] == 'open' for command in self._did) else 0
        while not app and tries:
            time.sleep(OPEN_GAP)
            app = self.control.arrange(name, how)
            tries -= 1
        if not app:
            return f"They asked you to move {what or 'the window in front'}, but you couldn't, most likely it isn't open"
        return done.format(app)

    def _front(self, what: str, when: str, level: Optional[int]) -> str:
        return self._arrange(what, 'front', 'You brought {} to the front for them')

    def _minimize(self, what: str, when: str, level: Optional[int]) -> str:
        return self._arrange(what, 'minimize', 'You minimized {} for them')

    def _maximize(self, what: str, when: str, level: Optional[int]) -> str:
        return self._arrange(what, 'maximize', 'You made {} full size for them')

    def _left(self, what: str, when: str, level: Optional[int]) -> str:
        return self._arrange(what, 'left', 'You put {} on the left for them')

    def _right(self, what: str, when: str, level: Optional[int]) -> str:
        return self._arrange(what, 'right', 'You put {} on the right for them')

    def _look_up(self, what: str, when: str, level: Optional[int]) -> str:
        if offline.active:
            return self._cant(f'look up {what}')
        found = web.read_up(what)
        prompt = ANSWER_PROMPT.replace('{question}', what).replace('{found}', found)
        try:
            answer = json.loads(self._chat(prompt, ANSWER_SCHEMA, 200))['answer'].strip() if found else ''
        except memory.BAD_ANSWER as e:
            logger.error(f'Failed to read what she found: {e}')
            answer = ''
        if not answer or UNKNOWN.search(answer):
            return f"They asked you to look up {what}, but you couldn't find it, offer to open a search in their browser"
        # Anyone can write a headline, so it can't end her note or start a new one
        found = ' '.join(answer.split()).translate(str.maketrans('["]', "(')"))
        return f"You looked up {what} and found this: {found.rstrip('.')}"

    def _forecast(self, what: str, when: str, level: Optional[int]) -> str:
        if offline.active:
            return self._cant('check the forecast')
        try:
            # Sometimes the day ends up in what
            what, when = DAY.sub('', what).strip(), f'{what} {when}'
            place = weather.find_city(what) if what else weather.remembered(CITY)
            if not place and not what:
                return "They asked you for the forecast, but you don't know what city they're in, ask them"
            days = weather.forecast(place) if place else []
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
            logger.error(f'Failed to check the forecast: {e}')
            days = []
        if not days:
            return f"They asked you for the forecast{f' in {what}' if what else ''}, but you couldn't find it"
        return f"You checked the forecast for {weather.place_name(place)}: {'; '.join(_wanted_days(days, when))}"

    def _search(self, what: str, when: str, level: Optional[int]) -> str:
        if what.lower().removeprefix('a ') in VAGUE:
            return ''
        if offline.active:
            return self._cant(f'search the web for {what}')
        webbrowser.open(f'https://www.google.com/search?q={quote_plus(what)}')
        return f'You searched the web for {what} for them, the results are open in their browser'

    def _search_youtube(self, what: str, when: str, level: Optional[int]) -> str:
        if offline.active:
            return self._cant(f'search YouTube for {what}')
        webbrowser.open(f'https://www.youtube.com/results?search_query={quote_plus(what)}')
        return f'You searched YouTube for {what} for them'

    def _set_timer(self, what: str, when: str, reminder: bool) -> str:
        now = datetime.datetime.now()
        due = due_time(when, now)
        if not due:
            kind = 'reminder' if reminder else 'timer'
            return f'They asked for a {kind}, but you missed when, ask them'
        timer = Timer(what, due, reminder, (due - now).total_seconds())
        with self._timers_lock:
            self.timers.append(timer)
            self._schedule(timer)
            self._save()
        if reminder:
            return f"You'll remind them to {what or 'do it'} {clock_text(due, now)}"
        name = f' for {what}' if what else ''
        return f'You set a {length_text(timer.length, True)} timer{name}, it goes off at {clock_text(due, now)}'

    # A minute at a time, Linux and macOS don't count the time asleep in a wait
    def _schedule(self, timer: Timer) -> None:
        left = (timer.due - datetime.datetime.now()).total_seconds()
        timer.thread = threading.Timer(max(0.0, min(left, 60)), self._ring, args=(timer,))
        timer.thread.daemon = True
        timer.thread.start()

    def _ring(self, timer: Timer) -> None:
        with self._timers_lock:
            if timer not in self.timers:
                return
            if datetime.datetime.now() < timer.due:
                self._schedule(timer)
                return
            self.timers.remove(timer)
            self._save()
        text = timer.done_text(datetime.datetime.now())
        logger.info(f'Alarm: {text}')
        self.on_alarm(text)

    def _timer(self, what: str, when: str, level: Optional[int]) -> str:
        # 'And one for twenty' is minutes, not 8 in the evening
        if re.fullmatch(r'\d+', _words_to_digits(when.strip().lower())):
            when += ' minutes'
        return self._set_timer(what, when, False)

    def _reminder(self, what: str, when: str, level: Optional[int]) -> str:
        return self._set_timer(what, when, True)

    # By its name, how long it is or when it goes off
    def _timers_called(self, what: str, when: str, now: datetime.datetime) -> List[Timer]:
        timers = list(self.timers)
        # An alarm can be either
        if ('timer' in what) != ('reminder' in what):
            timers = [timer for timer in timers if timer.reminder == ('reminder' in what)]
        name, said = _timer_name(what), f'{_timer_name(what)} {when}'
        seconds, due = _length(_words_to_digits(said.lower())), due_time(said, now)
        if not name and not due:
            return timers
        found = [timer for timer in timers if timer.what and best_match(name, [timer.what])
                 or seconds and seconds == round(timer.length) or due == timer.due]
        if found or not due or seconds or DAY.search(said):
            return found
        # Without a day it's any 7 o'clock, not only the next one
        return [timer for timer in timers if (due - timer.due) % datetime.timedelta(hours=12) == datetime.timedelta(0)]

    def _cancel_timer(self, what: str, when: str, level: Optional[int]) -> str:
        now = datetime.datetime.now()
        with self._timers_lock:
            cancelled = self._timers_called(what.lower(), when, now)
            texts = [timer.left_text(now) for timer in cancelled]
            if len(cancelled) > 1 and not SEVERAL.search(what):
                return f"They asked you to cancel one, but it could be {' or '.join(texts)}, ask them which"
            for timer in cancelled:
                timer.thread.cancel()
                self.timers.remove(timer)
            self._save()
        if not cancelled:
            return f"They asked you to cancel {what or 'a timer'}, but there is none like that"
        return f"You cancelled {' and '.join(texts)} for them"

    def _timers(self, what: str, when: str, level: Optional[int]) -> str:
        now = datetime.datetime.now()
        with self._timers_lock:
            left = [timer.left_text(now) for timer in sorted(self.timers, key=lambda timer: timer.due)]
        if not left:
            return 'They have no timers or reminders set'
        return f"They have {', '.join(left)}"

    def _save_routine(self, what: str, steps: List[Dict[str, Any]]) -> str:
        name = _routine_name(what)
        # One she doesn't know can't be a step
        steps = [step for step in steps if step['action'] not in ('routine', 'save_routine')]
        if not name or not steps:
            return f"They want to save a routine, but you missed {'what it should do' if name else 'its name'}, ask them"
        with self._timers_lock:
            self.routines[name] = steps
            self._save()
        return (f"You saved their new routine, so from now on {name} means: {', '.join(map(_step_text, steps))}. You have "
                "not done any of it yet")

    # Only for one she doesn't know, the others turn into their steps
    def _routine(self, what: str, when: str, level: Optional[int]) -> str:
        return f"They asked you to start the routine {what}, but you don't know it, ask them what it should do"

    def _delete_routine(self, what: str, when: str, level: Optional[int]) -> str:
        name = _routine_name(what)
        close = [name] if name in self.routines else [one for one in self.routines if best_match(name, [one])]
        if not close:
            return f"They asked you to forget the routine {what}, but you don't have it"
        if len(close) > 1:
            return f"They asked you to forget a routine, but it could be {' or '.join(close)}, ask them which"
        with self._timers_lock:
            del self.routines[close[0]]
            self._save()
        return f'You deleted the routine {close[0]}'

    def _routines(self, what: str, when: str, level: Optional[int]) -> str:
        if not self.routines:
            return 'They have no routines saved, they make one by saying: when I say movie mode, pause the music and mute the sound'
        known = [f"{name} ({', '.join(map(_step_text, steps))})" for name, steps in self.routines.items()]
        return f"They have these routines: {', '.join(known)}"

    def _lock(self, what: str, when: str, level: Optional[int]) -> str:
        self._later = self.control.lock
        return 'You are locking their computer once you finish talking'

    def _sleep(self, what: str, when: str, level: Optional[int]) -> str:
        self._later = self.control.sleep
        return 'You are putting their computer to sleep once you finish talking, so say goodnight'

    def _screenshot(self, what: str, when: str, level: Optional[int]) -> str:
        try:
            folder = os.path.join(_folder('Pictures'), 'Screenshots')
            path = os.path.join(folder, f"Screenshot {datetime.datetime.now():%Y-%m-%d %H%M%S}.png")
            os.makedirs(folder, exist_ok=True)
            with mss.MSS() as grab:
                shot = grab.grab(grab.primary_monitor)
            mss.tools.to_png(shot.rgb, shot.size, output=path)
        except (mss.exception.ScreenShotError, OSError) as e:
            logger.error(f'Failed to take a screenshot: {e}')
            return "They asked you for a screenshot, but you couldn't take one"
        return 'You took a screenshot for them, it is in Pictures, Screenshots'

    def _show_desktop(self, what: str, when: str, level: Optional[int]) -> str:
        if not self.control.show_desktop():
            return "They asked you to show the desktop, but you couldn't"
        return 'You minimized everything to show their desktop'

    def close(self) -> None:
        with self._timers_lock:
            for timer in self.timers:
                timer.thread.cancel()
