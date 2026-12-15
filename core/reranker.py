"""Cross-encoder reranking (iterations 3-4).

The vector search (bi-encoder) turns the question and each statement into vectors SEPARATELY and
compares the vectors. A cross-encoder reads the question and one statement TOGETHER and outputs
a relevance score, so it can notice that two different stories describe the same task.
It is too slow to run over the whole knowledge base, so it re-orders only the top candidates
from the vector search.

Model: BAAI/bge-reranker-v2-m3 (free, local, Apache 2.0), run with sentence-transformers.

Scores are cached on disk per (model, settings, question, problem), with the time they took, so
repeated evaluation runs and ranking variants do not recompute them but still report the real cost.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULT_RERANK_MODEL = "BAAI/bge-reranker-v2-m3"


class CrossEncoderReranker:
    def __init__(self, model_name: str = DEFAULT_RERANK_MODEL, max_length: int = 1024,
                 batch_size: int = 8, device: str | None = None,
                 cache_path: str | Path | None = "data/cache/rerank_scores.jsonl"):
        self.model_name = model_name
        self.max_length = max_length
        self.batch_size = batch_size
        self.device = device
        self._model = None                 # loaded on first use (not needed if all scores are cached)
        self.last_seconds = 0.0            # cross-encoder time of the last call (real or from cache)
        self.last_from_cache = False
        self.lock = threading.Lock()
        self.cache_path = Path(cache_path) if cache_path else None
        self.cache: dict[str, dict] = {}
        if self.cache_path and self.cache_path.exists():
            for line in self.cache_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    item = json.loads(line)
                    self.cache[item["key"]] = item

    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder  # heavy import, load lazily
            log.info("Loading reranker %s ...", self.model_name)
            self._model = CrossEncoder(self.model_name, max_length=self.max_length, device=self.device)
        return self._model

    def _key(self, query: str, pids: list[str]) -> str:
        raw = f"{self.model_name}|{self.max_length}|{query}|{','.join(sorted(pids))}"
        return hashlib.sha256(raw.encode()).hexdigest()

    def scores(self, query: str, hits: list) -> dict[str, float]:
        """Cross-encoder score for every hit, by problem_id."""
        pids = [h.payload["problem_id"] for h in hits]
        key = self._key(query, pids)
        with self.lock:
            if key in self.cache:
                item = self.cache[key]
                self.last_seconds, self.last_from_cache = item["seconds"], True
                return item["scores"]

        start = time.perf_counter()
        pairs = [(query, h.payload["text"]) for h in hits]
        raw = self.model.predict(pairs, batch_size=self.batch_size, show_progress_bar=False)
        seconds = time.perf_counter() - start
        scores = {pid: float(s) for pid, s in zip(pids, raw)}

        item = {"key": key, "scores": scores, "seconds": round(seconds, 3)}
        with self.lock:
            self.cache[key] = item
            if self.cache_path:
                self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.cache_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(item) + "\n")
        self.last_seconds, self.last_from_cache = seconds, False
        return scores

    def rerank(self, query: str, hits: list) -> list:
        """Return the hits re-ordered by cross-encoder relevance (best first)."""
        if not hits:
            return hits
        scores = self.scores(query, hits)
        for h in hits:
            h.payload["rerank_score"] = scores[h.payload["problem_id"]]
        return sorted(hits, key=lambda h: -scores[h.payload["problem_id"]])