import _thread
import ctypes
import os
import subprocess
import sys
import threading
from typing import Any, Dict, Optional

import pystray
from PIL import Image, ImageDraw

from asuka import ROOT
from asuka import console
from asuka.utils import config
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# From shlobj.h
CSIDL_PROGRAMS = 0x02
CSIDL_STARTUP = 0x07
CSIDL_FLAG_CREATE = 0x8000


# OneDrive and IT departments move these, so they don't come from the user folder
def _folder(csidl: int) -> str:
    path = ctypes.create_unicode_buffer(260)
    result = ctypes.windll.shell32.SHGetFolderPathW(None, csidl | CSIDL_FLAG_CREATE, None, 0, path)
    if result:
        logger.error(f'Failed to find the folder {csidl:#x}: error {result & 0xffffffff:#x}')
        raise OSError(f'Failed to find the folder {csidl:#x}')
    return path.value


ICON = os.path.join(ROOT, 'assets', 'asuka.ico')
USER_CONFIG = os.path.join(config.CONFIG_DIR, 'config.toml')
STARTUP_LINK = os.path.join(_folder(CSIDL_STARTUP), 'Asuka.lnk')
START_MENU_LINK = os.path.join(_folder(CSIDL_PROGRAMS), 'Asuka.lnk')
START = os.path.join(ROOT, 'start.bat')
# Windows Terminal only minimizes when asked to hide, the old console window really hides
CONHOST = os.path.join(os.environ['SystemRoot'], 'System32', 'conhost.exe')
LINK_SCRIPT = ('$link = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LINK); '
               '$link.TargetPath = $env:TARGET; $link.Arguments = $env:ARGS; $link.WorkingDirectory = $env:DIR; '
               '$link.IconLocation = $env:ICON; $link.WindowStyle = $env:STYLE; $link.Save()')
SW_SHOWNORMAL = 1
SW_SHOWMINNOACTIVE = 7
SW_HIDE = 0
SW_RESTORE = 9
# Seconds between looks at the status line
REFRESH = 0.2
SIZE = 32
DOTS = {'listening': '#5fd75f', 'hearing you': '#5fd75f', 'mic muted': '#ffd75f'}

user32 = ctypes.WinDLL('user32')


def make_link(path: str, args: str = '', style: int = SW_SHOWNORMAL) -> None:
    env = dict(os.environ, LINK=path, TARGET=CONHOST, ARGS=f'cmd /c "{START}"{args}', DIR=ROOT, ICON=ICON,
               STYLE=str(style))
    try:
        subprocess.run(['powershell', '-NoProfile', '-Command', LINK_SCRIPT], env=env, check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        logger.error(f"Failed to make the shortcut {path}: {e.stderr.decode(errors='replace')}")
        raise


# The installer runs this
def add_to_start_menu() -> None:
    make_link(START_MENU_LINK)


def start_with_windows(on: bool) -> None:
    if on:
        make_link(STARTUP_LINK, ' --hidden', SW_SHOWMINNOACTIVE)
    elif os.path.exists(STARTUP_LINK):
        os.remove(STARTUP_LINK)


class Tray:
    def __init__(self, hidden: bool = False):
        self.hidden = hidden
        self.manager: Optional[Any] = None
        self.window = ctypes.windll.kernel32.GetConsoleWindow()
        self._state = 'starting'
        self._settings: Optional[subprocess.Popen] = None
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
            pystray.MenuItem('Settings', self._open_settings),
            pystray.MenuItem('Open config file', self._open_config),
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
            # An open menu closes when it's updated, and only these two change it
            menu_changed = self._state == 'starting' or 'mic muted' in (state, self._state)
            self._state = state
            self.icon.icon = self._images.get(state, self._images[''])
            self.icon.title = f'Asuka · {state}'
            if menu_changed:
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
        if self._settings and self._settings.poll() is None:
            return
        self._settings = subprocess.Popen([sys.executable, '-m', 'asuka.settings_window'], cwd=ROOT,
                                          creationflags=subprocess.CREATE_NO_WINDOW)
        threading.Thread(target=self._wait_for_settings, args=(self._settings,), daemon=True).start()

    def _wait_for_settings(self, settings: subprocess.Popen) -> None:
        if settings.wait():
            logger.error('Failed to open her settings')
            self.icon.notify('There may be a mistake in config/config.toml', "Her settings didn't open")
        # Starting with Windows can be changed there too
        self.icon.update_menu()

    def _open_config(self) -> None:
        if not os.path.exists(USER_CONFIG):
            with open(USER_CONFIG, 'w', encoding='utf-8') as file:
                file.write('# Copy the settings you want to change here from default.toml, with their [section]\n'
                           '# She picks them up the next time she starts\n')
        subprocess.Popen(['notepad', USER_CONFIG])

    def _toggle_startup(self) -> None:
        try:
            start_with_windows(not os.path.exists(STARTUP_LINK))
        # Already in the log, the tick just stays off
        except subprocess.CalledProcessError:
            pass

    # Ctrl+C does the rest, the same as quitting from the window
    def _quit(self) -> None:
        _thread.interrupt_main()

    def close(self) -> None:
        self._closed.set()
        self.icon.stop()
        # So saying goodbye and any error can be seen
        if self.hidden:
            user32.ShowWindow(self.window, SW_RESTORE)
