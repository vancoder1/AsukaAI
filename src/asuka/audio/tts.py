import collections
import queue
import re
import threading
import time
from typing import Any, Callable, Dict, Iterable, Iterator, Optional, Union

import numpy as np
import sounddevice as sd

from asuka import console
from asuka import mood_tags
from asuka.audio import devices, pocket
from asuka.utils import config
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

VOICE = config.get('tts.voice')
SPEAKERS = config.get('tts.speakers')

# Emoji and markdown symbols, the voice would read them out
UNSPEAKABLE = re.compile('[#_`\u2300-\u23ff\u2600-\u27bf\u2b00-\u2bff\ufe0f\u200d\U0001f000-\U0001faff]')
# An action is shorter than this, a * open this long wasn't one
MAX_ACTION = 200
# Where an action can start, after ... it's usually still the same sentence
NEW_SENTENCE = re.compile(r'(?:^|\n|\]|(?<!\.)[.!?]["\'”’)]*)\s*\Z')
# Seconds without a call from the speaker before it counts as gone
DEVICE_TIMEOUT = 2.0
# How fast jane reads, to guess the length of a sentence that isn't fully made yet
CHARS_PER_SECOND = 14
# A sentence ends at . ! ? or ... with a space after it, or at a new line
SENTENCE_END = re.compile(r'[.!?\u2026]+["\')]*\s+|\n')
# A run-on reply still gets spoken in pieces this long, cut at a space
MAX_SENTENCE = 250
SPEAKERS_HINT = ('Check that your speakers or headphones are plugged in and turned on\n'
                 'Run with --devices to see the speakers there are')


def _speakable(pieces: Iterable[str]) -> Iterator[str]:
    # What came after a *, held back until it's clear whether it's an action like *smiles*
    held = None
    said = ''
    previous = ' '
    for piece in pieces:
        kept = ''
        for char in piece:
            if held is None:
                # Not the start of an action, like in f*ck or at the end of *smiles* and **so good**
                if char == '*' and not previous.isalnum() and previous != '*':
                    held = ''
                elif char != '*':
                    kept += char
            elif char == '*':
                # Anything else is a word she stresses, like in I *know* you
                if not (held[:1].islower() and NEW_SENTENCE.search(said + UNSPEAKABLE.sub('', kept))):
                    kept += held
                held = None
            # "* " is a bullet or "2 * 3", and an action never goes over a line
            elif (not held and char.isspace()) or char == '\n' or len(held) >= MAX_ACTION:
                kept += held + char
                held = None
            else:
                held += char
            previous = char
        kept = UNSPEAKABLE.sub('', kept)
        said += kept
        if kept:
            yield kept
    rest = UNSPEAKABLE.sub('', held or '')
    if rest:
        yield rest


def _until(pieces: Iterable[str], stop: threading.Event) -> Iterator[str]:
    for piece in pieces:
        if stop.is_set():
            return
        yield piece


def _sentences(pieces: Iterable[str]) -> Iterator[str]:
    text = ''
    for piece in pieces:
        text += piece
        searched = 0
        while True:
            end = SENTENCE_END.search(text, searched)
            # "Soft. Hey" stays one sentence, so the mood is used and not read out
            if end and mood_tags.is_unfinished(text[:end.end()]):
                searched = end.end()
                continue
            if end:
                cut = end.end()
            elif len(text) > MAX_SENTENCE:
                cut = text.rfind(' ', 0, MAX_SENTENCE + 1)
                if cut <= 0:
                    cut = MAX_SENTENCE
            else:
                break
            sentence, text = text[:cut].strip(), text[cut:].lstrip()
            searched = 0
            # Nothing to say in "..." on its own
            if any(char.isalnum() for char in sentence):
                yield sentence
    if any(char.isalnum() for char in text):
        yield text.strip()


