import concurrent.futures
import ctypes
import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import font
from tkinter import messagebox
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional

import sv_ttk

from asuka import ROOT
from asuka import memory
from asuka.audio import devices
from asuka.audio import pocket
from asuka.utils import config
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

ICON = os.path.join(ROOT, 'assets', 'asuka.ico')
PORTRAIT = os.path.join(ROOT, 'assets', 'portrait.png')
SYSTEM_DEFAULT = 'System default'
CITIES = {'Guess it from my internet address': '', 'No weather': 'none'}
# Small enough for most computers, any other can be typed in
MODELS = ['MobiusDevelopment/Gemma4-E4B-Uncensored-A8F4-128K', 'gemma4:e4b', 'llama3.2', 'llama3.2:1b']
STT_MODELS = {'Most accurate': 'medium-streaming', 'Quicker': 'small-streaming',
              'Quickest, for slow computers': 'tiny-streaming'}
# Milliseconds between looks at whether the work in the background is done
POLL_GAP = 50
QUIET, PROBLEM = '#b8b8b8', '#ff8a80'
# The theme's own text is a little small to read
TEXT_SCALE = 1.15
# How tall a screen has to be for the window to fit, without any scaling
SCREEN_HEIGHT = 750
# The taskbar and the title bar
BARS = '68p'
BODY = 'SunValleyBodyFont'
PAD, GAP = '14p', '6p'
# From dwmapi.h
DWMWA_USE_IMMERSIVE_DARK_MODE = 20


