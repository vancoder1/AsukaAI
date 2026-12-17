import contextlib
import logging
import math
import sys
import threading
import time
from typing import Any, Callable, Iterator, List, Optional

from rich.console import Console, Group
from rich.filesize import pick_unit_and_suffix
from rich.live import Live
from rich.logging import RichHandler
from rich.progress import BarColumn, Progress, TaskProgressColumn, TextColumn, TimeRemainingColumn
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
METER = '▁▂▃▄▅▆▇█'
# The meter goes from silence at -60 dB to full at -10 dB
METER_FLOOR = -60
METER_RANGE = 50
# How much of the last level each 10ms keeps, so the meter falls smoothly
METER_FALL = 0.9
# Moonshine reports progress for files it already has, so a bar waits this long
BAR_DELAY = 0.5

# Piped output on Windows would otherwise be cp1252, which has no ✓ or ✗
if not sys.stdout.isatty():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# Lets a pipe get each line whole instead of cut at 80 characters
window = Console(theme=THEME, highlight=False, soft_wrap=not sys.stdout.isatty())
verbose = False


class Failure(RuntimeError):
    def __init__(self, message: str, hint: str = ''):
        super().__init__(message)
        self.hint = hint


# The end of what was said or typed is the part that's changing
def _end(text: str) -> str:
    return text if len(text) <= 60 else f'…{text[-59:]}'


class Status:
    # Set from several threads, the live view reads it on each refresh
    def __init__(self):
        self.level = 0.0
        self.heard = ''
        self.waiting = False
        self.thinking = False
        self.speaking = False
        self.remembering = False
        self.catching_up = False
        self.muted = False
        # Empty when she listens all the time
        self.talk_key = ''
        self.held = False
        self.typed = ''

    def hear(self, level: float) -> None:
        self.level = max(level, self.level * METER_FALL)

    def meter(self) -> str:
        db = 20 * math.log10(max(self.level, 1e-9))
        filled = round((db - METER_FLOOR) / METER_RANGE * len(METER))
        return METER[:max(0, min(filled, len(METER)))]

    def line(self, spinner: Spinner) -> Any:
        if self.catching_up:
            return self._spinning(spinner, 'catching up on memory…')
        if self.speaking:
            return Text.assemble(('● ', 'asuka'), ('speaking', 'dim'))
        if self.thinking:
            return self._spinning(spinner, 'thinking…')
        if self.muted:
            return Text.assemble(('● ', 'warn'), ('mic muted, type to her instead', 'dim'))
        if self.waiting:
            return Text.assemble(('● ', 'you'), ('go on…', 'dim'))
        if self.heard:
            return Text.assemble(('● ', 'you'), ('hearing you  ', 'dim'), (f'"{_end(self.heard)}"', 'you'))
        if self.remembering:
            return self._spinning(spinner, 'remembering…')
        if self.talk_key and not self.held:
            return Text.assemble(('● ', 'dim'), (f'hold {self.talk_key} to talk, or type', 'dim'))
        return Text.assemble(('● ', 'ok'), ('listening  ', 'dim'), (self.meter(), 'ok'))

    def _spinning(self, spinner: Spinner, text: str) -> Spinner:
        spinner.update(text=Text(text, 'dim'))
        return spinner


class _View:
    def __init__(self):
        self.step: Optional[Spinner] = None
        self.step_text = ''
        self.step_started = 0.0
        self.reply: Optional[str] = None
        # Piped, 'Asuka: ' waits for her first word, a failed reply leaves no empty line
        self.reply_printed = False
        self.listening = False
        self.spinner = Spinner('dots', style='asuka')

    def parts(self) -> List[Any]:
        # The live view draws this on its own thread, so each field is read once
        step, step_text, step_started, reply = self.step, self.step_text, self.step_started, self.reply
        parts = []
        if step:
            label = Text(f'{step_text}...')
            took = time.time() - step_started
            if took >= 3:
                label.append(f'  {took:.0f}s', 'dim')
            step.update(text=label)
            parts.append(step)
        if _bars.tasks:
            parts.append(_bars)
        if reply:
            parts.append(self._reply_lines(reply))
        elif reply is not None and not self.listening:
            parts.append(self.spinner)
            self.spinner.update(text=Text.assemble(('Asuka ', 'asuka'), ('is thinking…', 'dim')))
        if self.listening:
            parts.append(status.line(self.spinner))
            if status.typed and (status.muted or status.talk_key):
                parts.append(Text.assemble(('You: ', 'you'), f'{_end(status.typed)}▏'))
        return parts

    def _reply_lines(self, text: str) -> Text:
        reply = Text.assemble(('Asuka: ', 'asuka'), text)
        lines = reply.wrap(window, window.width)
        # A reply taller than the window would push the status line off
        room = max(window.height - 3, 1)
        if len(lines) > room:
            return Text('\n').join(lines[-room:])
        return reply

    def __rich__(self) -> Group:
        return Group(*self.parts())


