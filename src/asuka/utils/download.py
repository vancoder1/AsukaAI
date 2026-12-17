import http.client
import os
import urllib.error
import urllib.request

from asuka import console
from asuka.utils import logging_config as lc
from asuka.utils import offline

logger = lc.configure_logger(__name__)

# Seconds a download can hang without getting any data before it gives up
TIMEOUT = 30
CHUNK = 1024 * 1024


def fetch(url: str, path: str, name: str) -> None:
    if os.path.exists(path):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with (urllib.request.urlopen(url, timeout=TIMEOUT) as response,
              open(f'{path}.part', 'wb') as file,
              console.bar(name) as update):
            total = response.length or 0
            done = 0
            while chunk := response.read(CHUNK):
                file.write(chunk)
                done += len(chunk)
                update(done, total)
            # A connection that drops halfway just ends the copy, the file would be cut off
            if response.length:
                raise urllib.error.ContentTooShortError(f'{response.length} bytes were missing', None)
        os.replace(f'{path}.part', path)
    except (OSError, http.client.HTTPException) as e:
        logger.error(f'Failed to download {name}: {e}')
        raise console.Failure(f'Failed to download {name}', offline.hint())
    logger.info(f'Downloaded {name}')