class SettingsWindow:
    def __init__(self):
        self.root = self._initialize_root()
        # What each setting shows now, by its name in the config
        self.answers: Dict[str, Callable[[], Any]] = {}
        self._add_header()
        self.tabs = ttk.Notebook(self.root)
        self.tabs.grid(row=1, padx=PAD, sticky='nsew')
        self._add_her()
        self._add_listening()
        self._add_memory()
        self._add_privacy()
        self.status = ttk.Label(self.root, foreground=QUIET, wraplength='200p')
        self.status.grid(row=2, sticky='w', padx=PAD, pady=PAD)
        self.save_button = self._add_buttons()
        # Once the window is up, so loading Ollama doesn't slow it down
        self.root.after_idle(self._in_background, _installed_models, self._show_models)

    def _initialize_root(self) -> tk.Tk:
        if sys.platform == 'win32':
            # Without it Windows stretches the window and the text gets blurry
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        root = tk.Tk()
        # Shown once everything is in place
        root.withdraw()
        root.title('Asuka settings')
        root.resizable(False, False)
        scale = min(max(1, root.winfo_fpixels('1i') / 96), root.winfo_screenheight() / SCREEN_HEIGHT)
        # In pixels per point
        root.tk.call('tk', 'scaling', scale * 96 / 72)
        self._initialize_theme(root, scale)
        root.bind('<Escape>', self._close_unchanged)
        if sys.platform == 'win32':
            root.iconbitmap(ICON)
            self._darken_title_bar(root)
        return root

    def _initialize_theme(self, root: tk.Tk, scale: float) -> None:
        sv_ttk.set_theme('dark', root)
        # Its fonts are in pixels, so they stay small on a scaled screen
        for name in font.names(root):
            if name.startswith('SunValley'):
                named = font.nametofont(name, root)
                named.configure(size=round(named['size'] * TEXT_SCALE * scale))
        root.option_add('*TCombobox*Listbox.font', BODY)

    def _darken_title_bar(self, root: tk.Tk) -> None:
        root.update_idletasks()
        dark = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.windll.user32.GetParent(root.winfo_id()),
                                                   DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(dark), 4)

    def _add_header(self) -> None:
        header = ttk.Frame(self.root)
        header.grid(row=0, sticky='w', padx=PAD, pady=(PAD, GAP))
        self.portrait = tk.PhotoImage(master=self.root, file=PORTRAIT)
        # Half size on a screen without scaling
        if self.root.winfo_fpixels('1i') < 120:
            self.portrait = self.portrait.subsample(2)
        ttk.Label(header, image=self.portrait).grid(rowspan=2, padx=(0, PAD))
        ttk.Label(header, text='Asuka', font=('Segoe UI Semibold', 20)).grid(row=0, column=1, sticky='sw')
        ttk.Label(header, text='She uses what you change from her next start', foreground=QUIET).grid(
            row=1, column=1, sticky='nw')

    def _add_her(self) -> None:
        tab = self._add_tab('Her')
        self.voice = self._add_choice(tab, 'tts.voice', 'Voice', {voice: voice for voice in pocket.VOICES},
                                      f"Only {', '.join(pocket.VOICES_WITH_MOODS)} has her moods")
        self.speakers = self._add_choice(tab, 'tts.speakers', 'Speakers', _devices('output'))
        self.model = self._add_choice(tab, 'llama.model', 'Model', {model: model for model in MODELS},
                                      'gemma4:e4b is quicker but censored, llama3.2 for less than 6 GB\n'
                                      'of VRAM, llama3.2:1b without a GPU, or any other from ollama.com', True)
        if sys.platform == 'win32':
            self.pet = self._add_switch(tab, 'pet.show', 'Show her on the desktop')
            self.pet_size = self._add_slider(tab, 'pet.size', 'Her size', 200, 700, 10, 'px')
            from asuka import tray
            self.starts_with_windows = os.path.exists(tray.STARTUP_LINK)
            self.startup = tk.BooleanVar(self.root, self.starts_with_windows)
            self._add_row(tab, 'Start with Windows', self._switch(tab, self.startup))

    def _add_listening(self) -> None:
        tab = self._add_tab('Listening')
        self.mic = self._add_choice(tab, 'stt.microphone', 'Microphone', _devices('input'))
        self.stt_model = self._add_choice(tab, 'stt.model', 'Speech recognition', STT_MODELS)
        self.keyterms = self._add_text(tab, 'stt.keyterms', 'Names she mishears', ', '.join(config.get('stt.keyterms')),
                                       _terms, 'With commas between them, keep Asuka in')
        if sys.platform == 'win32':
            self.hotkey = self._add_text(tab, 'stt.mute_hotkey', 'Mute key', config.get('stt.mute_hotkey'), str.strip)
            self.talk_key = self._add_text(tab, 'stt.talk_key', 'Talk key', config.get('stt.talk_key'), str.strip,
                                           'Hold it to talk, like f9 or mouse4, or leave it empty')
        self.max_pause = self._add_slider(tab, 'stt.max_pause', 'Waits while you think', 0.5, 5, 0.5, 's')
        self.interrupt_after = self._add_slider(tab, 'stt.interrupt_after', 'Talk to stop her for', 0.1, 1, 0.1, 's')
        self.vad_threshold = self._add_slider(tab, 'stt.vad_threshold', 'Ignore noise', 0.3, 0.9, 0.1, '')

    def _add_memory(self) -> None:
        tab = self._add_tab('Memory')
        self.about_you = self._add_text(tab, 'llama.about_you', 'Always remembers', config.get('llama.about_you'), str.strip,
                                        'A line or two about you, like your name')
        self.forget_button = self._add_action(
            tab, 'Her memory', 'Forget everything', 'What she knows about you, her diary and your chats', _forget,
            'She forgets everything about you, all your talks, reminders and routines, old copies too. There is no way back. Memories from --session stay.')
        self.logs_button = self._add_action(
            tab, 'Logs', 'Delete the logs', 'They have everything you said to her', _delete_logs,
            'This deletes every log she kept. Her memory stays.')

    def _add_privacy(self) -> None:
        tab = self._add_tab('Privacy')
        self.offline = self._add_switch(tab, 'network.offline', 'Keep her fully offline',
                                        'No weather, websites, web searches or downloads,\nthe rest of her still works')
        self.city = self._add_choice(tab, 'senses.city', 'City', CITIES,
                                     'For the weather and holidays, like Springfield, Illinois', True)
        self.desktop = self._add_switch(tab, 'senses.desktop', 'Let her see your computer',
                                        'The app in front, what is playing, your breaks,\nand the screen when you ask')

    def _add_tab(self, title: str) -> ttk.Frame:
        tab = ttk.Frame(self.tabs, padding=PAD)
        tab.columnconfigure(1, weight=1)
        self.tabs.add(tab, text=title)
        return tab

    def _add_row(self, tab: ttk.Frame, title: str, widget: tk.Widget, hint: str = '') -> None:
        row = tab.grid_size()[1]
        ttk.Label(tab, text=title).grid(row=row, column=0, sticky='w', padx=(0, PAD), pady=GAP)
        # A click next to a wide switch would flip it too
        widget.grid(row=row, column=1, sticky='w' if isinstance(widget, ttk.Checkbutton) else 'ew', pady=GAP)
        if hint:
            ttk.Label(tab, text=hint, foreground=QUIET).grid(row=row + 1, column=1, sticky='w')

    def _add_choice(self, tab: ttk.Frame, key: str, title: str, choices: Dict[str, Any], hint: str = '',
                    typed: bool = False) -> ttk.Combobox:
        current = config.get(key)
        # Unplugged right now, only a part of its name, or typed in by hand
        if current not in choices.values():
            choices = {**choices, str(current): current}
        box = ttk.Combobox(tab, values=list(choices), width=36, font=BODY, state='normal' if typed else 'readonly')
        box.set(next(label for label, value in choices.items() if value == current))
        # The picked text stays highlighted otherwise
        box.bind('<<ComboboxSelected>>', lambda event: box.selection_clear())
        self.answers[key] = lambda: choices.get(box.get(), box.get().strip())
        self._add_row(tab, title, box, hint)
        return box

    def _add_text(self, tab: ttk.Frame, key: str, title: str, current: str, read: Callable[[str], Any],
                  hint: str = '') -> ttk.Entry:
        entry = ttk.Entry(tab, font=BODY)
        entry.insert(0, current)
        self.answers[key] = lambda: read(entry.get())
        self._add_row(tab, title, entry, hint)
        return entry

    def _switch(self, tab: ttk.Frame, value: tk.BooleanVar) -> ttk.Checkbutton:
        return ttk.Checkbutton(tab, variable=value, style='Switch.TCheckbutton')

    def _add_switch(self, tab: ttk.Frame, key: str, title: str, hint: str = '') -> tk.BooleanVar:
        value = tk.BooleanVar(self.root, config.get(key))
        self.answers[key] = value.get
        self._add_row(tab, title, self._switch(tab, value), hint)
        return value

    def _add_slider(self, tab: ttk.Frame, key: str, title: str, low: float, high: float, step: float,
                    unit: str) -> tk.DoubleVar:
        current = config.get(key)
        value = tk.DoubleVar(self.root, current)
        frame = ttk.Frame(tab)
        frame.columnconfigure(0, weight=1)
        shown = ttk.Label(frame, width=7, anchor='e')

        # A value between two steps from the config stays until the slider moves
        def read() -> float:
            return current if value.get() == current else round(round(value.get() / step) * step, 1)

        def show(*_: Any) -> None:
            shown.configure(text=f'{read()} {unit}'.strip())
        value.trace_add('write', show)
        show()
        ttk.Scale(frame, from_=low, to=high, variable=value).grid(sticky='ew')
        shown.grid(row=0, column=1)
        self.answers[key] = read
        self._add_row(tab, title, frame)
        return value

    def _add_action(self, tab: ttk.Frame, title: str, name: str, hint: str, work: Callable[[], str],
                    question: str) -> ttk.Button:
        def ask() -> None:
            if messagebox.askyesno(f'{name}?', question, parent=self.root, icon='warning', default='no'):
                self._in_background(work, self._show_done)
        button = ttk.Button(tab, text=name, command=ask)
        self._add_row(tab, title, button, hint)
        return button

    def _add_buttons(self) -> ttk.Button:
        buttons = ttk.Frame(self.root)
        buttons.grid(row=2, sticky='e', padx=PAD, pady=PAD)
        save = ttk.Button(buttons, text='Save', command=self._save, style='Accent.TButton', width=9)
        save.grid(row=0, column=0, padx=(0, GAP))
        ttk.Button(buttons, text='Close', command=self.root.destroy, width=9).grid(row=0, column=1)
        return save

    # Ollama and the city lookup can take seconds, the window stays usable meanwhile
    def _in_background(self, work: Callable[[], Any], done: Callable[[concurrent.futures.Future], None]) -> None:
        future = concurrent.futures.Future()

        def run() -> None:
            try:
                future.set_result(work())
            # Raised again where the result is read
            except Exception as e:
                future.set_exception(e)

        # Tk only works from its own thread, so it looks for the result instead of being told
        def look() -> None:
            if future.done():
                done(future)
            else:
                self.root.after(POLL_GAP, look)
        threading.Thread(target=run, daemon=True).start()
        look()

    def _show_models(self, found: concurrent.futures.Future) -> None:
        installed = [name.removesuffix(':latest') for name in found.result()]
        self.model['values'] = list(dict.fromkeys(MODELS + installed))

    def _show_done(self, work: concurrent.futures.Future) -> None:
        try:
            self._say(work.result(), QUIET)
        except OSError as e:
            logger.error(f'Failed to delete it: {e}')
            self._say(f"Couldn't delete it: {e.strerror}", PROBLEM)

    def _say(self, text: str, color: str) -> None:
        self.status.configure(text=text, foreground=color)

    def _changes(self) -> Dict[str, Any]:
        answers = {key: answer() for key, answer in self.answers.items()}
        # Nothing to run her on without one
        answers['llama.model'] = answers['llama.model'] or config.get('llama.model')
        return {key: value for key, value in answers.items() if value != config.get(key)}

    def _startup_change(self) -> Optional[bool]:
        if sys.platform != 'win32' or self.startup.get() == self.starts_with_windows:
            return None
        return self.startup.get()

    # Escape is also how people leave a text box, so it doesn't throw away changes
    def _close_unchanged(self, event: tk.Event) -> None:
        if not self._changes() and self._startup_change() is None:
            self.root.destroy()

    def _save(self) -> None:
        changes, startup = self._changes(), self._startup_change()
        if not changes and startup is None:
            self.root.destroy()
            return
        self.save_button.state(['disabled'])
        self._say('Saving...', QUIET)
        self._in_background(lambda: _store(changes, startup), self._saved)

    def _saved(self, stored: concurrent.futures.Future) -> None:
        self.save_button.state(['!disabled'])
        try:
            stored.result()
        except ValueError as e:
            self._say(str(e), PROBLEM)
        except Exception as e:
            logger.error(f'Failed to save the settings: {e!r}')
            self._say("Couldn't save it, the newest file in logs says why", PROBLEM)
        else:
            self.root.destroy()

    def _place(self) -> None:
        self.root.update_idletasks()
        left = (self.root.winfo_screenwidth() - self.root.winfo_reqwidth()) // 2
        top = (self.root.winfo_screenheight() - self.root.winfo_reqheight() - self.root.winfo_pixels(BARS)) // 2
        self.root.geometry(f'+{left}+{max(0, top)}')

    def run(self) -> None:
        self._place()
        self.root.deiconify()
        self.root.mainloop()


