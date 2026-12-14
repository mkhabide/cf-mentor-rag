"""Quick check of the main metric: Hit Rate@3 (+ MRR@10) on hand-written test questions.

For each question we know the right problem. We search like the real system does
(question -> Qwen3 embedding -> Qdrant search over statements) and look at the place
of the right problem in the results.

Run from the project root (Qdrant must be running, Ollama is NOT needed):
    python3 -m eval.quick_check
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from qdrant_client import models

from core.embeddings import QwenEmbedder
from core.vector_store import QdrantStore

K_SENT_TO_AI = 3      # the system sends 3 problems to the AI
K_SEARCH = 10         # we look deeper to see the place of the right problem
MIN_SCORE = 0.25      # the app's similarity threshold (problems below it are not used)

# Each problem from the knowledge base gets 3 questions written in different words.
#   paraphrase - same task, new story
#   vague      - "I remember a problem about..."
#   technique  - only the task, no story
TESTS = [
    ("1063A", "paraphrase", "A librarian may reorder the letters on a shelf label. She wants the label to contain "
                            "as many substrings that read the same in both directions as possible. Print any best order."),
    ("1063A", "vague",      "I remember a problem where you shuffle a string to get the maximum count of palindromic pieces."),
    ("1063A", "technique",  "Given a string, permute its characters to maximize the number of palindromic substrings."),

    ("1593C", "paraphrase", "Dogs stand on a line and a kennel is at position n. A wolf starts at 0. Every second one dog "
                            "steps one unit toward the kennel, then the wolf steps one unit and catches dogs at its spot. "
                            "How many dogs can reach the kennel at most?"),
    ("1593C", "vague",      "Something about a cat chasing mice that run to a hole, and you choose which mouse moves each second."),
    ("1593C", "technique",  "Points on a line move to a target one at a time while a chaser advances each step; "
                            "maximize how many points reach the target. Greedy by distance to the target."),

    ("776C",  "paraphrase", "A chemist mixes consecutive bottles from a row. Each bottle has a value. Count how many "
                            "consecutive groups have a total that is an exact power of a given number k."),
    ("776C",  "vague",      "A problem where you count segments whose sum is a power of k, and k can be negative."),
    ("776C",  "technique",  "Count subarrays with sum equal to k^p for some p >= 0, using prefix sums and a hash map."),

    ("1692G", "paraphrase", "A sequence of numbers is shown. For a window of length k+1 starting at i, multiply the j-th "
                            "element by 2^j. Count the windows that become strictly increasing."),
    ("1692G", "vague",      "Count positions where a window, after multiplying by increasing powers of two, is sorted."),
    ("1692G", "technique",  "Count windows of length k+1 where every adjacent pair satisfies a[j] < 2*a[j+1]; "
                            "sliding window or two pointers."),

    ("1319D", "paraphrase", "A courier drives a fixed route in a one-way road network. His GPS always suggests some "
                            "shortest way to the destination and rebuilds it when he leaves it. Find the minimum and "
                            "maximum possible number of rebuilds."),
    ("1319D", "vague",      "The navigator rebuilds the route whenever the driver leaves the shortest path; count the rebuilds."),
    ("1319D", "technique",  "Directed graph, BFS distances to the target on the reversed graph, then for a given path "
                            "count edges that are not on any shortest path."),

    ("839C",  "paraphrase", "A traveller walks in a kingdom whose roads form a tree. From city 1 she always goes to a "
                            "random city she has not visited yet and stops when none is left. Find the expected distance."),
    ("839C",  "vague",      "Expected length of a random walk on a tree that never returns to visited cities."),
    ("839C",  "technique",  "Tree DFS from the root computing expected depth of the leaf reached when each child is "
                            "chosen with equal probability."),

    ("1081D", "paraphrase", "Some towns are special. The cost of a route is its heaviest road, and the distance between "
                            "two towns is the cheapest such cost. For every special town print the largest distance "
                            "to another special town."),
    ("1081D", "vague",      "Distance is the maximum edge on the path and you need the farthest special vertex for each special vertex."),
    ("1081D", "technique",  "Minimax path in a weighted graph: build a minimum spanning tree with DSU and find the "
                            "largest edge needed to connect all special vertices."),

    ("1326D2", "paraphrase", "From a word you may keep a beginning part and an ending part and glue them. Find the "
                             "longest glued word that reads the same backwards. The word can have a million letters."),
    ("1326D2", "vague",      "Longest palindrome made of a prefix plus a suffix of a string, hard version with large n."),
    ("1326D2", "technique",  "Strip the longest matching prefix/suffix, then find the longest palindromic prefix or "
                             "suffix of the middle using prefix-function or hashing."),

    ("835D",  "paraphrase", "A word has level k if it reads the same backwards and both of its halves have level k-1. "
                            "For a given word, count for each k how many of its substrings have level at least k."),
    ("835D",  "vague",      "Counting k-palindromes: palindromes whose halves are also palindromes, recursively."),
    ("835D",  "technique",  "O(n^2) DP over substrings: is_palindrome[l][r] and level[l][r] = level of the left half + 1."),
]


def in_collection(store: QdrantStore, problem_id: str) -> bool:
    flt = models.Filter(must=[
        models.FieldCondition(key="problem_id", match=models.MatchValue(value=problem_id)),
        models.FieldCondition(key="type", match=models.MatchValue(value="statement")),
    ])
    return store.client.count(store.collection, count_filter=flt, exact=True).count > 0


def main() -> None:
    embedder = QwenEmbedder()
    store = QdrantStore(url="http://localhost:6333", collection="cf_chunks",
                        vector_name="dense", dim=embedder.dim)

    rows = []
    for target, qtype, question in TESTS:
        if not in_collection(store, target):
            print(f"skip {target}: not in the knowledge base")
            continue
        hits = store.search_statements(embedder.embed_query(question), k=K_SEARCH)
        found = [h.payload["problem_id"] for h in hits]
        rank = found.index(target) + 1 if target in found else None
        score = hits[rank - 1].score if rank else None
        rows.append({
            "target": target, "type": qtype, "question": question, "rank": rank,
            "score": round(score, 3) if score is not None else None,
            "hit@3": rank is not None and rank <= K_SENT_TO_AI,
            "top3": [(h.payload["problem_id"], h.payload["title"], round(h.score, 3)) for h in hits[:3]],
        })

    # ---- per-question table
    print(f"\n{'target':>7}  {'type':<10} {'place':>5}  {'score':>5}  hit@3   top-3 found")
    print("-" * 100)
    for r in rows:
        place = str(r["rank"]) if r["rank"] else ">10"
        score = f"{r['score']:.3f}" if r["score"] is not None else "  -  "
        top3 = ", ".join(pid for pid, _, _ in r["top3"])
        print(f"{r['target']:>7}  {r['type']:<10} {place:>5}  {score}  {'✅' if r['hit@3'] else '❌'}     {top3}")

    # ---- metrics
    def hit_rate(rs, k=3):
        return sum(1 for r in rs if r["rank"] and r["rank"] <= k) / len(rs)

    def mrr(rs):
        return sum(1 / r["rank"] for r in rs if r["rank"]) / len(rs)

    by_type = defaultdict(list)
    for r in rows:
        by_type[r["type"]].append(r)

    print("\nResults")
    print(f"  {'type':<10} {'questions':>9} {'Hit@1':>6} {'Hit@3':>6} {'Hit@10':>7} {'MRR@10':>7}")
    for t, rs in list(by_type.items()) + [("ALL", rows)]:
        print(f"  {t:<10} {len(rs):>9} {hit_rate(rs, 1):>6.2f} {hit_rate(rs, 3):>6.2f} "
              f"{hit_rate(rs, 10):>7.2f} {mrr(rs):>7.2f}")

    hits3 = sum(r["hit@3"] for r in rows)
    print(f"\nMain metric  Hit Rate@3 = {hits3} / {len(rows)} = {hits3 / len(rows):.2f}")

    low = [r for r in rows if r["hit@3"] and r["score"] < MIN_SCORE]
    if low:
        print(f"Note: {len(low)} hits have similarity below {MIN_SCORE} and would be dropped by the app.")

    # ---- misses: what was found instead
    misses = [r for r in rows if not r["hit@3"]]
    if misses:
        print("\nMisses (the right problem was not in the top 3):")
        for r in misses:
            print(f"\n  [{r['type']}] target {r['target']}, place {r['rank'] or '>10'}")
            print(f"  Q: {r['question'][:110]}{'...' if len(r['question']) > 110 else ''}")
            for pid, title, sc in r["top3"]:
                print(f"     found {pid:>7}  {sc:.3f}  {title}")

    out = Path("eval/results/quick_check_baseline.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved details to {out}")


if __name__ == "__main__":
    main()