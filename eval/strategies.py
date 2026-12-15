"""Retrieval strategies that can be evaluated.

Each strategy takes a question and returns a ranked list of (problem_id, score), best first,
with every problem at most once. New enhancements are added here, so the same evaluation
runs on all of them.

    baseline        dense search over statement chunks with the user's text (original system)
    rewrite         E1: LLM rewrites the question into a story-free task, then dense search
    rewrite_fusion  E1b: dense search with the original AND the rewritten question, merged with RRF
    rerank                 iteration 3: top 30 from dense search, re-ordered by a cross-encoder
    rewrite_fusion_rerank  iteration 3b: top 30 from rewrite_fusion, re-ordered by a cross-encoder
    rerank_fusion          iteration 4: top 30 from dense search; vector order + cross-encoder order merged with RRF
    rerank_score_fusion    iteration 5: top 30 from dense search; standardized cosine + cross-encoder scores, equal weights
"""

from __future__ import annotations

from core.embeddings import QwenEmbedder
from core.retriever import Retriever
from core.vector_store import QdrantStore

# name -> (retrieval mode, use reranker, merge reranker order with vector order)
STRATEGY_MODES = {
    "baseline": ("dense", False, False),
    "rewrite": ("rewrite", False, False),
    "rewrite_fusion": ("rewrite_fusion", False, False),
    "rerank": ("dense", True, False),
    "rewrite_fusion_rerank": ("rewrite_fusion", True, False),
    "rerank_fusion": ("dense", True, "rrf"),
    "rerank_score_fusion": ("dense", True, "score"),
}


class Strategy:
    def __init__(self, name: str, retriever: Retriever):
        self.name = name
        self.retriever = retriever
        self.last_extra_latency = 0.0   # LLM time taken from the cache (not part of the wall time)
        self.last_rewritten: str | None = None
        self.last_status: str | None = None

    def search(self, query: str, k: int = 10) -> list[tuple[str, float]]:
        hits, self.last_rewritten = self.retriever.search_hits(query, k)
        rw, rr = self.retriever.rewriter, self.retriever.reranker
        self.last_extra_latency = rw.last_seconds if (rw is not None and rw.last_from_cache) else 0.0
        if rr is not None and rr.last_from_cache:
            self.last_extra_latency += rr.last_seconds   # cached reranker time still counts
        self.last_status = rw.last_status if rw is not None else None
        return [(h.payload["problem_id"], h.score) for h in hits]


def build(name: str, qdrant_url: str = "http://localhost:6333", collection: str = "cf_chunks",
          depth: int = 30) -> Strategy:
    if name not in STRATEGY_MODES:
        raise SystemExit(f"Unknown strategy '{name}'. Available: {', '.join(STRATEGY_MODES)}")
    mode, use_reranker, rerank_fusion = STRATEGY_MODES[name]
    embedder = QwenEmbedder()
    store = QdrantStore(url=qdrant_url, collection=collection, vector_name="dense", dim=embedder.dim)
    rewriter = None
    if mode != "dense":
        from core.query_rewriter import QueryRewriter, make_rewrite_llm
        rewriter = QueryRewriter(make_rewrite_llm())
    reranker = None
    if use_reranker:
        from core.reranker import CrossEncoderReranker
        reranker = CrossEncoderReranker()
    return Strategy(name, Retriever(embedder, store, rewriter=rewriter, mode=mode,
                                    reranker=reranker, rerank_depth=depth, rerank_fusion=rerank_fusion))