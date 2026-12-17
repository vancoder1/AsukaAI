import collections
import queue
import threading
import time
from typing import Any, Callable, List, Optional, Tuple, Union

import numpy as np
import sounddevice as sd
from moonshine_voice import MoonshineError, TranscriptEventListener
from moonshine_voice.transcriber import LineCompleted, LineStarted, LineTextChanged, Transcriber

from asuka import console
from asuka.audio import devices, echo_canceller, moonshine, turn_detector, voice_detector
from asuka.utils import config
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

LANGUAGE = config.get('stt.language')
MICROPHONE = config.get('stt.microphone')
MODEL = config.get('stt.model')
KEYTERMS = config.get('stt.keyterms')
VAD_THRESHOLD = config.get('stt.vad_threshold')
VAD_WINDOW = config.get('stt.vad_window')
MAX_PAUSE = config.get('stt.max_pause')
INTERRUPT_AFTER = config.get('stt.interrupt_after')
SAMPLE_RATE = 16000
MIC_HINT = ("Check that it's plugged in and that apps are allowed to use it\n"
            'Run with --devices to see the microphones there are')
# Chunks it takes while the echo canceller learns, her echo is always shorter
LEARNING_CHUNKS = 16
# Chunks of quiet before Smart Turn gets asked, sooner than Moonshine ends a line
QUIET_CHUNKS = 6
# Mic blocks are 10ms, enough of them for all that Smart Turn looks at
RECENT_BLOCKS = turn_detector.WINDOW // (SAMPLE_RATE // 100)
# Smart Turn's own cut-off for a finished turn
COMPLETE = 0.5
# Surer on a short pause, people stop that long mid-sentence
SURE = 0.9
# Strong enough for her name, at 16 every word comes out as a keyterm
KEYTERM_BOOST = 4
# At most this, so a short word over her voice still starts a line
LINE_THRESHOLD = 0.3
# Seconds without a call from the mic before it counts as gone, bluetooth ones start slow
MIC_TIMEOUT = 5.0
# Seconds she goes on listening once the talk key is up, people let go on the last word
TALK_TAIL = 0.25
# Samples a stream can take before it starts over, each update goes over all of them again
LONG_STREAM = 60 * SAMPLE_RATE


