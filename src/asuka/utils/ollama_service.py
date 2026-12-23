import os
import shutil
import subprocess
import sys
import time
from typing import Optional

import httpx
import ollama

from asuka import ROOT
from asuka import console
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# Seconds Ollama gets to answer after it was started
START_TIMEOUT = 30
POLL_GAP = 0.5
# Every OLLAMA_HOST that still means the Ollama app on this computer
LOCAL_HOSTS = ('', '127.0.0.1', '127.0.0.1:11434', 'localhost', 'localhost:11434', '0.0.0.0', '0.0.0.0:11434')
WINDOWS_APP = (os.path.join(os.environ['LOCALAPPDATA'], 'Programs', 'Ollama', 'ollama app.exe')
               if sys.platform == 'win32' else '')
MAC_APP = '/Applications/Ollama.app'
# The Linux service has its own models folder, a second one wouldn't see them
SERVICE_FILE = '/etc/systemd/system/ollama.service'
# Only there while systemd runs, WSL can have the service without it
SYSTEMD = '/run/systemd/system'
START_HINT = 'Start Ollama yourself, then start Asuka again'


def is_local() -> bool:
    host = os.environ.get('OLLAMA_HOST', '').strip().removeprefix('http://').rstrip('/')
    return host in LOCAL_HOSTS


def is_installed() -> bool:
    return shutil.which('ollama') is not None or os.path.exists(WINDOWS_APP) or os.path.exists(MAC_APP)


# Made through the proxy a VPN app sets in Windows, requests to this computer come back as 503
def connect(timeout: Optional[float] = None) -> ollama.Client:
    # Ollama can listen on 0.0.0.0, but Windows can't connect to it
    host = os.environ.get('OLLAMA_HOST', '').replace('0.0.0.0', '127.0.0.1')
    return ollama.Client(host=host, timeout=timeout, trust_env=False)


def answers() -> bool:
    try:
        connect(timeout=5).list()
    # Another program can sit on its port
    except (ollama.ResponseError, ConnectionError, httpx.HTTPError):
        return False
    return True


# One that answers can also run in Docker or WSL
def is_missing() -> bool:
    return is_local() and not is_installed() and not answers()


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
    if os.path.exists(SERVICE_FILE) and os.path.exists(SYSTEMD):
        logger.error("Failed to connect to Ollama, its service isn't running")
        raise console.Failure('Failed to connect to Ollama', 'Start it with: sudo systemctl start ollama')
    with console.step('Starting Ollama', 'Ollama'):
        try:
            _launch()
        except OSError as e:
            logger.error(f'Failed to start Ollama: {e}')
            raise console.Failure('Failed to start Ollama', START_HINT)
        give_up_at = time.time() + START_TIMEOUT
        while not answers():
            if time.time() > give_up_at:
                logger.error(f"Failed to start Ollama, it didn't answer within {START_TIMEOUT}s")
                raise console.Failure('Failed to start Ollama', START_HINT)
            time.sleep(POLL_GAP)
