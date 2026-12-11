import json
import os
import shutil
import threading
from typing import Any, Dict, Generator, List, Optional, Tuple

import httpx
import ollama

from asuka import ROOT
from asuka.utils import config
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

LLAMA_MODEL = config.get('llama.model')
SYSTEM_PROMPT = config.get('llama.system_prompt')
HISTORY_DIR = os.path.join(ROOT, config.get('llama.history_dir'))
SESSION_ID = config.get('llama.session_id')
MAX_TOKEN_LIMIT = config.get('llama.max_token_limit')
CONTEXT_LENGTH = config.get('llama.context_length')

SUMMARY_PROMPT = ("Here is what you remembered so far: {summary}\n\n"
                  "Here is the conversation you had after that:\n{conversation}\n\n"
                  "Distill all of it into a single summary of what you know about the user and your conversations. "
                  "Include as many specific details as you can. Write it as plain sentences without headings, lists "
                  "or bold text, and only write the summary itself.")


class AIModel:
    def __init__(self,
                 model_name: str = LLAMA_MODEL,
                 system_prompt: str = SYSTEM_PROMPT,
                 session_id: str = SESSION_ID,
                 history_dir: str = HISTORY_DIR,
                 max_token_limit: int = MAX_TOKEN_LIMIT,
                 context_length: int = CONTEXT_LENGTH):
        self.model_name = model_name
        self.system_prompt = system_prompt
        self.session_id = session_id
        self.history_dir = history_dir
        self.max_token_limit = max_token_limit
        self.context_length = context_length
        self.history_path = os.path.join(history_dir, f'{session_id}.json')
        self.client = self._initialize_client()
        self.summary, self.messages = self._load_history()
        logger.info(f'Loaded {len(self.messages)} messages of chat history')
        self._carried = ''
        self._lock = threading.Lock()
        self._summary_thread: Optional[threading.Thread] = None
        self._warm_up()

    def _initialize_client(self) -> ollama.Client:
        client = ollama.Client()
        try:
            client.show(self.model_name)
        except ollama.ResponseError as re:
            if re.status_code != 404:
                logger.error(f'Failed to find model {self.model_name}: {re.error}')
                raise RuntimeError(f'Failed to find model {self.model_name}')
            logger.info(f'Model {self.model_name} not found, attempting to pull it...')
            self._pull_model(client)
        except (ConnectionError, httpx.HTTPError) as ce:
            logger.error(f'Connection Error: {ce}')
            raise ConnectionError('Failed to connect to Ollama')
        return client

    def _pull_model(self, client: ollama.Client) -> None:
        try:
            shown = ''
            for progress in client.pull(self.model_name, stream=True):
                status = progress.status
                if progress.total:
                    # In steps of 10%, a big model would print thousands of lines otherwise
                    status += f' {(progress.completed or 0) * 10 // progress.total * 10}%'
                if status != shown:
                    shown = status
                    logger.info(f'Pulling {self.model_name}: {status}')
        except (ollama.ResponseError, httpx.HTTPError) as ep:
            logger.error(f'Failed to pull model {self.model_name}: {ep}')
            raise RuntimeError(f'Failed to pull model {self.model_name}')

    def _load_history(self) -> Tuple[str, List[Dict[str, str]]]:
        if not os.path.exists(self.history_path):
            return '', []
        with open(self.history_path, encoding='utf-8') as file:
            history = json.load(file)
        if isinstance(history, dict):
            return history['summary'], history['messages']
        # Old LangChain history, keep a copy of it before it gets converted
        shutil.copyfile(self.history_path, f'{self.history_path}.bak')
        roles = {'human': 'user', 'ai': 'assistant'}
        return '', [{'role': roles[message['type']], 'content': message['data']['content']}
                    for message in history if message['type'] in roles]

    def _save_history(self) -> None:
        os.makedirs(self.history_dir, exist_ok=True)
        temp_path = f'{self.history_path}.tmp'
        with open(temp_path, 'w', encoding='utf-8') as file:
            json.dump({'summary': self.summary, 'messages': self.messages}, file, indent=4, ensure_ascii=False)
        os.replace(temp_path, self.history_path)

    def _messages_for(self, input_text: str) -> List[Dict[str, str]]:
        with self._lock:
            system = self.system_prompt
            if self.summary:
                system += f'\n\nWhat you remember from earlier conversations with the user: {self.summary}'
            messages = [{'role': 'system', 'content': system}] + self.messages
        return messages + [{'role': 'user', 'content': f'{self._carried} {input_text}'.strip()}]

    def _chat(self, messages: List[Dict[str, str]], stream: bool = False, **options: Any) -> Any:
        return self.client.chat(model=self.model_name, messages=messages, stream=stream, think=False, keep_alive=-1,
                                options={'num_ctx': self.context_length, **options})

    def _warm_up(self) -> None:
        logger.info(f'Loading {self.model_name}...')
        try:
            self._cache_prompt()
        except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
            logger.error(f'Failed to load {self.model_name}: {e}')
            raise RuntimeError(f'Failed to load {self.model_name}')

    def _cache_prompt(self) -> None:
        # Puts the system prompt and history into Ollama's cache, so the next reply only has to read the new message
        self._chat(self._messages_for('')[:-1], num_predict=1)

    def stream(self, input_text: str) -> Generator[str, None, None]:
        response = self._chat(self._messages_for(input_text), stream=True)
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
        with self._lock:
            self.messages += [{'role': 'user', 'content': input_text}, {'role': 'assistant', 'content': reply}]
            self._save_history()
            too_long = (len(self.summary) + sum(len(m['content']) for m in self.messages)) // 4 > self.max_token_limit
        if too_long and not (self._summary_thread and self._summary_thread.is_alive()):
            self._summary_thread = threading.Thread(target=self._summarize, daemon=True)
            self._summary_thread.start()

    def _summarize(self) -> None:
        logger.info('Summarizing older messages...')
        with self._lock:
            # Half the limit at a time, so even a long old history fits in the context
            cut, size = 0, 0
            while cut < len(self.messages) and (size // 4 < self.max_token_limit // 2 or self.messages[cut]['role'] != 'user'):
                size += len(self.messages[cut]['content'])
                cut += 1
            conversation = '\n'.join(f"{'User' if m['role'] == 'user' else 'You'}: {m['content']}" for m in self.messages[:cut])
            prompt = SUMMARY_PROMPT.format(summary=self.summary or 'nothing yet', conversation=conversation)
        try:
            response = self._chat([{'role': 'user', 'content': prompt}])
        except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
            logger.error(f'Failed to summarize older messages: {e}')
            return
        summary = response.message.content.strip()
        if not summary:
            logger.error('Failed to summarize older messages: the summary came back empty')
            return
        with self._lock:
            self.summary = summary
            self.messages = self.messages[cut:]
            self._save_history()
        # A new summary changes the start of the prompt, which would make the next reply read it all again
        try:
            self._cache_prompt()
        except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
            logger.error(f'Failed to cache the new summary: {e}')

    def close(self) -> None:
        if self._summary_thread:
            self._summary_thread.join()
        try:
            self.client.generate(model=self.model_name, keep_alive=0)
        except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
            logger.error(f'Failed to unload {self.model_name}: {e}')
