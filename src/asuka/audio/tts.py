import collections
import re
import threading
import time
from typing import Any, Callable, Iterable, Iterator, Optional, Union

import numpy as np
import sounddevice as sd
from moonshine_voice import MoonshineError, TextToSpeech, download_tts_assets

from asuka import console
from asuka.audio import devices
from asuka.utils import config
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

LANGUAGE = config.get('tts.language')
VOICE = config.get('tts.voice')
SPEED = config.get('tts.speed')
SPEAKERS = config.get('tts.speakers')

# Emoji and markdown symbols, the voice would read them out
UNSPEAKABLE = re.compile('[#_`\u2300-\u23ff\u2600-\u27bf\u2b00-\u2bff\ufe0f\u200d\U0001f000-\U0001faff]')
# Even a long action like *leans back and crosses her arms* is shorter, a * open this long wasn't one
MAX_ACTION = 200
# Seconds without a call from the speaker before it counts as gone, like headphones that got turned off
DEVICE_TIMEOUT = 2.0
# How fast the voice reads at speed 1, to guess the length of a sentence that isn't fully made yet
CHARS_PER_SECOND = 15
SPEAKERS_HINT = ('Check that your speakers or headphones are plugged in and turned on\n'
                 'Run with --devices to see the speakers there are')


def _speakable(pieces: Iterable[str]) -> Iterator[str]:
    # What came after a *, held back until it's clear whether it's an action like *smiles*
    held = None
    previous = ' '
    for piece in pieces:
        kept = ''
        for char in piece:
            if held is None:
                # A * inside a word never starts an action, like f*ck or the * at the end of *smiles*
                if char == '*' and not previous.isalnum():
                    held = ''
                elif char != '*':
                    kept += char
            elif char == '*':
                held = None
            # A * with a space after it is a bullet or "2 * 3", and an action doesn't go over a line or run this long
            elif (not held and char.isspace()) or char == '\n' or len(held) >= MAX_ACTION:
                kept += held + char
                held = None
            else:
                held += char
            previous = char
        kept = UNSPEAKABLE.sub('', kept)
        if kept:
            yield kept
    rest = UNSPEAKABLE.sub('', held or '')
    if rest:
        yield rest


def _said_part(text: str, played: float) -> str:
    if played >= 1:
        return text
    # The voice gives no word timings, so the cut is guessed from how much of the sentence's audio played
    heard = text[:int(len(text) * played) + 1]
    said = heard[:heard.rfind(' ') + 1].strip()
    return f'{said}...' if said else ''


def _resample(samples: np.ndarray, from_rate: int, to_rate: int) -> np.ndarray:
    if from_rate == to_rate:
        return samples
    length = round(len(samples) * to_rate / from_rate)
    return np.interp(np.linspace(0, len(samples) - 1, length), np.arange(len(samples)), samples).astype(np.float32)


