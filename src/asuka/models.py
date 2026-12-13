from typing import Callable, List, Tuple

from moonshine_voice import MoonshineError, download_tts_assets, get_model_for_language, string_to_model_arch

from asuka import ai_model
from asuka import console
from asuka.audio import turn_detector, voice_detector
from asuka.utils import config
from asuka.utils import download
from asuka.utils import logging_config as lc
from asuka.utils import ollama_service

logger = lc.configure_logger(__name__)

STT_LANGUAGE = config.get('stt.language')
STT_MODEL = config.get('stt.model')
TTS_LANGUAGE = config.get('tts.language')
TTS_VOICE = config.get('tts.voice')


def _stt_model() -> None:
    try:
        with console.bar(f'STT model {STT_MODEL}', sized=False) as update:
            get_model_for_language(STT_LANGUAGE, string_to_model_arch(STT_MODEL),
                                   on_progress=lambda done, _: update(done, 1))
    # ValueError is a model name it doesn't know, OSError a download that didn't go through
    except (MoonshineError, ValueError, OSError) as e:
        logger.error(f'Failed to download STT model {STT_MODEL}: {e}')
        raise console.Failure(f'Failed to download STT model {STT_MODEL}')


def _tts_voice() -> None:
    try:
        with console.bar(f'TTS voice {TTS_VOICE}', sized=False) as update:
            download_tts_assets(TTS_LANGUAGE, voice=TTS_VOICE, on_progress=lambda done, _: update(done, 1))
    except (MoonshineError, ValueError, OSError) as e:
        logger.error(f'Failed to download TTS voice {TTS_VOICE}: {e}')
        raise console.Failure(f'Failed to download TTS voice {TTS_VOICE}')


def _downloads() -> List[Tuple[str, str, Callable[[], None]]]:
    downloads = [
        (f'Checking {ai_model.LLAMA_MODEL}', ai_model.LLAMA_MODEL, lambda: ai_model.connect(ai_model.LLAMA_MODEL)),
        ('Checking Silero VAD', 'Silero VAD',
         lambda: download.fetch(voice_detector.MODEL_URL, voice_detector.MODEL_PATH, 'Silero VAD model')),
        ('Checking Smart Turn', 'Smart Turn',
         lambda: download.fetch(turn_detector.MODEL_URL, turn_detector.MODEL_PATH, 'Smart Turn model')),
        (f'Checking STT model {STT_MODEL}', f'Speech recognition, {STT_MODEL}', _stt_model),
        (f'Checking TTS voice {TTS_VOICE}', f'Voice, {TTS_VOICE}', _tts_voice),
    ]
    if ai_model.EMBEDDING_MODEL:
        downloads.insert(1, (f'Checking {ai_model.EMBEDDING_MODEL}', ai_model.EMBEDDING_MODEL,
                             lambda: ai_model.connect(ai_model.EMBEDDING_MODEL)))
    return downloads


def download_all() -> bool:
    downloads = _downloads()
    # Without Ollama the speech models can still be got now, the language model on the first start
    if ollama_service.is_local() and not ollama_service.is_installed() and not ollama_service.answers():
        models = [model for model in (ai_model.LLAMA_MODEL, ai_model.EMBEDDING_MODEL) if model]
        logger.warning(f"Ollama isn't installed, so {' and '.join(models)} will download on the first start "
                       f'after you install it from https://ollama.com/download')
        downloads = [item for item in downloads if item[1] not in models]
    failed = []
    for text, done, fetch in downloads:
        try:
            with console.step(text, done):
                fetch()
        except console.Failure:
            failed.append(done)
    if failed:
        logger.error(f"Failed to download {', '.join(failed)}, the first start tries again")
    return not failed
