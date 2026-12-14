"""Build the fixed evaluation set (run once).

For 60 problems from the knowledge base it creates 5 questions each:
    paraphrase  same task, new story          (written by an LLM)
    vague       "I remember a problem about..." (written by an LLM)
    technique   only the task, no story        (written by an LLM)
    exact       the full original statement, as a user would paste it (code)
    typo        the paraphrase with ~5% typing mistakes  (code)

The right answer of every question is its source problem.

The LLM that writes the questions (default llama3.2:3b) is deliberately DIFFERENT from the
model that may later annotate the data (qwen3:4b), so the questions do not copy its wording.
The LLM sees only the statement (not the editorial), like a real user.

Run from the project root (Ollama running, model pulled: `ollama pull llama3.2:3b`):
    python3 -m eval.build_eval_set
The script can be stopped and started again: finished questions are kept.

Output:
    eval/eval_set.jsonl      the questions
    eval/eval_set_review.md  a random 20% sample for manual review
"""

from __future__ import annotations

import argparse
import json
import random
import re
import zlib
from collections import Counter, defaultdict
from pathlib import Path

from ollama import Client

# problems used in the pilot study (eval/quick_check.py) are left out, so the eval set is independent
PILOT_PROBLEMS = {"1063A", "1593C", "776C", "1692G", "1319D", "839C", "1081D", "1326D2", "835D"}

PROMPTS = {
    "paraphrase": (
        "Rewrite the programming problem below as a NEW short problem statement (3-5 sentences) with a "
        "completely different story, setting and names, but exactly the same task. Do not reuse the "
        "original characters, objects or the title. Do not explain the solution. "
        "Output only the new statement."
    ),
    "vague": (
        "You solved the programming problem below months ago and now remember it only vaguely. "
        "Write one or two sentences describing what it was about, the way you would type it into a "
        "search box to find it again. No numbers, no constraints, no title, no solution. "
        "Output only that description."
    ),
    "technique": (
        "Describe the core computational task of the programming problem below in one or two sentences, "
        "WITHOUT the story: no characters, places or objects from the story, only the abstract input and "
        "what must be computed (for example: 'Given an array of integers, count the pairs ...'). "
        "Do not explain how to solve it. Output only the description."
    ),
}
LENGTH_LIMITS = {"paraphrase": (15, 160), "vague": (6, 60), "technique": (8, 70)}  # words
LLM_TYPES = ("paraphrase", "vague", "technique")


# ------------------------------------------------------------------ sampling

def sample_problems(problems: list[dict], n: int, seed: int) -> list[dict]:
    """n problems, equal per rating group, spread over tags (round-robin by main tag)."""
    rng = random.Random(seed)
    groups = defaultdict(list)
    for p in problems:
        if p["problem_id"] not in PILOT_PROBLEMS:
            groups[p["rating_group"]].append(p)

    per_group = n // len(groups)
    chosen = []
    for g in sorted(groups):
        by_tag = defaultdict(list)
        for p in groups[g]:
            main_tag = (p.get("target_tags") or p.get("tags") or ["other"])[0]
            by_tag[main_tag].append(p)
        for lst in by_tag.values():
            rng.shuffle(lst)
        tags = sorted(by_tag)
        rng.shuffle(tags)
        picked = []
        while len(picked) < per_group and any(by_tag.values()):
            for t in tags:
                if by_tag[t] and len(picked) < per_group:
                    picked.append(by_tag[t].pop())
        chosen.extend(picked)
    return chosen


# ------------------------------------------------------------------ question makers

def statement_for_llm(p: dict) -> str:
    text = f"{p['description']}\n\nInput: {p.get('input_format', '')}\n\nOutput: {p.get('output_format', '')}"
    return text[:2500]


def make_exact(p: dict) -> str:
    """The full statement, as a user would paste it (without the title)."""
    parts = [p["description"].strip()]
    if p.get("input_format"):
        parts.append(f"Input: {p['input_format'].strip()}")
    if p.get("output_format"):
        parts.append(f"Output: {p['output_format'].strip()}")
    return "\n\n".join(parts)


def make_typo(text: str, seed: int, rate: float = 0.05) -> str:
    """Swap, drop or double ~5% of the letters."""
    rng = random.Random(seed)
    chars = list(text)
    i, out = 0, []
    while i < len(chars):
        c = chars[i]
        if c.isalpha() and rng.random() < rate:
            op = rng.choice(["swap", "drop", "double"])
            if op == "swap" and i + 1 < len(chars) and chars[i + 1].isalpha():
                out += [chars[i + 1], c]
                i += 2
                continue
            if op == "drop":
                i += 1
                continue
            out += [c, c]
        else:
            out.append(c)
        i += 1
    return "".join(out)


def clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    text = re.sub(r"^(here is|here's|sure|new statement|description)[^:\n]*:\s*", "", text, flags=re.IGNORECASE)
    text = text.strip().strip('"').strip("“”").strip()
    return " ".join(text.split())


