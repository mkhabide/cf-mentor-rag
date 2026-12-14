"""LLM client for a local Ollama server (free, no API key).

Settings are read from .env (see .env.example):
    OLLAMA_HOST     where Ollama runs            (default http://localhost:11434)
    OLLAMA_MODEL    model name, must be pulled   (default qwen3:4b)
    OLLAMA_NUM_CTX  context window in tokens     (default 8192)
    OLLAMA_THINK    true / false / empty         (default false: no "thinking" text, faster)

Usage:
    from core.llm import OllamaLLM
    llm = OllamaLLM()
    print(llm.ask("What is binary search?"))
"""

from __future__ import annotations

import logging
import os
import re
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv
from ollama import Client, ResponseError

log = logging.getLogger(__name__)

# load .env from the project root (works no matter where the script is started from)
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

_THINK_TAGS = re.compile(r"<think>.*?</think>", flags=re.DOTALL)


def _env_bool(name: str) -> bool | None:
    value = os.getenv(name, "").strip().lower()
    if value in ("true", "1", "yes"):
        return True
    if value in ("false", "0", "no"):
        return False
    return None  # not set -> don't send the option


class OllamaLLM:
    def __init__(
        self,
        model: str | None = None,
        host: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 800,
        num_ctx: int | None = None,
        think: bool | None = None,
        max_retries: int = 3,
        timeout: float = 300.0,   # local models on CPU can be slow
    ):
        self.host = host or os.getenv("OLLAMA_HOST", "http://localhost:11434")
        self.model = model or os.getenv("OLLAMA_MODEL", "qwen3:4b")
        self.num_ctx = num_ctx or int(os.getenv("OLLAMA_NUM_CTX", "8192"))
        self.think = think if think is not None else _env_bool("OLLAMA_THINK")
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.max_retries = max_retries
        self.client = Client(host=self.host, timeout=timeout)
        self.last_usage: dict = {}      # token counts of the last call
        self.last_latency: float = 0.0  # seconds

    def complete(self, messages: list[dict], **params) -> str:
        """Send a list of chat messages, return the answer text.

        messages: [{"role": "system" | "user" | "assistant", "content": "..."}]
        params:   optional temperature, max_tokens for this call
        """
        kwargs = dict(
            model=self.model,
            messages=messages,
            options={
                "temperature": params.get("temperature", self.temperature),
                "num_predict": params.get("max_tokens", self.max_tokens),
                # Ollama's default context is small; RAG prompts are long,
                # without this the start of the prompt is cut off silently.
                "num_ctx": self.num_ctx,
            },
        )
        think = params.get("think", self.think)   # a single call can override the default
        if think is not None:
            kwargs["think"] = think

        for attempt in range(1, self.max_retries + 1):
            start = time.perf_counter()
            try:
                resp = self.client.chat(**kwargs)
                self.last_latency = time.perf_counter() - start
                self.last_usage = {
                    "prompt_tokens": resp.get("prompt_eval_count"),
                    "completion_tokens": resp.get("eval_count"),
                }
                text = resp["message"]["content"] or ""
                return _THINK_TAGS.sub("", text).strip()   # in case the model still "thinks" inline

            except ResponseError as e:
                if e.status_code == 404:
                    raise RuntimeError(
                        f"Model '{self.model}' is not downloaded. Run: ollama pull {self.model}"
                    ) from e
                if "think" in str(e).lower():
                    raise RuntimeError(
                        f"Model '{self.model}' does not support the think option. "
                        "Leave OLLAMA_THINK empty in .env"
                    ) from e
                if attempt == self.max_retries:
                    raise
                time.sleep(2 ** attempt)
            except (ConnectionError, httpx.ConnectError) as e:
                raise RuntimeError(
                    f"Cannot connect to Ollama at {self.host}. Is it running? (ollama serve)"
                ) from e
            except httpx.TimeoutException:
                if attempt == self.max_retries:
                    raise
                log.warning("LLM call timed out, retry %d", attempt)
        raise RuntimeError("LLM call failed after retries")

    def ask(self, question: str, system: str | None = None, **params) -> str:
        """Simple request -> response."""
        messages = [{"role": "system", "content": system}] if system else []
        messages.append({"role": "user", "content": question})
        return self.complete(messages, **params)