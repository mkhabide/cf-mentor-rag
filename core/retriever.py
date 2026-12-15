"""Retriever: user input -> (optional query rewriting) -> embedding -> vector search in Qdrant
-> problems + their editorials.

Modes:
    dense            the original system: search with the user's text as it is
    rewrite          an LLM rewrites the text into a story-free task description, search with it
    rewrite_fusion   search with BOTH the original and the rewritten text, merge with RRF

Optional for every mode: a cross-encoder reranker re-orders the top candidates, or its result is
combined with the vector search: by order (rerank_fusion="rrf") or by score (rerank_fusion="score").
"""

from __future__ import annotations

from dataclasses import dataclass, field

from core.query_rewriter import rrf_fuse

MODES = ("dense", "rewrite", "rewrite_fusion")


def _zscores(values: list[float]) -> list[float]:
    """Standardize scores over the candidate list: (x - mean) / std."""
    n = len(values)
    mean = sum(values) / n
    std = (sum((v - mean) ** 2 for v in values) / n) ** 0.5 or 1.0
    return [(v - mean) / std for v in values]
FUSION_DEPTH = 20   # results taken from each list before fusion


@dataclass
class RetrievedProblem:
    problem_id: str
    title: str
    url: str
    rating: int | None
    tags: list[str]
    score: float          # cosine similarity between the query and the statement
    text: str             # statement chunk text
    editorial: str        # all editorial parts of the problem, joined

    def as_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class RetrievalResult:
    problems: list[RetrievedProblem] = field(default_factory=list)
    filtered_out: int = 0              # hits below min_score
    rewritten_query: str | None = None


class Retriever:
    def __init__(self, embedder, store, top_k: int = 3, min_score: float = 0.25,
                 rewriter=None, mode: str = "dense", reranker=None, rerank_depth: int = 30,
                 rerank_fusion: bool | str = False):
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        if mode != "dense" and rewriter is None:
            raise ValueError(f"mode '{mode}' needs a QueryRewriter")
        self.embedder = embedder
        self.store = store
        self.top_k = top_k
        self.min_score = min_score
        self.rewriter = rewriter
        self.mode = mode
        self.reranker = reranker          # optional cross-encoder: re-orders the top candidates
        self.rerank_depth = rerank_depth  # how many candidates the reranker reads
        # how to combine the vector search and the reranker:
        #   False   -> reranker order only (iteration 3)
        #   "rrf"   -> merge the two ORDERS with Reciprocal Rank Fusion (iteration 4); True = "rrf"
        #   "score" -> merge the two SCORES: standardize each over the candidates, equal weights (iteration 5)
        self.rerank_fusion = "rrf" if rerank_fusion is True else rerank_fusion

    def _search(self, text: str, k: int, **filters):
        return self.store.search_statements(self.embedder.embed_query(text), k=k, **filters)

    def search_hits(self, query: str, k: int, **filters):
        """Ranked statement hits (one per problem) and the rewritten query (if any).
        With a reranker: take `rerank_depth` candidates, re-order them with the cross-encoder
        (it reads the user's ORIGINAL question and each statement together), keep the top k."""
        if self.reranker is None:
            return self._candidates(query, k, **filters)
        hits, rewritten = self._candidates(query, max(k, self.rerank_depth), **filters)
        reranked = self.reranker.rerank(query, list(hits))
        if not self.rerank_fusion:
            return reranked[:k], rewritten
        # iteration 4: the vector search and the cross-encoder are good at different questions
        # (long stories vs. short descriptions), so their two orders are merged with RRF
        by_id = {h.payload["problem_id"]: h for h in hits}
        if self.rerank_fusion == "score":
            # keeps HOW confident each model is, not only the order (iteration 5)
            cos = _zscores([h.score for h in hits])
            ce = _zscores([h.payload["rerank_score"] for h in hits])
            combined = {h.payload["problem_id"]: 0.5 * a + 0.5 * b for h, a, b in zip(hits, cos, ce)}
            for h in hits:
                h.payload["fusion_score"] = combined[h.payload["problem_id"]]
            order = sorted(combined, key=combined.get, reverse=True)
        else:
            order = rrf_fuse([[h.payload["problem_id"] for h in hits],
                              [h.payload["problem_id"] for h in reranked]])
        return [by_id[pid] for pid in order[:k]], rewritten

    def _candidates(self, query: str, k: int, **filters):
        if self.mode == "dense":
            return self._search(query, k, **filters), None

        rewritten = self.rewriter.rewrite(query)
        if self.mode == "rewrite":
            return self._search(rewritten, k, **filters), rewritten

        # rewrite_fusion: original wording (keeps unique story words) + rewritten task
        depth = max(FUSION_DEPTH, k)
        lists = [self._search(query, depth, **filters), self._search(rewritten, depth, **filters)]
        best = {}
        for hits in lists:
            for h in hits:
                pid = h.payload["problem_id"]
                if pid not in best or h.score > best[pid].score:
                    best[pid] = h
        order = rrf_fuse([[h.payload["problem_id"] for h in hits] for hits in lists])
        return [best[pid] for pid in order[:k]], rewritten

    def retrieve(
        self,
        query: str,
        k: int | None = None,
        min_score: float | None = None,
        rating_min: int | None = None,
        rating_max: int | None = None,
        tags: list[str] | None = None,
    ) -> RetrievalResult:
        min_score = self.min_score if min_score is None else min_score
        hits, rewritten = self.search_hits(
            query, k or self.top_k, rating_min=rating_min, rating_max=rating_max, tags=tags
        )
        good = [h for h in hits if h.score >= min_score]

        # fetch the editorials of the found problems (parent-document step)
        editorials = self.store.get_editorials([h.payload["problem_id"] for h in good])

        problems = [
            RetrievedProblem(
                problem_id=h.payload["problem_id"],
                title=h.payload.get("title", ""),
                url=h.payload.get("url", ""),
                rating=h.payload.get("rating"),
                tags=h.payload.get("tags") or [],
                score=h.score,
                text=h.payload["text"],
                editorial="\n\n".join(c["text"] for c in editorials.get(h.payload["problem_id"], [])),
            )
            for h in good
        ]
        return RetrievalResult(problems=problems, filtered_out=len(hits) - len(good), rewritten_query=rewritten)