def check(qtype: str, text: str, title: str) -> str | None:
    """Return a reason if the question is not acceptable, else None."""
    words = len(text.split())
    lo, hi = LENGTH_LIMITS[qtype]
    if words < lo:
        return f"too short ({words} words)"
    if words > hi:
        return f"too long ({words} words)"
    if len(title) >= 6 and title.lower() in text.lower():
        return "copies the title"
    return None


def ask_llm(client: Client, model: str, qtype: str, p: dict, seed: int) -> str:
    resp = client.chat(
        model=model,
        messages=[
            {"role": "system", "content": PROMPTS[qtype]},
            {"role": "user", "content": f"PROBLEM:\n{statement_for_llm(p)}"},
        ],
        options={"temperature": 0.7, "num_predict": 300, "seed": seed},
    )
    return clean(resp["message"]["content"])


# ------------------------------------------------------------------ main

def write_review(items: list[dict], path: Path, seed: int) -> None:
    rng = random.Random(seed)
    sample = rng.sample(items, max(1, len(items) // 5))
    lines = [
        "# Eval set: manual review sample (20%)", "",
        "Mark each question: ✅ OK (same task, realistic) / ⚠️ weak / ❌ wrong.", "",
        "| qid | type | problem | question | review |", "|---|---|---|---|---|",
    ]
    for q in sorted(sample, key=lambda x: x["qid"]):
        text = q["query"].replace("|", "\\|")
        lines.append(f"| {q['qid']} | {q['type']} | {q['problem_id']} {q['title']} | {text} | |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build the evaluation question set")
    ap.add_argument("--problems", default="data/processed/problems.jsonl")
    ap.add_argument("--out", default="eval/eval_set.jsonl")
    ap.add_argument("--n-problems", type=int, default=60)
    ap.add_argument("--model", default="llama3.2:3b", help="question writer (not the annotation model!)")
    ap.add_argument("--host", default="http://localhost:11434")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--refresh-exact", action="store_true",
                    help="only rebuild the 'exact' questions in an existing eval set (no LLM needed)")
    args = ap.parse_args()

    if args.refresh_exact:
        problems = {json.loads(l)["problem_id"]: json.loads(l)
                    for l in open(args.problems, encoding="utf-8") if l.strip()}
        path = Path(args.out)
        items = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
        n = 0
        for q in items:
            if q["type"] == "exact":
                q["query"] = make_exact(problems[q["problem_id"]])
                q["generator"] = "code (full statement)"
                n += 1
        path.write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in items), encoding="utf-8")
        print(f"Rebuilt {n} 'exact' questions as full statements in {path}")
        return

    problems = [json.loads(line) for line in open(args.problems, encoding="utf-8") if line.strip()]
    chosen = sample_problems(problems, args.n_problems, args.seed)
    print(f"Sampled {len(chosen)} problems: {dict(Counter(p['rating_group'] for p in chosen))}")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {}
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                q = json.loads(line)
                done[(q["problem_id"], q["type"])] = q
        print(f"Resuming: {len(done)} questions already exist")

    client = Client(host=args.host, timeout=300)
    failed_checks = 0

    with open(out, "a", encoding="utf-8") as f:
        for n, p in enumerate(chosen, 1):
            pid = p["problem_id"]
            base = {"problem_id": pid, "title": p["title"], "rating": p["rating"],
                    "rating_group": p["rating_group"], "tags": p["tags"]}

            def save(qtype: str, query: str, generator: str, note: str | None = None) -> None:
                q = {"qid": f"{pid}-{qtype}", "type": qtype, "query": query,
                     "generator": generator, "check": note or "ok", **base}
                done[(pid, qtype)] = q
                f.write(json.dumps(q, ensure_ascii=False) + "\n")
                f.flush()

            if (pid, "exact") not in done:
                save("exact", make_exact(p), "code")

            for qtype in LLM_TYPES:
                if (pid, qtype) in done:
                    continue
                reason, text = None, ""
                for attempt in range(3):
                    seed = zlib.crc32(f"{pid}-{qtype}-{attempt}".encode())
                    text = ask_llm(client, args.model, qtype, p, seed)
                    reason = check(qtype, text, p["title"])
                    if reason is None:
                        break
                if reason:
                    failed_checks += 1
                save(qtype, text, args.model, reason)

            if (pid, "typo") not in done:
                save("typo", make_typo(done[(pid, "paraphrase")]["query"], zlib.crc32(pid.encode())), "code")

            print(f"[{n}/{len(chosen)}] {pid} done")

    items = [done[(p["problem_id"], t)] for p in chosen
             for t in ("paraphrase", "vague", "technique", "exact", "typo") if (p["problem_id"], t) in done]
    out.write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in items), encoding="utf-8")
    write_review(items, out.with_name("eval_set_review.md"), args.seed)

    print(f"\nSaved {len(items)} questions to {out}")
    print("Per type:", dict(Counter(q["type"] for q in items)))
    print(f"Questions that failed automatic checks after 3 tries: {failed_checks} (see 'check' field)")
    print(f"Manual review sample: {out.with_name('eval_set_review.md')}")


if __name__ == "__main__":
    main()