import os
from typing import Any, Tuple

from moonshine_voice import MoonshineError, get_model_for_language, string_to_model_arch

from asuka import ROOT
from asuka import console
from asuka.utils import logging_config as lc
from asuka.utils import offline
from asuka.utils.download import fetch

logger = lc.configure_logger(__name__)

# Moonshine's own copy on Hugging Face, some networks block their server
MIRROR_REVISION = 'e318117203f245fda2ca0142db6b8c057d86671c'
MIRROR_URL = f'https://huggingface.co/moonshine-ai/moonshine-voice-assets/resolve/{MIRROR_REVISION}/model'
# The newer build there doesn't run on moonshine-voice 0.1.6
MIRROR_BUILD = 'quantized_26_08_21'
MIRROR_DIR = os.path.join(ROOT, 'models', f'moonshine-{MIRROR_REVISION[:8]}')
MIRROR_FILES = ['adapter.ort', 'cross_kv.ort', 'decoder_kv.ort', 'encoder.ort', 'frontend.model.ort',
                'frontend.weights.ort', 'streaming_config.json', 'tokenizer.bin']


def _download_from_mirror(model: str, folder: str) -> None:
    for name in MIRROR_FILES:
        fetch(f'{MIRROR_URL}/{model}-en/{MIRROR_BUILD}/{name}', os.path.join(folder, name), f'STT model {model} {name}')


def download(language: str, model: str) -> Tuple[str, Any]:
    # The build that runs is only there in English
    mirrored = language == 'en' and model.endswith('-streaming')
    folder = os.path.join(MIRROR_DIR, model)
    try:
        arch = string_to_model_arch(model)
        # All of it is there, so their server isn't waited for on every start
        if mirrored and os.path.exists(os.path.join(folder, MIRROR_FILES[-1])):
            return folder, arch
        with console.bar(f'STT model {model}', sized=False) as update:
            return get_model_for_language(language, arch, on_progress=lambda done, _: update(done, 1))
    except OSError as e:
        if not mirrored:
            logger.error(f'Failed to download STT model {model}: {e}')
            raise console.Failure(f'Failed to download STT model {model}', offline.hint())
        logger.warning(f"Moonshine's server failed, trying Hugging Face: {e}")
    # ValueError is a model name it doesn't know
    except (MoonshineError, ValueError) as e:
        logger.error(f'Failed to load STT model {model}: {e}')
        raise console.Failure(f'Failed to load STT model {model}',
                              'stt.model has to be medium-streaming, small-streaming or tiny-streaming')
    _download_from_mirror(model, folder)
    return folder, arch
