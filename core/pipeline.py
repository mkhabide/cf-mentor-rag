"""RAG pipeline: user input -> embedding -> vector search -> one prompt -> LLM -> answer.

Usage:
    from core.pipeline import build_pipeline
    rag = build_pipeline()
    ans = rag.answer("Given an array, count pairs ...", hint_level=2)
    print(ans.text, [s.problem_id for s in ans.sources])
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from core.prompts import NO_RESULTS_NOTE, RAG_DISABLED_NOTE, build_messages, format_context
from core.retriever import RetrievedProblem, Retriever


@dataclass
class Answer:
    text: str
    sources: list[RetrievedProblem] = field(default_factory=list)
    debug: dict = field(default_factory=dict)


class RAGPipeline:
    def __init__(self, retriever: Retriever, llm, max_statement_chars: int = 1500,
                 max_editorial_chars: int = 2500):
        self.retriever = retriever
        self.llm = llm
        self.max_statement_chars = max_statement_chars
        self.max_editorial_chars = max_editorial_chars

    def answer(
        self,
        query: str,
        hint_level: int = 1,
        use_rag: bool = True,
        k: int | None = None,
        min_score: float | None = None,
        rating_min: int | None = None,
        rating_max: int | None = None,
        tags: list[str] | None = None,
    ) -> Answer:
        t0 = time.perf_counter()
        sources: list[RetrievedProblem] = []
        below = 0
        rewritten = None

        if use_rag:
            # 1-3. embed the user input, search Qdrant, fetch editorials of the found problems
            result = self.retriever.retrieve(
                query, k=k, min_score=min_score, rating_min=rating_min, rating_max=rating_max, tags=tags
            )
            sources, below = result.problems, result.filtered_out
            rewritten = result.rewritten_query
            context = (format_context([s.as_dict() for s in sources],
                                      self.max_statement_chars, self.max_editorial_chars)
                       if sources else NO_RESULTS_NOTE)
        else:
            context = RAG_DISABLED_NOTE
        t1 = time.perf_counter()

        # 4. original user input + found documents in one context window -> LLM
        messages = build_messages(query, hint_level, context)
        text = self.llm.complete(messages)
        t2 = time.perf_counter()

        return Answer(
            text=text,
            sources=sources,
            debug={
                "use_rag": use_rag,
                "retrieval_mode": self.retriever.mode + (
                    "" if not self.retriever.reranker else
                    (f" + rerank ({self.retriever.rerank_fusion} fusion)" if self.retriever.rerank_fusion
                     else " + rerank")),
                "rewritten_query": rewritten,
                "retrieval_s": round(t1 - t0, 2),
                "llm_s": round(t2 - t1, 2),
                "found": len(sources),
                "below_min_score": below,
                "prompt_chars": sum(len(m["content"]) for m in messages),
                "usage": getattr(self.llm, "last_usage", {}),
                "messages": messages,
            },
        )


def _fusion_setting(value: str):
    value = value.strip().lower()
    if value in ("score",):
        return "score"
    if value in ("rrf", "1", "true", "yes"):
        return "rrf"
    return False


def build_pipeline() -> RAGPipeline:
    """Create the default pipeline: Qwen3 embeddings + Qdrant + local Ollama LLM.
    Optional .env overrides: QDRANT_URL, QDRANT_COLLECTION, RAG_TOP_K, RAG_MIN_SCORE,
    RAG_RETRIEVAL_MODE (dense | rewrite | rewrite_fusion), RAG_RERANK (true | false), RAG_RERANK_DEPTH,
    RAG_RERANK_FUSION (false | rrf | score)."""
    from core.embeddings import QwenEmbedder
    from core.llm import OllamaLLM          # also loads .env
    from core.query_rewriter import QueryRewriter, make_rewrite_llm
    from core.vector_store import QdrantStore

    llm = OllamaLLM()
    mode = os.getenv("RAG_RETRIEVAL_MODE", "dense")
    reranker = None
    if os.getenv("RAG_RERANK", "false").lower() in ("1", "true", "yes"):
        from core.reranker import CrossEncoderReranker
        reranker = CrossEncoderReranker()

    embedder = QwenEmbedder()
    store = QdrantStore(
        url=os.getenv("QDRANT_URL", "http://localhost:6333"),
        collection=os.getenv("QDRANT_COLLECTION", "cf_chunks"),
        vector_name="dense",
        dim=embedder.dim,
    )
    retriever = Retriever(
        embedder, store,
        top_k=int(os.getenv("RAG_TOP_K", "3")),
        min_score=float(os.getenv("RAG_MIN_SCORE", "0.25")),
        rewriter=QueryRewriter(make_rewrite_llm()) if mode != "dense" else None,
        mode=mode,
        reranker=reranker,
        rerank_depth=int(os.getenv("RAG_RERANK_DEPTH", "30")),
        rerank_fusion=_fusion_setting(os.getenv("RAG_RERANK_FUSION", "false")),
    )
    return RAGPipeline(retriever, llm)