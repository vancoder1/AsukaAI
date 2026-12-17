import json
from typing import Any, Callable, Dict, List, Optional, Union

import httpx
import ollama
from rich.text import Text

from asuka import console
from asuka.audio import devices
from asuka.audio import pocket
from asuka.utils import config
from asuka.utils import logging_config as lc
from asuka.utils import ollama_service
from asuka.utils import weather

logger = lc.configure_logger(__name__)


def _ask(question: str, current: Any, check: Callable[[str], Any], empty: str = 'system default') -> Any:
    while True:
        shown = current if current != '' else empty
        answer = console.window.input(Text.assemble((question, 'bold'), (f' [{shown}]: ', 'dim'))).strip()
        if not answer:
            return current
        try:
            return check(answer)
        except ValueError as e:
            console.window.print(str(e), style='warn', markup=False)


def _device(kind: str) -> Callable[[str], Union[str, int]]:
    def check(answer: str) -> Union[str, int]:
        if answer.lower() == 'default':
            return ''
        # A name keeps working when the numbers move around after plugging something in
        if answer.isdigit():
            name = devices.name_of(int(answer), kind)
            if name is None:
                raise ValueError(f'There is no {devices.WORDS[kind]} number {answer} in the list')
            # Two of the same mic share a name, then only the number tells them apart
            return name if devices.find(name, kind) == int(answer) else int(answer)
        try:
            devices.find(answer, kind)
        except console.Failure as e:
            raise ValueError(e.hint)
        return answer
    return check


def _voice(answer: str) -> str:
    if answer not in pocket.VOICES:
        raise ValueError(f"There's no voice {answer}, pick one from the list")
    return answer


def check_city(answer: str) -> str:
    if answer.lower() == 'none':
        return 'none'
    if answer.lower() == 'auto':
        return ''
    try:
        place = weather.find_city(answer)
    except httpx.HTTPError as e:
        logger.error(f'Failed to look up the city {answer}: {e}')
        raise ValueError("Couldn't look it up, check that you're online")
    if not place:
        raise ValueError(f"There's no city {answer}, try its English name, or add the state or country after a comma")
    weather.remember(answer, place)
    console.window.print(f'Found {weather.place_name(place)}', style='ok', markup=False)
    return answer


def installed_models() -> Optional[List[str]]:
    try:
        return [model.model for model in ollama_service.connect().list().models]
    except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
        logger.info(f"Couldn't list the Ollama models: {e}")
        return None


def _show_choices() -> None:
    installed = installed_models()
    models = 'Ollama is not running' if installed is None else ', '.join(installed) or 'none yet'
    console.window.print(devices.table('Microphones', 'input'))
    console.window.print()
    console.window.print(devices.table('Speakers', 'output'))
    console.window.print()
    console.window.print(Text.assemble(('Voices  ', 'bold'), ', '.join(pocket.VOICES),
                                       (f"\n        {', '.join(pocket.VOICES_WITH_MOODS)} has her moods, "
                                        'the others always sound calm', 'dim')))
    console.window.print(Text.assemble(('Models  ', 'bold'), models,
                                       ('\n        or any other from ollama.com/library, it gets pulled on start',
                                        'dim')))
    console.window.print(Text.assemble(('City    ', 'bold'), 'like Springfield, Illinois, for the weather and holidays, '
                                       'auto to guess it, none for no weather',
                                       ('\n        auto asks ipwho.is where your internet address is', 'dim')))
    console.window.print()


def _changes() -> Dict[str, Any]:
    answers = {
        'stt.microphone': _ask('Microphone', config.get('stt.microphone'), _device('input')),
        'tts.speakers': _ask('Speakers', config.get('tts.speakers'), _device('output')),
        'tts.voice': _ask('Voice', config.get('tts.voice'), _voice),
        'llama.model': _ask('Model', config.get('llama.model'), str),
        'senses.city': _ask('City for the weather', config.get('senses.city'), check_city, 'auto'),
    }
    return {key: value for key, value in answers.items() if value != config.get(key)}


def run() -> bool:
    console.window.print('A number or a name from the lists, default for the system mic or speakers, '
                         'Enter keeps what is in brackets', style='asuka')
    console.window.print()
    try:
        _show_choices()
        changes = _changes()
    except (EOFError, KeyboardInterrupt):
        console.window.print('\nNothing saved')
        return False
    if not changes:
        console.window.print('Nothing changed')
        return True
    try:
        config.save(changes)
    # Reading it back came out different, or something holds the file
    except (ValueError, OSError) as e:
        logger.error(f'Failed to save config/config.toml: {e}')
        console.window.print('Put these in it by hand, each under its section:', markup=False)
        for key, value in changes.items():
            section, name = key.split('.')
            console.window.print(f'  [{section}] {name} = {json.dumps(value, ensure_ascii=False)}', markup=False)
        return False
    console.window.print('Saved to config/config.toml, she uses it from her next start', style='ok')
    return True
