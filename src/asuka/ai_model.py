import datetime
import json
import os
import sqlite3
import threading
from typing import Any, Dict, Generator, List, Optional

import httpx
import ollama

from asuka import ROOT
from asuka import archive
from asuka import console
from asuka import memory
from asuka.utils import config
from asuka.utils import logging_config as lc
from asuka.utils import ollama_service

logger = lc.configure_logger(__name__)

LLAMA_MODEL = config.get('llama.model')
SYSTEM_PROMPT = config.get('llama.system_prompt')
EMBEDDING_MODEL = config.get('llama.embedding_model')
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
# Tokens of chat moved into her memory at a time, small enough to be done in a short pause
CHUNK_TOKENS = 256
# Ollama lets go of the model this long after the last request, so closing the window doesn't keep it loaded for good
KEEP_ALIVE = '10m'
# Seconds between the pings that keep the model loaded while Asuka runs
PING_GAP = 240
# A start that fails after the early load leaves the model loaded only this long
PRELOAD_KEEP_ALIVE = '1m'
OLLAMA_HINT = 'Check that Ollama is running at the address in OLLAMA_HOST'
INSTALL_HINT = 'Install Ollama from https://ollama.com/download, then start Asuka again'
SEARCH_HINT = 'Set llama.embedding_model = "" in config/config.toml to start her without it'


def preload(model_name: str, embedding_model: str) -> None:
    try:
        # Without a prompt it only loads the model, another num_ctx would load it again later
        ollama.Client().generate(model=model_name, keep_alive=PRELOAD_KEEP_ALIVE, options={'num_ctx': CONTEXT_LENGTH})
    # Only a head start, connect() finds out what's wrong and says so
    except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
        logger.info(f"Couldn't load {model_name} early: {e}")
        return
    if not embedding_model:
        return
    try:
        ollama.Client().embed(model=embedding_model, input='', options=archive.OPTIONS, keep_alive=PRELOAD_KEEP_ALIVE)
    except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
        logger.info(f"Couldn't load {embedding_model} early: {e}")


def _pull_model(client: ollama.Client, model_name: str) -> None:
    layers = {}
    shown = ''
    logged = -1
    try:
        with console.bar(model_name) as update:
            for progress in client.pull(model_name, stream=True):
                if progress.digest and progress.total:
                    layers[progress.digest] = (progress.completed or 0, progress.total)
                    done = sum(done for done, _ in layers.values())
                    total = sum(total for _, total in layers.values())
                    update(done, total)
                    # In steps of 10%, so the log shows how far a stuck pull got without thousands of lines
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
        client.show(model_name)
    except ollama.ResponseError as re:
        if re.status_code != 404:
            logger.error(f'Failed to find model {model_name}: {re.error}')
            raise console.Failure(f'Failed to find model {model_name}',
                                  'llama.model and llama.embedding_model have to be models from https://ollama.com/library')
        logger.info(f'Model {model_name} not found, attempting to pull it...')
        _pull_model(client, model_name)


