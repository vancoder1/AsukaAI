import os
from typing import Any, Tuple

from moonshine_voice import MoonshineError, get_model_for_language, string_to_model_arch
from moonshine_voice.download import find_model_info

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
MIRROR_DIR = os.path.join(ROOT, 'models', f'moonshine-{MIRROR_BUILD}')
MIRROR_FILES = ['adapter.ort', 'cross_kv.ort', 'decoder_kv.ort', 'encoder.ort', 'frontend.model.ort',
                'frontend.weights.ort', 'streaming_config.json', 'tokenizer.bin']


def _download_from_mirror(model: str, folder: str) -> None:
    for name in MIRROR_FILES:
        fetch(f'{MIRROR_URL}/{model}-en/{MIRROR_BUILD}/{name}', os.path.join(folder, name), f'STT model {model} {name}')


def download(language: str, model: str) -> Tuple[str, Any]:
    try:
        arch = string_to_model_arch(model)
        find_model_info(language, arch)
    except (MoonshineError, ValueError) as e:
        logger.error(f'Failed to load STT model {model}: {e}')
        raise console.Failure(f'Failed to load STT model {model}',
                              'stt.model has to be medium-streaming, small-streaming or tiny-streaming')
    # The build that runs is only there in English
    mirrored = language == 'en' and model.endswith('-streaming')
    folder = os.path.join(MIRROR_DIR, model)
    # All of it is there, so their server isn't waited for on every start
    if mirrored and all(os.path.exists(os.path.join(folder, name)) for name in MIRROR_FILES):
        return folder, arch
    try:
        with console.bar(f'STT model {model}', sized=False) as update:
            return get_model_for_language(language, arch, on_progress=lambda done, _: update(done, 1))
    # ValueError is a file of the wrong size, like a page that says the site is blocked
    except (OSError, ValueError) as e:
        if not mirrored or offline.active:
            logger.error(f'Failed to download STT model {model}: {e}')
            raise console.Failure(f'Failed to download STT model {model}', offline.hint())
        logger.warning(f"Moonshine's server failed, trying Hugging Face: {e}")
    _download_from_mirror(model, folder)
    return folder, arch
