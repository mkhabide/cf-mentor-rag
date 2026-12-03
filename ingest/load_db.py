"""Step 5b: embed all chunks and upload them to Qdrant.

Input : data/processed/chunks.jsonl  (created by ingest.chunker; built automatically if missing)
Output: Qdrant collection `cf_chunks` + data/processed/load_report.json

Run from the project root (Qdrant must be running: docker compose up -d):
    python -m ingest.load_db                  # create collection if needed, upload everything
    python -m ingest.load_db --recreate       # delete the collection and load from scratch
    python -m ingest.load_db --rechunk        # rebuild chunks.jsonl first

Re-running is safe: point ids come from chunk_id, so existing points are overwritten,
and the embeddings cache skips texts that were already embedded.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from collections import Counter
from pathlib import Path

from core.embeddings import QwenEmbedder
from core.vector_store import QdrantStore
from ingest import chunker

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

SAMPLE_QUERIES = [
    "shortest path between two cities in a weighted graph",
    "count subarrays whose sum is at most k",
    "check if a string can be rearranged into a palindrome",
]


def load_chunks(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main() -> None:
    ap = argparse.ArgumentParser(description="Embed chunks and load them into Qdrant")
    ap.add_argument("--problems", default="data/processed/problems.jsonl")
    ap.add_argument("--chunks", default="data/processed/chunks.jsonl")
    ap.add_argument("--qdrant-url", default="http://localhost:6333")
    ap.add_argument("--collection", default="cf_chunks")
    ap.add_argument("--model", default="Qwen/Qwen3-Embedding-0.6B")
    ap.add_argument("--batch-size", type=int, default=64, help="chunks per embed + upsert step")
    ap.add_argument("--recreate", action="store_true", help="drop the collection before loading")
    ap.add_argument("--rechunk", action="store_true", help="rebuild chunks.jsonl from problems.jsonl")
    ap.add_argument("--report", default="data/processed/load_report.json")
    args = ap.parse_args()

    # 1. chunks
    if args.rechunk or not Path(args.chunks).exists():
        print("Building chunks ...")
        chunker.run(args.problems, args.chunks, max_tokens=400, overlap=50, include_note=False)
    chunks = load_chunks(args.chunks)
    print(f"Loaded {len(chunks)} chunks from {args.chunks}")

    # 2. embedder and collection
    embedder = QwenEmbedder(model_name=args.model)
    store = QdrantStore(url=args.qdrant_url, collection=args.collection, vector_name="dense", dim=embedder.dim)
    store.create_collection(recreate=args.recreate)
    print(f"Collection '{args.collection}' ready (vector size {embedder.dim}, cosine)")

    # 3. embed + upload in batches
    start = time.perf_counter()
    for i in range(0, len(chunks), args.batch_size):
        batch = chunks[i : i + args.batch_size]
        vectors = embedder.embed_documents([c["text"] for c in batch])
        store.upsert(batch, vectors)
        print(f"  uploaded {min(i + args.batch_size, len(chunks))}/{len(chunks)}")
    elapsed = time.perf_counter() - start

    # 4. check: counts + sample searches
    total = store.count()
    by_type = Counter(c["type"] for c in chunks)
    print(f"\nPoints in collection: {total} (expected {len(chunks)})")

    samples = []
    for q in SAMPLE_QUERIES:
        hits = store.search_statements(embedder.embed_query(q), k=3)
        found = [{"problem_id": h.payload["problem_id"], "title": h.payload["title"],
                  "tags": h.payload["tags"], "score": round(h.score, 3)} for h in hits]
        samples.append({"query": q, "top3": found})
        print(f"\nQuery: {q}")
        for f in found:
            print(f"  {f['score']:.3f}  {f['problem_id']:>7}  {f['title']}  {f['tags']}")

    # 5. report (commit it as evidence)
    report = {
        "collection": args.collection,
        "embedding_model": args.model,
        "vector_size": embedder.dim,
        "distance": "cosine",
        "chunks": len(chunks),
        "chunks_by_type": dict(by_type),
        "points_in_collection": total,
        "load_seconds": round(elapsed, 1),
        "sample_searches": samples,
    }
    Path(args.report).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nReport saved to {args.report}")


if __name__ == "__main__":
    main()