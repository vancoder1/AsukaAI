import datetime
import json
import os
from typing import Any, Dict, List, Optional, Tuple

import httpx

from asuka import ROOT
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

GEOCODING_URL = 'https://geocoding-api.open-meteo.com/v1/search'
LOCATION_URL = 'https://ipwho.is/'
FORECAST_URL = 'https://api.open-meteo.com/v1/forecast'
PLACE_FILE = os.path.join(ROOT, 'data', 'place.json')
# The countries that still go by Fahrenheit
FAHRENHEIT = {'US', 'PR', 'GU', 'VI', 'AS', 'MP', 'LR', 'MM', 'BS', 'BZ', 'KY', 'PW'}
# WMO weather codes, from the Open-Meteo docs
WORDS = {
    0: 'clear', 1: 'mostly clear', 2: 'partly cloudy', 3: 'cloudy', 45: 'foggy', 48: 'foggy with frost',
    51: 'light drizzle', 53: 'drizzle', 55: 'heavy drizzle', 56: 'freezing drizzle', 57: 'freezing drizzle',
    61: 'light rain', 63: 'raining', 65: 'heavy rain', 66: 'freezing rain', 67: 'freezing rain',
    71: 'light snow', 73: 'snowing', 75: 'heavy snow', 77: 'snowing', 80: 'rain showers', 81: 'rain showers',
    82: 'heavy rain showers', 85: 'snow showers', 86: 'heavy snow showers', 95: 'a thunderstorm',
    96: 'a thunderstorm with hail', 99: 'a thunderstorm with hail',
}


# Like Springfield, Illinois, USA, the parts after the name pick one of the cities with that name
def find_city(name: str) -> Optional[Dict[str, Any]]:
    city, *where = [part.strip().lower() for part in name.split(',')]
    response = httpx.get(GEOCODING_URL, params={'name': city, 'count': 100}, timeout=10)
    response.raise_for_status()
    for place in response.json().get('results', []):
        known = ' '.join(place.get(key, '') for key in ('admin1', 'country', 'country_code')).lower()
        # Most people write USA, the US is United States here
        known += ' usa' if place.get('country_code') == 'US' else ''
        if all(part in known for part in where):
            return place
    return None


def _unit(place: Dict[str, Any]) -> Tuple[str, str]:
    return ('fahrenheit', 'F') if place['country_code'] in FAHRENHEIT else ('celsius', 'C')


# From the internet address, the right city most of the time but wrong behind a VPN
def find_me() -> Dict[str, Any]:
    response = httpx.get(LOCATION_URL, headers={'User-Agent': 'AsukaAI'}, timeout=10)
    response.raise_for_status()
    found = response.json()
    # A limit or an address it can't place still comes back as 200
    if not found.get('success') or not found.get('country_code'):
        raise ValueError(found.get('message', 'no country in the answer'))
    return {'name': found['city'], 'admin1': found['region'], 'region_code': found.get('region_code'),
            'country': found['country'], 'country_code': found['country_code'], 'latitude': found['latitude'],
            'longitude': found['longitude']}


# For the holidays while she's kept offline, and so a city gets looked up only once
def remember(city: str, place: Dict[str, Any]) -> None:
    rounded = {**place, 'latitude': round(place['latitude'], 1), 'longitude': round(place['longitude'], 1)}
    try:
        os.makedirs(os.path.dirname(PLACE_FILE), exist_ok=True)
        with open(f'{PLACE_FILE}.tmp', 'w', encoding='utf-8') as file:
            json.dump({'city': city, 'place': rounded}, file)
        os.replace(f'{PLACE_FILE}.tmp', PLACE_FILE)
    except OSError as e:
        logger.error(f'Failed to save data/place.json: {e}')


def remembered(city: str) -> Optional[Dict[str, Any]]:
    if not os.path.exists(PLACE_FILE):
        return None
    try:
        with open(PLACE_FILE, encoding='utf-8') as file:
            found = json.load(file)
        return found['place'] if found['city'] == city else None
    except (OSError, ValueError, KeyError, TypeError) as e:
        logger.error(f'Failed to read data/place.json: {e}')
        return None


def place_name(place: Dict[str, Any]) -> str:
    return ', '.join(dict.fromkeys(place[key] for key in ('name', 'admin1', 'country') if place.get(key)))


# Rounded to about 10 km, so it says less about where you live
def now(place: Dict[str, Any]) -> str:
    unit, letter = _unit(place)
    response = httpx.get(FORECAST_URL, timeout=10, params={
        'latitude': round(place['latitude'], 1), 'longitude': round(place['longitude'], 1), 'current': 'temperature_2m,weather_code',
        'temperature_unit': unit})
    response.raise_for_status()
    current = response.json()['current']
    return f"{WORDS.get(current['weather_code'], 'cloudy')}, {round(current['temperature_2m'])}°{letter}"


# Today and the week after it, a line for each
def forecast(place: Dict[str, Any]) -> List[str]:
    unit, letter = _unit(place)
    response = httpx.get(FORECAST_URL, timeout=10, params={
        'latitude': round(place['latitude'], 1), 'longitude': round(place['longitude'], 1), 'timezone': 'auto',
        'forecast_days': 8,
        'daily': 'weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max', 'temperature_unit': unit})
    response.raise_for_status()
    daily = response.json()['daily']
    days = zip(daily['time'], daily['weather_code'], daily['temperature_2m_min'], daily['temperature_2m_max'],
               daily['precipitation_probability_max'])
    return [f"{datetime.date.fromisoformat(day):%A} {WORDS.get(code, 'cloudy')}, {round(low)} to {round(high)}°{letter}"
            + (f', {chance}% chance of rain or snow' if chance else '') for day, code, low, high, chance in days]
