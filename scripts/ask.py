"""Ask CF Mentor from the command line (full RAG flow, no UI).

Run from the project root:
    python -m scripts.ask "Given an array, count pairs i<j with a[j]-a[i]=j-i" --level 2
    python -m scripts.ask "..." --no-rag          # LLM only, for comparison
"""

import argparse

from core.pipeline import build_pipeline


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--level", type=int, default=1, choices=[1, 2, 3, 4])
    ap.add_argument("--k", type=int, default=None)
    ap.add_argument("--no-rag", action="store_true")
    args = ap.parse_args()

    rag = build_pipeline()
    ans = rag.answer(args.question, hint_level=args.level, use_rag=not args.no_rag, k=args.k)

    if not args.no_rag:
        print("Retrieved problems:")
        for s in ans.sources:
            print(f"  {s.score:.3f}  {s.problem_id:>7}  {s.title}  {s.tags}  {s.url}")
        if not ans.sources:
            print("  (none above the similarity threshold)")
    print(f"\nAnswer (level {args.level}):\n{ans.text}\n")
    d = ans.debug
    print(f"search {d['retrieval_s']}s | LLM {d['llm_s']}s | prompt {d['prompt_chars']} chars | {d['usage']}")


if __name__ == "__main__":
    main()