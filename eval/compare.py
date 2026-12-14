"""Compare two evaluation runs on the same questions and check the 30% goal.

The goal is reached when:
  1. Hit Rate@3 (main questions) grows by at least +30% relative to the base run, and
  2. the 95% paired-bootstrap interval of the gain is above zero (the gain is not luck).

Run from the project root (after run_eval for both runs):
    python3 -m eval.compare --base baseline --new <name>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from eval import metrics as M
from eval.report import fmt, pct, upsert_section

TARGET = 0.30


def load(name: str) -> dict:
    path = Path(f"eval/results/{name}.json")
    if not path.exists():
        raise SystemExit(f"{path} not found. Run: python3 -m eval.run_eval --name {name} ...")
    return json.loads(path.read_text(encoding="utf-8"))


def aligned(base: dict, new: dict, types) -> tuple[list, list]:
    b = {r["qid"]: r["rank"] for r in base["rows"] if r["type"] in types}
    n = {r["qid"]: r["rank"] for r in new["rows"] if r["type"] in types}
    common = sorted(set(b) & set(n))
    if len(common) != len(b):
        print(f"Warning: only {len(common)} of {len(b)} questions are in both runs")
    return [b[q] for q in common], [n[q] for q in common]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="baseline")
    ap.add_argument("--new", required=True)
    ap.add_argument("--bootstrap", type=int, default=1000)
    args = ap.parse_args()

    base, new = load(args.base), load(args.new)
    b_ranks, n_ranks = aligned(base, new, M.MAIN_TYPES)

    hit = M.paired_bootstrap([M.hit(r, 3) for r in b_ranks], [M.hit(r, 3) for r in n_ranks], args.bootstrap)
    mrr = M.paired_bootstrap([M.rr(r) for r in b_ranks], [M.rr(r) for r in n_ranks], args.bootstrap)

    ob, on = aligned(base, new, M.ORIGINAL_MAIN_TYPES)
    orig = M.paired_bootstrap([M.hit(r, 3) for r in ob], [M.hit(r, 3) for r in on], args.bootstrap)

    fixed = sum(1 for b, n in zip(b_ranks, n_ranks) if not M.hit(b, 3) and M.hit(n, 3))
    broken = sum(1 for b, n in zip(b_ranks, n_ranks) if M.hit(b, 3) and not M.hit(n, 3))

    reached = hit["rel_gain"] >= TARGET and hit["diff_ci"][0] > 0
    real = hit["diff_ci"][0] > 0

    # per type and guardrails
    type_rows = []
    for t in ["paraphrase", "vague", "typo", "technique", "exact"]:
        bt, nt = aligned(base, new, (t,))
        if bt:
            b3, n3 = M.hit_rate(bt, 3), M.hit_rate(nt, 3)
            rel = (n3 / b3 - 1) if b3 > 0 else float("inf")
            type_rows.append((t, len(bt), b3, n3, rel))
    lat_b, lat_n = base["metrics"]["latency"]["p95"], new["metrics"]["latency"]["p95"]

    worse = hit["diff_ci"][1] < 0
    if reached:
        verdict = "✅ **Goal reached**: gain ≥ +30% and larger than natural variation."
    elif real:
        verdict = "⚠️ **Real gain, but below +30%.**"
    elif worse:
        verdict = "❌ **Significantly worse than the base**: the whole 95% interval of the change is below zero."
    else:
        verdict = "❌ **No reliable change**: the 95% interval includes zero (could be luck)."

    lines = [
        f"### Comparison: `{args.new}` vs `{args.base}`", "",
        "| Main metric | Base | New | Change | Relative | 95% interval of change |",
        "|---|:---:|:---:|:---:|:---:|:---:|",
        f"| **Hit Rate@3** | {fmt(hit['base'])} | {fmt(hit['new'])} | {hit['diff']:+.2f} | "
        f"**{pct(hit['rel_gain'])}** | {hit['diff_ci'][0]:+.2f} … {hit['diff_ci'][1]:+.2f} |",
        f"| MRR@10 | {fmt(mrr['base'])} | {fmt(mrr['new'])} | {mrr['diff']:+.2f} | "
        f"{pct(mrr['rel_gain'])} | {mrr['diff_ci'][0]:+.2f} … {mrr['diff_ci'][1]:+.2f} |",
        f"| Hit Rate@3, original kick-off set | {fmt(orig['base'])} | {fmt(orig['new'])} | {orig['diff']:+.2f} | "
        f"{pct(orig['rel_gain'])} | {orig['diff_ci'][0]:+.2f} … {orig['diff_ci'][1]:+.2f} |", "",
        "Main metric = questions in the user's own language (paraphrase + vague + typo).", "",
        f"Relative gain of Hit Rate@3, 95% interval: {pct(hit['rel_gain_ci'][0])} … {pct(hit['rel_gain_ci'][1])}. "
        f"Share of bootstrap samples with no gain: {hit['p_not_better']:.3f}.", "",
        f"Questions moved into the top 3: **{fixed}** · moved out of the top 3: **{broken}** "
        f"(of {len(b_ranks)}).", "",
        verdict, "",
        "**By question type (Hit Rate@3)**", "",
        "| Type | n | Base | New | Relative |", "|---|:---:|:---:|:---:|:---:|",
        *[f"| {t} | {n} | {fmt(b)} | {fmt(w)} | {pct(r) if r != float('inf') else 'n/a'} |"
          for t, n, b, w, r in type_rows],
        "", f"**Search time p95:** {lat_b * 1000:.0f} ms → {lat_n * 1000:.0f} ms", "",
    ]
    md = "\n".join(lines)
    print(md)
    upsert_section(f"compare-{args.new}-vs-{args.base}", md, "## Part 4.")


if __name__ == "__main__":
    main()