import subprocess
from typing import List

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

_failed = set()


# What a command printed
def read(command: List[str]) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, encoding='utf-8', errors='replace',
                              timeout=2).stdout
    except (OSError, subprocess.SubprocessError) as e:
        # Once, it runs every few seconds
        if command[0] not in _failed:
            logger.error(f'Failed to run {command[0]}: {e}')
        _failed.add(command[0])
        return ''


# If a command worked
def run(command: List[str]) -> bool:
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=5)
    except (OSError, subprocess.SubprocessError) as e:
        logger.error(f'Failed to run {command[0]}: {e}')
        return False
    if result.returncode:
        logger.error(f'Failed to run {command[0]}: {result.stderr.strip()}')
    return result.returncode == 0
