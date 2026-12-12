import codecs
import os
import tomllib
from typing import Any, Dict

from asuka import ROOT
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

CONFIG_DIR = os.path.join(ROOT, 'config')


def _read(name: str) -> Dict[str, Any]:
    with open(os.path.join(CONFIG_DIR, name), 'rb') as file:
        data = file.read()
    try:
        # Windows PowerShell 5.1 saves files as UTF-16, the rest as UTF-8 with or without a BOM
        if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            return tomllib.loads(data.decode('utf-16'))
        return tomllib.loads(data.decode('utf-8-sig'))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        logger.error(f'Failed to read config/{name}: {e}')
        raise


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
    if os.path.exists(os.path.join(CONFIG_DIR, 'config.toml')):
        _merge(settings, _read('config.toml'))
    return settings


_settings = _load()


def get(key: str) -> Any:
    value = _settings
    for part in key.split('.'):
        value = value[part]
    return value
