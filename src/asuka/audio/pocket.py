import json
import os
import re
import threading
import time
from typing import Dict, Generator, List, Optional

import numpy as np
import onnxruntime as ort
import sentencepiece as spm

from asuka import ROOT
from asuka import console
from asuka import mood_tags
from asuka.utils import logging_config as lc
from asuka.utils.download import fetch

logger = lc.configure_logger(__name__)

# Kyutai's Pocket TTS, run the same way as KevinAHM/pocket-tts-onnx
# Both pinned to a commit, so a change upstream can't change her voice
ENGINE_REVISION = '58a6d00cf13d239b6748cb0769f35c580a8f606c'
VOICES_REVISION = '0fc18535ef60b43603130f82832a2b6dbbe6b04b'
ENGINE_URL = f'https://huggingface.co/KevinAHM/pocket-tts-onnx/resolve/{ENGINE_REVISION}/onnx/english_2026-04'
VOICES_URL = (f'https://huggingface.co/kyutai/pocket-tts-without-voice-cloning/resolve/{VOICES_REVISION}/'
              'languages/english_2026-04/embeddings')
MODEL_DIR = os.path.join(ROOT, 'models', f'pocket-tts-{ENGINE_REVISION[:8]}')
VOICES_DIR = os.path.join(ROOT, 'models', f'pocket-tts-voices-{VOICES_REVISION[:8]}')
# Her moods, made for the voices listed here, other voices always sound calm
MOODS_REVISION = '65a6e13a8b49cc2fc28b10c5d5642a6fd5b13c63'
MOODS_URL = f'https://huggingface.co/vancoder1/asuka-voice/resolve/{MOODS_REVISION}'
MOODS_DIR = os.path.join(ROOT, 'models', f'asuka-voice-{MOODS_REVISION[:8]}')
VOICES_WITH_MOODS = ['jane']
ENGINE_FILES = ['bundle.json', 'tokenizer.model', 'text_conditioner.onnx', 'flow_lm_main_int8.onnx',
                'flow_lm_flow_int8.onnx', 'mimi_decoder_int8.onnx']
VOICES = ['alba', 'anna', 'azelma', 'bill_boerst', 'caro_davy', 'charles', 'cosette', 'daan', 'eponine', 'estelle',
          'eve', 'fantine', 'george', 'giovanni', 'jane', 'javert', 'jean', 'juergen', 'lola', 'marius', 'mary',
          'michael', 'paul', 'peter_yearsley', 'rafael', 'stuart_bell', 'vera']

# Kyutai's default, the ONNX port's 0.7 misreads more words
TEMPERATURE = 0.3
THREADS = 4
# The model's own sign that the speech is over
EOS_THRESHOLD = -4.0
# The model reads up to this many tokens at a time, longer text gets cut at commas
MAX_TOKENS = 50
# 2 frames are 0.16s of audio, so she starts talking right away
FIRST_FRAMES = 2
MAX_FRAMES = 15
# Seconds of audio to stay ahead of the speaker by, decoding in small steps until then
TARGET_BUFFER = 0.2

DTYPES = {'float32': np.float32, 'float16': np.float16, 'int64': np.int64, 'bool': np.bool_}
FILLS = {'nan': np.nan, 'ones': 1, 'zeros': 0, 'empty': 0}
SAFETENSORS_DTYPES = {'F32': np.float32, 'F16': np.float16, 'I64': np.int64, 'BOOL': np.bool_}


def voice_path(voice: str) -> str:
    return os.path.join(VOICES_DIR, f'{voice}.safetensors')


def mood_path(voice: str, mood: str) -> str:
    return os.path.join(MOODS_DIR, voice, f'{mood}.safetensors')


def download(voice: str) -> None:
    if voice not in VOICES:
        logger.error(f'There is no voice {voice}')
        raise console.Failure(f'There is no voice {voice}',
                              f"Set tts.voice in config/config.toml to one of {', '.join(VOICES)}")
    for name in ENGINE_FILES:
        fetch(f'{ENGINE_URL}/{name}', os.path.join(MODEL_DIR, name), f'Pocket TTS {name}')
    fetch(f'{VOICES_URL}/{voice}.safetensors', voice_path(voice), f'TTS voice {voice}')
    if voice in VOICES_WITH_MOODS:
        for mood in mood_tags.MOODS:
            fetch(f'{MOODS_URL}/{voice}/{mood}.safetensors', mood_path(voice, mood), f'TTS voice {voice}, {mood}')


