import ctypes
import msvcrt
import sys
import threading
from ctypes import wintypes
from typing import Callable

from asuka import console

# From consoleapi.h
ENABLE_MOUSE_INPUT = 0x10
ENABLE_QUICK_EDIT_MODE = 0x40
ENABLE_EXTENDED_FLAGS = 0x80
# Seconds between looks at what was typed
POLL = 0.03

kernel32 = ctypes.WinDLL('kernel32')
kernel32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
kernel32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]


# Reads what gets typed in her window while the status line keeps changing
class Keyboard:
    def __init__(self, can_type: Callable[[], bool], on_line: Callable[[str], None]):
        self.can_type = can_type
        self.on_line = on_line
        self._mode = wintypes.DWORD()
        self._closed = threading.Event()
        self._thread = threading.Thread(target=self._watch, daemon=True)

    def start(self) -> None:
        self._handle = msvcrt.get_osfhandle(sys.stdin.fileno())
        # Nothing to type in when it's a pipe
        if not kernel32.GetConsoleMode(self._handle, ctypes.byref(self._mode)):
            return
        # A click would start selecting text, and that stops everything she prints until it's over
        # Without quick edit the mouse wheel comes here too and doesn't scroll anymore
        mode = self._mode.value & ~(ENABLE_QUICK_EDIT_MODE | ENABLE_MOUSE_INPUT)
        kernel32.SetConsoleMode(self._handle, mode | ENABLE_EXTENDED_FLAGS)
        self._thread.start()

    def _watch(self) -> None:
        while not self._closed.wait(POLL):
            while msvcrt.kbhit():
                self._press(msvcrt.getwch())

    def _press(self, char: str) -> None:
        # Arrows and F keys come in two parts, an à starts the same but comes alone
        if char in '\x00\xe0' and msvcrt.kbhit():
            msvcrt.getwch()
            return
        if not self.can_type():
            return
        typed = console.status.typed
        if char == '\r':
            console.type_text('')
            if typed.strip():
                self.on_line(typed.strip())
        elif char == '\b':
            console.type_text(typed[:-1])
        # Escape
        elif char == '\x1b':
            console.type_text('')
        elif char.isprintable():
            console.type_text(typed + char)

    def close(self) -> None:
        self._closed.set()
        if self._thread.is_alive():
            self._thread.join()
            kernel32.SetConsoleMode(self._handle, self._mode.value)