status = Status()
_view = _View()
_bars = Progress(TextColumn('  {task.description}'), BarColumn(bar_width=30, complete_style='asuka'),
                 TaskProgressColumn(), TextColumn('{task.fields[size]}', style='dim'), TimeRemainingColumn())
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
    started = time.time()
    # A step can start inside another one, like Ollama starting while the model is checked
    outer = _view.step, _view.step_text, _view.step_started
    with _lock:
        _view.step, _view.step_text, _view.step_started = Spinner('dots', style='asuka'), text, started
    try:
        _redraw()
        yield
    finally:
        with _lock:
            _view.step, _view.step_text, _view.step_started = outer
        _redraw()
    if not done:
        return
    took = time.time() - started
    line = Text.assemble(('✓ ', 'ok'), done)
    if took >= 1:
        line.append(f'  {took:.1f}s', 'dim')
    window.print(line)


def you(text: str) -> None:
    window.print(Text.assemble(('You: ', 'you'), text))


def ask() -> str:
    return window.input(Text('You: ', 'you'))


def type_text(text: str) -> None:
    status.typed = text
    _redraw()


def reply_started() -> None:
    with _lock:
        _view.reply = ''
        _view.reply_printed = False
        status.thinking = True
    if window.is_terminal:
        _redraw()


def reply_token(text: str) -> None:
    with _lock:
        _view.reply += text
        status.thinking = False
        status.speaking = True
    if not window.is_terminal:
        if not _view.reply_printed:
            _view.reply_printed = True
            window.print('Asuka: ', end='')
        window.print(text, end='', markup=False, soft_wrap=True)


def reply_done(said: str, interrupted: bool) -> None:
    with _lock:
        _view.reply = None
        status.thinking = status.speaking = False
    if not window.is_terminal:
        if _view.reply_printed:
            window.print(' (interrupted)' if interrupted else '')
        elif interrupted:
            window.print('Asuka: (interrupted)')
        return
    _redraw()
    if not said and not interrupted:
        return
    line = Text.assemble(('Asuka: ', 'asuka'), said)
    if interrupted:
        line.append(' (interrupted)' if said else '(interrupted)', 'dim')
    window.print(line)


def listen() -> None:
    with _lock:
        _view.listening = True
    _redraw()


def is_listening() -> bool:
    return _view.listening


def stop() -> None:
    with _lock:
        _view.listening = False
    _redraw()


@contextlib.contextmanager
def bar(name: str, sized: bool = True) -> Iterator[Callable[[float, float], None]]:
    started = time.time()
    # The bar's task once it's shown, None when the window isn't a terminal
    shown: List[Optional[int]] = []

    def update(done: float, total: float) -> None:
        if not shown:
            if time.time() - started < BAR_DELAY:
                return
            logger.info(f'Downloading {name}...')
            if not window.is_terminal:
                shown.append(None)
                window.print(f'Downloading {name}...', markup=False)
                return
            with _lock:
                # No total gives a bar that moves back and forth
                shown.append(_bars.add_task(name, total=total or None, size=''))
            _redraw()
        if shown[0] is None:
            return
        size = ''
        if sized:
            unit, suffix = pick_unit_and_suffix(int(total or done), ['bytes', 'kB', 'MB', 'GB'], 1000)
            size = f'{done / unit:.1f}/{total / unit:.1f} {suffix}' if total else f'{done / unit:.1f} {suffix}'
        _bars.update(shown[0], completed=done, total=total or None, size=size)

    try:
        yield update
    finally:
        if shown and shown[0] is not None:
            with _lock:
                _bars.remove_task(shown[0])
            _redraw()
    if shown and shown[0] is not None:
        window.print(Text.assemble(('✓ ', 'ok'), f'Downloaded {name}'))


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
