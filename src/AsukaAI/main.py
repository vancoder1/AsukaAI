import argparse
import difflib
import logging
import queue
import re
import sys
import threading
import time
from typing import Any, Generator, Iterable, List, Optional, Set, Tuple

from moonshine_voice import MoonshineError

import ai_model
from utils import logging_config as lc

logging.getLogger("httpx").setLevel(logging.WARNING)
logger = lc.configure_logger(__name__)

FILLERS = {'um', 'uh', 'hmm', 'hm', 'mm', 'mhm', 'ah', 'oh', 'huh', 'er', 'erm', 'em'}


def new_words(text: str, heard: Set[str]) -> List[str]:
    # Her own voice coming back through the mic gets transcribed a bit off, so close matches count as heard
    # Single letters are skipped since "Asuka" tends to come back as "a sucker"
    return [word for word in re.findall(r"[a-z]+(?:'[a-z]+)*", text.lower())
            if len(word) > 1 and word not in FILLERS
            and not difflib.get_close_matches(word, heard, n=1, cutoff=0.8)]


def steady_words(text: str, previous: str, heard: Set[str]) -> Set[str]:
    # The end of a partial is often a guess that the next partial fixes, so a word has to show up in both
    return set(new_words(text, heard)) & set(new_words(previous, heard))


def strip_echo(text: str, heard: Set[str]) -> str:
    words = text.split()
    while words and not new_words(words[0], heard):
        words.pop(0)
    return ' '.join(words)


def is_echo(text: str, heard: Set[str]) -> bool:
    # A few of her words always come back misheard, like "which" as "witches", so a third of them have to be new
    found = new_words(text, heard)
    return not found or len(found) * 3 < len(new_words(text, set()))


class ConversationManager:
    def __init__(self, text_mode: bool = False, mute: bool = False, session_id: Optional[str] = None):
        self.text_mode = text_mode
        self.mute = mute
        self.session_id = session_id or ai_model.SESSION_ID
        self.turns = queue.Queue()
        self._interrupted = threading.Event()
        self._replying = False
        self._reply_started_at = 0.0
        self._last_partial = ''
        self._first_token_at: Optional[float] = None
        # Ollama goes last, a model left loaded there stays loaded after a failed start
        self.tts = None if mute else self._initialize_tts()
        self.stt = None if text_mode else self._initialize_stt()
        self.asuka_ai = self._initialize_ai_model()

    # The audio modules are imported here, so text mode with --mute works without PortAudio
    def _initialize_tts(self) -> Any:
        from audio import tts_engine
        logger.info('Initializing TTS...')
        return tts_engine.TTS()

    def _initialize_stt(self) -> Any:
        from audio import stt_engine
        logger.info('Initializing STT...')
        return stt_engine.STT(lambda text, start, end: self.turns.put((text, start, end)), self._on_text)

    def _initialize_ai_model(self) -> ai_model.AIModel:
        logger.info(f"Initializing AI Model (session '{self.session_id}')...")
        return ai_model.AIModel(session_id=self.session_id)

    def run(self) -> None:
        if self.stt:
            self.stt.start()
            logger.info('Listening, just start talking')
        while True:
            if self.text_mode:
                input_text = self._read_typed_input()
                if input_text.lower() == 'exit':
                    return
                self.reply(input_text, time.time())
            else:
                self.reply(*self._next_turn())

    def _read_typed_input(self) -> str:
        while True:
            try:
                text = input('\nYOU: ').strip()
            except EOFError:
                return 'exit'
            if text:
                return text

    def _next_turn(self) -> Tuple[str, float]:
        while True:
            try:
                # The timeout lets Ctrl+C through on Windows
                text, speech_start, speech_end = self.turns.get(timeout=0.1)
            except queue.Empty:
                continue
            # Started while she was talking, so some of it can be her own voice coming back
            heard = self.tts.recent_words() if self.tts and speech_start < self.tts.last_audio_at else set()
            text = strip_echo(text, heard)
            if not is_echo(text, heard):
                self.stt.restart()
                return text, speech_end

    def _on_text(self, text: str) -> None:
        if not self._replying:
            return
        heard = self.tts.recent_words() if self.tts else set()
        found = steady_words(text, self._last_partial, heard)
        self._last_partial = text
        # Before she makes a sound there's no echo to mix up with the user, so one word is enough
        audible = self.tts and self.tts.first_audio_at and self.tts.first_audio_at > self._reply_started_at
        if len(found) >= (self.stt.interrupt_words if audible else 1):
            self.interrupt()

    def _printed(self, tokens: Iterable[str]) -> Generator[str, None, None]:
        for token in tokens:
            if self._interrupted.is_set():
                return
            if self._first_token_at is None:
                self._first_token_at = time.time()
            print(token, end='', flush=True)
            yield token

    def reply(self, input_text: str, speech_end: float) -> None:
        logger.info(f'YOU: {input_text}')
        self._interrupted.clear()
        self._reply_started_at = time.time()
        self._first_token_at = None
        self._last_partial = ''
        self._replying = True
        print('AI: ', end='', flush=True)
        tokens = self.asuka_ai.stream(input_text)
        try:
            if self.tts:
                reply = self.tts.speak(self._printed(tokens))
                first_audio = self.tts.first_audio_at
            else:
                reply = ''.join(self._printed(tokens)).strip()
                first_audio = self._first_token_at
        finally:
            self._replying = False
            tokens.close()
        print()
        self.asuka_ai.remember(input_text, reply)
        if first_audio and self._first_token_at:
            logger.info(f"Replied {first_audio - speech_end:.2f}s after you stopped talking "
                        f"(turn {self._reply_started_at - speech_end:.2f}s, "
                        f"first token {self._first_token_at - self._reply_started_at:.2f}s)")

    def interrupt(self) -> None:
        if self._replying and not self._interrupted.is_set():
            logger.info('Interrupted')
        self._interrupted.set()
        if self.tts:
            self.tts.stop()

    def close(self) -> None:
        logger.info('Closing...')
        self.interrupt()
        if self.stt:
            self.stt.close()
        if self.tts:
            self.tts.close()
        self.asuka_ai.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Talk to Asuka')
    parser.add_argument('--text', action='store_true', help='Type to Asuka instead of talking')
    parser.add_argument('--mute', action='store_true', help="Don't speak the replies out loud")
    parser.add_argument('--session', help='Chat history to use instead of llama.session_id from the config')
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    manager = None
    try:
        manager = ConversationManager(args.text, args.mute, args.session)
        manager.run()
    except KeyboardInterrupt:
        logger.info('Exiting the program...')
    except (ConnectionError, RuntimeError, MoonshineError):
        # Already logged where it happened
        sys.exit(1)
    finally:
        if manager:
            manager.close()


if __name__ == '__main__':
    main()