def connect(model_name: str) -> ollama.Client:
    client = ollama.Client()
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
                 embedding_model: str = EMBEDDING_MODEL):
        self.model_name = model_name
        self.system_prompt = system_prompt
        self.session_id = session_id
        self.history_dir = history_dir
        self.max_token_limit = max_token_limit
        self.facts_token_limit = facts_token_limit
        self.diary_token_limit = diary_token_limit
        self.context_length = context_length
        self.embedding_model = embedding_model
        self.history_path = os.path.join(history_dir, f'{session_id}.json')
        self.client = self._initialize_client()
        self.upkeep_client = ollama.Client()
        self.ping_client = ollama.Client()
        self.history = memory.load(self.history_path)
        self.archive = self._initialize_archive()
        logger.info(f"Loaded {len(self.history['messages'])} messages of chat history")
        self._carried = ''
        self._asked_at: Optional[str] = None
        self._lock = threading.Lock()
        self._stop_upkeep = threading.Event()
        self._timer: Optional[threading.Timer] = None
        self._upkeep_thread: Optional[threading.Thread] = None
        self._closed = threading.Event()
        # What a reply that waits for the memory work is going to say, None when nothing waits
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

    def _initialize_archive(self) -> Optional[archive.Archive]:
        if not self.embedding_model:
            return None
        _find_model(self.client, self.embedding_model)
        try:
            found = archive.Archive(os.path.join(self.history_dir, f'{self.session_id}.db'), self.embedding_model,
                                    KEEP_ALIVE)
            found.keep_loaded(self.client)
            return found
        except (ollama.ResponseError, ConnectionError, httpx.HTTPError, sqlite3.Error) as e:
            logger.error(f'Failed to open old chats with {self.embedding_model}: {e}')
            raise console.Failure(f'Failed to open old chats with {self.embedding_model}', SEARCH_HINT)

    def _messages_for(self, input_text: str, time: Optional[str] = None, recall: str = '') -> List[Dict[str, str]]:
        time = time or datetime.datetime.now().isoformat(timespec='seconds')
        with self._lock:
            system = memory.system_prompt(self.system_prompt, self.history, datetime.date.today())
            messages = [{'role': 'system', 'content': system}] + memory.chat_messages(self.history)
            last = self.history['messages'][-1]['time'] if self.history['messages'] else None
        note = memory.time_note(time, last)
        return messages + [{'role': 'user', 'content': note + recall + f'{self._carried} {input_text}'.strip()}]

    def _chat(self, messages: List[Dict[str, str]], stream: bool = False, client: Optional[ollama.Client] = None,
              **options: Any) -> Any:
        return (client or self.client).chat(model=self.model_name, messages=messages, stream=stream, think=False,
                                            keep_alive=KEEP_ALIVE, options={'num_ctx': self.context_length, **options})

    def _over_hard_limit(self, input_text: str = '', recall: str = '') -> bool:
        messages = self._messages_for(input_text, recall=recall)
        size = memory.tokens(''.join(message['content'] for message in messages)) + MESSAGE_TOKENS * len(messages)
        return size + REPLY_ROOM > self.context_length

    def _recent_tokens(self) -> int:
        with self._lock:
            return sum(memory.tokens(message['content']) for message in self.history['messages'])

    def _warm_up(self) -> None:
        with console.step(f'Loading {self.model_name}', self.model_name):
            try:
                self._cache_prompt()
            except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
                logger.error(f'Failed to load {self.model_name}: {e}')
                raise console.Failure(f'Failed to load {self.model_name}',
                                      'A model too big for your RAM or VRAM fails here too, try a smaller llama.model')

    def _cache_prompt(self, client: Optional[ollama.Client] = None) -> None:
        # Puts the system prompt and history into Ollama's cache, so the next reply only has to read the new message
        self._chat(self._messages_for('')[:-1], client=client, num_predict=1)

    def _initialize_pinger(self) -> threading.Thread:
        pinger = threading.Thread(target=self._keep_loaded, daemon=True)
        pinger.start()
        return pinger

    def _keep_loaded(self) -> None:
        while not self._closed.wait(PING_GAP):
            try:
                # Without a prompt it only loads the model. A different num_ctx would make Ollama load it all over again
                self.ping_client.generate(model=self.model_name, keep_alive=KEEP_ALIVE,
                                          options={'num_ctx': self.context_length})
            # A closed client, from close(), comes back as RuntimeError
            except (ollama.ResponseError, ConnectionError, RuntimeError, httpx.HTTPError) as e:
                if not self._closed.is_set():
                    logger.error(f'Failed to keep {self.model_name} loaded: {e}')
            if not self.archive:
                continue
            try:
                self.archive.keep_loaded(self.ping_client)
            except (ollama.ResponseError, ConnectionError, RuntimeError, httpx.HTTPError) as e:
                if not self._closed.is_set():
                    logger.error(f'Failed to keep {self.embedding_model} loaded: {e}')

    def heard(self) -> None:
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
            self.upkeep_client = ollama.Client()
            self._upkeep_thread = threading.Thread(target=self._upkeep, daemon=True)
            self._upkeep_thread.start()

    def _wait_for(self, thread: Optional[threading.Thread]) -> None:
        # Short waits so Ctrl+C still gets through on Windows
        while thread and thread.is_alive():
            thread.join(0.1)

    def _upkeep_chat(self, prompt: str, schema: Optional[Dict[str, Any]], num_predict: int) -> str:
        parts = self.upkeep_client.chat(model=self.model_name, messages=[{'role': 'user', 'content': prompt}],
                                        stream=True, think=False, keep_alive=KEEP_ALIVE, format=schema,
                                        options={'num_ctx': self.context_length, 'temperature': 0,
                                                 'num_predict': num_predict})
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
            # The start of the prompt changed, so it's read in now instead of when the next reply is waiting
            self._cache_prompt(self.upkeep_client)
        except (ollama.ResponseError, ConnectionError, RuntimeError, httpx.HTTPError) as e:
            if not self._stop_upkeep.is_set():
                logger.error(f'Failed to load the new memory into {self.model_name}: {e}')

    def _save(self, **changes: Any) -> None:
        with self._lock:
            self.history.update(changes)
            memory.save(self.history_path, self.history)

    def _update_memory(self) -> bool:
        today = datetime.date.today().isoformat()
        changed = False
        while self._waiting is None and not self._stop_upkeep.is_set() and self.history['old_summary']:
            # In one go a long summary only gives a fact or two
            piece, rest = memory.summary_piece(self.history['old_summary'], CHUNK_TOKENS)
            try:
                facts = memory.facts_from_notes(self._upkeep_chat, self.history['facts'], ' '.join(piece), today)
            except json.JSONDecodeError as e:
                if self._stop_upkeep.is_set():
                    raise
                # It would fail the same way every time, the diary and the .bak still have this part
                logger.error(f'Failed to read the facts in a piece of the old summary, skipping it: {e}')
                facts = self.history['facts']
            self._save(facts=facts, old_summary=rest)
            self._fit_memory()
            changed = True
        normal_size = min(self.max_token_limit // 2, CHUNK_TOKENS)
        size = normal_size
        while not self._stop_upkeep.is_set() and self.history['messages'] and (
                self._recent_tokens() > self.max_token_limit or self._over_hard_limit()):
            if self._waiting is not None and not self._over_hard_limit(self._waiting):
                # A reply is waiting, the rest can be done in the next quiet moment
                return changed
            with self._lock:
                messages = list(self.history['messages'])
            chunk = messages[:memory.oldest_chunk(messages, size)]
            facts = self.history['facts']
            try:
                # A day at a time, so dates like 'in two weeks' get counted from the day they were said
                for day, said in memory.by_day(chunk):
                    facts = memory.update_facts(self._upkeep_chat, facts, memory.transcript(said), day or today)
            except json.JSONDecodeError as e:
                if self._stop_upkeep.is_set():
                    raise
                # The answer ran out of room, a smaller piece of the chat gives a shorter one
                if len(chunk) > 2 and size > 1:
                    size //= 2
                    continue
                # Even one exchange didn't work, and it would fail the same way every time, so it only goes in the diary
                logger.error(f'Failed to read the facts in one exchange, it only goes in the diary: {e}')
                facts = self.history['facts']
            diary = memory.write_diary(self._upkeep_chat, self.history['diary'], chunk, facts)
            self._archive(chunk)
            # Only now that both are done does the chunk leave, so a step that got cut off loses nothing
            with self._lock:
                self.history.update(facts=facts, diary=diary, messages=self.history['messages'][len(chunk):])
                memory.save(self.history_path, self.history)
            # Kept in size as it goes, a long catch up would grow every prompt after it
            self._fit_memory()
            changed = True
            # The smaller size was only for the part that didn't fit
            size = normal_size
        return self._fit_memory() or changed

    def _archive(self, chunk: List[Dict[str, Any]]) -> None:
        if not self.archive:
            return
        try:
            self.archive.add(chunk)
        # Only search misses out on this part, the facts and the diary still get it
        except (ollama.ResponseError, ConnectionError, httpx.HTTPError, sqlite3.Error) as e:
            logger.error(f'Failed to add a part of the chat to the old chats: {e}')

    def _fit_memory(self) -> bool:
        facts = memory.merge_facts(self._upkeep_chat, self.history['facts'], self.facts_token_limit)
        diary = memory.roll_up_diary(self._upkeep_chat, self.history['diary'], self.diary_token_limit)
        if facts == self.history['facts'] and diary == self.history['diary']:
            return False
        self._save(facts=facts, diary=diary)
        return True

    def _recall(self, input_text: str) -> str:
        if not self.archive:
            return ''
        try:
            return memory.recall_note(self.archive.search(f'{self._carried} {input_text}'))
        # Not worth missing a reply over, she answers from what's in the prompt
        except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
            logger.error(f'Failed to search old chats: {e}')
            return ''

    def stream(self, input_text: str) -> Generator[str, None, None]:
        if self._over_hard_limit(input_text):
            logger.info('Memory is full, catching up before replying...')
            self._waiting = input_text
            console.status.catching_up = True
            try:
                # A run the user stopped by talking has to end before a new one can start
                self._wait_for(self._upkeep_thread)
                if self._over_hard_limit(input_text):
                    self._start_upkeep()
                    self._wait_for(self._upkeep_thread)
            finally:
                console.status.catching_up = False
            self._waiting = None
        else:
            self.heard()
        recall = self._recall(input_text)
        if self._over_hard_limit(input_text, recall):
            # No room for it this time
            recall = ''
        # Stored with the message, so its time note reads the same next turn and Ollama's cache still matches
        self._asked_at = datetime.datetime.now().isoformat(timespec='seconds')
        response = self._chat(self._messages_for(input_text, self._asked_at, recall), stream=True)
        try:
            for part in response:
                yield part.message.content
        except (ollama.ResponseError, httpx.HTTPError) as e:
            # Not worth quitting over, the reply just ends here and the next one tries again
            logger.error(f'Failed to get a reply from {self.model_name}: {e}')
        finally:
            # Closing the request is what makes Ollama stop generating
            response.close()

    def remember(self, input_text: str, reply: str) -> None:
        input_text = f'{self._carried} {input_text}'.strip()
        if not reply.strip():
            # She didn't get to say anything, so this goes out again with the next message
            self._carried = input_text
            return
        self._carried = ''
        now = datetime.datetime.now().isoformat(timespec='seconds')
        with self._lock:
            self.history['messages'] += [{'role': 'user', 'content': input_text, 'time': self._asked_at or now},
                                         {'role': 'assistant', 'content': reply, 'time': now}]
            memory.save(self.history_path, self.history)
        if self._over_hard_limit():
            self._start_upkeep()
        elif self.history['old_summary'] or self._recent_tokens() > self.max_token_limit:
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
        # A ping after the unload would load the model again, and a slow one would hold up quitting
        self.ping_client.close()
        self._wait_for(self.pinger)
        try:
            self.client.generate(model=self.model_name, keep_alive=0)
        except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
            logger.error(f'Failed to unload {self.model_name}: {e}')
        if self.archive:
            self.archive.close()
