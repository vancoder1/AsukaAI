import datetime
import re
import sys
import threading
import time
from typing import Any, Dict, Optional, Tuple

import holidays
import httpx
import psutil

from asuka import console
from asuka.utils import config
from asuka.utils import logging_config as lc
from asuka.utils import offline
from asuka.utils import screen
from asuka.utils import weather

logger = lc.configure_logger(__name__)

CITY = config.get('senses.city')
DESKTOP = config.get('senses.desktop')

# Seconds between looks at the screen, the keyboard and the music
LOOK_GAP = 5
# Seconds between weather checks, and between tries while it fails
WEATHER_GAP = 30 * 60
RETRY_GAP = 60
# Seconds away from the keyboard, the mouse and her that count as a break, asleep too
BREAK = 10 * 60
# Holidays further off than this many days don't come up
HOLIDAY_DAYS = 14
# Longer titles are mostly file paths, lists of tabs and videos
TITLE_LENGTH = 80
# Said once when it's over, so she doesn't think it still goes on
OVER = {'playing': 'Nothing is playing anymore', 'battery': 'The laptop is plugged in again',
        'streak': 'They took a break'}
NOTES_RULE = ("The notes in square brackets at the start of the user's messages are what you notice around you, like "
              "the time, the weather or what's on their screen, not what they said. Bring one up only when it fits, "
              "the way a friend in the same room would.")


def _over(seconds: float) -> str:
    if seconds < 2 * 60 * 60:
        return 'over an hour'
    return f'over {int(seconds // 3600)} hours'


# Titles come from web pages and songs, so they can't close her note or start a new one
def _clean(text: str) -> str:
    # Apps that cut a title short can leave half an emoji, and Ollama can't be sent that
    text = text.encode('utf-8', 'ignore').decode()
    return re.sub(r'\s+', ' ', text.replace('[', '(').replace(']', ')').replace('"', "'")).strip()


def _holidays_for(place: Dict[str, Any]) -> Optional[holidays.HolidayBase]:
    try:
        country = holidays.country_holidays(place['country_code'])
    except NotImplementedError:
        logger.info(f"No holidays known for {place['country']}")
        return None
    # Unofficial ones like Halloween and Valentine's Day are the ones people talk about
    categories = set(country.supported_categories) & {'public', 'optional', 'unofficial'}
    # The names are in the country's own language, like Bayern, so the code goes first
    code = place.get('region_code')
    region = code if code in country.subdivisions else country.subdivisions_aliases.get(place.get('admin1'))
    return holidays.country_holidays(place['country_code'], subdiv=region, categories=categories, language='en_US')


