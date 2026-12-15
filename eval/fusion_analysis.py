"""Offline analysis: how to combine the vector-search score and the cross-encoder score.

Uses eval/results/candidates_dump.jsonl (from eval.dump_candidates), so it needs no models and
runs in seconds. Compares:
  - rank fusion (RRF) with different weights and constants
  - score fusion: standardized (z-score) cosine + cross-encoder score, with different weights
  - candidate depth 10 / 20 / 30 for equal-weight score fusion

Because the test set was already used by earlier iterations, any weight chosen on it could be
over-fitted. So every family is also checked with 2-fold cross-validation, split BY PROBLEM
(all questions about one problem stay in the same half), repeated 20 times: the weight is chosen
on one half and measured on the other, unseen half.

Run from the project root:
    python3 -m eval.fusion_analysis
Output: printed tables + eval/results/fusion_analysis.json
"""

from __future__ import annotations

import json
import random
import statistics

MAIN = ("paraphrase", "vague", "typo")
WEIGHTS = [i / 10 for i in range(11)]


def load(path="eval/results/candidates_dump.jsonl"):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def rank_of(q, order):
    return order.index(q["problem_id"]) + 1 if q["problem_id"] in order else None


def hit3(qs, order_fn):
    return sum(1 for q in qs if (r := rank_of(q, order_fn(q))) is not None and r <= 3) / len(qs)


def dense_order(q):
    return [c["pid"] for c in q["candidates"]]


def ce_order(q):
    return [c["pid"] for c in sorted(q["candidates"], key=lambda c: -c["ce"])]


def rrf_order(q, w=0.5, k=60):
    s = {}
    for r, p in enumerate(dense_order(q), 1):
        s[p] = s.get(p, 0) + (1 - w) / (k + r)
    for r, p in enumerate(ce_order(q), 1):
        s[p] = s.get(p, 0) + w / (k + r)
    return sorted(s, key=lambda p: -s[p])


def _z(v):
    m, sd = statistics.mean(v), statistics.pstdev(v) or 1.0
    return [(x - m) / sd for x in v]


def _minmax(v):
    lo, hi = min(v), max(v)
    return [(x - lo) / ((hi - lo) or 1.0) for x in v]


def score_order(q, w=0.5, norm=_z, depth=None):
    c = q["candidates"][:depth] if depth else q["candidates"]
    a, b = norm([x["cos"] for x in c]), norm([x["ce"] for x in c])
    s = {x["pid"]: (1 - w) * u + w * v for x, u, v in zip(c, a, b)}
    return sorted(s, key=lambda p: -s[p])


FAMILIES = {
    "RRF, k=60": lambda w: (lambda q: rrf_order(q, w, 60)),
    "RRF, k=10": lambda w: (lambda q: rrf_order(q, w, 10)),
    "score fusion (z-score)": lambda w: (lambda q: score_order(q, w)),
}


def cross_validate(main, family, repeats=20):
    pids = sorted({q["problem_id"] for q in main})
    results = []
    for seed in range(repeats):
        ps = pids[:]
        random.Random(seed).shuffle(ps)
        half = set(ps[: len(ps) // 2])
        folds = [[q for q in main if q["problem_id"] in half], [q for q in main if q["problem_id"] not in half]]
        correct = 0.0
        for i in (0, 1):
            train, test = folds[i], folds[1 - i]
            best_w = max(WEIGHTS, key=lambda w: hit3(train, family(w)))
            correct += hit3(test, family(best_w)) * len(test)
        results.append(correct / len(main))
    return results


def main() -> None:
    data = load()
    main_q = [q for q in data if q["type"] in MAIN]
    out = {"n_main": len(main_q)}

    print(f"Main questions: {len(main_q)}")
    print(f"  vector search only : {hit3(main_q, dense_order):.3f}")
    print(f"  cross-encoder only : {hit3(main_q, ce_order):.3f}")
    print(f"  right problem in the 30 candidates: "
          f"{sum(q['problem_id'] in dense_order(q) for q in main_q) / len(main_q):.3f}")

    print("\nHit Rate@3 by weight of the cross-encoder (0 = vector only, 1 = cross-encoder only)")
    print("  " + " ".join(f"{w:>5}" for w in WEIGHTS))
    out["grid"] = {}
    for name, fam in FAMILIES.items():
        vals = [hit3(main_q, fam(w)) for w in WEIGHTS]
        out["grid"][name] = dict(zip(map(str, WEIGHTS), vals))
        print(f"  {' '.join(f'{v:5.3f}' for v in vals)}   {name}")

    print("\n2-fold cross-validation by problem, 20 repeats (weight chosen on one half, measured on the other)")
    out["cv"] = {}
    for name, fam in FAMILIES.items():
        r = cross_validate(main_q, fam)
        out["cv"][name] = {"mean": statistics.mean(r), "min": min(r), "max": max(r)}
        print(f"  {name:<24} mean {statistics.mean(r):.3f}  (min {min(r):.3f}, max {max(r):.3f})")

    print("\nEqual-weight score fusion")
    print(f"  z-score scaling      : {hit3(main_q, lambda q: score_order(q, 0.5)):.3f}")
    print(f"  min-max scaling      : {hit3(main_q, lambda q: score_order(q, 0.5, _minmax)):.3f}")
    out["depth"] = {}
    for depth in (10, 20, 30):
        v = hit3(main_q, lambda q, d=depth: score_order(q, 0.5, depth=d))
        out["depth"][depth] = v
        print(f"  depth {depth:>2} candidates  : {v:.3f}")

    print("\nBy question type (Hit Rate@3): vector only / RRF / equal-weight score fusion")
    out["by_type"] = {}
    for t in ("paraphrase", "vague", "typo", "technique", "exact"):
        qs = [q for q in data if q["type"] == t]
        row = (hit3(qs, dense_order), hit3(qs, lambda q: rrf_order(q)), hit3(qs, lambda q: score_order(q, 0.5)))
        out["by_type"][t] = row
        print(f"  {t:<10} {row[0]:.2f} / {row[1]:.2f} / {row[2]:.2f}")

    with open("eval/results/fusion_analysis.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print("\nSaved eval/results/fusion_analysis.json")


if __name__ == "__main__":
    main()