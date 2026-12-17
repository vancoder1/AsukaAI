import codecs
import json
import os
import re
import sys
import tomllib
from typing import Any, Dict, List

from asuka import ROOT
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

CONFIG_DIR = os.path.join(ROOT, 'config')
USER_CONFIG = os.path.join(CONFIG_DIR, 'config.toml')


def _text(name: str) -> str:
    with open(os.path.join(CONFIG_DIR, name), 'rb') as file:
        data = file.read()
    # Windows PowerShell 5.1 saves files as UTF-16, the rest as UTF-8 with or without a BOM
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode('utf-16')
    return data.decode('utf-8-sig')


def _read(name: str) -> Dict[str, Any]:
    try:
        return tomllib.loads(_text(name))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        logger.error(f'Failed to read config/{name}: {e}')
        # On the defaults she'd go online and open another chat
        sys.exit(1)


def _merge(settings: Dict[str, Any], changes: Dict[str, Any], prefix: str = '') -> None:
    for key, value in changes.items():
        if key not in settings:
            logger.warning(f'Unknown setting {prefix}{key} in config/config.toml')
        # Like tts = "x" where [tts] should be, or a word where a list should be
        elif any(isinstance(settings[key], kind) != isinstance(value, kind) for kind in (dict, list)):
            logger.warning(f'Ignored {prefix}{key} in config/config.toml, write it the same way as in config/default.toml')
        elif isinstance(settings[key], dict):
            _merge(settings[key], value, f'{prefix}{key}.')
        else:
            settings[key] = value


def _load() -> Dict[str, Any]:
    settings = _read('default.toml')
    if os.path.exists(USER_CONFIG):
        _merge(settings, _read('config.toml'))
    return settings


_settings = _load()


def get(key: str) -> Any:
    value = _settings
    for part in key.split('.'):
        value = value[part]
    return value


# Only these lines change, the user's comments and other settings stay
def save(changes: Dict[str, Any]) -> None:
    lines = []
    if os.path.exists(USER_CONFIG):
        # splitlines also cuts at odd characters inside a value
        lines = _text('config.toml').replace('\r\n', '\n').removesuffix('\n').split('\n')
    for key, value in changes.items():
        section, name = key.split('.')
        _put(lines, section, name, f'{name} = {json.dumps(value, ensure_ascii=False)}')
    text = '\n'.join(lines) + '\n'
    # A header inside a long string would put the setting in the wrong place
    settings = tomllib.loads(text)
    for key, value in changes.items():
        section, name = key.split('.')
        if settings.get(section, {}).get(name) != value:
            raise ValueError(f'{key} would end up in the wrong place')
    temp_path = f'{USER_CONFIG}.tmp'
    with open(temp_path, 'w', encoding='utf-8') as file:
        file.write(text)
    os.replace(temp_path, USER_CONFIG)


# A list or a long text can take more than one line
def _value_end(lines: List[str], start: int) -> int:
    for end in range(start + 1, len(lines) + 1):
        try:
            tomllib.loads('\n'.join(lines[start:end]))
            return end
        except tomllib.TOMLDecodeError:
            continue
    return start + 1


def _put(lines: List[str], section: str, name: str, line: str) -> None:
    headers = [i for i, text in enumerate(lines) if re.match(rf'\s*\[\s*{section}\s*\]\s*(#.*)?$', text)]
    if not headers:
        lines.extend(([''] if lines else []) + [f'[{section}]', line])
        return
    start = headers[0] + 1
    # Her own prompt can have a line like [happy] Yay! in it
    end = next((i for i in range(start, len(lines)) if re.match(r'\s*\[[\w\s.-]+\]\s*(#.*)?$', lines[i])), len(lines))
    for i in range(start, end):
        if re.match(rf'\s*{name}\s*=', lines[i]):
            lines[i:_value_end(lines, i)] = [line]
            return
    lines.insert(start, line)
