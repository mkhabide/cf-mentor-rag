"""Query rewriting (enhancement E1).

Before searching, a local LLM rewrites the user's text (a story, a vague memory, a pasted
statement, text with typos) into a short, story-free description of the computational task,
e.g. "Given an array of integers, find the largest subset where any two differ by at most 5".

Why: the baseline evaluation showed that questions written in this form are found 93% of
the time (Hit Rate@3), while stories, vague memories and typos are found only 52-65%.

Rewrites are cached on disk (with the time the LLM took), so repeated evaluation runs do not
call the LLM again but still report the real cost.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from pathlib import Path

REWRITE_PROMPT = """You help to search a database of competitive programming problems.
Rewrite the user's text as the core computational task in one or two sentences.
Rules:
- No story: remove characters, names, places and objects of the story.
- Describe only the abstract input and what must be computed, for example:
  "Given an array of integers, count the pairs (i, j) with a[j] - a[i] = j - i."
- Fix spelling mistakes.
- If the text is vague, write the most likely task.
- Do not explain how to solve it. Output only the task description."""


class QueryRewriter:
    def __init__(self, llm, cache_path: str | Path | None = "data/cache/rewrites.jsonl"):
        self.llm = llm                      # any object with .complete(messages, **params) and .model
        self.cache_path = Path(cache_path) if cache_path else None
        self.cache: dict[str, dict] = {}
        self.lock = threading.Lock()
        self.last_seconds = 0.0             # LLM time of the last rewrite (also when taken from cache)
        self.last_from_cache = False
        if self.cache_path and self.cache_path.exists():
            for line in self.cache_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    item = json.loads(line)
                    self.cache[item["key"]] = item

    def _key(self, text: str) -> str:
        return hashlib.sha256(f"{getattr(self.llm, 'model', '')}|{REWRITE_PROMPT}|{text}".encode()).hexdigest()

    def rewrite(self, text: str) -> str:
        key = self._key(text)
        with self.lock:
            if key in self.cache:
                self.last_seconds = self.cache[key]["seconds"]
                self.last_from_cache = True
                return self.cache[key]["rewrite"]

        start = time.perf_counter()
        out = self.llm.complete(
            [{"role": "system", "content": REWRITE_PROMPT},
             {"role": "user", "content": text[:6000]}],
            temperature=0.0, max_tokens=150,
        )
        seconds = time.perf_counter() - start
        out = re.sub(r"<think>.*?</think>", "", out, flags=re.DOTALL)
        out = " ".join(out.split()).strip().strip('"') or text   # fall back to the original text

        item = {"key": key, "query": text, "rewrite": out, "seconds": round(seconds, 3)}
        with self.lock:
            self.cache[key] = item
            if self.cache_path:
                self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.cache_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(item, ensure_ascii=False) + "\n")
        self.last_seconds = seconds
        self.last_from_cache = False
        return out


def rrf_fuse(rankings: list[list[str]], k: int = 60) -> list[str]:
    """Reciprocal Rank Fusion: merge several ranked lists of ids into one.
    An id gets sum(1 / (k + rank)) over the lists; ids found high in several lists win."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, pid in enumerate(ranking, 1):
            scores[pid] = scores.get(pid, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)