"""Measure a retrieval strategy on the fixed eval set and update the report.

For every question: search (top 10), find the place of the right problem, time the search.
Then compute the metrics overall and per condition, with 95% confidence intervals.

Run from the project root (Qdrant running; Ollama NOT needed):
    python3 -m eval.run_eval                         # baseline
    python3 -m eval.run_eval --strategy baseline --name baseline_run2   # stability check

Output:
    eval/results/<name>.json   all numbers + every question's result
    EVALUATION_REPORT.md       a results section (replaced on re-run)
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from eval import metrics as M
from eval.report import fmt, upsert_section
from eval.strategies import build

K_SEARCH = 10


def run(strategy, questions: list[dict]) -> list[dict]:
    strategy.search("warm-up question to load the model", k=K_SEARCH)  # not timed
    rows = []
    for i, q in enumerate(questions, 1):
        t0 = time.perf_counter()
        results = strategy.search(q["query"], k=K_SEARCH)
        latency = time.perf_counter() - t0 + strategy.last_extra_latency
        found = [pid for pid, _ in results]
        rank = found.index(q["problem_id"]) + 1 if q["problem_id"] in found else None
        rows.append({
            "qid": q["qid"], "type": q["type"], "problem_id": q["problem_id"],
            "rating_group": q["rating_group"], "rank": rank, "latency_s": round(latency, 4),
            "top3": results[:3], "rewritten": strategy.last_rewritten,
            "rewrite_status": strategy.last_status,
        })
        if i % 50 == 0:
            print(f"  {i}/{len(questions)}")
    return rows


def compute(rows: list[dict], n_boot: int) -> dict:
    main = [r for r in rows if r["type"] in M.MAIN_TYPES]
    main_ranks = [r["rank"] for r in main]
    hit3 = [M.hit(r, 3) for r in main_ranks]
    rr = [M.rr(r) for r in main_ranks]

    by_type = defaultdict(list)
    by_group = defaultdict(list)
    for r in rows:
        by_type[r["type"]].append(r["rank"])
    for r in main:
        by_group[r["rating_group"]].append(r["rank"])

    lat = [r["latency_s"] for r in rows]
    orig = [r["rank"] for r in rows if r["type"] in M.ORIGINAL_MAIN_TYPES]
    return {
        "original_main": M.summary(orig),
        "main": {
            **M.summary(main_ranks),
            "hit@3_ci": M.bootstrap_ci(hit3, n_boot),
            "mrr@10_ci": M.bootstrap_ci(rr, n_boot),
            "hit@3_split_half": M.split_half(hit3),
        },
        "by_type": {t: M.summary(v) for t, v in by_type.items()},
        "by_rating_group": {g: M.summary(v) for g, v in sorted(by_group.items())},
        "latency": {"p50": M.percentile(lat, 50), "p95": M.percentile(lat, 95), "mean": sum(lat) / len(lat)},
    }


def markdown(name: str, strategy: str, m: dict, rows: list[dict], n_questions: int) -> str:
    main = m["main"]
    lo, hi = main["hit@3_ci"]
    mlo, mhi = main["mrr@10_ci"]
    h1, h2 = main["hit@3_split_half"]
    types = ["paraphrase", "vague", "typo", "technique", "exact"]
    om = m["original_main"]

    lines = [
        f"### Results: `{name}`", "",
        f"Strategy `{strategy}` · {n_questions} questions · {datetime.now():%Y-%m-%d %H:%M}", "",
        "**Main metrics** (questions in the user's own language: paraphrase + vague + typo, "
        f"n = {main['n']})", "",
        "| Metric | Value | 95% interval |", "|---|:---:|:---:|",
        f"| **Hit Rate@3** | **{fmt(main['hit@3'])}** | {fmt(lo)} – {fmt(hi)} |",
        f"| **MRR@10** | **{fmt(main['mrr@10'])}** | {fmt(mlo)} – {fmt(mhi)} |", "",
        f"Natural variation: Hit Rate@3 on two random halves of the questions = {fmt(h1)} and {fmt(h2)}.  ",
        f"Original kick-off set (paraphrase + vague + technique, n = {om['n']}): "
        f"Hit Rate@3 = {fmt(om['hit@3'])}, MRR@10 = {fmt(om['mrr@10'])}.", "",
        "**By question type**", "",
        "| Type | n | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR@10 |", "|---|:---:|:---:|:---:|:---:|:---:|:---:|",
    ]
    for t in types:
        if t in m["by_type"]:
            s = m["by_type"][t]
            star = " (main)" if t in M.MAIN_TYPES else " (check)"
            lines.append(f"| {t}{star} | {s['n']} | {fmt(s['hit@1'])} | {fmt(s['hit@3'])} | "
                         f"{fmt(s['hit@5'])} | {fmt(s['hit@10'])} | {fmt(s['mrr@10'])} |")
    lines += [
        "", "**By problem difficulty** (main questions)", "",
        "| Rating | n | Hit@3 | MRR@10 |", "|---|:---:|:---:|:---:|",
    ]
    for g, s in m["by_rating_group"].items():
        lines.append(f"| {g} | {s['n']} | {fmt(s['hit@3'])} | {fmt(s['mrr@10'])} |")
    lat = m["latency"]
    lines += [
        "", f"**Search time:** median {lat['p50'] * 1000:.0f} ms · 95th percentile {lat['p95'] * 1000:.0f} ms", "",
    ]

    statuses = Counter(r.get("rewrite_status") for r in rows if r.get("rewrite_status"))
    if statuses:
        fb = sum(v for k, v in statuses.items() if k.startswith("fallback"))
        lines += [f"**Rewriter:** {sum(statuses.values())} questions rewritten · "
                  f"{fb} fell back to the original question · statuses: "
                  + ", ".join(f"{k} {v}" for k, v in statuses.most_common()), ""]

    rewrites = [r for r in rows if r.get("rewritten") and r["type"] in M.MAIN_TYPES]
    if rewrites:
        lines += ["**Examples of rewritten questions**", "",
                  "| Question | Rewritten for search | Place |", "|---|---|:---:|"]
        for r in rewrites[:5]:
            text = r["rewritten"].replace("|", "\\|")
            lines.append(f"| {r['qid']} | {text} | {r['rank'] or '>10'} |")
        lines.append("")

    misses = [r for r in rows if r["type"] in M.MAIN_TYPES and not M.hit(r["rank"], 3)]
    if misses:
        lines += [f"**Examples of misses** ({len(misses)} main questions missed the top 3; first 8 shown)", "",
                  "| Question | Right problem | Place | Found instead (top 3) |", "|---|---|:---:|---|"]
        for r in misses[:8]:
            found = ", ".join(pid for pid, _ in r["top3"])
            lines.append(f"| {r['qid']} | {r['problem_id']} | {r['rank'] or '>10'} | {found} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description="Evaluate a retrieval strategy")
    ap.add_argument("--strategy", default="baseline")
    ap.add_argument("--name", default=None, help="name of this run (default: strategy name)")
    ap.add_argument("--eval-set", default="eval/eval_set.jsonl")
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--no-report", action="store_true", help="do not update EVALUATION_REPORT.md")
    args = ap.parse_args()
    name = args.name or args.strategy

    questions = [json.loads(line) for line in open(args.eval_set, encoding="utf-8") if line.strip()]
    print(f"Loaded {len(questions)} questions")

    strategy = build(args.strategy)
    rows = run(strategy, questions)
    m = compute(rows, args.bootstrap)

    out = Path(f"eval/results/{name}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"name": name, "strategy": args.strategy, "created": datetime.now().isoformat(),
                               "metrics": m, "rows": rows}, indent=2, ensure_ascii=False), encoding="utf-8")

    main_m = m["main"]
    print(f"\nMain  Hit Rate@3 = {main_m['hit@3']:.3f}  (95%: {main_m['hit@3_ci'][0]:.3f} – {main_m['hit@3_ci'][1]:.3f})")
    print(f"Main  MRR@10     = {main_m['mrr@10']:.3f}  (95%: {main_m['mrr@10_ci'][0]:.3f} – {main_m['mrr@10_ci'][1]:.3f})")
    for t, s in m["by_type"].items():
        print(f"  {t:<10} n={s['n']:<3} Hit@3={s['hit@3']:.2f}  MRR={s['mrr@10']:.2f}")
    print(f"Search time: p50 {m['latency']['p50'] * 1000:.0f} ms, p95 {m['latency']['p95'] * 1000:.0f} ms")
    print(f"Saved {out}")

    if not args.no_report:
        before = "### 2.3" if name.startswith("baseline") else "## Part 4."
        upsert_section(f"results-{name}", markdown(name, args.strategy, m, rows, len(questions)), before)


if __name__ == "__main__":
    main()