def _read_safetensors(path: str) -> Dict[str, np.ndarray]:
    with open(path, 'rb') as file:
        size = int.from_bytes(file.read(8), 'little')
        header = json.loads(file.read(size))
        data = file.read()
    header.pop('__metadata__', None)
    tensors = {}
    for name, info in header.items():
        start, end = info['data_offsets']
        tensors[name] = np.frombuffer(data[start:end], SAFETENSORS_DTYPES[info['dtype']]).reshape(info['shape'])
    return tensors


def _prepared(text: str) -> str:
    text = ' '.join(text.split())
    text = text[0].upper() + text[1:]
    return f'{text}.' if text[-1].isalnum() else text


def _chunks(text: str, tokenizer: spm.SentencePieceProcessor) -> List[str]:
    pieces = []
    for sentence in re.split(r'(?<=[.!?])\s+', text.strip()):
        if len(tokenizer.encode(sentence)) > MAX_TOKENS:
            pieces += re.split(r'(?<=[,;:])\s+', sentence)
        else:
            pieces.append(sentence)
    chunks = [pieces[0]]
    for piece in pieces[1:]:
        if len(tokenizer.encode(f'{chunks[-1]} {piece}')) <= MAX_TOKENS:
            chunks[-1] += f' {piece}'
        else:
            chunks.append(piece)
    return chunks


