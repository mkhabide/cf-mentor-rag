"""How deep is the right problem? Hit Rate@k for large k (10, 20, 30, 50).

A reranker can only re-order the candidates it receives, so Hit Rate@k of the candidate list is
the UPPER LIMIT of what reranking k candidates can reach. Run this before building the reranker.

Run from the project root (Qdrant running; for rewrite_fusion the stored rewrites are reused):
    python3 -m eval.candidate_recall
"""

from __future__ import annotations

import json

from eval import metrics as M
from eval.strategies import build

DEPTHS = (3, 10, 20, 30, 50)


def main() -> None:
    questions = [json.loads(l) for l in open("eval/eval_set.jsonl", encoding="utf-8") if l.strip()]
    main_q = [q for q in questions if q["type"] in M.MAIN_TYPES]
    out = {}
    for name in ("baseline", "rewrite_fusion"):
        strategy = build(name)
        ranks = []
        for q in main_q:
            found = [pid for pid, _ in strategy.search(q["query"], k=max(DEPTHS))]
            ranks.append(found.index(q["problem_id"]) + 1 if q["problem_id"] in found else None)
        out[name] = {k: M.hit_rate(ranks, k) for k in DEPTHS}
        print(f"{name:<15} " + "  ".join(f"Hit@{k}={out[name][k]:.2f}" for k in DEPTHS))
    with open("eval/results/candidate_recall.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print("Saved eval/results/candidate_recall.json")


if __name__ == "__main__":
    main()