"""Embeddings client for CF Mentor.

Turns text chunks (problem statements, editorials) and user queries into vectors
that can be stored in and searched with Qdrant.

Default model: Qwen/Qwen3-Embedding-0.6B (local, free, Apache 2.0).
  - output size: 1024 (can be reduced with `truncate_dim`, e.g. 512)
  - documents are embedded as-is
  - queries get a task instruction: "Instruct: {task}\nQuery:{query}"
"""

from __future__ import annotations

import hashlib
import logging
import sqlite3
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

DEFAULT_QUERY_TASK = (
    "Given a competitive programming problem or a description of it, "
    "retrieve similar problems that can be solved with the same technique"
)


class Embedder(ABC):
    """Common interface, so other models can be plugged in later."""

    model_name: str
    dim: int

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed chunks that are stored in the vector DB."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Embed a user query for searching."""


class EmbeddingCache:
    """Small SQLite cache: the same (model, dim, text) is never embedded twice.

    Makes re-running ingestion fast after the first time.
    Safe to use from several threads (Streamlit runs each request in its own thread).
    """

    def __init__(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False: allow the connection in other threads,
        # the lock makes sure only one thread uses it at a time
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.lock = threading.Lock()
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS emb (key TEXT PRIMARY KEY, vec BLOB NOT NULL)"
        )

    @staticmethod
    def key(model: str, dim: int, kind: str, text: str) -> str:
        return hashlib.sha256(f"{model}|{dim}|{kind}|{text}".encode()).hexdigest()

    def get_many(self, keys: list[str]) -> dict[str, np.ndarray]:
        found: dict[str, np.ndarray] = {}
        with self.lock:
            for i in range(0, len(keys), 500):  # SQLite parameter limit
                part = keys[i : i + 500]
                rows = self.conn.execute(
                    f"SELECT key, vec FROM emb WHERE key IN ({','.join('?' * len(part))})", part
                ).fetchall()
                found.update({k: np.frombuffer(v, dtype=np.float32) for k, v in rows})
        return found

    def put_many(self, items: dict[str, np.ndarray]) -> None:
        with self.lock:
            self.conn.executemany(
                "INSERT OR REPLACE INTO emb (key, vec) VALUES (?, ?)",
                [(k, v.astype(np.float32).tobytes()) for k, v in items.items()],
            )
            self.conn.commit()


class QwenEmbedder(Embedder):
    """Local embeddings with Qwen3-Embedding via sentence-transformers."""

    def __init__(
        self,
        model_name: str = "Qwen/Qwen3-Embedding-0.6B",
        truncate_dim: int | None = None,
        max_seq_length: int = 2048,
        batch_size: int = 16,
        device: str | None = None,
        query_task: str = DEFAULT_QUERY_TASK,
        cache_path: str | Path | None = "data/cache/embeddings.sqlite",
    ):
        from sentence_transformers import SentenceTransformer  # heavy import, load lazily

        log.info("Loading embedding model %s ...", model_name)
        self.model = SentenceTransformer(
            model_name, device=device, truncate_dim=truncate_dim
        )
        # Model supports 32k tokens, but long inputs are slow and memory-hungry on CPU.
        # Our chunks are short, so cap the length.
        self.model.max_seq_length = max_seq_length

        self.model_name = model_name
        get_dim = getattr(self.model, "get_embedding_dimension", None) or self.model.get_sentence_embedding_dimension
        self.dim = int(get_dim())
        self.batch_size = batch_size
        self.query_prompt = f"Instruct: {query_task}\nQuery:"
        self.cache = EmbeddingCache(cache_path) if cache_path else None
        log.info("Model ready: dim=%d, device=%s", self.dim, self.model.device)

    # ---- public API -------------------------------------------------------

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, kind="doc", prompt=None)

    def embed_query(self, text: str) -> list[float]:
        # Queries are NOT cached: they rarely repeat, and caching would make
        # measured search times unrealistically fast on repeated test runs.
        vec = self._encode([self._clean(text)], self.query_prompt)
        return vec[0].tolist()

    # ---- internals --------------------------------------------------------

    def _encode(self, texts: list[str], prompt: str | None) -> np.ndarray:
        return self.model.encode(
            texts,
            prompt=prompt,
            batch_size=self.batch_size,
            normalize_embeddings=True,  # unit length -> works with Cosine in Qdrant
            convert_to_numpy=True,
            show_progress_bar=len(texts) > self.batch_size,
        )

    def _embed(self, texts: list[str], kind: str, prompt: str | None) -> list[list[float]]:
        if not texts:
            return []
        clean = [self._clean(t) for t in texts]

        if self.cache is None:
            vecs = self._encode(clean, prompt)
            return vecs.tolist()

        keys = [EmbeddingCache.key(self.model_name, self.dim, kind, t) for t in clean]
        cached = self.cache.get_many(keys)

        # embed only texts that are not cached (deduplicated, order kept)
        todo: dict[str, str] = {}
        for k, t in zip(keys, clean):
            if k not in cached and k not in todo:
                todo[k] = t

        if todo:
            start = time.perf_counter()
            new_vecs = self._encode(list(todo.values()), prompt)
            new = dict(zip(todo.keys(), new_vecs))
            self.cache.put_many(new)
            cached.update(new)
            log.info(
                "Embedded %d new %s texts in %.1fs (%d from cache)",
                len(todo), kind, time.perf_counter() - start, len(texts) - len(todo),
            )

        return [cached[k].tolist() for k in keys]

    @staticmethod
    def _clean(text: str) -> str:
        text = " ".join((text or "").split())  # collapse whitespace / newlines
        return text if text else "(empty)"     # empty strings are not allowed


def cosine(a: list[float], b: list[float]) -> float:
    a_, b_ = np.asarray(a), np.asarray(b)
    return float(a_ @ b_ / (np.linalg.norm(a_) * np.linalg.norm(b_)))