import threading
import time
from typing import Callable, List, Optional

import numpy as np
import sounddevice as sd
from moonshine_voice import MicTranscriber, MoonshineError, TranscriptEventListener, string_to_model_arch
from moonshine_voice.transcriber import LineCompleted, LineStarted, LineTextChanged

from audio import turn_detector
from utils import logging_config as lc
from utils import json_handler as jh
from utils import constants
from utils.config_loader import load_settings_from_json

logger = lc.configure_logger(__name__)

STT_CONFIG_DEFS = {
    'LANGUAGE': ('stt.language', 'en'),
    'MODEL': ('stt.model', 'medium-streaming'),
    'VAD_THRESHOLD': ('stt.vad_threshold', 0.5),
    'VAD_WINDOW': ('stt.vad_window', 0.25),
    'MAX_PAUSE': ('stt.max_pause', 2.0),
    'INTERRUPT_WORDS': ('stt.interrupt_words', 2),
}

_config_values = load_settings_from_json(logger, jh.JsonHandler(constants.CONFIG_FILE_PATH), STT_CONFIG_DEFS, "STT")

LANGUAGE = _config_values['LANGUAGE']
MODEL = _config_values['MODEL']
VAD_THRESHOLD = _config_values['VAD_THRESHOLD']
VAD_WINDOW = _config_values['VAD_WINDOW']
MAX_PAUSE = _config_values['MAX_PAUSE']
INTERRUPT_WORDS = _config_values['INTERRUPT_WORDS']


class STT(TranscriptEventListener):
    def __init__(self,
                 on_turn: Callable[[str, float, float], None],
                 on_text: Callable[[str], None],
                 language: str = LANGUAGE,
                 model: str = MODEL,
                 vad_threshold: float = VAD_THRESHOLD,
                 vad_window: float = VAD_WINDOW,
                 max_pause: float = MAX_PAUSE,
                 interrupt_words: int = INTERRUPT_WORDS):
        self.on_turn = on_turn
        self.on_text = on_text
        self.language = language
        self.model = model
        self.vad_threshold = vad_threshold
        self.vad_window = vad_window
        self.max_pause = max_pause
        self.interrupt_words = interrupt_words
        self.started_at = 0.0
        self._lines: List[str] = []
        self._audio = np.zeros(0, dtype=np.float32)
        self._speech_start = 0.0
        self._speech_end = 0.0
        self._timer: Optional[threading.Timer] = None
        self._lock = threading.Lock()
        self.turn_detector = self._initialize_turn_detector()
        self.mic = self._initialize_mic()

    def _initialize_turn_detector(self) -> turn_detector.SmartTurn:
        logger.info('Loading Smart Turn...')
        return turn_detector.SmartTurn()

    def _initialize_mic(self) -> MicTranscriber:
        logger.info(f'Loading STT model {self.model}...')
        mic = (MicTranscriber()
               .language(self.language)
               .model_arch(string_to_model_arch(self.model))
               # A shorter window than the default 0.5s starts lines sooner, which matters for interruptions
               .options({'vad_threshold': self.vad_threshold, 'vad_window_duration': self.vad_window}))
        mic.add_listener(self)
        try:
            return mic.load()
        except MoonshineError as e:
            logger.error(f'Failed to load STT model {self.model}: {e}')
            raise

    def start(self) -> None:
        try:
            self.mic.start()
        except sd.PortAudioError as e:
            logger.error(f'Failed to open the microphone: {e}')
            raise RuntimeError('Failed to open the microphone')
        self.started_at = time.time()

    def restart(self) -> None:
        # Moonshine goes over every line since the start on each update, so a long talk keeps getting slower
        self.mic.stop()
        self.start()

    def on_line_started(self, event: LineStarted) -> None:
        with self._lock:
            if self._timer:
                self._timer.cancel()
                self._timer = None

    def on_line_text_changed(self, event: LineTextChanged) -> None:
        self.on_text(event.line.text)

    def on_line_completed(self, event: LineCompleted) -> None:
        line = event.line
        with self._lock:
            if line.text.strip():
                if not self._lines:
                    self._speech_start = self.started_at + line.start_time
                self._lines.append(line.text.strip())
                self._speech_end = self.started_at + line.start_time + line.duration
                self._audio = np.concatenate([self._audio, np.asarray(line.audio_data, dtype=np.float32)])
                self._audio = self._audio[-turn_detector.WINDOW:]
            if not self._lines:
                return
            audio = self._audio
        if self.turn_detector.is_complete(audio) >= 0.5:
            self._complete()
            return
        # Sounds like they're not done yet, give them a moment to go on
        with self._lock:
            self._timer = threading.Timer(self.max_pause, self._complete)
            self._timer.start()

    def _complete(self) -> None:
        with self._lock:
            if self._timer:
                self._timer.cancel()
                self._timer = None
            text = ' '.join(self._lines)
            speech_start, speech_end = self._speech_start, self._speech_end
            self._lines = []
            self._audio = np.zeros(0, dtype=np.float32)
        if text:
            self.on_turn(text, speech_start, speech_end)

    def close(self) -> None:
        with self._lock:
            if self._timer:
                self._timer.cancel()
        self.mic.close()
