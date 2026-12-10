import collections
import re
import threading
import time
from typing import Any, Iterable, Iterator, Optional, Set

import numpy as np
import sounddevice as sd
from moonshine_voice import MoonshineError, TextToSpeech

from utils import logging_config as lc
from utils import json_handler as jh
from utils import constants
from utils.config_loader import load_settings_from_json

logger = lc.configure_logger(__name__)

TTS_CONFIG_DEFS = {
    'LANGUAGE': ('tts.language', 'en_us'),
    'VOICE': ('tts.voice', 'kokoro_af_heart'),
    'SPEED': ('tts.speed', 1.0),
}

_config_values = load_settings_from_json(logger, jh.JsonHandler(constants.CONFIG_FILE_PATH), TTS_CONFIG_DEFS, "TTS")

LANGUAGE = _config_values['LANGUAGE']
VOICE = _config_values['VOICE']
SPEED = _config_values['SPEED']

# Emoji and markdown symbols, the voice would read them out
UNSPEAKABLE = re.compile('[#_`☀-➿️‍\U0001f000-\U0001faff]')


def _speakable(pieces: Iterable[str]) -> Iterator[str]:
    in_action = False
    for piece in pieces:
        kept = ''
        # Skip *smiles* and other actions, even when the stars come in different tokens
        for char in piece:
            if char == '*':
                in_action = not in_action
            elif not in_action:
                kept += char
        kept = UNSPEAKABLE.sub('', kept)
        if kept:
            yield kept


def _resample(samples: np.ndarray, from_rate: int, to_rate: int) -> np.ndarray:
    if from_rate == to_rate:
        return samples
    length = round(len(samples) * to_rate / from_rate)
    return np.interp(np.linspace(0, len(samples) - 1, length), np.arange(len(samples)), samples).astype(np.float32)


class TTS:
    def __init__(self,
                 language: str = LANGUAGE,
                 voice: str = VOICE,
                 speed: float = SPEED):
        self.language = language
        self.voice = voice
        self.speed = speed
        self.first_audio_at: Optional[float] = None
        self.last_audio_at = 0.0
        self._queue = collections.deque()
        self._position = 0
        self._spoken = []
        self._words: Set[str] = set()
        self._previous_words: Set[str] = set()
        self._speaking = False
        self._stopped = False
        self._played = threading.Event()
        self._lock = threading.Lock()
        self.engine = self._initialize_engine()
        self.sample_rate = self._warm_up()
        self.player = self._initialize_player()

    def _initialize_engine(self) -> TextToSpeech:
        logger.info(f'Loading TTS voice {self.voice}...')
        try:
            return TextToSpeech().language(self.language).voice(self.voice).options({'speed': self.speed}).load()
        except MoonshineError as e:
            logger.error(f'Failed to load TTS voice {self.voice}: {e}')
            raise

    def _warm_up(self) -> int:
        _, sample_rate = self.engine.synthesize('Hello.')
        return sample_rate

    def _initialize_player(self) -> sd.OutputStream:
        try:
            try:
                sd.check_output_settings(samplerate=self.sample_rate, channels=1, dtype='float32')
                rate = self.sample_rate
            except sd.PortAudioError:
                # Some devices only play at their own rate, so the voice gets resampled to it
                rate = int(sd.query_devices(kind='output')['default_samplerate'])
            player = sd.OutputStream(samplerate=rate, channels=1, dtype='float32', latency='low', callback=self._play)
            player.start()
        except sd.PortAudioError as e:
            logger.error(f'Failed to open audio output: {e}')
            raise RuntimeError('Failed to open audio output')
        return player

    def _play(self, outdata: np.ndarray, frames: int, time_info: Any, status: sd.CallbackFlags) -> None:
        outdata.fill(0)
        filled = 0
        with self._lock:
            while filled < frames and self._queue:
                if self._queue[0] is None:
                    self._queue.popleft()
                    self._played.set()
                    continue
                samples, text = self._queue[0]
                if self._position == 0:
                    self._spoken.append(text)
                    if self.first_audio_at is None:
                        self.first_audio_at = time.time()
                count = min(frames - filled, len(samples) - self._position)
                outdata[filled:filled + count, 0] = samples[self._position:self._position + count]
                filled += count
                self._position += count
                if self._position == len(samples):
                    self._queue.popleft()
                    self._position = 0
            if filled:
                self.last_audio_at = time.time()

    @property
    def is_speaking(self) -> bool:
        return self._speaking

    def recent_words(self) -> Set[str]:
        with self._lock:
            return self._words | self._previous_words

    def speak(self, pieces: Iterable[str]) -> str:
        # A reply that got stopped halfway leaves its cancel behind, which would end this one right away
        self.engine.cancel_stream()
        self.engine.next_chunk()
        with self._lock:
            self._speaking = True
            self._stopped = False
            self.first_audio_at = None
            self._spoken = []
            self._previous_words, self._words = self._words, set()
            self._played.clear()
        for chunk in self.engine.stream(_speakable(pieces)):
            if not chunk.samples:
                continue
            samples = _resample(np.asarray(chunk.samples, dtype=np.float32), chunk.sample_rate, self.player.samplerate)
            with self._lock:
                if self._stopped:
                    break
                self._queue.append((samples, chunk.text.strip()))
                self._words.update(re.findall(r"[a-z']+", chunk.text.lower()))
        with self._lock:
            if not self._stopped:
                # Tells the player the reply is over once everything before it has played
                self._queue.append(None)
        # Short waits so Ctrl+C still gets through on Windows
        while not self._played.wait(0.1):
            pass
        with self._lock:
            self._speaking = False
            return ' '.join(text for text in self._spoken if text)

    def stop(self) -> None:
        with self._lock:
            self._stopped = True
            self._queue.clear()
            self._position = 0
            self._played.set()
        # Waits for the sentence being synthesized right now, so the speaker has to go quiet before this
        self.engine.cancel_stream()

    def close(self) -> None:
        self.stop()
        self.player.close()
        self.engine.close()
