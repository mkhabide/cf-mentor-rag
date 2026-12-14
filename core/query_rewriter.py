"""Query rewriting.

Before searching, a local LLM rewrites the user's text (a story, a vague memory, a pasted
statement, text with typos) into a short, story-free description of the computational task,
e.g. "Given an array of integers, find the largest subset where any two differ by at most 5".

Why: the baseline evaluation showed that questions written in this form are found 93% of
the time (Hit Rate@3), while stories, vague memories and typos are found only 52-65%.

Version history
    v1  plain instruction. FAILED: qwen3 returned its own reasoning ("Okay, let's tackle this
        problem...") instead of a task, cut after 150 tokens, so search used that text.
    v2  think=False + "/no_think", answer format "TASK: ...", validation, fallback to the
        original question. STOPPED after 3 rewrites: the model still reasoned, because
        Ollama's qwen3:4b is a thinking-only model; the validator accepted the placeholder
        "TASK: <the task description>" copied from the instruction.
    v3  a non-thinking model (qwen3:4b-instruct-2507), same format and fallback, and the
        validator also rejects placeholders.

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

REWRITER_VERSION = "v3"
# A NON-thinking model. Ollama's "qwen3:4b" is the thinking-only Qwen3-4B-Thinking-2507: it always
# reasons first and ignores think=False and /no_think. The instruct version answers directly.
DEFAULT_REWRITE_MODEL = "qwen3:4b-instruct-2507-q4_K_M"

REWRITE_PROMPT = """You help to search a database of competitive programming problems.
Rewrite the user's text as the core computational task in one or two sentences.
Rules:
- No story: remove characters, names, places and objects of the story.
- Describe only the abstract input and what must be computed.
- Fix spelling mistakes.
- If the text is vague, write the most likely task.
- Do not explain how to solve it. Do not think aloud.
Answer with exactly one line in this form:
TASK: <the task description>

Example
User: Dogs stand on a line and a kennel is at position n. A wolf starts at 0 and every second one dog steps toward the kennel, then the wolf steps and catches dogs at its spot. How many dogs can reach the kennel?
TASK: Given positions of k points between 0 and n, each second one chosen point moves right by 1 and then a chaser starting at 0 moves right by 1 and removes points at its position; find the maximum number of points that reach n."""

MAX_WORDS = 80
_REASONING_START = re.compile(r"^(okay|ok|so|let'?s|we are given|first|alright|hmm|the user)\b", re.IGNORECASE)


def parse_rewrite(raw: str) -> tuple[str | None, str]:
    """Extract the task from the LLM answer. Returns (task or None, status)."""
    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)
    text = re.sub(r"<think>.*", "", text, flags=re.DOTALL)          # unclosed thinking block
    matches = re.findall(r"TASK:\s*(.+)", text)
    if matches:
        task = matches[-1].strip().strip('"')
        status = "ok"
    else:
        task = " ".join(text.split()).strip().strip('"')
        status = "no_task_prefix"
        if _REASONING_START.match(task):
            return None, "reasoning_text"
    if not task:
        return None, "empty"
    if re.fullmatch(r"<[^>]*>", task) or "task description" in task.lower():
        return None, "placeholder"
    if len(task.split()) > MAX_WORDS:
        return None, "too_long"
    return task, status


def make_rewrite_llm():
    """LLM client for rewriting: a non-thinking model, and the think option is never sent
    (non-thinking models can reject it). Model can be changed with REWRITE_MODEL in .env."""
    import os

    from core.llm import OllamaLLM
    llm = OllamaLLM(model=os.getenv("REWRITE_MODEL", DEFAULT_REWRITE_MODEL))
    llm.think = None
    return llm


class QueryRewriter:
    def __init__(self, llm, cache_path: str | Path | None = "data/cache/rewrites.jsonl"):
        self.llm = llm                      # any object with .complete(messages, **params) and .model
        self.cache_path = Path(cache_path) if cache_path else None
        self.cache: dict[str, dict] = {}
        self.lock = threading.Lock()
        self.last_seconds = 0.0             # LLM time of the last rewrite (also when taken from cache)
        self.last_from_cache = False
        self.last_status = ""
        if self.cache_path and self.cache_path.exists():
            for line in self.cache_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    item = json.loads(line)
                    self.cache[item["key"]] = item

    def _key(self, text: str) -> str:
        raw = f"{REWRITER_VERSION}|{getattr(self.llm, 'model', '')}|{REWRITE_PROMPT}|{text}"
        return hashlib.sha256(raw.encode()).hexdigest()

    def rewrite(self, text: str) -> str:
        """Return the rewritten task, or the original text if the rewrite is not usable."""
        key = self._key(text)
        with self.lock:
            if key in self.cache:
                item = self.cache[key]
                self.last_seconds, self.last_from_cache = item["seconds"], True
                self.last_status = item.get("status", "ok")
                return item["rewrite"]

        start = time.perf_counter()
        raw = self.llm.complete(
            [{"role": "system", "content": REWRITE_PROMPT},
             {"role": "user", "content": text[:6000]}],
            temperature=0.0, max_tokens=200,
        )
        seconds = time.perf_counter() - start
        task, status = parse_rewrite(raw)
        out = task if task else text            # fallback: keep the user's original question
        if task is None:
            status = f"fallback:{status}"

        item = {"key": key, "version": REWRITER_VERSION, "query": text, "raw": raw[:1000],
                "rewrite": out, "status": status, "seconds": round(seconds, 3)}
        with self.lock:
            self.cache[key] = item
            if self.cache_path:
                self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.cache_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(item, ensure_ascii=False) + "\n")
        self.last_seconds, self.last_from_cache, self.last_status = seconds, False, status
        return out


def rrf_fuse(rankings: list[list[str]], k: int = 60) -> list[str]:
    """Reciprocal Rank Fusion: merge several ranked lists of ids into one.
    An id gets sum(1 / (k + rank)) over the lists; ids found high in several lists win."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, pid in enumerate(ranking, 1):
            scores[pid] = scores.get(pid, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)