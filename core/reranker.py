"""Cross-encoder reranking (iteration 3).

The vector search (bi-encoder) turns the question and each statement into vectors SEPARATELY and
compares the vectors. A cross-encoder reads the question and one statement TOGETHER and outputs
a relevance score, so it can notice that two different stories describe the same task.
It is too slow to run over the whole knowledge base, so it re-orders only the top candidates
from the vector search.

Model: BAAI/bge-reranker-v2-m3 (free, local, Apache 2.0), run with sentence-transformers.
"""

from __future__ import annotations

import logging
import time

log = logging.getLogger(__name__)

DEFAULT_RERANK_MODEL = "BAAI/bge-reranker-v2-m3"


class CrossEncoderReranker:
    def __init__(self, model_name: str = DEFAULT_RERANK_MODEL, max_length: int = 1024,
                 batch_size: int = 8, device: str | None = None):
        from sentence_transformers import CrossEncoder  # heavy import, load lazily

        log.info("Loading reranker %s ...", model_name)
        self.model = CrossEncoder(model_name, max_length=max_length, device=device)
        self.model_name = model_name
        self.batch_size = batch_size
        self.last_seconds = 0.0

    def rerank(self, query: str, hits: list) -> list:
        """Return the hits re-ordered by cross-encoder relevance (best first).
        Each hit must have .payload["text"]. The rerank score is stored in .payload["rerank_score"]."""
        if not hits:
            return hits
        start = time.perf_counter()
        pairs = [(query, h.payload["text"]) for h in hits]
        scores = self.model.predict(pairs, batch_size=self.batch_size, show_progress_bar=False)
        self.last_seconds = time.perf_counter() - start
        for h, s in zip(hits, scores):
            h.payload["rerank_score"] = float(s)
        return [h for _, h in sorted(zip(scores, hits), key=lambda x: -x[0])]