class TTS:
    def __init__(self,
                 on_played: Optional[Callable[[np.ndarray, int, float], None]] = None,
                 language: str = LANGUAGE,
                 voice: str = VOICE,
                 speed: float = SPEED,
                 speakers: Union[str, int] = SPEAKERS):
        self.on_played = on_played
        self.language = language
        self.voice = voice
        self.speed = speed
        self.device = devices.find(speakers, 'output')
        self.first_audio_at: Optional[float] = None
        self._output_rate = 0
        self._output_latency = 0.0
        self._last_play_at = time.time()
        self._queue = collections.deque()
        self._position = 0
        # Each sentence as [text, samples, whether all of it is made], a sentence comes in several chunks
        self._sentences = []
        self._playing = -1
        self._sentence_played = 0
        self._stopped = False
        self._cancelling: Optional[threading.Thread] = None
        self._played = threading.Event()
        self._lock = threading.Lock()
        with console.step(f'Loading TTS voice {self.voice}', f'Voice, {self.voice}'):
            self.engine = self._initialize_engine()
            self.sample_rate = self._warm_up()
        self.player = self._initialize_player()

    def _initialize_engine(self) -> TextToSpeech:
        self._download_voice()
        try:
            return TextToSpeech().language(self.language).voice(self.voice).options({'speed': self.speed}).load()
        except MoonshineError as e:
            logger.error(f'Failed to load TTS voice {self.voice}: {e}')
            raise console.Failure(f'Failed to load TTS voice {self.voice}',
                                  'Check tts.voice and tts.language in config/config.toml')
        except OSError as e:
            logger.error(f'Failed to load TTS voice {self.voice}: {e}')
            raise console.Failure(f'Failed to load TTS voice {self.voice}')

    def _download_voice(self) -> None:
        try:
            with console.bar(f'TTS voice {self.voice}', sized=False) as update:
                download_tts_assets(self.language, voice=self.voice, on_progress=lambda done, _: update(done, 1))
        except OSError as e:
            logger.error(f'Failed to download TTS voice {self.voice}: {e}')
            raise console.Failure(f'Failed to download TTS voice {self.voice}', console.ONLINE_HINT)
        except (MoonshineError, ValueError) as e:
            logger.error(f'Failed to load TTS voice {self.voice}: {e}')
            raise console.Failure(f'Failed to load TTS voice {self.voice}',
                                  'Check tts.voice and tts.language in config/config.toml')

    def _warm_up(self) -> int:
        _, sample_rate = self.engine.synthesize('Hello.')
        return sample_rate

    def _initialize_player(self) -> sd.OutputStream:
        try:
            try:
                sd.check_output_settings(device=self.device, samplerate=self.sample_rate, channels=1, dtype='float32')
                rate = self.sample_rate
            except sd.PortAudioError:
                # Some devices only play at their own rate, so the voice gets resampled to it
                rate = int(sd.query_devices(self.device, 'output')['default_samplerate'])
            player = sd.OutputStream(device=self.device, samplerate=rate, channels=1, dtype='float32', latency='low',
                                     callback=self._play)
            # The callback passes these on, so they have to be set before its first call
            self._output_rate, self._output_latency = rate, player.latency
            player.start()
        except sd.PortAudioError as e:
            logger.error(f'Failed to open audio output: {e}')
            raise console.Failure('Failed to open audio output', SPEAKERS_HINT)
        return player

    def _play(self, outdata: np.ndarray, frames: int, time_info: Any, status: sd.CallbackFlags) -> None:
        self._last_play_at = time.time()
        outdata.fill(0)
        filled = 0
        with self._lock:
            while filled < frames and self._queue:
                if self._queue[0] is None:
                    self._queue.popleft()
                    self._played.set()
                    continue
                samples, sentence = self._queue[0]
                if sentence != self._playing:
                    self._playing = sentence
                    self._sentence_played = 0
                    if self.first_audio_at is None:
                        self.first_audio_at = time.time()
                count = min(frames - filled, len(samples) - self._position)
                outdata[filled:filled + count, 0] = samples[self._position:self._position + count]
                filled += count
                self._position += count
                self._sentence_played += count
                if self._position == len(samples):
                    self._queue.popleft()
                    self._position = 0
        if self.on_played:
            self.on_played(outdata[:, 0], self._output_rate, self._output_latency)

    def speak(self, pieces: Iterable[str]) -> str:
        # A cancel that lands after this point would end the new reply instead
        if self._cancelling:
            self._cancelling.join()
        # A reply that got stopped halfway leaves its cancel behind, which would end this one right away
        self.engine.cancel_stream()
        self.engine.next_chunk()
        with self._lock:
            self._stopped = False
            self.first_audio_at = None
            self._sentences = []
            self._playing = -1
            self._sentence_played = 0
            self._played.clear()
        for chunk in self.engine.stream(_speakable(pieces)):
            if not chunk.samples:
                continue
            samples = _resample(np.asarray(chunk.samples, dtype=np.float32), chunk.sample_rate, self.player.samplerate)
            with self._lock:
                if self._stopped:
                    break
                if chunk.text.strip() or not self._sentences:
                    self._sentences.append([chunk.text.strip(), 0, False])
                self._sentences[-1][1] += len(samples)
                self._sentences[-1][2] = chunk.is_final
                self._queue.append((samples, len(self._sentences) - 1))
        with self._lock:
            if not self._stopped:
                # Tells the player the reply is over once everything before it has played
                self._queue.append(None)
        reopened = False
        # Short waits so Ctrl+C still gets through on Windows
        while not self._played.wait(0.1):
            if time.time() - self._last_play_at > DEVICE_TIMEOUT:
                # PortAudio only knows the devices it saw at the start, so a new stream can land on the same dead one
                if reopened or not self._reopen_player():
                    logger.error('Failed to play audio, the rest of this reply stays quiet')
                    with self._lock:
                        self._queue.clear()
                        self._position = 0
                    break
                reopened = True
        with self._lock:
            return ' '.join(text for text, _, _ in self._sentences[:self._playing + 1] if text)

    def _reopen_player(self) -> bool:
        logger.error('Audio output stopped, opening it again...')
        old_player = self.player
        try:
            self.player = self._initialize_player()
        except RuntimeError:
            return False
        # Opening a bluetooth device can take a while, that time doesn't count
        self._last_play_at = time.time()
        try:
            old_player.close()
        except sd.PortAudioError as e:
            logger.error(f'Failed to close the old audio output: {e}')
        return True

    def stop(self) -> None:
        with self._lock:
            if self._sentence_played:
                text, length, made = self._sentences[self._playing]
                if not made:
                    length = max(length, len(text) / CHARS_PER_SECOND / self.speed * self.player.samplerate)
                self._sentences[self._playing][0] = _said_part(text, self._sentence_played / length)
                self._sentence_played = 0
            self._stopped = True
            self._queue.clear()
            self._position = 0
            self._played.set()
        # Cancelling waits for the sentence being synthesized right now, which can take most of a second
        if not (self._cancelling and self._cancelling.is_alive()):
            self._cancelling = threading.Thread(target=self.engine.cancel_stream, daemon=True)
            self._cancelling.start()

    def close(self) -> None:
        self.stop()
        self._cancelling.join()
        self.player.close()
        self.engine.close()
