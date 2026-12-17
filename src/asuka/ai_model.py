import datetime
import json
import os
import threading
import time
from typing import Any, Dict, Generator, List, Optional, Tuple

import httpx
import ollama

from asuka import ROOT
from asuka import console
from asuka import memory
from asuka.actions import Actions, about
from asuka.senses import Senses
from asuka.utils import config
from asuka.utils import logging_config as lc
from asuka.utils import offline
from asuka.utils import ollama_service

logger = lc.configure_logger(__name__)

LLAMA_MODEL = config.get('llama.model')
SYSTEM_PROMPT = config.get('llama.system_prompt')
ABOUT_YOU = config.get('llama.about_you')
if ABOUT_YOU:
    SYSTEM_PROMPT += f'\n\nThe user wants you to always know this about them: {ABOUT_YOU}'
HISTORY_DIR = os.path.join(ROOT, config.get('llama.history_dir'))
SESSION_ID = config.get('llama.session_id')
MAX_TOKEN_LIMIT = config.get('llama.max_token_limit')
FACTS_TOKEN_LIMIT = config.get('llama.facts_token_limit')
DIARY_TOKEN_LIMIT = config.get('llama.diary_token_limit')
CONTEXT_LENGTH = config.get('llama.context_length')

# Seconds of quiet after her reply before memory work starts
QUIET_GAP = 5.0
# Room left in the context for the new message and her reply
REPLY_ROOM = 512
# Tokens the chat template adds around every message, measured on gemma
MESSAGE_TOKENS = 6
# Tokens of chat moved into her memory at a time, small enough for a short pause
CHUNK_TOKENS = 256
# So closing the window doesn't keep the model loaded for good
KEEP_ALIVE = '10m'
# Seconds between the pings that keep the model loaded while Asuka runs
PING_GAP = 240
# A start that fails after the early load leaves the model loaded only this long
PRELOAD_KEEP_ALIVE = '1m'
# Read without her persona, in character she gets half of it wrong
READ_SCREEN = ('This is a screenshot. Someone asked about it: "{asked}"\nAnswer them in one or two short sentences, only '
               "with what you can read in it. If it isn't in the screenshot, say so.")
# Kept with the message in place of the picture
SEEN = 'You looked at their screen, and this is what it says: {read}'
UNSEEN = "They asked you to look at their screen, but you can't see it"
# Without this she says she already did it, or complains about being asked again
SAY_DONE = 'say so in a few warm words like you did it right as they asked'
# Seconds in which 'yes' or a question is still about the last thing
FOLLOW_UP_GAP = 120
# Most she writes down about the screen
READ_TOKENS = 100
OLLAMA_HINT = 'Check that Ollama is running at the address in OLLAMA_HOST'
INSTALL_HINT = 'Install Ollama from https://ollama.com/download, then start Asuka again'


# These run on Ollama's servers, even though Ollama itself is here
def _is_cloud(model_name: str) -> bool:
    return model_name.endswith('cloud')


# Without who made it, the whole name leaves no room for the download bar
def short_name(model_name: str) -> str:
    return model_name.split('/')[-1]


def preload(model_name: str) -> None:
    if offline.active and _is_cloud(model_name):
        return
    try:
        # No prompt only loads the model, another num_ctx would load it again
        ollama_service.connect().generate(model=model_name, keep_alive=PRELOAD_KEEP_ALIVE,
                                          options={'num_ctx': CONTEXT_LENGTH})
    # Only a head start, connect() finds out what's wrong and says so
    except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
        logger.info(f"Couldn't load {model_name} early: {e}")


