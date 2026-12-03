"""Prompt texts and context formatting for CF Mentor."""

from __future__ import annotations

SYSTEM_PROMPT = """You are CF Mentor, a coach for competitive programming (Codeforces).
The user is stuck on a problem. Help them learn to solve it themselves.

Rules:
- You may get CONTEXT: similar Codeforces problems with their official editorials.
  Base your help on the ideas in these editorials.
- Answer ONLY at the requested hint level. Never reveal more than that level allows.
- Do not write code unless the hint level is 4 and the user explicitly asks for code.
- When you use a problem from the context, cite it, e.g. "(see 1520D)".
- If the context does not fit the user's problem, say so honestly and give only general advice.
- If the user's problem itself is in the context, still follow the hint level strictly.
- Be short and clear."""

HINT_LEVELS = {
    1: ("Observation", "Give one key observation about the problem in at most 3 sentences. "
                       "Do not name the algorithm."),
    2: ("Technique", "Name the technique or data structure and say in at most 3 sentences why it fits. "
                     "No solution steps."),
    3: ("Approach", "Outline the solution in at most 10 short bullet points, with time complexity. No code."),
    4: ("Full solution", "Explain the full solution step by step with complexity. "
                         "Add code only if the user asked for it."),
}

NO_RESULTS_NOTE = (
    "(No similar problems were found in the knowledge base. Tell the user this in one sentence, "
    "then give only short general advice at the requested hint level.)"
)
RAG_DISABLED_NOTE = "(Retrieval is disabled. Answer from your own knowledge.)"


def _cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " ..."


def format_context(problems: list[dict], max_statement_chars: int, max_editorial_chars: int) -> str:
    """problems: dicts with problem_id, title, rating, tags, score, text (statement), editorial."""
    blocks = []
    for p in problems:
        header = (f"[{p['problem_id']} | {p.get('title', '')} | rating {p.get('rating')} | "
                  f"tags: {', '.join(p.get('tags') or [])} | similarity {p['score']:.2f}]")
        blocks.append(
            f"{header}\nSTATEMENT:\n{_cut(p['text'], max_statement_chars)}\n"
            f"EDITORIAL:\n{_cut(p.get('editorial') or '(no editorial)', max_editorial_chars)}"
        )
    return "\n\n---\n\n".join(blocks)


def build_messages(query: str, hint_level: int, context: str) -> list[dict]:
    """One context window: system rules + hint level + retrieved documents + original user input."""
    name, rule = HINT_LEVELS[hint_level]
    user = (
        f"HINT LEVEL {hint_level} ({name}): {rule}\n\n"
        f"CONTEXT:\n{context}\n\n"
        f"USER QUESTION:\n{query}"
    )
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]