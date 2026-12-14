import _thread
import ctypes
import os
import subprocess
import threading
from typing import Any, Dict, Optional

import pystray
from PIL import Image, ImageDraw

from asuka import ROOT
from asuka import console
from asuka.utils import config
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

ICON = os.path.join(ROOT, 'assets', 'asuka.ico')
USER_CONFIG = os.path.join(config.CONFIG_DIR, 'config.toml')
STARTUP_LINK = os.path.join(os.environ['APPDATA'], 'Microsoft', 'Windows', 'Start Menu', 'Programs', 'Startup',
                            'Asuka.lnk')
# Windows Terminal only minimizes when asked to hide, the old console window really hides
CONHOST = os.path.join(os.environ['SystemRoot'], 'System32', 'conhost.exe')
LINK_SCRIPT = ('$link = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LINK); '
               '$link.TargetPath = $env:TARGET; $link.Arguments = $env:ARGS; $link.WorkingDirectory = $env:DIR; '
               '$link.IconLocation = $env:ICON; $link.WindowStyle = 7; $link.Save()')
SW_HIDE = 0
SW_RESTORE = 9
# Seconds between looks at the status line
REFRESH = 0.2
SIZE = 32
DOTS = {'listening': '#5fd75f', 'hearing you': '#5fd75f', 'mic muted': '#ffd75f'}

user32 = ctypes.WinDLL('user32')


class Tray:
    def __init__(self, hidden: bool = False):
        self.hidden = hidden
        self.manager: Optional[Any] = None
        self.window = ctypes.windll.kernel32.GetConsoleWindow()
        self._state = 'starting'
        self._closed = threading.Event()
        self._images = self._initialize_images()
        self.icon = self._initialize_icon()

    def _initialize_images(self) -> Dict[str, Image.Image]:
        base = Image.open(ICON)
        # Picks the drawing made for small sizes instead of shrinking the big one
        base.size = (SIZE, SIZE)
        base = base.convert('RGBA')
        images = {'': base}
        for state, color in DOTS.items():
            image = base.copy()
            ImageDraw.Draw(image).ellipse((SIZE * 5 // 8, SIZE * 5 // 8, SIZE - 1, SIZE - 1), fill=color,
                                          outline='white', width=2)
            images[state] = image
        return images

    def _initialize_icon(self) -> pystray.Icon:
        menu = pystray.Menu(
            pystray.MenuItem(lambda item: 'Show window' if self.hidden else 'Hide window', self._toggle_window,
                             default=True),
            pystray.MenuItem('Mute microphone', self._toggle_mic, enabled=lambda item: self.manager is not None,
                             checked=lambda item: bool(self.manager and self.manager.stt.muted)),
            pystray.MenuItem('Open settings', self._open_settings),
            pystray.MenuItem('Start with Windows', self._toggle_startup,
                             checked=lambda item: os.path.exists(STARTUP_LINK)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem('Quit', self._quit))
        return pystray.Icon('Asuka', self._images[''], 'Asuka · starting', menu)

    def start(self) -> None:
        threading.Thread(target=self.icon.run, daemon=True).start()
        threading.Thread(target=self._watch, daemon=True).start()
        if self.hidden:
            user32.ShowWindow(self.window, SW_HIDE)

    def _watch(self) -> None:
        while not self._closed.wait(REFRESH):
            state = self._read_state()
            if state == self._state:
                continue
            # Started hidden, so this is the only way to know she's done loading
            if self._state == 'starting' and self.hidden:
                self.icon.notify('Just start talking', 'Asuka is listening')
            self._state = state
            self.icon.icon = self._images.get(state, self._images[''])
            self.icon.title = f'Asuka · {state}'
            self.icon.update_menu()

    def _read_state(self) -> str:
        status = console.status
        if not console.is_listening():
            return 'starting'
        if status.muted:
            return 'mic muted'
        if status.speaking:
            return 'speaking'
        if status.thinking:
            return 'thinking'
        if status.heard:
            return 'hearing you'
        return 'listening'

    def _toggle_window(self) -> None:
        self.hidden = not self.hidden
        user32.ShowWindow(self.window, SW_HIDE if self.hidden else SW_RESTORE)
        if not self.hidden:
            user32.SetForegroundWindow(self.window)

    def _toggle_mic(self) -> None:
        self.manager.toggle_mic()

    def _open_settings(self) -> None:
        if not os.path.exists(USER_CONFIG):
            with open(USER_CONFIG, 'w', encoding='utf-8') as file:
                file.write('# Copy the settings you want to change here from default.toml, with their [section]\n'
                           '# She picks them up the next time she starts\n')
        subprocess.Popen(['notepad', USER_CONFIG])

    def _toggle_startup(self) -> None:
        if os.path.exists(STARTUP_LINK):
            os.remove(STARTUP_LINK)
        else:
            self._add_to_startup()

    def _add_to_startup(self) -> None:
        start = os.path.join(ROOT, 'start.bat')
        env = dict(os.environ, LINK=STARTUP_LINK, TARGET=CONHOST, ARGS=f'cmd /c "{start}" --hidden', DIR=ROOT,
                   ICON=ICON)
        try:
            subprocess.run(['powershell', '-NoProfile', '-Command', LINK_SCRIPT], env=env, check=True,
                           capture_output=True)
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to add Asuka to startup: {e.stderr.decode(errors='replace')}")

    # Ctrl+C does the rest, the same as quitting from the window
    def _quit(self) -> None:
        _thread.interrupt_main()

    def close(self) -> None:
        self._closed.set()
        self.icon.stop()
        # So saying goodbye and any error can be seen
        if self.hidden:
            user32.ShowWindow(self.window, SW_RESTORE)