def _devices(kind: str) -> Dict[str, Any]:
    return {SYSTEM_DEFAULT: '', **devices.choices(kind)}


def _terms(text: str) -> List[str]:
    return [term.strip() for term in text.split(',') if term.strip()]


def _forget() -> str:
    session = os.path.join(ROOT, config.get('llama.history_dir'), config.get('llama.session_id'))
    if memory.ask_to_forget(session):
        return 'She forgot everything'
    return 'She is running, so she forgets everything on her next start'


def _delete_logs() -> str:
    lc.delete_logs()
    return 'The logs are gone'


# Ollama takes half a second to load, so setup only gets imported when it's needed
def _installed_models() -> List[str]:
    from asuka import setup
    return setup.installed_models() or []


def _check_hotkey(title: str, keys: str) -> None:
    from asuka.utils import hotkey
    try:
        hotkey.parse(keys)
    except ValueError as e:
        raise ValueError(f'{title}: {e}')


def _set_startup(on: bool) -> None:
    from asuka import tray
    try:
        tray.start_with_windows(on)
    except (subprocess.CalledProcessError, OSError) as e:
        logger.error(f'Failed to change starting with Windows: {e}')
        raise ValueError("Couldn't change starting with Windows")


def _store(changes: Dict[str, Any], startup: Optional[bool]) -> None:
    for key, title in (('stt.mute_hotkey', 'Mute key'), ('stt.talk_key', 'Talk key')):
        if changes.get(key):
            _check_hotkey(title, changes[key])
    if 'senses.city' in changes:
        from asuka import setup
        try:
            changes['senses.city'] = setup.check_city(changes['senses.city'] or 'auto')
        except ValueError as e:
            raise ValueError(f'{e}. Nothing is saved yet')
    if startup is not None:
        _set_startup(startup)
    try:
        if changes:
            config.save(changes)
    except (ValueError, OSError) as e:
        logger.error(f'Failed to save config/config.toml: {e}')
        raise ValueError("Couldn't save it, change config/config.toml by hand instead")


def open_window() -> bool:
    try:
        window = SettingsWindow()
    # No screen to open it on, like over SSH
    except tk.TclError as e:
        logger.info(f"Couldn't open the settings window: {e}")
        return False
    try:
        window.run()
    except KeyboardInterrupt:
        pass
    return True


# The tray starts it this way, without loading the rest of her
if __name__ == '__main__':
    open_window()
