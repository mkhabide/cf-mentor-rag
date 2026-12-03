""" https://huggingface.co/datasets/open-r1/codeforces """

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

DATASET = "open-r1/codeforces"

# Techniques we want to cover evenly (Codeforces tag names).
TARGET_TAGS = [
    "greedy", "math", "implementation", "dp", "constructive algorithms", "sortings",
    "binary search", "brute force", "graphs", "strings", "number theory",
    "two pointers", "data structures",
]
# Rating groups: (name, min, max) inclusive.
RATING_GROUPS = [("800-1100", 800, 1100), ("1200-1500", 1200, 1500), ("1600-2000", 1600, 2000)]
MIN_EDITORIAL_CHARS = 200

FIELDS = [
    "id", "aliases", "contest_id", "index", "contest_name", "contest_start_year",
    "time_limit", "memory_limit", "title", "description", "input_format",
    "output_format", "interaction_format", "note", "examples", "editorial",
    "rating", "tags",
]


# --------------------------------------------------------------------------- loading

def load_rows(input_path: str | None) -> list[dict]:
    if input_path:
        with open(input_path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    from datasets import load_dataset  # pip install datasets

    ds = load_dataset(DATASET, split="train")  # 'test' split is left out on purpose
    keep = [c for c in FIELDS if c in ds.column_names]
    return ds.select_columns(keep).to_list()


# --------------------------------------------------------------------------- cleaning

_LATEX = [
    (r"\$\$\$|\$\$|\$", ""),                       # math delimiters ($$$x$$$ on Codeforces)
    (r"\\(?:le|leq|leqslant)\b", "<="), (r"\\(?:ge|geq|geqslant)\b", ">="),
    (r"\\(?:ne|neq)\b", "!="), (r"\\lt\b", "<"), (r"\\gt\b", ">"),
    (r"\\(?:cdot|times)\b", "*"), (r"\\(?:ldots|dots|cdots)\b", "..."),
    (r"\\(?:texttt|textbf|textit|text|mathrm|mathbf|mathit|operatorname)\{([^{}]*)\}", r"\1"),
    (r"\\([{}%_&#])", r"\1"),                      # escaped symbols
    (r"\\(?:left|right|,|;|!|quad|qquad)", " "),
]


def clean_text(text: str | None) -> str:
    """Make statement text readable for embeddings: strip LaTeX markers, keep content."""
    if not text:
        return ""
    for pattern, repl in _LATEX:
        text = re.sub(pattern, repl, text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def to_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def rating_group(rating: int) -> str | None:
    for name, lo, hi in RATING_GROUPS:
        if lo <= rating <= hi:
            return name
    return None


# --------------------------------------------------------------------------- filtering

def filter_and_dedupe(rows: list[dict]) -> tuple[list[dict], Counter]:
    """Keep problems that fit the knowledge base. Returns kept rows and drop reasons."""
    dropped: Counter = Counter()
    seen: set[str] = set()
    kept = []
    # Sort for a stable result: newest contests first, so Div.1/Div.2 copies resolve the same way.
    rows = sorted(rows, key=lambda r: (str(r.get("contest_id")), str(r.get("index"))), reverse=True)

    for r in rows:
        rating = to_int(r.get("rating"))
        tags = r.get("tags") or []
        editorial = (r.get("editorial") or "").strip()

        if rating is None or rating_group(rating) is None:
            dropped["rating missing or outside 800-2000"] += 1
            continue
        if len(editorial) < MIN_EDITORIAL_CHARS:
            dropped["no editorial / too short"] += 1
            continue
        if (r.get("interaction_format") or "").strip() or "interactive" in tags:
            dropped["interactive"] += 1
            continue
        if not (r.get("description") or "").strip():
            dropped["empty statement"] += 1
            continue

        ids = {str(r.get("id"))} | {str(a) for a in (r.get("aliases") or [])}
        if ids & seen:
            dropped["duplicate (alias of a kept problem)"] += 1
            continue
        seen |= ids

        r["rating"] = rating
        kept.append(r)
    return kept, dropped


def balanced_sample(rows: list[dict], target: int, seed: int) -> list[dict]:
    """Pick about `target` problems spread evenly over rating groups x target tags.

    For every (rating group, tag) cell we take up to `per_cell` problems that have the tag.
    A problem has several tags, so it is counted in its first unfilled cell only.
    Leftover places are filled randomly from the remaining problems.
    """
    rng = random.Random(seed)
    rows = rows[:]
    rng.shuffle(rows)

    per_cell = max(1, target // (len(RATING_GROUPS) * len(TARGET_TAGS)))
    chosen: dict[str, dict] = {}

    for group, _, _ in RATING_GROUPS:
        in_group = [r for r in rows if rating_group(r["rating"]) == group]
        for tag in TARGET_TAGS:
            picked = 0
            for r in in_group:
                if picked >= per_cell:
                    break
                if r["id"] not in chosen and tag in (r.get("tags") or []):
                    chosen[r["id"]] = r
                    picked += 1

    rest = [r for r in rows if r["id"] not in chosen]
    for r in rest[: max(0, target - len(chosen))]:
        chosen[r["id"]] = r

    return list(chosen.values())[:target]


# --------------------------------------------------------------------------- annotation

def annotate(r: dict) -> dict:
    contest_id, index = str(r.get("contest_id")), str(r.get("index"))
    tags = sorted(r.get("tags") or [])
    return {
        "problem_id": f"{contest_id}{index}",           # e.g. "1520D"
        "source_id": str(r.get("id")),                  # id in open-r1/codeforces
        "aliases": [str(a) for a in (r.get("aliases") or [])],
        "contest_id": contest_id,
        "index": index,
        "title": (r.get("title") or "").strip(),
        "url": f"https://codeforces.com/problemset/problem/{contest_id}/{index}",
        "contest_name": r.get("contest_name"),
        "year": to_int(r.get("contest_start_year")),
        "rating": r["rating"],
        "rating_group": rating_group(r["rating"]),
        "tags": tags,
        "target_tags": [t for t in tags if t in TARGET_TAGS],
        "time_limit": r.get("time_limit"),
        "memory_limit": r.get("memory_limit"),
        "description": clean_text(r.get("description")),
        "input_format": clean_text(r.get("input_format")),
        "output_format": clean_text(r.get("output_format")),
        "note": clean_text(r.get("note")),
        "examples": r.get("examples") or [],
        "editorial": clean_text(r.get("editorial")),
    }


# --------------------------------------------------------------------------- statistics

def build_stats(problems: list[dict], total_rows: int, dropped: Counter, seed: int) -> dict:
    tag_counts = Counter(t for p in problems for t in p["tags"])
    return {
        "source": DATASET,
        "seed": seed,
        "rows_in_source": total_rows,
        "dropped": dict(dropped),
        "problems": len(problems),
        "per_rating_group": dict(Counter(p["rating_group"] for p in problems)),
        "per_target_tag": {t: tag_counts.get(t, 0) for t in TARGET_TAGS},
        "all_tags": dict(tag_counts.most_common()),
        "per_year": dict(sorted(Counter(p["year"] for p in problems).items(), key=lambda x: str(x[0]))),
        "avg_chars": {
            "description": round(sum(len(p["description"]) for p in problems) / max(1, len(problems))),
            "editorial": round(sum(len(p["editorial"]) for p in problems) / max(1, len(problems))),
        },
    }


def stats_markdown(s: dict) -> str:
    lines = [
        "# Dataset statistics", "",
        f"Source: `{s['source']}` (train split) · seed `{s['seed']}` · "
        f"{s['rows_in_source']} source rows → **{s['problems']} problems**", "",
        "## Dropped during filtering", "", "| Reason | Count |", "|---|---:|",
        *[f"| {k} | {v} |" for k, v in s["dropped"].items()], "",
        "## Problems per rating group", "", "| Rating | Problems |", "|---|---:|",
        *[f"| {g} | {s['per_rating_group'].get(g, 0)} |" for g, _, _ in RATING_GROUPS], "",
        "## Problems per target tag", "",
        "A problem can have several tags, so the sum is larger than the number of problems.", "",
        "| Tag | Problems |", "|---|---:|",
        *[f"| {t} | {c} |" for t, c in s["per_target_tag"].items()], "",
        "## Average text length (characters)", "",
        f"- statement: {s['avg_chars']['description']}",
        f"- editorial: {s['avg_chars']['editorial']}", "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", type=int, default=1000, help="number of problems to keep")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--input", help="local .jsonl with source rows instead of downloading")
    ap.add_argument("--out-dir", default="data/processed")
    args = ap.parse_args()

    rows = load_rows(args.input)
    print(f"Loaded {len(rows)} rows")

    kept, dropped = filter_and_dedupe(rows)
    print(f"After filtering: {len(kept)} rows ({sum(dropped.values())} dropped)")

    sample = balanced_sample(kept, args.target, args.seed)
    problems = sorted((annotate(r) for r in sample), key=lambda p: (p["rating"], p["problem_id"]))

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "problems.jsonl", "w", encoding="utf-8") as f:
        for p in problems:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    stats = build_stats(problems, len(rows), dropped, args.seed)
    (out / "stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    Path("data/STATS.md").write_text(stats_markdown(stats), encoding="utf-8")

    print(f"Saved {len(problems)} problems to {out / 'problems.jsonl'}")
    print("Per rating group:", stats["per_rating_group"])
    print("Per target tag:  ", stats["per_target_tag"])


if __name__ == "__main__":
    main()