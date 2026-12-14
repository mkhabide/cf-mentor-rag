"""Writes result sections into EVALUATION_REPORT.md.

Each section is wrapped in markers, so running the same evaluation again replaces its
section instead of adding a copy:
    <!-- auto:NAME:start --> ... <!-- auto:NAME:end -->
"""

from __future__ import annotations

import re
from pathlib import Path

REPORT = Path("EVALUATION_REPORT.md")


def upsert_section(name: str, markdown: str, before_heading: str) -> None:
    """Insert or replace the section `name`. New sections go right before `before_heading`
    (e.g. '## Part 3.'), or at the end if that heading is missing."""
    text = REPORT.read_text(encoding="utf-8") if REPORT.exists() else "# Evaluation report\n"
    start, end = f"<!-- auto:{name}:start -->", f"<!-- auto:{name}:end -->"
    block = f"{start}\n{markdown.strip()}\n{end}\n"

    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end) + r"\n?", flags=re.DOTALL)
    if pattern.search(text):
        text = pattern.sub(lambda _: block, text)
    else:
        pos = text.find(before_heading)
        text = (text[:pos] + block + "\n" + text[pos:]) if pos != -1 else (text.rstrip() + "\n\n" + block)

    REPORT.write_text(text, encoding="utf-8")
    print(f"Report updated: {REPORT} (section '{name}')")


def fmt(x: float) -> str:
    return f"{x:.2f}"


def pct(x: float) -> str:
    return f"{x * 100:+.0f}%"