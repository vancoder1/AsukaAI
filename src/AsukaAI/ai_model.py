import json
import os
import shutil
import threading
from typing import Any, Dict, Generator, List, Optional, Tuple

import ollama

from utils import logging_config as lc
from utils import json_handler as jh
from utils import constants
from utils.config_loader import load_settings_from_json

logger = lc.configure_logger(__name__)

AI_MODEL_CONFIG_DEFS = {
    'LLAMA_MODEL': ('llama.model', 'llama3.2'),
    'SYSTEM_PROMPT': ('llama.system_prompt', 'You are a helpful AI assistant.'),
    'HISTORY_DIR': ('llama.history_dir', 'data/chats'),
    'SESSION_ID': ('llama.session_id', 'asuka_session'),
    'MAX_TOKEN_LIMIT': ('llama.max_token_limit', 6144),
    'CONTEXT_LENGTH': ('llama.context_length', 8192),
}

_config_values = load_settings_from_json(logger, jh.JsonHandler(constants.CONFIG_FILE_PATH), AI_MODEL_CONFIG_DEFS, "AIModel")

LLAMA_MODEL = _config_values['LLAMA_MODEL']
SYSTEM_PROMPT = _config_values['SYSTEM_PROMPT']
HISTORY_DIR = _config_values['HISTORY_DIR']
SESSION_ID = _config_values['SESSION_ID']
MAX_TOKEN_LIMIT = _config_values['MAX_TOKEN_LIMIT']
CONTEXT_LENGTH = _config_values['CONTEXT_LENGTH']

SUMMARY_PROMPT = ("Here is what you remembered so far: {summary}\n\n"
                  "Here is the conversation you had after that:\n{conversation}\n\n"
                  "Distill all of it into a single summary of what you know about the user and your conversations. "
                  "Include as many specific details as you can.")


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
                logger.error(f'Error: {re.error}')
                raise
            logger.info(f'Model {self.model_name} not found, attempting to pull it...')
            self._pull_model(client)
        except ConnectionError as ce:
            logger.error(f'Connection Error: {ce}')
            raise
        return client

    def _pull_model(self, client: ollama.Client) -> None:
        try:
            status = ''
            for progress in client.pull(self.model_name, stream=True):
                if progress.status != status:
                    status = progress.status
                    logger.info(f'Pulling {self.model_name}: {status}')
        except ollama.ResponseError as ep:
            logger.error(f'Error pulling model: {ep.error}')
            raise RuntimeError(f'Error pulling model: {ep.error}')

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
        # Also puts the system prompt and history into Ollama's cache, so the first reply is quick
        self._chat(self._messages_for('')[:-1], num_predict=1)

    def stream(self, input_text: str) -> Generator[str, None, None]:
        response = self._chat(self._messages_for(input_text), stream=True)
        try:
            for part in response:
                yield part.message.content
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
        except (ollama.ResponseError, ConnectionError) as e:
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

    def close(self) -> None:
        if self._summary_thread:
            self._summary_thread.join()
        try:
            self.client.generate(model=self.model_name, keep_alive=0)
        except (ollama.ResponseError, ConnectionError) as e:
            logger.error(f'Failed to unload {self.model_name}: {e}')
