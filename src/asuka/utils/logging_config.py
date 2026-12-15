import datetime as dt
import glob
import logging
import os
from logging.handlers import RotatingFileHandler

from asuka import ROOT
from asuka import console

LOG_DIR = os.path.join(ROOT, 'logs')
LOG_FILE = os.path.join(LOG_DIR, f"log_{dt.datetime.now().strftime('%Y-%m-%d')}.log")
MAX_FILE_SIZE = 5 * 1024 * 1024
BACKUP_COUNT = 5
DATE_FORMAT = '%Y-%m-%d %H:%M:%S'


def _file_handler() -> RotatingFileHandler:
    os.makedirs(LOG_DIR, exist_ok=True)
    handler = RotatingFileHandler(LOG_FILE, maxBytes=MAX_FILE_SIZE, backupCount=BACKUP_COUNT, encoding='utf-8')
    handler.setFormatter(logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(name)s | %(filename)s:%(lineno)d | %(message)s', DATE_FORMAT))
    return handler


def delete_logs() -> None:
    for path in glob.glob(os.path.join(glob.escape(LOG_DIR), '*.log*')):
        try:
            os.remove(path)
        # Windows keeps a file that's in use, so that one gets emptied
        except PermissionError:
            open(path, 'w').close()


def configure_logger(name: str) -> logging.Logger:
    # Every module logs through the one asuka logger, so the log file is only opened once
    app_logger = logging.getLogger('asuka')
    if not app_logger.handlers:
        app_logger.setLevel(logging.INFO)
        app_logger.addHandler(_file_handler())
        app_logger.addHandler(console.WindowHandler())
        app_logger.propagate = False
    return logging.getLogger(name)
