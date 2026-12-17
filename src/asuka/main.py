import _thread
import argparse
import os
import queue
import sys
import threading
import time
from typing import IO, Any, Callable, Generator, Iterable, List, Optional, Tuple

from rich.text import Text

from asuka import ROOT
from asuka import actions
from asuka import ai_model
from asuka import console
from asuka import memory
from asuka import mood_tags
from asuka import senses
from asuka.utils import config
from asuka.utils import logging_config as lc
from asuka.utils import offline

logger = lc.configure_logger(__name__)

# Relative, it's shorter to read and the scripts start in the project folder
LOG_FILE = os.path.relpath(lc.LOG_FILE, ROOT)
PORTAUDIO_HINT = ('PortAudio is missing, install it with: sudo apt install libportaudio2\n'
                  'Text mode with --mute works without it')
MUTE_HOTKEY = config.get('stt.mute_hotkey') if sys.platform == 'win32' else ''
TALK_KEY = config.get('stt.talk_key') if sys.platform == 'win32' else ''
SHOW_PET = config.get('pet.show')
OFFLINE = config.get('network.offline')


# Says back what she heard, so Ollama and her memory stay out of --check
class Repeater:
    def stream(self, input_text: str) -> Generator[str, None, None]:
        yield f'You said: {input_text}'

    def heard(self) -> None:
        pass

    def remember(self, input_text: str, reply: Optional[str]) -> None:
        pass

    def close(self) -> None:
        pass


