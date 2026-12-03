"""Step 5a: split annotated problems into searchable chunks.

Input : data/processed/problems.jsonl   (from step 2)
Output: data/processed/chunks.jsonl

Each problem gives:
  - 1 statement chunk  : title + description + input format + output format (+ note, optional)
  - 1..N editorial chunks: the editorial split by paragraphs into ~400-token pieces
                           with ~50 tokens of overlap

Run from the project root:
    python -m ingest.chunker
    python -m ingest.chunker --max-tokens 300 --overlap 40 --include-note
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

# Rough token estimate: ~4 characters per token for English text.
CHARS_PER_TOKEN = 4

# Metadata copied from the problem into every chunk (Qdrant payload).
META_FIELDS = [
    "problem_id", "title", "url", "rating", "rating_group", "tags", "target_tags",
    "contest_name", "year",
]


def approx_tokens(text: str) -> int:
    return len(text) // CHARS_PER_TOKEN + 1


def statement_text(p: dict, include_note: bool) -> str:
    parts = [f"Title: {p['title']}", p["description"]]
    if p.get("input_format"):
        parts.append(f"Input: {p['input_format']}")
    if p.get("output_format"):
        parts.append(f"Output: {p['output_format']}")
    if include_note and p.get("note"):
        parts.append(f"Note: {p['note']}")
    return "\n\n".join(parts)


def _split_long(paragraph: str, max_chars: int) -> list[str]:
    """Split a paragraph that is longer than one chunk by sentences (or hard cut)."""
    sentences = re.split(r"(?<=[.!?])\s+", paragraph)
    pieces, cur = [], ""
    for s in sentences:
        while len(s) > max_chars:              # a single very long "sentence" (e.g. code)
            pieces.append(s[:max_chars])
            s = s[max_chars:]
        if cur and len(cur) + 1 + len(s) > max_chars:
            pieces.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        pieces.append(cur)
    return pieces


def split_editorial(text: str, max_tokens: int, overlap_tokens: int) -> list[str]:
    """Group paragraphs into chunks of up to max_tokens.
    The end of the previous chunk (about overlap_tokens) is repeated at the start of the next one,
    so an idea split between two chunks is not lost."""
    max_chars = max_tokens * CHARS_PER_TOKEN
    overlap_chars = overlap_tokens * CHARS_PER_TOKEN

    paragraphs: list[str] = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if para:
            paragraphs.extend(_split_long(para, max_chars) if len(para) > max_chars else [para])

    chunks, cur = [], ""
    for para in paragraphs:
        if cur and len(cur) + 2 + len(para) > max_chars:
            chunks.append(cur)
            tail = cur[-overlap_chars:] if overlap_chars else ""
            tail = tail.split(" ", 1)[-1] if " " in tail else tail   # start at a word boundary
            cur = f"{tail}\n\n{para}".strip() if tail else para
        else:
            cur = f"{cur}\n\n{para}".strip()
    if cur:
        chunks.append(cur)
    return chunks


def make_chunks(p: dict, max_tokens: int, overlap_tokens: int, include_note: bool) -> list[dict]:
    meta = {k: p.get(k) for k in META_FIELDS}
    chunks = [{
        "chunk_id": f"{p['problem_id']}#statement",
        "type": "statement",
        "part": 0,
        **meta,
        "text": statement_text(p, include_note),
    }]
    for i, part in enumerate(split_editorial(p["editorial"], max_tokens, overlap_tokens)):
        chunks.append({
            "chunk_id": f"{p['problem_id']}#editorial-{i}",
            "type": "editorial",
            "part": i,
            **meta,
            "text": part,
        })
    return chunks


def run(problems_path: str, chunks_path: str, max_tokens: int, overlap: int, include_note: bool) -> list[dict]:
    with open(problems_path, encoding="utf-8") as f:
        problems = [json.loads(line) for line in f if line.strip()]

    chunks = [c for p in problems for c in make_chunks(p, max_tokens, overlap, include_note)]

    Path(chunks_path).parent.mkdir(parents=True, exist_ok=True)
    with open(chunks_path, "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    by_type = Counter(c["type"] for c in chunks)
    tokens = [approx_tokens(c["text"]) for c in chunks]
    print(f"Problems: {len(problems)}")
    print(f"Chunks:   {len(chunks)}  (statement: {by_type['statement']}, editorial: {by_type['editorial']})")
    print(f"Approx tokens per chunk: avg {sum(tokens) // len(tokens)}, max {max(tokens)}")
    print(f"Saved to {chunks_path}")
    return chunks


def main() -> None:
    ap = argparse.ArgumentParser(description="Split problems into chunks")
    ap.add_argument("--problems", default="data/processed/problems.jsonl")
    ap.add_argument("--out", default="data/processed/chunks.jsonl")
    ap.add_argument("--max-tokens", type=int, default=400)
    ap.add_argument("--overlap", type=int, default=50)
    ap.add_argument("--include-note", action="store_true", help="add the examples note to statements")
    args = ap.parse_args()
    run(args.problems, args.out, args.max_tokens, args.overlap, args.include_note)


if __name__ == "__main__":
    main()