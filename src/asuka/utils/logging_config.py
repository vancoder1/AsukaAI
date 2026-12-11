import datetime as dt
import logging
import os
from logging.handlers import RotatingFileHandler
from typing import Optional

from asuka import ROOT

LOG_DIR = os.path.join(ROOT, 'logs')
MAX_FILE_SIZE = 5 * 1024 * 1024
BACKUP_COUNT = 5
DATE_FORMAT = '%Y-%m-%d %H:%M:%S'


class CustomFormatter(logging.Formatter):
    COLORS = {
        logging.DEBUG: '\033[0;36m',  # Cyan
        logging.INFO: '\033[0;32m',  # Green
        logging.WARNING: '\033[0;33m',  # Yellow
        logging.ERROR: '\033[0;31m',  # Red
        logging.CRITICAL: '\033[0;35m'  # Magenta
    }
    RESET = '\033[0m'

    def __init__(self, fmt: str, datefmt: Optional[str] = None):
        super().__init__(fmt, datefmt)
        self._formatters = {level: logging.Formatter(color + fmt + self.RESET, datefmt)
                            for level, color in self.COLORS.items()}

    def format(self, record: logging.LogRecord) -> str:
        if record.levelno in self._formatters:
            return self._formatters[record.levelno].format(record)
        return super().format(record)


def _file_handler() -> RotatingFileHandler:
    os.makedirs(LOG_DIR, exist_ok=True)
    log_file = os.path.join(LOG_DIR, f"log_{dt.datetime.now().strftime('%Y-%m-%d')}.log")
    handler = RotatingFileHandler(log_file, maxBytes=MAX_FILE_SIZE, backupCount=BACKUP_COUNT, encoding='utf-8')
    handler.setFormatter(logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(name)s | %(filename)s:%(lineno)d | %(message)s', DATE_FORMAT))
    return handler


def _console_handler() -> logging.StreamHandler:
    handler = logging.StreamHandler()
    handler.setFormatter(CustomFormatter('%(asctime)s | %(levelname)-8s | %(name)s | %(message)s', DATE_FORMAT))
    return handler


def configure_logger(name: str) -> logging.Logger:
    # Every module logs through the one asuka logger, so the log file is only opened once
    app_logger = logging.getLogger('asuka')
    if not app_logger.handlers:
        app_logger.setLevel(logging.INFO)
        app_logger.addHandler(_file_handler())
        app_logger.addHandler(_console_handler())
        app_logger.propagate = False
    return logging.getLogger(name)
