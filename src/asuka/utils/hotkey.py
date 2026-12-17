import ctypes
import threading
from ctypes import wintypes
from typing import Callable, Tuple

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# From winuser.h
MODIFIERS = {'alt': 0x1, 'ctrl': 0x2, 'shift': 0x4, 'win': 0x8}
# What VkKeyScanW says has to be held for a character, in its high byte
HELD = {0x1: 'shift', 0x2: 'ctrl', 0x4: 'alt'}
MOD_NOREPEAT = 0x4000
VK_F1 = 0x70
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
PM_NOREMOVE = 0

user32 = ctypes.WinDLL('user32', use_last_error=True)
user32.VkKeyScanW.restype = ctypes.c_short


def parse(keys: str) -> Tuple[int, int]:
    *names, key = keys.lower().replace(' ', '').split('+')
    modifiers = MOD_NOREPEAT
    for name in names:
        if name not in MODIFIERS:
            raise ValueError(f'{name} is not ctrl, alt, shift or win')
        modifiers |= MODIFIERS[name]
    # These keys have the same code on every layout, a Russian one has no m to look up
    if len(key) == 1 and key.isascii() and key.isalnum():
        return modifiers, ord(key.upper())
    if len(key) == 1:
        # The low byte is the key for that letter on the keyboard layout in use
        code = user32.VkKeyScanW(ord(key))
        if code == -1:
            raise ValueError(f"{key} isn't on this keyboard")
        # Like shift for !, but a letter is just its key
        if not key.isalnum():
            for bit, held in HELD.items():
                if (code >> 8) & bit:
                    modifiers |= MODIFIERS[held]
        return modifiers, code & 0xff
    if key[:1] == 'f' and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        return modifiers, VK_F1 + int(key[1:]) - 1
    raise ValueError(f'{key} is not a letter, a digit or f1 to f24')


class Hotkey:
    def __init__(self, keys: str, on_press: Callable[[], None]):
        self.keys = keys
        self.on_press = on_press
        self.modifiers, self.key = parse(keys)
        self.registered = False
        self._thread_id = 0
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._listen, daemon=True)

    def start(self) -> bool:
        self._thread.start()
        self._ready.wait()
        return self.registered

    # The hotkey belongs to the thread that registered it and comes in its message queue
    def _listen(self) -> None:
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_NOREMOVE)
        self._thread_id = threading.get_native_id()
        self.registered = bool(user32.RegisterHotKey(None, 1, self.modifiers, self.key))
        if not self.registered:
            logger.error(f'Failed to set the hotkey {self.keys}: {ctypes.FormatError(ctypes.get_last_error())}')
        self._ready.set()
        if not self.registered:
            return
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                self.on_press()
        user32.UnregisterHotKey(None, 1)

    def close(self) -> None:
        if self.registered:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            self._thread.join()
