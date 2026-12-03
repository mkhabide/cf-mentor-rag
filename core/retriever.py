"""Retriever: user input -> query embedding -> vector search in Qdrant -> problems + editorials."""

from __future__ import annotations

from dataclasses import dataclass, field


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
    filtered_out: int = 0  # hits below min_score


class Retriever:
    def __init__(self, embedder, store, top_k: int = 3, min_score: float = 0.25):
        self.embedder = embedder
        self.store = store
        self.top_k = top_k
        self.min_score = min_score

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

        # 1. user input -> embedding (with the query instruction)
        q_vec = self.embedder.embed_query(query)

        # 2. vector search over statement chunks
        hits = self.store.search_statements(
            q_vec, k=k or self.top_k, rating_min=rating_min, rating_max=rating_max, tags=tags
        )
        good = [h for h in hits if h.score >= min_score]

        # 3. fetch the editorials of the found problems (parent-document step)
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
        return RetrievalResult(problems=problems, filtered_out=len(hits) - len(good))