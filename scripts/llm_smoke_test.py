"""Step 6 check: simple request -> response with the local Ollama LLM client.

Run from the project root (Ollama must be running and the model pulled):
    python -m scripts.llm_smoke_test
    python -m scripts.llm_smoke_test "Explain two pointers in 2 sentences"
"""

import sys

from core.llm import OllamaLLM

DEFAULT_QUESTION = "In two sentences: what is binary search and what is its time complexity?"


def main() -> None:
    question = " ".join(sys.argv[1:]) or DEFAULT_QUESTION
    llm = OllamaLLM()

    print(f"Model:    {llm.model} @ {llm.host} (context {llm.num_ctx} tokens)")
    print(f"Question: {question}\n")

    answer = llm.ask(question, system="You are a helpful competitive programming tutor.")

    print(f"Answer:\n{answer}\n")
    print(f"Latency: {llm.last_latency:.2f}s | Tokens: {llm.last_usage}")

    assert answer.strip(), "empty answer"
    print("\nOK: LLM client works.")


if __name__ == "__main__":
    main()