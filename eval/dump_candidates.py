"""Export the 30 candidates of every test question with both scores, for offline analysis.

For each question: the vector-search top 30 (problem_id, cosine similarity, in order) and the
cross-encoder score of each candidate. Cross-encoder scores come from the cache created by the
rerank_fusion run, so this takes only a few minutes.

Run from the project root (Qdrant running):
    python3 -m eval.dump_candidates
Output: eval/results/candidates_dump.jsonl
"""

from __future__ import annotations

import json
from pathlib import Path

from core.embeddings import QwenEmbedder
from core.reranker import CrossEncoderReranker
from core.vector_store import QdrantStore

DEPTH = 30


def main() -> None:
    questions = [json.loads(l) for l in open("eval/eval_set.jsonl", encoding="utf-8") if l.strip()]
    embedder = QwenEmbedder()
    store = QdrantStore(url="http://localhost:6333", collection="cf_chunks", vector_name="dense", dim=embedder.dim)
    reranker = CrossEncoderReranker()

    out = Path("eval/results/candidates_dump.jsonl")
    computed = 0
    with open(out, "w", encoding="utf-8") as f:
        for i, q in enumerate(questions, 1):
            hits = store.search_statements(embedder.embed_query(q["query"]), k=DEPTH)
            ce = reranker.scores(q["query"], hits)
            computed += not reranker.last_from_cache
            f.write(json.dumps({
                "qid": q["qid"], "type": q["type"], "problem_id": q["problem_id"],
                "words": len(q["query"].split()),
                "candidates": [{"pid": h.payload["problem_id"], "cos": round(h.score, 5),
                                "ce": round(ce[h.payload["problem_id"]], 5)} for h in hits],
            }) + "\n")
            if i % 50 == 0:
                print(f"  {i}/{len(questions)}")
    print(f"Saved {out} ({computed} questions needed new cross-encoder scores, the rest came from the cache)")


if __name__ == "__main__":
    main()