import contextlib
import logging
import sys
import threading
import time
from typing import Any, Iterator, List, Optional

from rich.console import Console, Group
from rich.live import Live
from rich.logging import RichHandler
from rich.spinner import Spinner
from rich.text import Text
from rich.theme import Theme

# logging_config imports this module, so its logger can't come from there
logger = logging.getLogger(__name__)

THEME = Theme({
    'you': 'bold cyan',
    'asuka': 'bold #ff87af',
    'ok': 'green',
    'warn': 'yellow',
    'err': 'bold red',
})

# Piped output on Windows would otherwise be cp1252, which has no ✓ or ✗
if not sys.stdout.isatty():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ONLINE_HINT = "Check that you're online, it only has to download once"

window = Console(theme=THEME, highlight=False)
verbose = False


class Failure(RuntimeError):
    def __init__(self, message: str, hint: str = ''):
        super().__init__(message)
        self.hint = hint


class _View:
    def __init__(self):
        self.step: Optional[Spinner] = None
        self.step_text = ''
        self.step_started = 0.0

    def parts(self) -> List[Any]:
        parts = []
        if self.step:
            label = Text(f'{self.step_text}...')
            took = time.time() - self.step_started
            if took >= 3:
                label.append(f'  {took:.0f}s', 'dim')
            self.step.update(text=label)
            parts.append(self.step)
        return parts

    def __rich__(self) -> Group:
        return Group(*self.parts())


_view = _View()
_live: Optional[Live] = None
_lock = threading.RLock()


def _redraw() -> None:
    global _live
    with _lock:
        wanted = window.is_terminal and bool(_view.parts())
        if wanted and not _live:
            _live = Live(_view, console=window, transient=True, refresh_per_second=12,
                         redirect_stdout=False, redirect_stderr=False)
            _live.start()
        elif not wanted and _live:
            _live.stop()
            _live = None
        elif _live:
            _live.refresh()


@contextlib.contextmanager
def step(text: str, done: str) -> Iterator[None]:
    # stacklevel points the log file at the line that started the step, not at this one
    logger.info(f'{text}...', stacklevel=3)
    if verbose:
        yield
        return
    if not window.is_terminal:
        window.print(f'{text}...', markup=False)
        yield
        return
    with _lock:
        _view.step, _view.step_text, _view.step_started = Spinner('dots', style='asuka'), text, time.time()
    try:
        _redraw()
        yield
    finally:
        with _lock:
            _view.step = None
        _redraw()
    if not done:
        return
    took = time.time() - _view.step_started
    line = Text.assemble(('✓ ', 'ok'), done)
    if took >= 1:
        line.append(f'  {took:.1f}s', 'dim')
    window.print(line)


def failed(error: Exception, log_path: str) -> None:
    if isinstance(error, Failure) and error.hint:
        window.print(Text('\n'.join(f'  {line}' for line in error.hint.splitlines())))
    window.print(Text(f'  Full log: {log_path}', 'dim'))


class WindowHandler(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self._rich = RichHandler(show_path=False, markup=False, log_time_format='%H:%M:%S')
        self._rich.setFormatter(logging.Formatter('%(name)s: %(message)s'))

    def emit(self, record: logging.LogRecord) -> None:
        if verbose:
            self._rich.console = window
            self._rich.emit(record)
        elif record.levelno >= logging.ERROR:
            window.print(Text.assemble(('✗ ', 'err'), record.getMessage()))
        elif record.levelno >= logging.WARNING:
            window.print(Text.assemble(('⚠ ', 'warn'), record.getMessage()))
