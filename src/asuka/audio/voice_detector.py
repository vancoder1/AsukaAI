import os
from typing import List

import numpy as np
import onnxruntime as ort

from asuka import ROOT
from asuka.utils import download

MODEL_URL = 'https://github.com/snakers4/silero-vad/raw/v6.3/src/silero_vad/data/silero_vad.onnx'
MODEL_PATH = os.path.join(ROOT, 'models', 'silero-vad-v6.3.onnx')
SAMPLE_RATE = 16000
# Silero takes 512 samples at a time, plus the last 64 of the chunk before
CHUNK = 512
CONTEXT = 64


class SileroVAD:
    def __init__(self, model_path: str = MODEL_PATH):
        self.model_path = model_path
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._audio = np.zeros(CONTEXT, dtype=np.float32)
        self.session = self._initialize_session()

    def _initialize_session(self) -> ort.InferenceSession:
        download.fetch(MODEL_URL, self.model_path, 'Silero VAD model')
        options = ort.SessionOptions()
        # It takes half a millisecond, more threads only cost more to start
        options.inter_op_num_threads = 1
        options.intra_op_num_threads = 1
        return ort.InferenceSession(self.model_path, sess_options=options, providers=['CPUExecutionProvider'])

    def hear(self, audio: np.ndarray) -> List[float]:
        self._audio = np.concatenate([self._audio, audio])
        probabilities = []
        while len(self._audio) >= CONTEXT + CHUNK:
            inputs = {'input': self._audio[np.newaxis, :CONTEXT + CHUNK], 'state': self._state,
                      'sr': np.array(SAMPLE_RATE, dtype=np.int64)}
            output, self._state = self.session.run(None, inputs)
            probabilities.append(float(output[0, 0]))
            self._audio = self._audio[CHUNK:]
        return probabilities
