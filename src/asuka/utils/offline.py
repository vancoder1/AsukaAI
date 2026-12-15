import os
import socket
import sys
from typing import Any, Set, Tuple
from urllib.parse import urlsplit

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

ONLINE_HINT = "Check that you're online, it only has to download once"
OFFLINE_HINT = 'She is kept offline. Run her once with --download to get it, or turn off network.offline'
# Where in each event's arguments the host or the address is
EVENTS = {'socket.connect': 1, 'socket.sendto': 1, 'socket.sendmsg': 1, 'socket.getaddrinfo': 0,
          'socket.gethostbyname': 0, 'socket.gethostbyaddr': 0, 'socket.getnameinfo': 0}
LOCAL = {'localhost', '127.0.0.1', '::1', '0.0.0.0', '::'}

active = False
_allowed = set(LOCAL)


# Ollama can run on another computer, only that one stays reachable
def _ollama_addresses() -> Set[str]:
    host = urlsplit('//' + os.environ.get('OLLAMA_HOST', '').split('://')[-1]).hostname
    if not host:
        return set()
    try:
        return {host} | {info[4][0] for info in socket.getaddrinfo(host, None)}
    except OSError as e:
        logger.error(f'Failed to find {host} from OLLAMA_HOST: {e}')
        return {host}


def _refuse(event: str, args: Tuple[Any, ...]) -> None:
    if event not in EVENTS:
        return
    target = args[EVENTS[event]]
    # Sockets inside this computer have a path, not a host and a port
    host = target[0] if isinstance(target, tuple) else target if 'host' in event or 'addr' in event else None
    if host is not None and (host.decode() if isinstance(host, bytes) else host) not in _allowed:
        raise ConnectionError(f"{host} isn't allowed while she is kept offline")


# The libraries she uses go through this too, not only her own code
def block() -> None:
    global active
    _allowed.update(_ollama_addresses())
    sys.addaudithook(_refuse)
    active = True
    logger.info('Kept offline')


def hint() -> str:
    return OFFLINE_HINT if active else ONLINE_HINT
