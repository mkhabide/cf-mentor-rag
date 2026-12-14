"""Metric and statistics helpers (no model or database needed).

A "rank" is the place of the right problem in the results: 1, 2, 3, ... or None (not found).
"""

from __future__ import annotations

import random
from statistics import mean

# Main metric: questions written in the user's own language (decided after the full baseline, see report 2.4)
MAIN_TYPES = ("paraphrase", "vague", "typo")
# The original main set from the kick-off plan, still reported for transparency
ORIGINAL_MAIN_TYPES = ("paraphrase", "vague", "technique")
KS = (1, 3, 5, 10)


def hit(rank: int | None, k: int) -> float:
    return 1.0 if rank is not None and rank <= k else 0.0


def rr(rank: int | None, k: int = 10) -> float:
    """Reciprocal rank, 0 if not in the top k."""
    return 1.0 / rank if rank is not None and rank <= k else 0.0


def hit_rate(ranks: list, k: int) -> float:
    return mean(hit(r, k) for r in ranks) if ranks else 0.0


def mrr(ranks: list, k: int = 10) -> float:
    return mean(rr(r, k) for r in ranks) if ranks else 0.0


def summary(ranks: list) -> dict:
    out = {f"hit@{k}": hit_rate(ranks, k) for k in KS}
    out["mrr@10"] = mrr(ranks)
    out["n"] = len(ranks)
    return out


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    i = (len(s) - 1) * p / 100
    lo, hi = int(i), min(int(i) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def bootstrap_ci(values: list[float], n_boot: int = 1000, seed: int = 0) -> tuple[float, float]:
    """95% confidence interval of the mean: resample the questions with replacement."""
    if not values:
        return (0.0, 0.0)
    rng = random.Random(seed)
    n = len(values)
    means = [mean(values[rng.randrange(n)] for _ in range(n)) for _ in range(n_boot)]
    return percentile(means, 2.5), percentile(means, 97.5)


def paired_bootstrap(base: list[float], new: list[float], n_boot: int = 1000, seed: int = 0) -> dict:
    """Compare two systems on the SAME questions.

    Returns the difference (new - base), the relative gain (new / base - 1) and their 95% intervals.
    Each bootstrap sample re-picks the same question indices for both systems.
    """
    assert len(base) == len(new) and base, "need the same non-empty question list"
    rng = random.Random(seed)
    n = len(base)
    diffs, rels = [], []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        b = mean(base[i] for i in idx)
        w = mean(new[i] for i in idx)
        diffs.append(w - b)
        if b > 0:
            rels.append(w / b - 1)
    b0, w0 = mean(base), mean(new)
    return {
        "base": b0,
        "new": w0,
        "diff": w0 - b0,
        "diff_ci": (percentile(diffs, 2.5), percentile(diffs, 97.5)),
        "rel_gain": (w0 / b0 - 1) if b0 > 0 else float("inf"),
        "rel_gain_ci": (percentile(rels, 2.5), percentile(rels, 97.5)) if rels else (0.0, 0.0),
        "p_not_better": sum(d <= 0 for d in diffs) / n_boot,   # share of samples with no gain
    }


def split_half(values: list[float], seed: int = 0) -> tuple[float, float]:
    """Score on two random halves of the questions: shows how much the score depends on the sample."""
    idx = list(range(len(values)))
    random.Random(seed).shuffle(idx)
    h = len(idx) // 2
    return mean(values[i] for i in idx[:h]), mean(values[i] for i in idx[h:])