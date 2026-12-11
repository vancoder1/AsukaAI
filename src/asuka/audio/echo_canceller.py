import collections
from typing import Optional

import numpy as np
from livekit import rtc

SAMPLE_RATE = 16000
# The echo canceller takes exactly 10ms at a time
FRAME = SAMPLE_RATE // 100
# About half a second of speaker audio, older audio is no use once the mic falls that far behind
MAX_PLAYED = 50
# Frames of her voice it takes to learn the room, some of her echo gets through before that
LEARNING_FRAMES = 300
# Frames her echo keeps coming in after she goes quiet
ECHO_TAIL_FRAMES = 50
# Speaker audio quieter than this doesn't count as her talking
SOUND_LEVEL = 0.01


class Resampler:
    # Keeps its place between blocks, so a stream cut into 10ms pieces comes out without a click at every edge
    def __init__(self, from_rate: int, to_rate: int):
        self.step = from_rate / to_rate
        self._position = 0.0
        self._rest = np.zeros(0, dtype=np.float32)

    def __call__(self, samples: np.ndarray) -> np.ndarray:
        audio = np.concatenate([self._rest, samples])
        positions = np.arange(self._position, len(audio) - 1, self.step)
        resampled = np.interp(positions, np.arange(len(audio)), audio).astype(np.float32)
        next_position = self._position + len(positions) * self.step
        kept = min(int(next_position), len(audio))
        self._rest = audio[kept:]
        self._position = next_position - kept
        return resampled


def _frame(samples: np.ndarray) -> rtc.AudioFrame:
    data = (np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes()
    return rtc.AudioFrame(data, SAMPLE_RATE, 1, FRAME)


class EchoCanceller:
    def __init__(self):
        self.output_latency = 0.0
        self._listening = False
        self._her_frames = 0
        self._quiet_frames = ECHO_TAIL_FRAMES
        self._played = collections.deque(maxlen=MAX_PLAYED)
        self._played_rate = 0
        self._resampler: Optional[Resampler] = None
        self._played_audio = np.zeros(0, dtype=np.float32)
        self._heard_audio = np.zeros(0, dtype=np.float32)
        self.apm = self._initialize_apm()

    def _initialize_apm(self) -> rtc.AudioProcessingModule:
        return rtc.AudioProcessingModule(echo_cancellation=True, high_pass_filter=True)

    @property
    def learning(self) -> bool:
        return self._her_frames < LEARNING_FRAMES and self._quiet_frames < ECHO_TAIL_FRAMES

    def start(self) -> None:
        # The speaker runs from the start, audio it played before the mic opened would throw the timing off
        self._played.clear()
        self._listening = True

    # Called from the speaker's thread with everything it plays, silence included, so the timing lines up
    def played(self, samples: np.ndarray, sample_rate: int, latency: float) -> None:
        if not self._listening:
            return
        if sample_rate != self._played_rate:
            self._played_rate = sample_rate
            self._resampler = Resampler(sample_rate, SAMPLE_RATE)
        self.output_latency = latency
        self._played.append(self._resampler(samples))

    def clean(self, samples: np.ndarray, latency: float) -> np.ndarray:
        while self._played:
            self._played_audio = np.concatenate([self._played_audio, self._played.popleft()])
        frames = len(self._played_audio) // FRAME
        for i in range(frames):
            played = self._played_audio[i * FRAME:(i + 1) * FRAME]
            if np.sqrt(np.mean(played ** 2)) > SOUND_LEVEL:
                self._her_frames += 1
                self._quiet_frames = 0
            else:
                self._quiet_frames += 1
            self.apm.process_reverse_stream(_frame(played))
        self._played_audio = self._played_audio[frames * FRAME:]
        # Time from a sample going out to the speaker until its echo comes in from the mic, the canceller fine tunes it
        self.apm.set_stream_delay_ms(round((self.output_latency + latency) * 1000))
        audio = np.concatenate([self._heard_audio, samples])
        frames = len(audio) // FRAME
        cleaned = np.empty(frames * FRAME, dtype=np.float32)
        for i in range(frames):
            frame = _frame(audio[i * FRAME:(i + 1) * FRAME])
            self.apm.process_stream(frame)
            cleaned[i * FRAME:(i + 1) * FRAME] = np.frombuffer(frame.data, dtype=np.int16) / 32768
        self._heard_audio = audio[frames * FRAME:]
        return cleaned
