import datetime
import sys
import threading
import time
from typing import Any, Dict, Optional, Tuple

import holidays
import httpx
import psutil

from asuka.utils import config
from asuka.utils import logging_config as lc
from asuka.utils import weather

logger = lc.configure_logger(__name__)

CITY = config.get('senses.city')
DESKTOP = config.get('senses.desktop')

# Seconds between looks at the screen, the keyboard and the music
LOOK_GAP = 5
# Seconds between weather checks, it doesn't change faster than that
WEATHER_GAP = 30 * 60
# Seconds away from the keyboard and mouse that count as a break
BREAK = 10 * 60
# Holidays further off than this many days don't come up
HOLIDAY_DAYS = 14
# Longer titles are mostly file paths and lists of tabs
TITLE_LENGTH = 80
# The order she reads them in
KEYS = ['weather', 'app', 'playing', 'battery', 'away', 'streak']
# Said once when something she was told about is over, so she doesn't think it still goes on
OVER = {'playing': 'Nothing is playing anymore', 'battery': 'The laptop is plugged in again',
        'away': 'They are back at the computer'}
NOTES_RULE = ("The notes in square brackets at the start of the user's messages are what you notice around you, like "
              "the time, the weather or what's on their screen, not what they said. Bring one up only when it fits, "
              "the way a friend in the same room would.")


def _over(seconds: float) -> str:
    if seconds < 30 * 60:
        return 'over 10 minutes'
    if seconds < 60 * 60:
        return 'over half an hour'
    if seconds < 2 * 60 * 60:
        return 'over an hour'
    return f'over {int(seconds // 3600)} hours'


def _holidays_for(place: Dict[str, Any]) -> Optional[holidays.HolidayBase]:
    try:
        country = holidays.country_holidays(place['country_code'])
    except NotImplementedError:
        logger.info(f"No holidays known for {place['country']}")
        return None
    # Unofficial ones like Halloween and Valentine's Day are the ones people talk about
    categories = set(country.supported_categories) & {'public', 'optional', 'unofficial'}
    return holidays.country_holidays(place['country_code'], subdiv=country.subdivisions_aliases.get(place.get('admin1')),
                                     categories=categories, language='en_US')


class Senses:
    def __init__(self, city: str = CITY, watch_desktop: bool = DESKTOP):
        self.city = city
        self.watch_desktop = watch_desktop
        # Loaded now, while her own window is still the one in front
        self.desktop = self._initialize_desktop() if watch_desktop else None
        self.place: Optional[Dict[str, Any]] = None
        self.holidays: Optional[holidays.HolidayBase] = None
        self._weather = ''
        self._app: Optional[Tuple[str, str]] = None
        self._app_in_front = False
        self._app_since = time.time()
        # None when the system can't tell
        self._idle: Optional[float] = None
        self._active_since = time.time()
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
            if self.city and time.time() >= next_weather:
                next_weather = time.time() + WEATHER_GAP
                self._check_weather()
            self._ready.set()
            if self.desktop:
                self._look()
            if self._closed.wait(LOOK_GAP):
                return

    def _check_weather(self) -> None:
        try:
            if not self.place:
                self.place = self._find_place()
            if self.place:
                self._weather = weather.now(self.place)
        # A broken answer comes back as ValueError or KeyError
        except (httpx.HTTPError, ValueError, KeyError) as e:
            logger.error(f'Failed to check the weather: {e}')

    def _find_place(self) -> Optional[Dict[str, Any]]:
        place = weather.find_city(self.city)
        if not place:
            logger.error(f"Failed to find the city {self.city}, write senses.city like Springfield, Illinois")
            # It won't be found next time either
            self.city = ''
            return None
        logger.info(f'Weather and holidays for {weather.place_name(place)}')
        self.holidays = _holidays_for(place)
        return place

    def _look(self) -> None:
        now = time.time()
        front = self.desktop.front_app()
        if front and (not self._app or front[0] != self._app[0]):
            self._app_since = now
        self._app = front or self._app
        self._app_in_front = bool(front)
        self._idle = self.desktop.idle_seconds()
        if self._idle is not None and self._idle >= BREAK:
            self._active_since = now
        self._playing = self.desktop.now_playing()

    def _app_text(self, now: float) -> str:
        name, title = self._app
        if title.endswith(f' - {name}'):
            title = title[:-len(f' - {name}')]
        text = f'{name}, "{title[:TITLE_LENGTH]}"' if title and title != name else name
        if not self._app_in_front:
            return f'Last app they had in front: {text}'
        if now - self._app_since >= 60 * 60:
            return f'On their screen: {text}, for {_over(now - self._app_since)}'
        return f'On their screen: {text}'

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

    def _now(self) -> Dict[str, str]:
        now = time.time()
        found = {'weather': f'Outside: {self._weather}' if self._weather else ''}
        if not self.desktop:
            return found
        title, artist = self._playing or ('', '')
        # A video in the browser is already in the window title
        if title and self._app and title in self._app[1]:
            title = ''
        found['app'] = self._app_text(now) if self._app else ''
        found['playing'] = f'Playing: "{title}"{f" by {artist}" if artist else ""}' if title else ''
        found['battery'] = self._battery_text()
        found['away'] = ''
        found['streak'] = ''
        if self._idle is None:
            return found
        streak = now - self._active_since
        if self._idle >= BREAK:
            found['away'] = f'Nobody has touched the keyboard or mouse in {_over(self._idle)}'
        elif streak >= 2 * 60 * 60:
            found['streak'] = f'They have been at the computer for {_over(streak)} without a break'
        return found

    # Only what changed since she was last told, everything else she still sees in the chat
    def notice(self, told: Dict[str, str]) -> Dict[str, str]:
        found = self._now()
        changes = {}
        for key in KEYS:
            text = found.get(key) or (OVER.get(key, '') if told.get(key) else '')
            if text and text != told.get(key):
                changes[key] = text
        return changes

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
        # Her first prompt waits for the holidays, a later change would make Ollama read it all again
        self._ready.wait(5)
        holiday = self._holiday(today) if self.holidays is not None else ''
        return f' {holiday}\n\n{NOTES_RULE}' if holiday else f'\n\n{NOTES_RULE}'

    def close(self) -> None:
        self._closed.set()
