import collections
from typing import Any, Dict, List, Optional, Union

import sounddevice as sd
from rich.table import Table
from rich.text import Text

from asuka import console
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

CHANNELS = {'input': 'max_input_channels', 'output': 'max_output_channels'}
WORDS = {'input': 'microphone', 'output': 'speakers'}
SETTINGS = {'input': 'stt.microphone', 'output': 'tts.speakers'}
CUT_NAME = 31


def _default(kind: str) -> Optional[int]:
    index = sd.default.device[0 if kind == 'input' else 1]
    return index if index is not None and index >= 0 else None


def _every(kind: str) -> List[Dict[str, Any]]:
    return [device for device in sd.query_devices() if device[CHANNELS[kind]] > 0]


def _devices(kind: str) -> List[Dict[str, Any]]:
    every = _every(kind)
    default = _default(kind)
    if default is None:
        return every
    # Windows lists every device once per host API, the one the default device is on is the one to use
    host_api = sd.query_devices(default)['hostapi']
    found = []
    for device in every:
        if device['hostapi'] != host_api:
            continue
        name = device['name']
        # MME cuts names at 31 characters, the other host APIs have the whole name, WDM-KS sometimes with more on it
        if len(name) == CUT_NAME:
            names = collections.Counter(other['name'] for other in every
                                        if other['name'].startswith(name) and other['name'] != name)
            name = max(names, key=lambda whole: (names[whole], -len(whole)), default=name)
        found.append(dict(device, name=name))
    return found


def _matching(name: str, found: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    matches = [device for device in found if name.lower() in device['name'].lower()]
    exact = [device for device in matches if device['name'].lower() == name.lower()]
    return exact or matches


def _names(found: List[Dict[str, Any]]) -> List[str]:
    return list(dict.fromkeys(device['name'] for device in found))


def _missing(name: Union[str, int], kind: str) -> console.Failure:
    logger.error(f"Failed to find the {WORDS[kind]} '{name}' set in {SETTINGS[kind]}")
    choices = '\n'.join(f'  {device}' for device in _names(_devices(kind))) or '  none at all'
    hint = f'These are the ones there are, put one of them in {SETTINGS[kind]}:\n{choices}'
    # "1" in quotes is a name to TOML, the number from --devices goes in without them
    if isinstance(name, str) and name.isdigit():
        hint = f'For the number from --devices, write it without quotes: {SETTINGS[kind].split(".")[1]} = {name}'
    return console.Failure(f"Failed to find the {WORDS[kind]} '{name}'", hint)


def find(name: Union[str, int], kind: str) -> Optional[int]:
    if name == '':
        return None
    if isinstance(name, int):
        if any(device['index'] == name for device in _every(kind)):
            return name
        raise _missing(name, kind)
    # A device only one of the other host APIs has can still be picked by name
    matches = _matching(name, _devices(kind)) or _matching(name, _every(kind))
    if not matches:
        raise _missing(name, kind)
    if len(_names(matches)) > 1:
        logger.error(f"Failed to pick the {WORDS[kind]} '{name}' set in {SETTINGS[kind]}, more than one fits it")
        choices = '\n'.join(f'  {device}' for device in _names(matches))
        raise console.Failure(f"More than one {WORDS[kind]} fits '{name}'",
                              f'Put more of the name in {SETTINGS[kind]}, it fits all of these:\n{choices}')
    return matches[0]['index']


# What to show for each device and what to save for it
def choices(kind: str) -> Dict[str, Union[str, int]]:
    found = _devices(kind)
    names = collections.Counter(device['name'] for device in found)
    # Two of the same mic share a name, then only the number tells them apart
    return {device['name'] if names[device['name']] == 1 else f"{device['name']} ({device['index']})":
            device['name'] if names[device['name']] == 1 else device['index'] for device in found}


def name_of(index: int, kind: str) -> Optional[str]:
    return next((device['name'] for device in _devices(kind) if device['index'] == index), None)


def table(title: str, kind: str) -> Table:
    table = Table(title=title, title_justify='left', title_style='bold', box=None, pad_edge=False)
    table.add_column('#', justify='right', style='dim')
    table.add_column('Name')
    table.add_column('')
    default = _default(kind)
    for device in _devices(kind):
        table.add_row(str(device['index']), Text(device['name']), 'default' if device['index'] == default else '',
                      style='ok' if device['index'] == default else None)
    return table


def show() -> None:
    console.window.print(table('Microphones', 'input'))
    console.window.print()
    console.window.print(table('Speakers', 'output'))
    console.window.print()
    console.window.print('Put a name, part of one, or the number without quotes in config/config.toml:\n'
                         '  microphone under [stt], speakers under [tts]', style='dim', markup=False)
