"""Demo / smoke test for the embeddings client.

Run from the project root:
    python -m scripts.embed_demo

Checks:
  1. vector size equals the model dimension
  2. N texts -> N vectors
  3. similar problems are closer than unrelated ones
"""

import logging

from core.embeddings import QwenEmbedder, cosine

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

DOCS = {
    "dijkstra": "Given a weighted graph of cities and roads, find the minimum travel "
                "distance from city 1 to every other city.",
    "bfs_grid": "A robot moves on a grid with walls. Find the minimum number of moves "
                "to reach the exit cell.",
    "palindromes": "Count the number of palindromic substrings of a given string.",
    "prefix_sums": "Given an array and many queries l, r, output the sum of elements "
                   "on each segment.",
}
QUERY = "shortest path between two vertices in a graph with edge lengths"


def main() -> None:
    emb = QwenEmbedder()

    doc_vecs = emb.embed_documents(list(DOCS.values()))
    q_vec = emb.embed_query(QUERY)

    assert len(doc_vecs) == len(DOCS), "one vector per text expected"
    assert all(len(v) == emb.dim for v in doc_vecs + [q_vec]), "wrong vector size"
    print(f"\nModel: {emb.model_name} | dimension: {emb.dim}")
    print(f"Query: {QUERY!r}\n")

    scores = sorted(
        ((cosine(q_vec, v), name) for name, v in zip(DOCS, doc_vecs)), reverse=True
    )
    for score, name in scores:
        print(f"  {score:.3f}  {name}")

    assert scores[0][1] == "dijkstra", "expected the shortest-path problem to rank first"
    print("\nOK: the most similar document is the shortest-path problem.")


if __name__ == "__main__":
    main()