class STT(TranscriptEventListener):
    def __init__(self,
                 on_turn: Callable[[str, float], None],
                 on_speech: Callable[[], None],
                 language: str = LANGUAGE,
                 model: str = MODEL,
                 keyterms: List[str] = KEYTERMS,
                 vad_threshold: float = VAD_THRESHOLD,
                 vad_window: float = VAD_WINDOW,
                 max_pause: float = MAX_PAUSE,
                 interrupt_after: float = INTERRUPT_AFTER,
                 microphone: Union[str, int] = MICROPHONE,
                 push_to_talk: bool = False):
        self.on_turn = on_turn
        self.on_speech = on_speech
        self.language = language
        self.model = model
        self.keyterms = keyterms
        self.vad_threshold = vad_threshold
        self.vad_window = vad_window
        self.max_pause = max_pause
        self.interrupt_after = interrupt_after
        self.push_to_talk = push_to_talk
        self.device = devices.find(microphone, 'input')
        self.started_at = 0.0
        self.muted = False
        self._held_until = 0.0
        self._was_listening = False
        self._stopping = False
        self.mic: Optional[sd.InputStream] = None
        self._resampler: Optional[echo_canceller.Resampler] = None
        self._heard_at = 0.0
        self._opened_at = 0.0
        self._voiced = 0
        self._quiet = QUIET_CHUNKS
        self._spoke = False
        self._talking = False
        self._recent = collections.deque(maxlen=RECENT_BLOCKS)
        self._ended_early = False
        self._voiced_needed = round(interrupt_after * SAMPLE_RATE / voice_detector.CHUNK)
        self._heard = queue.Queue()
        # Where the voice detector heard someone, in samples since the Moonshine stream started
        self._voiced_spans: List[Tuple[int, int]] = []
        self._fed = 0
        self._closed = threading.Event()
        self._lines: List[str] = []
        self._audio = np.zeros(0, dtype=np.float32)
        self._speech_end = 0.0
        self._timer: Optional[threading.Timer] = None
        self._lock = threading.Lock()
        self._stream_lock = threading.Lock()
        self.echo_canceller = echo_canceller.EchoCanceller()
        self.voice_detector = self._initialize_voice_detector()
        self.turn_detector = self._initialize_turn_detector()
        self.transcriber = self._initialize_transcriber()
        self.stream = self._initialize_stream()
        self.worker = threading.Thread(target=self._transcribe, daemon=True)

    def _initialize_voice_detector(self) -> voice_detector.SileroVAD:
        with console.step('Loading Silero VAD', 'Voice detection'):
            return voice_detector.SileroVAD()

    def _initialize_turn_detector(self) -> turn_detector.SmartTurn:
        with console.step('Loading Smart Turn', 'Smart Turn'):
            return turn_detector.SmartTurn()

    def _initialize_transcriber(self) -> Transcriber:
        with console.step(f'Loading STT model {self.model}', f'Speech recognition, {self.model}'):
            model_path, model_arch = moonshine.download(self.language, self.model)
            try:
                options = {'vad_threshold': min(LINE_THRESHOLD, self.vad_threshold), 'vad_window_duration': self.vad_window,
                           'keyterm_boost': KEYTERM_BOOST}
                transcriber = Transcriber(model_path, model_arch, options=options)
            except (MoonshineError, OSError) as e:
                logger.error(f'Failed to load STT model {self.model}: {e}')
                raise console.Failure(f'Failed to load STT model {self.model}')
            try:
                transcriber.set_keyterms(self.keyterms)
            except MoonshineError as e:
                logger.error(f'Failed to set stt.keyterms: {e}')
                raise console.Failure('Failed to set stt.keyterms', 'Put each word in its own quotes, without commas')
            return transcriber

    def _initialize_stream(self) -> Any:
        stream = self.transcriber.create_stream()
        stream.add_listener(self)
        return stream

    def _initialize_mic(self) -> sd.InputStream:
        try:
            sd.check_input_settings(device=self.device, samplerate=SAMPLE_RATE, channels=1, dtype='float32')
            rate = SAMPLE_RATE
        except sd.PortAudioError:
            # Some devices only record at their own rate, so it gets resampled
            rate = int(sd.query_devices(self.device, 'input')['default_samplerate'])
        self._resampler = echo_canceller.Resampler(rate, SAMPLE_RATE)
        return sd.InputStream(device=self.device, samplerate=rate, channels=1, dtype='float32', blocksize=rate // 100,
                              latency='low', callback=self._hear)

    def start(self) -> None:
        self.stream.start()
        self.worker.start()
        try:
            self._open_mic()
        except sd.PortAudioError as e:
            logger.error(f'Failed to open the microphone: {e}')
            raise console.Failure('Failed to open the microphone', MIC_HINT)
        self.started_at = time.time()

    def _open_mic(self) -> None:
        try:
            self.mic = self._initialize_mic()
            self.echo_canceller.start()
            self.mic.start()
        finally:
            self._opened_at = time.time()

    # A mic that got unplugged only goes quiet, nothing else tells
    def check_mic(self) -> None:
        if time.time() - max(self._heard_at, self._opened_at) < MIC_TIMEOUT:
            return
        # Said once, it can stay unplugged for hours
        if self._heard_at > self._opened_at:
            logger.error('The microphone stopped, opening it again until it works...')
        if self.mic:
            self.mic.close()
            self.mic = None
        try:
            self._open_mic()
        # Still unplugged, the next try comes soon
        except sd.PortAudioError:
            pass

    def restart(self) -> None:
        # Someone's already talking again, that would cut their sentence in two
        if self._quiet < QUIET_CHUNKS:
            return
        with self._stream_lock:
            self._restart_stream()

    def _restart_stream(self) -> None:
        # Moonshine rereads every line on each update, so a long talk gets slower
        self.stream.stop()
        self.stream.start()
        self.started_at = time.time()
        self._voiced_spans = []
        self._fed = 0

    def hold(self) -> None:
        self._held_until = float('inf')

    def let_go(self) -> None:
        self._held_until = time.time() + TALK_TAIL

    @property
    def listening(self) -> bool:
        return not self.muted and (not self.push_to_talk or time.time() < self._held_until)

    # On the mic's thread, so Moonshine gets the audio on another one
    def _hear(self, indata: np.ndarray, frames: int, time_info: Any, status: sd.CallbackFlags) -> None:
        self._heard_at = time.time()
        audio = self.echo_canceller.clean(self._resampler(indata[:, 0]), self.mic.latency)
        listening = self.listening
        if not listening:
            audio = np.zeros_like(audio)
        if len(audio):
            console.status.hear(float(np.sqrt(np.mean(audio ** 2))))
        voiced = False
        event = ''
        # Someone who holds a key is talking for sure, her echo doesn't matter then
        learning = self.echo_canceller.learning and not self.push_to_talk
        for probability in self.voice_detector.hear(audio):
            if probability > self.vad_threshold:
                self._voiced += 1
                self._quiet = 0
            else:
                self._voiced = 0
                self._quiet += 1
                self._spoke = False
            if not self._spoke and self._voiced >= (LEARNING_CHUNKS if learning else self._voiced_needed):
                self._spoke = True
                self.on_speech()
            # The detector still hears a voice for a moment after the mic went off
            voiced = voiced or (listening and self._voiced >= (LEARNING_CHUNKS if learning else 1))
            # A blip like a click or a bit of her echo isn't worth asking Smart Turn about
            self._talking = self._talking or self._voiced >= (LEARNING_CHUNKS if learning else self._voiced_needed)
            if self._talking and self._quiet == QUIET_CHUNKS:
                self._talking = False
                # The talk key says when they're done, not a pause
                event = '' if self.push_to_talk else 'paused'
        # Nobody looks at the event of an empty block
        if len(audio):
            if self._was_listening and not listening:
                event = 'muted' if self.muted else 'let go'
            self._was_listening = listening
        self._heard.put((audio, voiced, event))

    def _transcribe(self) -> None:
        while not self._closed.is_set():
            pieces = [self._heard.get()]
            # What piled up while Moonshine was busy goes in at once, up to the end of a turn
            while not self._heard.empty() and pieces[-1][2] not in ('muted', 'let go'):
                pieces.append(self._heard.get())
            audio = np.concatenate([piece for piece, _, _ in pieces])
            if not len(audio):
                continue
            self._recent.extend(piece for piece, _, _ in pieces)
            with self._stream_lock:
                for piece, voiced, _ in pieces:
                    if voiced:
                        self._voiced_spans.append((self._fed, self._fed + len(piece)))
                    self._fed += len(piece)
                try:
                    self.stream.add_audio(audio, SAMPLE_RATE)
                    events = {event for _, _, event in pieces}
                    if 'muted' in events or 'let go' in events:
                        self._stop_listening('muted' in events)
                    elif 'paused' in events:
                        self._end_line_early()
                    # With music on nobody may take a turn for hours, a second of quiet never cuts a word
                    elif self._fed > LONG_STREAM and not self._lines and self._quiet * voice_detector.CHUNK > SAMPLE_RATE:
                        self._restart_stream()
                except MoonshineError as e:
                    logger.error(f'Failed to transcribe: {e}')

    def _end_line_early(self) -> None:
        # Empty when Moonshine already ended the line and the turn went out
        recent = list(self._recent)
        if not recent or self.turn_detector.is_complete(np.concatenate(recent)) < SURE:
            return
        # Stopping the stream makes Moonshine finish the line right away
        self._ended_early = True
        try:
            self._restart_stream()
        finally:
            self._ended_early = False

    def _stop_listening(self, muted: bool) -> None:
        self._stopping = True
        try:
            self._restart_stream()
        finally:
            self._stopping = False
            self._complete(muted)

    def on_line_started(self, event: LineStarted) -> None:
        with self._lock:
            if self._timer:
                self._timer.cancel()
                self._timer = None
            console.status.waiting = False

    def on_line_text_changed(self, event: LineTextChanged) -> None:
        line = event.line
        # Her own echo gets written down too, only show what the voice detector heard
        if line.text.strip() and self._is_voiced(line.start_time, line.duration):
            with self._lock:
                console.status.heard = ' '.join(self._lines + [line.text.strip()])

    def _is_voiced(self, start: float, duration: float) -> bool:
        start, end = start * SAMPLE_RATE, (start + duration) * SAMPLE_RATE
        return any(voiced_start < end and voiced_end > start for voiced_start, voiced_end in self._voiced_spans)

    def on_line_completed(self, event: LineCompleted) -> None:
        line = event.line
        # Her echo still gets written down sometimes, the voice detector never hears it
        heard = self._is_voiced(line.start_time, line.duration)
        with self._lock:
            if line.text.strip() and heard:
                self._lines.append(line.text.strip())
                self._speech_end = self.started_at + line.start_time + line.duration
                self._audio = np.concatenate([self._audio, np.asarray(line.audio_data, dtype=np.float32)])
                self._audio = self._audio[-turn_detector.WINDOW:]
            if not self._lines:
                console.status.heard = ''
                return
            audio = self._audio
        # The turn ends when the key goes up, or never when the mic got muted
        if self.push_to_talk or self._stopping:
            return
        if self._ended_early or self.turn_detector.is_complete(audio) >= COMPLETE:
            self._complete()
            return
        # Sounds like they're not done yet, give them a moment to go on
        with self._lock:
            self._timer = threading.Timer(self.max_pause, self._complete)
            self._timer.start()
            console.status.waiting = True

    def _complete(self, muted: bool = False) -> None:
        with self._lock:
            if self._timer:
                self._timer.cancel()
                self._timer = None
            text = ' '.join(self._lines)
            speech_end = self._speech_end
            self._lines = []
            self._audio = np.zeros(0, dtype=np.float32)
            self._recent.clear()
            console.status.heard = ''
            console.status.waiting = False
        # Half a sentence from before the mic got muted
        if text and not (muted or self.muted):
            self.on_turn(text, speech_end)

    def close(self) -> None:
        if self.mic:
            self.mic.close()
        self._closed.set()
        self._heard.put((np.zeros(0, dtype=np.float32), False, ''))
        if self.worker.is_alive():
            self.worker.join()
        # The worker can still start one until it ends
        with self._lock:
            if self._timer:
                self._timer.cancel()
        self.stream.close()
        self.transcriber.close()