class ConversationManager:
    def __init__(self, text_mode: bool = False, mute: bool = False, session_id: Optional[str] = None,
                 check: bool = False):
        self.text_mode = text_mode
        self.mute = mute
        self.session_id = session_id or ai_model.SESSION_ID
        # --check never opens the chat, so it works next to her
        self.session_lock = None if check else self._initialize_lock()
        # Ollama takes the longest, so it loads the model while the rest loads here
        if not ((text_mode and mute) or check):
            threading.Thread(target=ai_model.preload, args=(ai_model.LLAMA_MODEL,), daemon=True).start()
        # Before the voice loads, so it starts while her own window is still in front
        self.senses = None if check else senses.Senses()
        self.actions = None if check else self._initialize_actions()
        self.turns = queue.Queue()
        self._interrupted = threading.Event()
        self._replying = False
        self._reply_started_at = 0.0
        self._first_token_at: Optional[float] = None
        self._shown = ''
        # The voice needs the STT first to tell its echo canceller what she says
        if not (text_mode and mute):
            self._stop_telemetry()
        self.stt = None if text_mode else self._initialize_stt()
        self.hotkeys = self._initialize_hotkeys() if self.stt else []
        self.keyboard = self._initialize_keyboard() if self.stt and sys.platform == 'win32' else None
        self.tts = None if mute else self._initialize_tts()
        self.asuka_ai = Repeater() if check else self._initialize_ai_model()
        if self.actions:
            self.actions.start()

    def _initialize_actions(self) -> actions.Actions:
        return actions.Actions(self._on_alarm, os.path.join(ai_model.HISTORY_DIR, f'{self.session_id}.actions.json'))

    def _initialize_lock(self) -> IO[str]:
        session = os.path.join(ai_model.HISTORY_DIR, self.session_id)
        session_lock = memory.lock(f'{session}.lock')
        if not session_lock:
            logger.error(f"Failed to start, Asuka is already running with session '{self.session_id}'")
            raise console.Failure(f"Failed to start, Asuka is already running with session '{self.session_id}'",
                                  'Close her other window first')
        try:
            memory.forget_if_asked(session)
        except OSError as e:
            logger.error(f'Failed to forget everything: {e}')
            raise console.Failure('Failed to forget everything, as asked in the settings',
                                  'Close what has her memory in data/chats open, then start her again')
        return session_lock

    def _stop_telemetry(self) -> None:
        from asuka.audio import telemetry
        telemetry.turn_off()

    # The audio modules are imported here, so text mode with --mute works without PortAudio
    def _initialize_tts(self) -> Any:
        try:
            from asuka.audio import tts
        # On Linux that's usually PortAudio not being installed
        except OSError as e:
            logger.error(f'Failed to load TTS: {e}')
            raise console.Failure('Failed to load TTS', PORTAUDIO_HINT)
        return tts.TTS(self.stt.echo_canceller.played if self.stt else None)

    def _initialize_stt(self) -> Any:
        try:
            from asuka.audio import stt
        except OSError as e:
            logger.error(f'Failed to load STT: {e}')
            raise console.Failure('Failed to load STT', PORTAUDIO_HINT)
        return stt.STT(self._on_turn, self._on_speech, push_to_talk=bool(TALK_KEY))

    def _initialize_hotkeys(self) -> List[Any]:
        hotkeys = []
        if MUTE_HOTKEY:
            hotkeys.append(self._initialize_hotkey('stt.mute_hotkey', MUTE_HOTKEY, self.toggle_mic))
        if TALK_KEY:
            hotkeys.append(self._initialize_hotkey('stt.talk_key', TALK_KEY, self.hold_to_talk, self.let_go))
            console.status.talk_key = TALK_KEY.title()
        return hotkeys

    def _initialize_hotkey(self, setting: str, keys: str, on_press: Callable[[], None],
                           on_release: Optional[Callable[[], None]] = None) -> Any:
        from asuka.utils import hotkey
        try:
            return hotkey.Hotkey(keys, on_press, on_release)
        except ValueError as e:
            logger.error(f'Failed to read {setting}: {e}')
            raise console.Failure(f'Failed to read {setting}', 'Write it like ctrl+alt+m, f9 or mouse4')

    def _initialize_keyboard(self) -> Any:
        from asuka.utils import keyboard
        return keyboard.Keyboard(lambda: not self.stt.listening, self._on_typed)

    def _initialize_ai_model(self) -> ai_model.AIModel:
        logger.info(f"Initializing AI Model (session '{self.session_id}')...")
        return ai_model.AIModel(session_id=self.session_id, senses=self.senses, actions=self.actions)

    def run(self) -> None:
        if self.stt:
            self.stt.start()
            for hotkey in self.hotkeys:
                hotkey.start()
            if self.keyboard:
                self.keyboard.start()
            muting = f'{MUTE_HOTKEY.title()} mutes the mic, ' if MUTE_HOTKEY else ''
            ready = f'Ready, hold {TALK_KEY.title()} to talk' if TALK_KEY else 'Listening, just start talking'
            logger.info(ready)
            # With --verbose the log line above is already in the window
            if not console.verbose:
                console.window.print(f'{ready}. {muting}Ctrl+C to quit', style='asuka')
            console.listen()
        else:
            console.window.print('Type to her and press Enter, /memory to see what she remembers, exit to quit',
                                 style='asuka')
        while True:
            if self.text_mode:
                input_text = self._read_typed_input()
                if input_text.lower() == 'exit':
                    return
                if input_text.lower() == '/memory':
                    self._show_memory()
                    continue
                self.reply(input_text, time.time())
            else:
                self.reply(*self._next_turn())

    def _show_memory(self) -> None:
        history = self.asuka_ai.history
        facts = [fact['text'] for fact in history['facts']]
        diary = [f"{memory.entry_dates(entry)}: {entry['text']}" for entry in history['diary']]
        for title, lines in (('What she knows about you', facts), ('Her diary', diary)):
            console.window.print(f'{title}:', style='asuka')
            for line in lines or ['Nothing yet.']:
                console.window.print(Text(f'- {line}'))
        # The newest messages only go into the facts and the diary once there are too many
        console.window.print(Text(f"Plus the last {len(history['messages'])} messages, not sorted into these yet", 'dim'))

    def _read_typed_input(self) -> str:
        while True:
            try:
                console.window.print()
                text = console.ask().strip()
            except EOFError:
                return 'exit'
            if text:
                return text

    def _next_turn(self) -> Tuple[str, float]:
        while True:
            turns = [self._wait_for_turn()]
            # Everything said while she was busy gets one answer, not one each
            while not self.turns.empty():
                turns.append(self.turns.get())
            self.stt.restart()
            # A muted mic drops what it heard, but not what was typed or an alarm
            turns = [turn for turn in turns if not (turn[2] and self.stt.muted)]
            if turns:
                return ' '.join(text for text, _, _ in turns if text), turns[-1][1]

    # The text, when it ended and if it came from the mic
    def _wait_for_turn(self) -> Tuple[str, float, bool]:
        while True:
            try:
                # The timeout lets Ctrl+C through on Windows
                return self.turns.get(timeout=0.1)
            except queue.Empty:
                self.stt.check_mic()

    def _on_turn(self, text: str, speech_end: float) -> None:
        # Talking that started just before her reply did never got to stop it
        if self._replying:
            self.interrupt()
        # Last, or she could stop the reply to this one
        self.turns.put((text, speech_end, True))

    # Runs on the timer's own thread
    def _on_alarm(self, text: str) -> None:
        self.asuka_ai.alarm(text)
        if self.text_mode:
            # Typing waits for Enter, so she can only bring it up with her next reply
            console.window.print(text, style='asuka', markup=False)
        else:
            # An empty turn, so she says it without anyone talking first
            self.turns.put(('', time.time(), False))

    # Runs on the microphone's thread
    def _on_speech(self) -> None:
        if self._replying:
            self.interrupt()
        else:
            # Talking stops her memory work, the network call it makes can't hold up the mic
            threading.Thread(target=self.asuka_ai.heard, daemon=True).start()

    # Runs on the keyboard's thread
    def _on_typed(self, text: str) -> None:
        if text.lower() == 'exit':
            # The same as Ctrl+C
            _thread.interrupt_main()
        elif text.lower() == '/memory':
            self._show_memory()
        else:
            self._on_speech()
            self.turns.put((text, time.time(), False))

    # Shows the reply without its mood tags, the voice still gets them
    def _printed(self, tokens: Iterable[str]) -> Generator[str, None, None]:
        tags = mood_tags.TagFilter()
        for token in tokens:
            if self._interrupted.is_set():
                return
            if self._first_token_at is None:
                self._first_token_at = time.time()
            self._show(tags.feed(token))
            yield token
        self._show(tags.flush())

    def _show(self, text: str) -> None:
        if text:
            self._shown += text
            console.reply_token(text)

    def reply(self, input_text: str, speech_end: float) -> None:
        logger.info(f'YOU: {input_text}')
        if not self.text_mode and input_text.strip():
            console.window.print()
            console.you(input_text)
        self._interrupted.clear()
        self._reply_started_at = time.time()
        self._first_token_at = None
        self._shown = ''
        self._replying = True
        reply = None
        console.reply_started()
        tokens = self.asuka_ai.stream(input_text)
        try:
            if self.tts:
                reply = self.tts.speak(self._printed(tokens))
                first_audio = self.tts.first_audio_at
            else:
                reply = mood_tags.strip(''.join(self._printed(tokens))).strip()
                first_audio = self._first_token_at
        finally:
            self._replying = False
            tokens.close()
            # Ctrl+C in the middle leaves no reply, what was shown so far stays on screen
            console.reply_done(self._shown.strip() if reply is None else reply,
                               reply is None or self._interrupted.is_set())
        self.asuka_ai.remember(input_text, reply)
        if self.actions:
            self.actions.after_reply()
        if first_audio and self._first_token_at:
            logger.info(f"Replied {first_audio - speech_end:.2f}s after you stopped talking "
                        f"(turn {self._reply_started_at - speech_end:.2f}s, "
                        f"first token {self._first_token_at - self._reply_started_at:.2f}s, "
                        f"voice {first_audio - self._first_token_at:.2f}s)")

    def interrupt(self) -> None:
        # Every partial after the first one would stop her again
        if self._interrupted.is_set():
            return
        if self._replying:
            logger.info('Interrupted')
        self._interrupted.set()
        if self.tts:
            self.tts.stop()

    def toggle_mic(self) -> None:
        self.stt.muted = not self.stt.muted
        console.status.muted = self.stt.muted
        logger.info('Microphone muted' if self.stt.muted else 'Microphone on')
        # Muted because someone walked in, so she stops talking too
        if self.stt.muted:
            self.interrupt()

    def hold_to_talk(self) -> None:
        if self.stt.muted:
            return
        self.stt.hold()
        console.status.held = True
        if self._replying:
            self.interrupt()

    def let_go(self) -> None:
        self.stt.let_go()
        console.status.held = False

    def close(self) -> None:
        self.interrupt()
        console.stop()
        for hotkey in self.hotkeys:
            hotkey.close()
        if self.keyboard:
            self.keyboard.close()
        if self.stt:
            self.stt.close()
        if self.tts:
            self.tts.close()
        # Before her memory work, one that goes off during it would be gone without being said
        if self.actions:
            self.actions.close()
        self.asuka_ai.close()
        if self.senses:
            self.senses.close()
        if self.session_lock:
            self.session_lock.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Talk to Asuka')
    parser.add_argument('--text', action='store_true', help='Type to Asuka instead of talking')
    parser.add_argument('--mute', action='store_true', help="Don't speak the replies out loud")
    parser.add_argument('--session', help='Chat history to use instead of llama.session_id from the config')
    parser.add_argument('--hidden', action='store_true', help='Start with the window hidden in the tray, Windows only')
    parser.add_argument('--verbose', action='store_true', help='Show the full log in the window too')
    parser.add_argument('--devices', action='store_true', help='List microphones and speakers and exit')
    parser.add_argument('--setup', action='store_true', help='Open her settings, with --text it asks in the terminal')
    parser.add_argument('--download', action='store_true', help='Download everything she needs and exit')
    parser.add_argument('--check', action='store_true', help='Say back what she hears, to check the mic and speakers')
    return parser.parse_args()