def _pull_model(client: ollama.Client, model_name: str) -> None:
    layers = {}
    shown = ''
    logged = -1
    try:
        with console.bar(short_name(model_name)) as update:
            for progress in client.pull(model_name, stream=True):
                if progress.digest and progress.total:
                    layers[progress.digest] = (progress.completed or 0, progress.total)
                    done = sum(done for done, _ in layers.values())
                    total = sum(total for _, total in layers.values())
                    update(done, total)
                    # Steps of 10% show how far a stuck pull got
                    if done * 10 // total > logged:
                        logged = done * 10 // total
                        logger.info(f'Pulling {model_name}: {logged * 10}%')
                elif progress.status != shown:
                    shown = progress.status
                    logger.info(f'Pulling {model_name}: {shown}')
    except (ollama.ResponseError, httpx.HTTPError) as ep:
        logger.error(f'Failed to pull model {model_name}: {ep}')
        raise console.Failure(f'Failed to pull model {model_name}',
                              f"Check that you're online and that {model_name} is in https://ollama.com/library")


def _find_model(client: ollama.Client, model_name: str) -> None:
    try:
        # A stuck Ollama can't hold up the start
        ollama_service.connect(timeout=5).show(model_name)
    except ollama.ResponseError as re:
        if re.status_code != 404:
            logger.error(f'Failed to find model {model_name}: {re.error}')
            raise console.Failure(f'Failed to find model {model_name}',
                                  'llama.model has to be a model from https://ollama.com/library')
        # Ollama would do the download, so it has to be stopped here
        if offline.active:
            logger.error(f'Failed to find model {model_name}, it has to be downloaded and she is kept offline')
            raise console.Failure(f'Failed to find model {model_name}', offline.hint())
        logger.info(f'Model {model_name} not found, attempting to pull it...')
        _pull_model(client, model_name)


def connect(model_name: str) -> ollama.Client:
    if offline.active and _is_cloud(model_name):
        logger.error(f'Failed to use {model_name}, it runs online and she is kept offline')
        raise console.Failure(f'Failed to use {model_name}, it runs online',
                              'She is kept offline. Pick a model without cloud in its name, or turn off network.offline')
    client = ollama_service.connect()
    try:
        _find_model(client, model_name)
        return client
    except (ConnectionError, httpx.HTTPError) as ce:
        if not ollama_service.is_local():
            logger.error(f'Failed to connect to Ollama: {ce}')
            raise console.Failure('Failed to connect to Ollama', OLLAMA_HINT)
        if not ollama_service.is_installed():
            logger.error(f"Failed to connect to Ollama, it isn't installed: {ce}")
            raise console.Failure('Failed to connect to Ollama', INSTALL_HINT)
        logger.info(f"Ollama isn't running: {ce}")
    ollama_service.start()
    try:
        _find_model(client, model_name)
    except (ConnectionError, httpx.HTTPError) as ce:
        logger.error(f'Failed to connect to Ollama: {ce}')
        raise console.Failure('Failed to connect to Ollama', 'Start the Ollama app, or run ollama serve')
    return client


