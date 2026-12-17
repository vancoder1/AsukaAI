import ctypes
import threading
from ctypes import wintypes
from typing import Callable, Optional, Tuple

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# From winuser.h
MODIFIERS = {'alt': 0x1, 'ctrl': 0x2, 'shift': 0x4, 'win': 0x8}
# The same ones as keys, there are two for win
MODIFIER_KEYS = {0x1: (0x12,), 0x2: (0x11,), 0x4: (0x10,), 0x8: (0x5b, 0x5c)}
KEYS = {'mouse3': 0x04, 'mouse4': 0x05, 'mouse5': 0x06, 'rightshift': 0xa1, 'rightctrl': 0xa3, 'rightalt': 0xa5}
# What VkKeyScanW says has to be held for a character, in its high byte
HELD = {0x1: 'shift', 0x2: 'ctrl', 0x4: 'alt'}
MOD_NOREPEAT = 0x4000
VK_F1 = 0x70
WM_HOTKEY = 0x0312
PM_REMOVE = 1
# Seconds between looks at the keys, the shortest taps are about 30ms
POLL = 0.01

user32 = ctypes.WinDLL('user32', use_last_error=True)
user32.VkKeyScanW.restype = ctypes.c_short
user32.GetAsyncKeyState.restype = ctypes.c_short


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
    if key in KEYS:
        return modifiers, KEYS[key]
    raise ValueError(f"{key} is not a letter, a digit, f1 to f24, mouse3 to mouse5 or right ctrl, alt or shift")


class Hotkey:
    def __init__(self, keys: str, on_press: Callable[[], None], on_release: Optional[Callable[[], None]] = None):
        self.keys = keys
        self.on_press = on_press
        self.on_release = on_release
        self.modifiers, self.key = parse(keys)
        self._closed = threading.Event()
        self._thread = threading.Thread(target=self._watch, daemon=True)

    def start(self) -> None:
        self._thread.start()

    # Windows only sends a hotkey without other keys like shift down, so running in a game lost it
    def _is_down(self) -> bool:
        held = [keys for bit, keys in MODIFIER_KEYS.items() if self.modifiers & bit]
        return all(any(user32.GetAsyncKeyState(key) < 0 for key in keys) for keys in [(self.key,), *held])

    def _watch(self) -> None:
        # Works over apps that run as admin too, but only says when the keys go down
        registered = not self.on_release and user32.RegisterHotKey(None, 1, self.modifiers, self.key)
        if not registered and not self.on_release:
            logger.info(f'Another app uses {self.keys} too')
        msg = wintypes.MSG()
        was_down = False
        while not self._closed.wait(POLL):
            sent = user32.PeekMessageW(ctypes.byref(msg), None, WM_HOTKEY, WM_HOTKEY, PM_REMOVE)
            down = self._is_down()
            if (down or sent) and not was_down:
                self.on_press()
            elif was_down and not down and self.on_release:
                self.on_release()
            was_down = down
        if registered:
            user32.UnregisterHotKey(None, 1)

    def close(self) -> None:
        self._closed.set()
        if self._thread.is_alive():
            self._thread.join()