def _show_devices() -> None:
    try:
        from asuka.audio import devices
    except OSError as e:
        logger.error(f'Failed to load the list of devices: {e}')
        console.failed(console.Failure('Failed to load the list of devices', PORTAUDIO_HINT), LOG_FILE)
        sys.exit(1)
    devices.show()


def _run_setup(text_mode: bool) -> bool:
    try:
        from asuka import setup
    except OSError as e:
        logger.error(f'Failed to load the list of devices: {e}')
        console.failed(console.Failure('Failed to load the list of devices', PORTAUDIO_HINT), LOG_FILE)
        return False
    if text_mode or not _open_settings():
        return setup.run()
    return True


def _open_settings() -> bool:
    try:
        from asuka import settings_window
    # Linux keeps tkinter in a package of its own
    except ImportError as e:
        logger.info(f"Couldn't load the settings window: {e}")
        return False
    return settings_window.open_window()


def _start_tray(hidden: bool) -> Any:
    from asuka import tray
    icon = tray.Tray(hidden)
    icon.start()
    return icon


def _start_pet() -> Any:
    from asuka.pet import pet
    girl = pet.Pet()
    girl.start()
    return girl


def _print_header(session_id: str) -> None:
    header = Text.assemble(('Asuka', 'asuka'), (f'  {ai_model.short_name(ai_model.LLAMA_MODEL)} · session {session_id}', 'dim'),
                           (' · offline' if OFFLINE else '', 'dim'))
    console.window.print(header)


