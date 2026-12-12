import os
import shutil
import subprocess
import sys
import time

import httpx
import ollama

from asuka import ROOT
from asuka import console
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# Seconds Ollama gets to answer after it was started
START_TIMEOUT = 30
POLL_GAP = 0.5
# What OLLAMA_HOST can be and still mean the Ollama on this computer that its app starts
LOCAL_HOSTS = ('', '127.0.0.1', '127.0.0.1:11434', 'localhost', 'localhost:11434', '0.0.0.0', '0.0.0.0:11434')
WINDOWS_APP = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', 'Ollama', 'ollama app.exe')
MAC_APP = '/Applications/Ollama.app'


def is_local() -> bool:
    host = os.environ.get('OLLAMA_HOST', '').strip().removeprefix('http://').rstrip('/')
    return host in LOCAL_HOSTS


def is_installed() -> bool:
    return shutil.which('ollama') is not None or os.path.exists(WINDOWS_APP) or os.path.exists(MAC_APP)


def answers() -> bool:
    try:
        ollama.Client().list()
    except (ConnectionError, httpx.HTTPError):
        return False
    return True


def _launch() -> None:
    if sys.platform == 'win32' and os.path.exists(WINDOWS_APP):
        subprocess.Popen([WINDOWS_APP], creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
    elif sys.platform == 'darwin' and os.path.exists(MAC_APP):
        subprocess.Popen(['open', '-a', 'Ollama'])
    else:
        # It keeps running after Asuka closes, like it would as a service
        os.makedirs(os.path.join(ROOT, 'logs'), exist_ok=True)
        with open(os.path.join(ROOT, 'logs', 'ollama.log'), 'ab') as log:
            if sys.platform == 'win32':
                subprocess.Popen(['ollama', 'serve'], stdout=log, stderr=log,
                                 creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
            else:
                subprocess.Popen(['ollama', 'serve'], stdout=log, stderr=log, start_new_session=True)


def start() -> None:
    with console.step('Starting Ollama', 'Ollama'):
        try:
            _launch()
        except OSError as e:
            logger.error(f'Failed to start Ollama: {e}')
            raise console.Failure('Failed to start Ollama', 'Start the Ollama app yourself, then start Asuka again')
        give_up_at = time.time() + START_TIMEOUT
        while not answers():
            if time.time() > give_up_at:
                logger.error(f"Failed to start Ollama, it didn't answer within {START_TIMEOUT}s")
                raise console.Failure('Failed to start Ollama',
                                      'Start the Ollama app yourself, then start Asuka again')
            time.sleep(POLL_GAP)