class Senses:
    def __init__(self, city: str = CITY, watch_desktop: bool = DESKTOP):
        self.city = city
        # Loaded now, while her own window is still the one in front
        self.desktop = self._initialize_desktop() if watch_desktop else None
        self.place: Optional[Dict[str, Any]] = None
        self.holidays: Optional[holidays.HolidayBase] = None
        self._weather = ''
        self._weather_error = ''
        self._app: Optional[Tuple[str, str, bool]] = None
        self._app_in_front = False
        # Where the last window in front was, hers doesn't count
        self._spot: Optional[Tuple[int, int]] = None
        self._app_since = time.time()
        # None when the system can't tell
        self._idle: Optional[float] = None
        self._active_since = time.time()
        # A restart isn't a break
        self._took_break = False
        self._spoke_at = time.time()
        self._looked_at = time.time()
        self._playing: Optional[Tuple[str, str]] = None
        self._ready = threading.Event()
        self._closed = threading.Event()
        self.watcher = self._initialize_watcher()

    def _initialize_desktop(self) -> Any:
        if sys.platform == 'win32':
            from asuka.utils import windows_desktop as desktop
        elif sys.platform == 'darwin':
            from asuka.utils import macos_desktop as desktop
        else:
            from asuka.utils import linux_desktop as desktop
        return desktop

    def _initialize_watcher(self) -> threading.Thread:
        watcher = threading.Thread(target=self._watch, daemon=True)
        watcher.start()
        return watcher

    def _watch(self) -> None:
        next_weather = 0.0
        while True:
            if self.city != 'none' and time.time() >= next_weather:
                next_weather = time.time() + (WEATHER_GAP if self._check_weather() else RETRY_GAP)
            self._ready.set()
            if self.desktop:
                self._look()
            if self._closed.wait(LOOK_GAP):
                return

    def _check_weather(self) -> bool:
        if offline.active:
            self._remember_place()
            return True
        try:
            if not self.place:
                self.place = self._find_place()
            if self.place:
                self._weather = weather.now(self.place)
            self._weather_error = ''
            return True
        # Also what a broken answer raises, like one without a temperature
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
            # Once, not every minute while offline
            if str(e) != self._weather_error:
                logger.error(f'Failed to check the weather: {e}. Set your city with --setup, or none for no weather')
            self._weather_error = str(e)
            return False

    def _remember_place(self) -> None:
        if self.place:
            return
        self.place = weather.remembered(self.city)
        if self.place:
            self.holidays = _holidays_for(self.place)
            logger.info(f'Kept offline, so only the holidays for {weather.place_name(self.place)}')

    def _find_place(self) -> Optional[Dict[str, Any]]:
        if self.city not in ('', 'auto'):
            # Looked up once, not on every start
            place = weather.remembered(self.city) or weather.find_city(self.city)
            if not place:
                logger.error(f"Failed to find the city {self.city}, write senses.city like Springfield, Illinois")
                # It won't be found next time either
                self.city = 'none'
                return None
            logger.info(f'Weather and holidays for {weather.place_name(place)}')
        else:
            place = weather.find_me()
            logger.info(f'Weather and holidays for {weather.place_name(place)}, guessed from your internet address')
            # A wrong guess behind a VPN is easy to miss, --verbose shows the log line already
            if not console.verbose:
                console.window.print(f'Weather for {weather.place_name(place)}, --setup to change the city',
                                     style='dim', markup=False)
        weather.remember(self.city, place)
        self.holidays = _holidays_for(place)
        return place

    def _look(self) -> None:
        now = time.time()
        if now - self._looked_at >= BREAK:
            self._took_break = True
            self._active_since = self._app_since = now
        self._looked_at = now
        front = self.desktop.front_app()
        if front and (not self._app or front[0] != self._app[0]):
            self._app_since = now
        self._app = front or self._app
        self._app_in_front = bool(front)
        self._spot = self.desktop.front_spot() or self._spot
        self._idle = self.desktop.idle_seconds()
        # Talking to her by voice leaves the keyboard alone, but it's no break
        if self._idle is not None and min(self._idle, now - self._spoke_at) >= BREAK:
            self._took_break = True
            self._active_since = now
        self._playing = self.desktop.now_playing()

    def _app_text(self, now: float) -> str:
        name, title, game = self._app
        if title.endswith(f' - {name}'):
            title = title[:-len(f' - {name}')]
        name, title = _clean(name), _clean(title)[:TITLE_LENGTH]
        # A game's title is only its name again
        text = f'{name}, "{title}"' if title and title != name and not game else name
        if not self._app_in_front:
            return f'Last app they had in front: {text}'
        start = f'Playing the game {text}' if game else f'On their screen: {text}'
        if now - self._app_since >= 60 * 60:
            return f'{start}, for {_over(now - self._app_since)}'
        return start

    def _playing_text(self) -> str:
        title, artist = self._playing or ('', '')
        # A video in the browser is already in the window title
        if not title or (self._app and title in self._app[1]):
            return ''
        title, artist = _clean(title)[:TITLE_LENGTH], _clean(artist)[:TITLE_LENGTH]
        return f'Playing: "{title}"' + (f' by {artist}' if artist else '')

    def hears_music(self) -> bool:
        return bool(self._playing)

    def _battery_text(self) -> str:
        battery = psutil.sensors_battery()
        # Unknown counts as plugged in
        if not battery or battery.power_plugged is not False:
            return ''
        if battery.percent < 10:
            return 'The laptop is on battery and almost dead'
        if battery.percent < 25:
            return 'The laptop is on battery and getting low'
        return 'The laptop is on battery'

    def _streak_text(self, now: float) -> str:
        if self._idle is None or now - self._active_since < 2 * 60 * 60:
            return ''
        return f'They have been at the computer for {_over(now - self._active_since)} without a break'

    # In the order she reads them
    def _now(self) -> Dict[str, str]:
        now = time.time()
        found = {'weather': f'Outside: {self._weather}' if self._weather else ''}
        if self.desktop:
            found['app'] = self._app_text(now) if self._app else ''
            found['playing'] = self._playing_text()
            found['battery'] = self._battery_text()
            streak = self._streak_text(now)
            # Without idle time she can't tell a break from none
            if self._idle is not None and (streak or self._took_break):
                found['streak'] = streak
        return found

    # Only what changed since she was last told, everything else she still sees in the chat
    def notice(self, told: Dict[str, str]) -> Dict[str, str]:
        self._spoke_at = time.time()
        changes = {}
        for key, text in self._now().items():
            text = text or (OVER.get(key, '') if told.get(key) else '')
            if text and text != told.get(key):
                changes[key] = text
        return changes

    # Only when asked, a picture with every message would slow her down
    def asked_to_look(self, input_text: str) -> bool:
        return bool(self.desktop) and screen.wanted(input_text)

    def screenshot(self) -> Optional[bytes]:
        logger.info('Looking at the screen...')
        return screen.capture(self.desktop.front_spot() or self._spot)

    def _holiday(self, today: datetime.date) -> str:
        for ahead in range(HOLIDAY_DAYS + 1):
            name = self.holidays.get(today + datetime.timedelta(days=ahead))
            if not name:
                continue
            if ahead == 0:
                return f'It is {name} today.'
            if ahead == 1:
                return f'{name} is tomorrow.'
            return f'{name} is in {ahead} days.'
        return ''

    # Goes right after the date in her prompt
    def about(self, today: datetime.date) -> str:
        # Waits for the holidays, a later change makes Ollama read the prompt again
        self._ready.wait(5)
        # Only once, the first check can hang on a bad network
        self._ready.set()
        holiday = self._holiday(today) if self.holidays is not None else ''
        return f' {holiday}\n\n{NOTES_RULE}' if holiday else f'\n\n{NOTES_RULE}'

    def close(self) -> None:
        self._closed.set()
