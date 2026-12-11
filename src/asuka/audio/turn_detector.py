import os
import shutil
import urllib.error
import urllib.request

import numpy as np
import onnxruntime as ort

from asuka import ROOT
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

MODEL_URL = 'https://huggingface.co/pipecat-ai/smart-turn-v3/resolve/main/smart-turn-v3.2-cpu.onnx'
# Seconds the download can hang without getting any data before it gives up
DOWNLOAD_TIMEOUT = 30
MODEL_PATH = os.path.join(ROOT, 'models', 'smart-turn-v3.2-cpu.onnx')
SAMPLE_RATE = 16000
WINDOW = 8 * SAMPLE_RATE
N_FFT = 400
HOP_LENGTH = 160
N_MELS = 80


def _hz_to_mel(hz: np.ndarray) -> np.ndarray:
    return np.where(hz < 1000, hz * 3 / 200, 15 + np.log(np.maximum(hz, 1e-10) / 1000) * 27 / np.log(6.4))


def _mel_to_hz(mel: np.ndarray) -> np.ndarray:
    return np.where(mel < 15, mel * 200 / 3, 1000 * np.exp((mel - 15) * np.log(6.4) / 27))


def _mel_filters() -> np.ndarray:
    filter_freqs = _mel_to_hz(np.linspace(_hz_to_mel(np.array(0.0)), _hz_to_mel(np.array(8000.0)), N_MELS + 2))
    fft_freqs = np.linspace(0, SAMPLE_RATE // 2, N_FFT // 2 + 1)
    slopes = filter_freqs[None, :] - fft_freqs[:, None]
    down = -slopes[:, :-2] / np.diff(filter_freqs)[:-1]
    up = slopes[:, 2:] / np.diff(filter_freqs)[1:]
    return np.maximum(0, np.minimum(down, up)) * (2 / (filter_freqs[2:] - filter_freqs[:-2]))


MEL_FILTERS = _mel_filters()
HANN_WINDOW = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N_FFT) / N_FFT)


def log_mel(audio: np.ndarray) -> np.ndarray:
    # Same features as Whisper's feature extractor, which Smart Turn was trained on
    audio = audio[-WINDOW:].astype(np.float64)
    audio = np.pad(audio, (WINDOW - len(audio), 0))
    audio = (audio - audio.mean()) / np.sqrt(audio.var() + 1e-7)
    padded = np.pad(audio, N_FFT // 2, mode='reflect')
    frames = np.lib.stride_tricks.sliding_window_view(padded, N_FFT)[::HOP_LENGTH][:-1]
    power = np.abs(np.fft.rfft(frames * HANN_WINDOW, axis=1)) ** 2
    mel = np.log10(np.maximum(power @ MEL_FILTERS, 1e-10)).T
    mel = np.maximum(mel, mel.max() - 8)
    return ((mel + 4) / 4).astype(np.float32)


class SmartTurn:
    def __init__(self, model_path: str = MODEL_PATH):
        self.model_path = model_path
        self.session = self._initialize_session()

    def _initialize_session(self) -> ort.InferenceSession:
        if not os.path.exists(self.model_path):
            logger.info('Downloading Smart Turn model...')
            os.makedirs(os.path.dirname(self.model_path), exist_ok=True)
            try:
                with (urllib.request.urlopen(MODEL_URL, timeout=DOWNLOAD_TIMEOUT) as response,
                      open(f'{self.model_path}.part', 'wb') as file):
                    shutil.copyfileobj(response, file)
                    # A connection that drops halfway just ends the copy, the file would be cut off
                    if response.length:
                        raise urllib.error.ContentTooShortError(f'{response.length} bytes were missing', None)
            except OSError as e:
                logger.error(f'Failed to download Smart Turn model: {e}')
                raise ConnectionError('Failed to download Smart Turn model')
            os.replace(f'{self.model_path}.part', self.model_path)
        options = ort.SessionOptions()
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.inter_op_num_threads = 1
        # Every core is a bit faster on an idle PC, but 3x slower than 4 threads once a game or her own STT is busy
        options.intra_op_num_threads = 4
        return ort.InferenceSession(self.model_path, sess_options=options, providers=['CPUExecutionProvider'])

    def is_complete(self, audio: np.ndarray) -> float:
        return float(self.session.run(None, {'input_features': log_mel(audio)[np.newaxis]})[0].item())