def _said_part(text: str, played: float) -> str:
    if played >= 1:
        return text
    # No word timings, so the cut is guessed from how much audio played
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
                 voice: str = VOICE,
                 speakers: Union[str, int] = SPEAKERS):
        self.on_played = on_played
        self.voice = voice
        self.device = devices.find(speakers, 'output')
        self.first_audio_at: Optional[float] = None
        self._output_rate = 0
        self._output_latency = 0.0
        self._last_play_at = time.time()
        self._queue = collections.deque()
        self._position = 0
        # Each sentence as [text, samples so far, whether that's all of it, mood]
        self._sentences = []
        self._playing = -1
        self._sentence_played = 0
        # What she sounds like right now, for her face on the desktop
        self.mood = 'neutral'
        self.level = 0.0
        self._stop = threading.Event()
        self._say_error: Optional[Exception] = None
        self._played = threading.Event()
        self._lock = threading.Lock()
        with console.step(f'Loading TTS voice {self.voice}', f'Voice, {self.voice}'):
            self.engine = self._initialize_engine()
            self.voice_states = self._load_voices()
            self.sample_rate = self.engine.sample_rate
            self._warm_up()
        self.player = self._initialize_player()

    def _initialize_engine(self) -> pocket.PocketTTS:
        pocket.download(self.voice)
        return pocket.PocketTTS()

    def _load_voices(self) -> Dict[str, Any]:
        neutral = self.engine.load_voice(pocket.voice_path(self.voice))
        if self.voice not in pocket.VOICES_WITH_MOODS:
            return dict.fromkeys(['neutral'] + mood_tags.MOODS, neutral)
        moods = {mood: self.engine.load_voice(pocket.mood_path(self.voice, mood)) for mood in mood_tags.MOODS}
        return {'neutral': neutral, **moods}

    def _warm_up(self) -> None:
        # The first sentence through the models is slow, better here than in her first reply
        for _ in self.engine.stream('Hello.', self.voice_states['neutral'], threading.Event()):
            pass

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
                    self.mood = self._sentences[sentence][3]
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
        self.level = float(np.sqrt(np.mean(outdata ** 2)))
        if self.on_played:
            self.on_played(outdata[:, 0], self._output_rate, self._output_latency)

    def speak(self, pieces: Iterable[str]) -> str:
        with self._lock:
            self._stop.clear()
            self.first_audio_at = None
            self._sentences = []
            self._playing = -1
            self._sentence_played = 0
            self.mood = 'neutral'
            self._played.clear()
        self._say_error = None
        sentences = queue.Queue()
        # Makes her voice on its own, so the next sentence gets read while this one is said
        saying = threading.Thread(target=self._say_all, args=(sentences,), daemon=True)
        saying.start()
        # Every reply starts calm, a tag changes her mood until the next one
        mood = 'neutral'
        try:
            for sentence in _sentences(_speakable(_until(pieces, self._stop))):
                mood, text = mood_tags.split(sentence, mood)
                if any(char.isalnum() for char in text):
                    sentences.put((text, mood))
        except BaseException:
            self.stop()
            raise
        finally:
            sentences.put(None)
            # Short waits so Ctrl+C still gets through on Windows
            while saying.is_alive():
                saying.join(0.1)
        if self._say_error:
            raise self._say_error
        with self._lock:
            if not self._stop.is_set():
                # Tells the player the reply is over once everything before it has played
                self._queue.append(None)
        reopened = False
        # Short waits so Ctrl+C still gets through on Windows
        while not self._played.wait(0.1):
            if time.time() - self._last_play_at > DEVICE_TIMEOUT:
                # PortAudio can hand back the same dead device, so it only tries once
                if reopened or not self._reopen_player():
                    logger.error('Failed to play audio, the rest of this reply stays quiet')
                    with self._lock:
                        self._queue.clear()
                        self._position = 0
                    break
                reopened = True
        with self._lock:
            return ' '.join(text for text, *_ in self._sentences[:self._playing + 1] if text)

    def _say_all(self, sentences: queue.Queue) -> None:
        try:
            while (sentence := sentences.get()) is not None:
                self._say(*sentence)
        # Raised again in speak, where it would have come out before
        except Exception as e:
            self._say_error = e
            self.stop()

    def _say(self, sentence: str, mood: str) -> None:
        with self._lock:
            if self._stop.is_set():
                return
            self._sentences.append([sentence, 0, False, mood])
            index = len(self._sentences) - 1
        for chunk in self.engine.stream(sentence, self.voice_states[mood], self._stop):
            samples = _resample(chunk, self.sample_rate, self.player.samplerate)
            with self._lock:
                if self._stop.is_set():
                    return
                self._sentences[index][1] += len(samples)
                self._queue.append((samples, index))
        with self._lock:
            self._sentences[index][2] = True

    def _reopen_player(self) -> bool:
        logger.error('Audio output stopped, opening it again...')
        old_player = self.player
        try:
            self.player = self._initialize_player()
        except console.Failure:
            return False
        # Opening a bluetooth device can take a while, that time doesn't count
        self._last_play_at = time.time()
        old_player.close()
        return True

    def stop(self) -> None:
        with self._lock:
            if self._sentence_played:
                text, length, made, _ = self._sentences[self._playing]
                if not made:
                    length = max(length, len(text) / CHARS_PER_SECOND * self.player.samplerate)
                self._sentences[self._playing][0] = _said_part(text, self._sentence_played / length)
                self._sentence_played = 0
            self._stop.set()
            self._queue.clear()
            self._position = 0
            self._played.set()

    def close(self) -> None:
        self.stop()
        self.player.close()
