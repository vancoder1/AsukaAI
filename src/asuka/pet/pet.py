import os
import subprocess
import sys
import threading
import time
from typing import Any, Optional

from asuka import ROOT
from asuka import console
from asuka.utils import config
from asuka.utils import logging_config as lc
from asuka.utils import windows_desktop

logger = lc.configure_logger(__name__)

SIZE = config.get('pet.size')
PLACE_FILE = os.path.join(ROOT, 'data', 'pet.json')
# Seconds between looks at her, her mouth has to keep up with her voice
REFRESH = 1 / 30
# Seconds without the mouse, the keyboard or a talk before she dozes off
DOZES_AFTER = 5 * 60


class Pet:
    def __init__(self):
        self.manager: Optional[Any] = None
        self._busy_at = time.time()
        self._closed = threading.Event()
        self.process = self._initialize_process()

    def _initialize_process(self) -> subprocess.Popen:
        os.makedirs(os.path.dirname(PLACE_FILE), exist_ok=True)
        # Low priority, so drawing her never holds up her voice
        flags = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
        return subprocess.Popen([sys.executable, '-m', 'asuka.pet.window', str(SIZE), PLACE_FILE], cwd=ROOT,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                creationflags=flags)

    def start(self) -> None:
        threading.Thread(target=self._tell, daemon=True).start()
        threading.Thread(target=self._listen, daemon=True).start()

    def _tell(self) -> None:
        told = ''
        while not self._closed.wait(REFRESH):
            line = self._line()
            if line == told:
                continue
            told = line
            try:
                self.process.stdin.write(line)
                self.process.stdin.flush()
            # Her window is gone or closing, _listen logs why
            except (OSError, ValueError):
                return

    def _line(self) -> str:
        tts = self.manager.tts if self.manager else None
        senses = self.manager.senses if self.manager else None
        sound = 'music' if senses and senses.hears_music() else 'quiet'
        state = self._read_state()
        if state == 'speaking' and tts:
            return f'{state} {tts.mood} {tts.level:.3f} {sound}\n'
        return f'{state} neutral 0 {sound}\n'

    def _read_state(self) -> str:
        status = console.status
        if not self.manager:
            return 'asleep'
        state = 'listening'
        if status.speaking:
            state = 'speaking'
        elif status.thinking:
            state = 'thinking'
        elif status.muted:
            state = 'muted'
        elif status.heard or status.waiting or status.held:
            state = 'hearing'
        now = time.time()
        if state not in ('listening', 'muted'):
            self._busy_at = now
        idle = windows_desktop.idle_seconds()
        if idle is not None and min(idle, now - self._busy_at) > DOZES_AFTER:
            return 'asleep'
        return state

    def _listen(self) -> None:
        last = ''
        for line in self.process.stdout:
            last = line.strip() or last
            # A right click on her
            if line.strip() == 'mic' and self.manager and self.manager.stt:
                self.manager.toggle_mic()
        if self.process.wait():
            logger.error(f'Failed to keep her on the desktop: {last}')

    def close(self) -> None:
        self._closed.set()
        # It quits on its own once the pipe closes
        try:
            self.process.stdin.close()
        except OSError:
            pass
