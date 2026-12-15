import concurrent.futures
import ctypes
import os
import sys
import threading
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Dict, List

from asuka import ROOT
from asuka.audio import devices
from asuka.audio import pocket
from asuka.utils import config
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

ICON = os.path.join(ROOT, 'assets', 'asuka.ico')
SYSTEM_DEFAULT = 'System default'
CITIES = {'Guess it from my internet address': '', 'No weather': 'none'}
# Tried with her and small enough for most computers, the rest of the library can be typed in
MODELS = ['gemma4:e4b', 'llama3.2', 'llama3.2:1b']
# Milliseconds between looks at whether the work in the background is done
POLL_GAP = 50
QUIET = 'gray40'
PAD, GAP = '12p', '6p'


class SettingsWindow:
    def __init__(self):
        self.root = self._initialize_root()
        self.form = ttk.Frame(self.root, padding=PAD)
        self.form.grid(sticky='nsew')
        self.form.columnconfigure(1, weight=1)
        self.mics = self._device_choices('input')
        self.speakers = self._device_choices('output')
        self.mic = self._add_choice('Microphone', list(self.mics), _label(self.mics, config.get('stt.microphone')))
        self.speaker = self._add_choice('Speakers', list(self.speakers),
                                        _label(self.speakers, config.get('tts.speakers')))
        self.voice = self._add_choice('Voice', pocket.VOICES, config.get('tts.voice'),
                                      f"Only {', '.join(pocket.VOICES_WITH_MOODS)} has her moods")
        self.model = self._add_choice('Model', MODELS, config.get('llama.model'),
                                      'llama3.2 for less than 6 GB of VRAM, llama3.2:1b without a GPU,\n'
                                      'or type any other from ollama.com/library', True)
        self.city = self._add_choice('City', list(CITIES), _label(CITIES, config.get('senses.city')),
                                     'For the weather and holidays, like Springfield, Illinois', True)
        self.desktop = self._add_tick('Let her see which app is open, what is playing and the screen when asked',
                                      config.get('senses.desktop'))
        self.offline = self._add_tick('Keep her fully offline, without weather, websites and web searches',
                                      config.get('network.offline'))
        self.pet = self._add_tick('Show her on the desktop', config.get('pet.show'), sys.platform == 'win32')
        self.status = ttk.Label(self.form, text='She uses these from her next start', foreground=QUIET, wraplength='340p')
        self.status.grid(columnspan=2, sticky='w', pady=(PAD, 0))
        self.save_button = self._add_buttons()
        # Once the window is up, so loading Ollama doesn't slow it down
        self.root.after_idle(self._in_background, _installed_models, self._show_models)

    def _initialize_root(self) -> tk.Tk:
        if sys.platform == 'win32':
            # Without it Windows stretches the window and the text gets blurry
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        root = tk.Tk()
        root.title('Asuka settings')
        root.resizable(False, False)
        if sys.platform == 'win32':
            root.iconbitmap(ICON)
        return root

    def _device_choices(self, kind: str) -> Dict[str, Any]:
        choices = {SYSTEM_DEFAULT: '', **devices.choices(kind)}
        current = config.get(devices.SETTINGS[kind])
        # Unplugged right now, or only a part of its name
        if current not in choices.values():
            choices[str(current)] = current
        return choices

    def _add_choice(self, title: str, values: List[str], current: str, hint: str = '',
                    typed: bool = False) -> ttk.Combobox:
        ttk.Label(self.form, text=title).grid(column=0, sticky='w', padx=(0, PAD), pady=(GAP, 0))
        box = ttk.Combobox(self.form, values=values, width=48, state='normal' if typed else 'readonly')
        box.set(current)
        box.grid(column=1, row=self.form.grid_size()[1] - 1, sticky='ew', pady=(GAP, 0))
        if hint:
            ttk.Label(self.form, text=hint, foreground=QUIET).grid(column=1, sticky='w')
        return box

    def _add_tick(self, title: str, current: bool, shown: bool = True) -> tk.BooleanVar:
        tick = tk.BooleanVar(self.root, current)
        if shown:
            ttk.Checkbutton(self.form, text=title, variable=tick).grid(columnspan=2, sticky='w', pady=(GAP, 0))
        return tick

    def _add_buttons(self) -> ttk.Button:
        buttons = ttk.Frame(self.form)
        buttons.grid(columnspan=2, sticky='e', pady=(PAD, 0))
        save = ttk.Button(buttons, text='Save', command=self._save)
        save.grid(row=0, column=0, padx=(0, GAP))
        ttk.Button(buttons, text='Close', command=self.root.destroy).grid(row=0, column=1)
        self.root.bind('<Escape>', lambda event: self.root.destroy())
        return save

    # Ollama and the city lookup can take seconds, the window stays usable meanwhile
    def _in_background(self, work: Callable[[], Any], done: Callable[[concurrent.futures.Future], None]) -> None:
        future = concurrent.futures.Future()

        def run() -> None:
            try:
                future.set_result(work())
            except (ValueError, OSError) as e:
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

    def _say(self, text: str, color: str) -> None:
        self.status.configure(text=text, foreground=color)

    def _changes(self) -> Dict[str, Any]:
        city = self.city.get().strip()
        answers = {
            'stt.microphone': self.mics[self.mic.get()],
            'tts.speakers': self.speakers[self.speaker.get()],
            'tts.voice': self.voice.get(),
            'llama.model': self.model.get().strip() or config.get('llama.model'),
            'senses.city': CITIES.get(city, city),
            'senses.desktop': self.desktop.get(),
            'network.offline': self.offline.get(),
            'pet.show': self.pet.get(),
        }
        return {key: value for key, value in answers.items() if value != config.get(key)}

    def _save(self) -> None:
        changes = self._changes()
        if not changes:
            self.root.destroy()
            return
        self.save_button.state(['disabled'])
        self._say('Saving...', QUIET)
        self._in_background(lambda: _store(changes), self._saved)

    def _saved(self, stored: concurrent.futures.Future) -> None:
        self.save_button.state(['!disabled'])
        try:
            stored.result()
        except ValueError as e:
            self._say(str(e), 'firebrick')
        else:
            self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def _label(choices: Dict[str, Any], current: Any) -> str:
    return next((label for label, value in choices.items() if value == current), str(current))


# Ollama takes half a second to load, so setup only gets imported when it's needed
def _installed_models() -> List[str]:
    from asuka import setup
    return setup.installed_models() or []


def _store(changes: Dict[str, Any]) -> None:
    if 'senses.city' in changes:
        from asuka import setup
        changes['senses.city'] = setup.check_city(changes['senses.city'] or 'auto')
    try:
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