# Hidden in the tray, nobody sees what Python prints
def _log_crash(kind: Any, error: Any, trace: Any, *_: Any) -> None:
    logger.critical(f'Crashed, {LOG_FILE} has the details: {error!r}', exc_info=(kind, error, trace))


def main() -> None:
    sys.excepthook = _log_crash
    threading.excepthook = lambda crash: _log_crash(*crash)
    args = parse_args()
    console.verbose = args.verbose
    if args.devices:
        _show_devices()
        return
    if args.setup:
        sys.exit(0 if _run_setup(args.text) else 1)
    if args.download:
        from asuka import models
        try:
            done = models.download_all()
        except KeyboardInterrupt:
            logger.info('Exiting the program...')
            done = False
        sys.exit(0 if done else 1)
    if OFFLINE:
        offline.block()
    if sys.platform == 'win32':
        from asuka.utils import power
        power.stop_throttling()
    if args.check:
        console.window.print('Checking the mic and speakers, she says back what she hears', style='asuka')
    else:
        _print_header(args.session or ai_model.SESSION_ID)
    manager = None
    failure = None
    # Text mode needs the window to type in
    icon = _start_tray(args.hidden) if sys.platform == 'win32' and not args.text else None
    girl = None
    try:
        if sys.platform == 'win32' and SHOW_PET and not (args.mute or args.check):
            girl = _start_pet()
        manager = ConversationManager(args.text, args.mute, args.session, args.check)
        if icon:
            icon.manager = manager
        if girl:
            girl.manager = manager
        manager.run()
    except KeyboardInterrupt:
        logger.info('Exiting the program...')
    except (ConnectionError, RuntimeError) as e:
        failure = e
    finally:
        if icon:
            icon.close()
        if girl:
            girl.close()
        if manager:
            with console.step('Saying goodbye', ''):
                manager.close()
    if failure:
        # The error itself is already in the window, logged where it happened
        console.failed(failure, LOG_FILE)
        sys.exit(1)
    console.window.print('Bye!', style='asuka')