class AIModel:
    def __init__(self,
                 model_name: str = LLAMA_MODEL,
                 system_prompt: str = SYSTEM_PROMPT,
                 session_id: str = SESSION_ID,
                 history_dir: str = HISTORY_DIR,
                 max_token_limit: int = MAX_TOKEN_LIMIT,
                 facts_token_limit: int = FACTS_TOKEN_LIMIT,
                 diary_token_limit: int = DIARY_TOKEN_LIMIT,
                 context_length: int = CONTEXT_LENGTH,
                 senses: Optional[Senses] = None,
                 actions: Optional[Actions] = None):
        self.model_name = model_name
        self.system_prompt = system_prompt
        self.session_id = session_id
        self.history_dir = history_dir
        self.max_token_limit = max_token_limit
        self.facts_token_limit = facts_token_limit
        self.diary_token_limit = diary_token_limit
        self.context_length = context_length
        self.senses = senses
        self.actions = actions
        self.history_path = os.path.join(history_dir, f'{session_id}.json')
        self.client = self._initialize_client()
        self.can_see = self._initialize_sight()
        self.upkeep_client = ollama_service.connect()
        self.ping_client = ollama_service.connect()
        self.history = memory.load(self.history_path)
        logger.info(f"Loaded {len(self.history['messages'])} messages of chat history")
        self._carried = ''
        self._asked_at: Optional[str] = None
        self._sensed: Dict[str, str] = {}
        self._alarms: List[str] = []
        self._alarms_lock = threading.Lock()
        self._screen_room = 0
        self._shown_at = 0.0
        self._lock = threading.Lock()
        self._stop_upkeep = threading.Event()
        self._timer: Optional[threading.Timer] = None
        self._upkeep_thread: Optional[threading.Thread] = None
        self._closed = threading.Event()
        # What a waiting reply is going to say, None when nothing waits
        self._waiting: Optional[str] = None
        if self._over_hard_limit():
            # Ollama refuses a prompt that doesn't fit, so this can't wait for a quiet moment
            with console.step('Catching up on memory', 'Memory caught up'):
                self._waiting = ''
                self._upkeep()
                self._waiting = None
        self._warm_up()
        self.pinger = self._initialize_pinger()

    def _initialize_client(self) -> ollama.Client:
        return connect(self.model_name)

    def _initialize_sight(self) -> bool:
        try:
            return 'vision' in (self.client.show(self.model_name).capabilities or [])
        except (ollama.ResponseError, httpx.HTTPError) as e:
            logger.error(f'Failed to check if {self.model_name} can see pictures: {e}')
            return False

    def _messages_for(self, input_text: str, time: Optional[str] = None,
                      sensed: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
        time = time or datetime.datetime.now().isoformat(timespec='seconds')
        today = datetime.date.today()
        surroundings = self.senses.about(today) if self.senses else ''
        if self.actions:
            surroundings += f'\n\n{about()}'
        with self._lock:
            system = memory.system_prompt(self.system_prompt, self.history, today, surroundings)
            messages = [{'role': 'system', 'content': system}] + memory.chat_messages(self.history)
            last = self.history['messages'][-1]['time'] if self.history['messages'] else None
        note = memory.time_note(time, last) + memory.sensed_note(sensed or {})
        return messages + [{'role': 'user', 'content': note + f'{self._carried} {input_text}'.strip()}]

    def _chat(self, messages: List[Dict[str, Any]], stream: bool = False, client: Optional[ollama.Client] = None,
              schema: Optional[Dict[str, Any]] = None, **options: Any) -> Any:
        # Another num_ctx would make Ollama load the model again
        return (client or self.client).chat(model=self.model_name, messages=messages, stream=stream, think=False,
                                            keep_alive=KEEP_ALIVE, format=schema,
                                            options={'num_ctx': self.context_length, **options})

    def _over_hard_limit(self, input_text: str = '', screen_room: int = 0) -> bool:
        messages = self._messages_for(input_text)
        # In bytes, since a token is fewer letters in Arabic or Chinese
        size = len(''.join(message['content'] for message in messages).encode()) // 4 + MESSAGE_TOKENS * len(messages)
        return size + screen_room + REPLY_ROOM > self.context_length

    def _recent_tokens(self) -> int:
        with self._lock:
            return sum(memory.tokens(message['content']) for message in self.history['messages'])

    def _warm_up(self) -> None:
        with console.step(f'Loading {short_name(self.model_name)}', short_name(self.model_name)):
            try:
                self._cache_prompt()
            except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
                logger.error(f'Failed to load {self.model_name}: {e}')
                raise console.Failure(f'Failed to load {self.model_name}',
                                      'A model too big for your RAM or VRAM fails here too, try a smaller llama.model')

    def _cache_prompt(self, client: Optional[ollama.Client] = None) -> None:
        # So the next reply only has to read the new message
        self._chat(self._messages_for('')[:-1], client=client, num_predict=1)

    def _initialize_pinger(self) -> threading.Thread:
        pinger = threading.Thread(target=self._keep_loaded, daemon=True)
        pinger.start()
        return pinger

    def _keep_loaded(self) -> None:
        while not self._closed.wait(PING_GAP):
            try:
                # No prompt only loads the model, another num_ctx would load it again
                self.ping_client.generate(model=self.model_name, keep_alive=KEEP_ALIVE,
                                          options={'num_ctx': self.context_length})
            # A closed client, from close(), comes back as RuntimeError
            except (ollama.ResponseError, ConnectionError, RuntimeError, httpx.HTTPError) as e:
                if not self._closed.is_set():
                    logger.error(f'Failed to keep {self.model_name} loaded: {e}')

    def heard(self) -> None:
        # Every short pause in their voice gets here, mostly with nothing to stop
        with self._lock:
            if not self._timer and not (self._upkeep_thread and self._upkeep_thread.is_alive()):
                return
        # Her next reply needs the room, so the memory work has to finish first
        if self._over_hard_limit():
            return
        self._interrupt_upkeep()

    def _interrupt_upkeep(self) -> None:
        with self._lock:
            if self._timer:
                self._timer.cancel()
                self._timer = None
            if self._upkeep_thread and self._upkeep_thread.is_alive():
                self._stop_upkeep.set()
                # Closing the connection is the only way to stop a request from another thread
                self.upkeep_client.close()

    def _start_upkeep(self) -> None:
        with self._lock:
            if self._timer:
                self._timer.cancel()
                self._timer = None
            # A timer that already went off can still get here after close()
            if self._closed.is_set() or (self._upkeep_thread and self._upkeep_thread.is_alive()):
                return
            self._stop_upkeep.clear()
            # A closed client can't send anything, so every run gets a new one
            self.upkeep_client.close()
            self.upkeep_client = ollama_service.connect()
            self._upkeep_thread = threading.Thread(target=self._upkeep, daemon=True)
            self._upkeep_thread.start()

    def _wait_for(self, thread: Optional[threading.Thread]) -> None:
        # Short waits so Ctrl+C still gets through on Windows
        while thread and thread.is_alive():
            thread.join(0.1)

    def _upkeep_chat(self, prompt: str, schema: Optional[Dict[str, Any]], num_predict: int) -> str:
        parts = self._chat([{'role': 'user', 'content': prompt}], stream=True, client=self.upkeep_client, schema=schema,
                           temperature=0, num_predict=num_predict)
        return ''.join(part.message.content for part in parts)

    def _upkeep(self) -> None:
        logger.info('Updating memory...')
        console.status.remembering = True
        try:
            changed = self._update_memory()
        # A request on a connection that was closed to stop it comes back as RuntimeError
        except (ollama.ResponseError, ConnectionError, RuntimeError, httpx.HTTPError, json.JSONDecodeError) as e:
            if not self._stop_upkeep.is_set():
                logger.error(f'Failed to update memory: {e}')
            return
        finally:
            console.status.remembering = False
        if not changed:
            return
        try:
            # Her prompt changed, so it's read in now and not while a reply waits
            self._cache_prompt(self.upkeep_client)
        except (ollama.ResponseError, ConnectionError, RuntimeError, httpx.HTTPError) as e:
            if not self._stop_upkeep.is_set():
                logger.error(f'Failed to load the new memory into {self.model_name}: {e}')

    def _write(self) -> None:
        try:
            memory.save(self.history_path, self.history)
        # It's all still in memory, so the next save has it too
        except OSError as e:
            logger.error(f'Failed to save her memory: {e}')

    def _save(self, **changes: Any) -> None:
        with self._lock:
            self.history.update(changes)
            self._write()

    def _update_memory(self) -> bool:
        today = datetime.date.today().isoformat()
        changed = False
        normal_size = min(self.max_token_limit // 2, CHUNK_TOKENS)
        size = normal_size
        while not self._stop_upkeep.is_set() and self.history['messages'] and (
                self._recent_tokens() > self.max_token_limit or self._over_hard_limit()):
            if self._waiting is not None and not self._over_hard_limit(self._waiting, self._screen_room):
                # A reply is waiting, the rest can be done in the next quiet moment
                return changed
            with self._lock:
                messages = list(self.history['messages'])
            chunk = messages[:memory.oldest_chunk(messages, size)]
            facts = self.history['facts']
            try:
                # A day at a time, so 'in two weeks' counts from the day it was said
                for day, said in memory.by_day(chunk):
                    facts = memory.update_facts(self._upkeep_chat, facts, memory.transcript(said), day or today)
            except json.JSONDecodeError as e:
                if self._stop_upkeep.is_set():
                    raise
                # The answer ran out of room, a smaller piece of the chat gives a shorter one
                if len(chunk) > 2 and size > 1:
                    size //= 2
                    continue
                # It would fail the same way every time, so it only goes in the diary
                logger.error(f'Failed to read the facts in one exchange, it only goes in the diary: {e}')
                facts = self.history['facts']
            diary = memory.write_diary(self._upkeep_chat, self.history['diary'], chunk, facts)
            # The chunk only leaves once both are done, so getting cut off loses nothing
            with self._lock:
                self.history.update(facts=facts, diary=diary, messages=self.history['messages'][len(chunk):])
                self._write()
            # Kept in size as it goes, a long catch up would grow every prompt after it
            self._fit_memory()
            changed = True
            # The smaller size was only for the part that didn't fit
            size = normal_size
        return self._fit_memory() or changed

    def _fit_memory(self) -> bool:
        facts = memory.trim_facts(self._upkeep_chat, self.history['facts'], self.facts_token_limit)
        diary = memory.roll_up_diary(self._upkeep_chat, self.history['diary'], self.diary_token_limit)
        if facts == self.history['facts'] and diary == self.history['diary']:
            return False
        self._save(facts=facts, diary=diary)
        return True

    def stream(self, input_text: str) -> Generator[str, None, None]:
        # Stored with the message, so Ollama's cache still matches next turn
        self._asked_at = datetime.datetime.now().isoformat(timespec='seconds')
        asked = f'{self._carried} {input_text}'.strip()
        self._sensed, shot = self._notice(asked)
        # The notes and what she reads on the screen need room too
        needed = memory.sensed_note(self._sensed) + input_text
        self._screen_room = READ_TOKENS if shot else 0
        if self._over_hard_limit(needed, self._screen_room):
            logger.info('Memory is full, catching up before replying...')
            self._waiting = needed
            console.status.catching_up = True
            try:
                # A run the user stopped by talking has to end before a new one can start
                self._wait_for(self._upkeep_thread)
                if self._over_hard_limit(needed, self._screen_room):
                    self._start_upkeep()
                    self._wait_for(self._upkeep_thread)
            finally:
                console.status.catching_up = False
            self._waiting = None
        else:
            self.heard()
        if shot:
            self._sensed['screen'] = self._read_screen(shot, asked)
        self._sensed.update(self._act(input_text))
        response = self._chat(self._messages_for(input_text, self._asked_at, self._sensed), stream=True)
        try:
            for part in response:
                yield part.message.content
        except (ollama.ResponseError, httpx.HTTPError) as e:
            # Not worth quitting over, the reply just ends here and the next one tries again
            logger.error(f'Failed to get a reply from {self.model_name}: {e}')
        finally:
            # Closing the request is what makes Ollama stop generating
            response.close()

    def _read_screen(self, shot: bytes, asked: str) -> str:
        try:
            response = self._chat([{'role': 'user', 'content': READ_SCREEN.format(asked=asked), 'images': [shot]}],
                                  temperature=0, num_predict=READ_TOKENS)
        except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
            logger.error(f'Failed to read the screen: {e}')
            return UNSEEN
        # A bracket on the screen can't close her note
        read = response.message.content.replace('[', '(').replace(']', ')')
        logger.info(f'Read on the screen: {read}')
        return SEEN.format(read=' '.join(read.split()))

    def _command_chat(self, prompt: str, schema: Optional[Dict[str, Any]], num_predict: int) -> str:
        response = self._chat([{'role': 'user', 'content': prompt}], schema=schema, temperature=0, num_predict=num_predict)
        return response.message.content

    def _last_exchange(self) -> Optional[Tuple[str, str]]:
        with self._lock:
            last = self.history['messages'][-2:]
        if len(last) < 2 or not last[-1]['time']:
            return None
        gap = datetime.datetime.now() - datetime.datetime.fromisoformat(last[-1]['time'])
        return (last[0]['content'], last[1]['content']) if gap.total_seconds() < FOLLOW_UP_GAP else None

    def _act(self, input_text: str) -> Dict[str, str]:
        found = {}
        # Only taken off the list once she said it, in remember()
        with self._alarms_lock:
            if self._alarms:
                found['alarm'] = '. '.join(self._alarms)
        if not self.actions:
            return found
        try:
            did = self.actions.do(self._command_chat, input_text, self._last_exchange())
        except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
            logger.error(f'Failed to check what they asked for: {e}')
            return found
        if did:
            logger.info(f'Did: {did}')
            found['did'] = f'{did}, {SAY_DONE}'
        return found

    # Said with her next reply, it went off while nobody was talking
    def alarm(self, text: str) -> None:
        with self._alarms_lock:
            self._alarms.append(f'{text}, tell them')

    def _notice(self, input_text: str) -> Tuple[Dict[str, str], Optional[bytes]]:
        if not self.senses:
            return {}, None
        with self._lock:
            told = memory.told(self.history)
        sensed = self.senses.notice(told)
        shot = None
        asked_to_look = self.senses.asked_to_look(input_text)
        if asked_to_look:
            self._shown_at = time.time()
        # Without a new look she makes up the answer to the next question
        if self.can_see and ('?' in input_text or asked_to_look) and time.time() - self._shown_at < FOLLOW_UP_GAP:
            shot = self.senses.screenshot()
        if asked_to_look and not shot:
            sensed['screen'] = UNSEEN
        if sensed:
            logger.info(f'Noticed: {memory.sensed_note(sensed).strip()}')
        return sensed, shot

    def remember(self, input_text: str, reply: str) -> None:
        input_text = f'{self._carried} {input_text}'.strip()
        if not reply.strip():
            # She didn't get to say anything, so this goes out again with the next message
            self._carried = input_text
            return
        self._carried = ''
        if 'alarm' in self._sensed:
            with self._alarms_lock:
                self._alarms = [text for text in self._alarms if text not in self._sensed['alarm']]
        now = datetime.datetime.now().isoformat(timespec='seconds')
        asked = {'role': 'user', 'content': input_text, 'time': self._asked_at or now}
        if self._sensed:
            asked['sensed'] = self._sensed
        with self._lock:
            self.history['messages'] += [asked, {'role': 'assistant', 'content': reply, 'time': now}]
            self._write()
        if self._over_hard_limit():
            self._start_upkeep()
        elif self._recent_tokens() > self.max_token_limit:
            with self._lock:
                if self._timer:
                    self._timer.cancel()
                self._timer = threading.Timer(QUIET_GAP, self._start_upkeep)
                self._timer.daemon = True
                self._timer.start()

    def close(self) -> None:
        self._closed.set()
        self._interrupt_upkeep()
        self._wait_for(self._upkeep_thread)
        # The last save may have failed
        with self._lock:
            self._write()
        # A late ping would load it again, and a slow one holds up quitting
        self.ping_client.close()
        self._wait_for(self.pinger)
        try:
            # A stuck Ollama can't hold up quitting
            ollama_service.connect(timeout=5).generate(model=self.model_name, keep_alive=0)
        except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
            logger.error(f'Failed to unload {self.model_name}: {e}')
