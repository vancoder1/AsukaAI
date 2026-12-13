import contextlib
import os
import sqlite3
from typing import Any, Dict, List, Tuple

import httpx
import numpy as np
import ollama

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# embeddinggemma finds a lot more with these in front of what it reads
QUERY_PREFIX = 'task: search result | query: '
LINE_PREFIX = 'title: none | text: '
# Lets some small talk through, she's told to skip what doesn't fit
MIN_SCORE = 0.3
MOST_LINES = 3
# Ollama's embedding runner falls over on a thousand lines at once
BATCH = 64
# The GPU is full with the chat model, swapping it out would cost seconds
OPTIONS = {'num_gpu': 0}


class Archive:
    def __init__(self, path: str, model_name: str, keep_alive: str):
        self.path = path
        self.model_name = model_name
        self.keep_alive = keep_alive
        self.client = ollama.Client()
        # Swapped in one go so a search never sees half an add
        self._index = self._initialize_index()

    def _open(self) -> contextlib.closing:
        # Closed after each use, an open file stays locked on Windows
        return contextlib.closing(sqlite3.connect(self.path))

    def _initialize_index(self) -> Tuple[List[Tuple[str, str]], np.ndarray]:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with self._open() as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS lines (time TEXT NOT NULL, content TEXT NOT NULL, '
                       'model TEXT NOT NULL, vector BLOB NOT NULL, UNIQUE (time, content))')
            stale = db.execute('SELECT rowid, content FROM lines WHERE model != ?', (self.model_name,)).fetchall()
            if stale:
                # Vectors from another model mean nothing to this one
                logger.info(f'Reading {len(stale)} old lines again with {self.model_name}...')
                vectors = self._embed([content for _, content in stale], LINE_PREFIX)
                db.executemany('UPDATE lines SET model = ?, vector = ? WHERE rowid = ?',
                               [(self.model_name, vector.tobytes(), rowid) for (rowid, _), vector in zip(stale, vectors)])
            rows = db.execute('SELECT time, content, vector FROM lines ORDER BY rowid').fetchall()
        if not rows:
            return [], np.empty((0, 0), dtype=np.float32)
        return [(time, content) for time, content, _ in rows], np.stack([np.frombuffer(row[2], np.float32) for row in rows])

    def _embed(self, texts: List[str], prefix: str) -> np.ndarray:
        embeddings = []
        for start in range(0, len(texts), BATCH):
            answer = self.client.embed(model=self.model_name, input=[prefix + text for text in texts[start:start + BATCH]],
                                       options=OPTIONS, keep_alive=self.keep_alive)
            embeddings += answer.embeddings
        vectors = np.array(embeddings, dtype=np.float32)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    def add(self, messages: List[Dict[str, Any]]) -> None:
        lines, vectors = self._index
        known = set(lines)
        # Only what the user said, she makes things up
        new = list(dict.fromkeys((message['time'] or '', message['content']) for message in messages
                                 if message['role'] == 'user' and message['content'].strip()))
        new = [line for line in new if line not in known]
        if not new:
            return
        added = self._embed([content for _, content in new], LINE_PREFIX)
        with self._open() as db, db:
            db.executemany('INSERT OR IGNORE INTO lines VALUES (?, ?, ?, ?)',
                           [(time, content, self.model_name, vector.tobytes()) for (time, content), vector in
                            zip(new, added)])
        self._index = lines + new, np.concatenate([vectors.reshape(-1, added.shape[1]), added])

    def search(self, text: str) -> List[Tuple[str, str]]:
        lines, vectors = self._index
        if not lines or not text.strip():
            return []
        scores = vectors @ self._embed([text], QUERY_PREFIX)[0]
        found = []
        for index in np.argsort(-scores):
            if scores[index] < MIN_SCORE or len(found) == MOST_LINES:
                break
            # The same hello from every other day would fill all the room
            if lines[index][1] not in [content for _, content in found]:
                found.append(lines[index])
        return found

    def keep_loaded(self, client: ollama.Client) -> None:
        client.embed(model=self.model_name, input='', options=OPTIONS, keep_alive=self.keep_alive)

    def close(self) -> None:
        try:
            self.client.embed(model=self.model_name, input='', options=OPTIONS, keep_alive=0)
        except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as e:
            logger.error(f'Failed to unload {self.model_name}: {e}')
        self.client.close()