class PocketTTS:
    def __init__(self, model_dir: str = MODEL_DIR):
        self.model_dir = model_dir
        self.bundle = self._load_bundle()
        self.sample_rate = self.bundle['sample_rate']
        self.tokenizer = spm.SentencePieceProcessor(model_file=os.path.join(model_dir, 'tokenizer.model'))
        self.text_conditioner = self._initialize_session('text_conditioner.onnx')
        self.flow_lm_main = self._initialize_session('flow_lm_main_int8.onnx')
        self.flow_lm_flow = self._initialize_session('flow_lm_flow_int8.onnx')
        # Its memory pool held 170MB for little speed, the others need theirs
        self.mimi_decoder = self._initialize_session('mimi_decoder_int8.onnx', memory_pool=False)
        self._rng = np.random.default_rng()

    def _load_bundle(self) -> Dict:
        with open(os.path.join(self.model_dir, 'bundle.json')) as file:
            return json.load(file)

    def _initialize_session(self, name: str, memory_pool: bool = True) -> ort.InferenceSession:
        options = ort.SessionOptions()
        options.intra_op_num_threads = min(os.cpu_count(), THREADS)
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = memory_pool
        return ort.InferenceSession(os.path.join(self.model_dir, name), options, providers=['CPUExecutionProvider'])

    def load_voice(self, path: str) -> Dict[str, np.ndarray]:
        tensors = _read_safetensors(path)
        voice = {}
        for entry in self.bundle['flow_lm_state_manifest']:
            # Voice files keep the position as offset, the model takes it as step
            key = 'offset' if entry['key'] == 'step' else entry['key']
            name = f"{entry['module']}/{key}"
            if name in tensors:
                voice[entry['input_name']] = tensors[name]
        return voice

    def _state(self, manifest: List[Dict], voice: Optional[Dict[str, np.ndarray]] = None) -> Dict[str, np.ndarray]:
        state = {}
        for entry in manifest:
            array = np.full(entry['shape'], FILLS[entry['fill']], DTYPES[entry['dtype']])
            # A voice only keeps the start of the model's memory, the rest stays empty
            known = (voice or {}).get(entry['input_name'])
            if known is not None:
                array[tuple(slice(0, length) for length in known.shape)] = known
            state[entry['input_name']] = array
        return state

    def _run_flow_lm_main(self, state: Dict[str, np.ndarray], sequence: np.ndarray,
                          text_embeddings: np.ndarray) -> List[np.ndarray]:
        result = self.flow_lm_main.run(None, {'sequence': sequence, 'text_embeddings': text_embeddings, **state})
        for entry in self.bundle['flow_lm_state_manifest']:
            state[entry['input_name']] = result[2 + entry['index']]
        return result[:2]

    def _latents(self, text: str, voice: Dict[str, np.ndarray],
                 stop: threading.Event) -> Generator[np.ndarray, None, None]:
        latent_dim = self.bundle['latent_dim']
        manifest = self.bundle['flow_lm_state_manifest']
        state = self._state(manifest, voice)
        tokens = np.array([self.tokenizer.encode(text)], dtype=np.int64)
        text_embeddings = self.text_conditioner.run(None, {'token_ids': tokens})[0]
        self._run_flow_lm_main(state, np.zeros((1, 0, latent_dim), np.float32), text_embeddings)
        no_text = np.zeros((1, 0, self.bundle['conditioning_dim']), np.float32)
        latent = np.full((1, 1, latent_dim), np.nan, np.float32)
        # A voice that never ends its speech stops a couple of seconds past what the text needs
        frame_limit = int(np.ceil((tokens.shape[1] / 3 + 2) * self.bundle['frame_rate']))
        # Its memory holds the voice, the text and the speech so far, and nothing past the end
        cache_length = next(entry['shape'][2] for entry in manifest if entry['key'] == 'cache')
        step = next(entry['input_name'] for entry in manifest if entry['key'] == 'step')
        frame_limit = min(frame_limit, cache_length - int(state[step][0]))
        frames_after_eos = (3 if len(text.split()) <= 4 else 1) + 2
        eos_at = None
        for frame in range(frame_limit):
            if stop.is_set():
                return
            conditioning, eos_logit = self._run_flow_lm_main(state, latent, no_text)
            if eos_at is None and eos_logit[0][0] > EOS_THRESHOLD:
                eos_at = frame
            if eos_at is not None and frame >= eos_at + frames_after_eos:
                return
            noise = self._rng.normal(0.0, np.sqrt(TEMPERATURE), (1, latent_dim)).astype(np.float32)
            flow = self.flow_lm_flow.run(None, {'c': conditioning, 's': np.zeros((1, 1), np.float32),
                                                't': np.ones((1, 1), np.float32), 'x': noise})[0]
            latent = (noise + flow).reshape(1, 1, latent_dim)
            yield latent

    def _decode(self, latents: List[np.ndarray], state: Dict[str, np.ndarray]) -> np.ndarray:
        result = self.mimi_decoder.run(None, {'latent': np.concatenate(latents, axis=1), **state})
        for entry in self.bundle['mimi_state_manifest']:
            state[entry['input_name']] = result[1 + entry['index']]
        return result[0].reshape(-1)

    def _frames_to_decode(self, waiting: int, decoded: int, started: Optional[float], start: float) -> int:
        if started is None:
            return FIRST_FRAMES if waiting >= FIRST_FRAMES else 0
        ahead = decoded / self.bundle['frame_rate'] - (time.perf_counter() - start - started)
        if ahead < TARGET_BUFFER:
            return min(waiting, 3)
        return MAX_FRAMES if waiting >= MAX_FRAMES else 0

    def _stream_chunk(self, text: str, voice: Dict[str, np.ndarray],
                      stop: threading.Event) -> Generator[np.ndarray, None, None]:
        decoder = self._state(self.bundle['mimi_state_manifest'])
        latents = []
        decoded = 0
        start = time.perf_counter()
        started = None
        for latent in self._latents(text, voice, stop):
            latents.append(latent)
            count = self._frames_to_decode(len(latents) - decoded, decoded, started, start)
            if count:
                yield self._decode(latents[decoded:decoded + count], decoder)
                decoded += count
                if started is None:
                    started = time.perf_counter() - start
        if decoded < len(latents) and not stop.is_set():
            yield self._decode(latents[decoded:], decoder)

    def stream(self, text: str, voice: Dict[str, np.ndarray],
               stop: threading.Event) -> Generator[np.ndarray, None, None]:
        if not text.strip():
            return
        for chunk in _chunks(text, self.tokenizer):
            yield from self._stream_chunk(_prepared(chunk), voice, stop)
            if stop.is_set():
                return
