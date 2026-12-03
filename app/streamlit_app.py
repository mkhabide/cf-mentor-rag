"""CF Mentor - Streamlit UI (step 7: user input -> LLM -> answer on screen).

Run from the project root:
    streamlit run app/streamlit_app.py

In this step the question goes straight to the local LLM (Ollama).
Retrieval from Qdrant (RAG) is added in step 8.
"""

import sys
from pathlib import Path

import streamlit as st

# make `core` importable when Streamlit runs this file
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.llm import OllamaLLM  # noqa: E402

SYSTEM_PROMPT = (
    "You are CF Mentor, a coach for competitive programming (Codeforces). "
    "Help the user solve the problem themselves. Answer ONLY at the requested hint level "
    "and never reveal more. Do not write code unless the level is 4 and the user asks for it."
)

HINT_LEVELS = {
    1: ("Observation", "Give one key observation in at most 3 sentences. Do not name the algorithm."),
    2: ("Technique", "Name the technique or data structure and why it fits, in at most 3 sentences."),
    3: ("Approach", "Outline the solution in at most 10 short bullet points, with complexity. No code."),
    4: ("Full solution", "Explain the full solution step by step with complexity."),
}


@st.cache_resource
def get_llm() -> OllamaLLM:
    return OllamaLLM()  # created once, reused between reruns


def build_messages(question: str, level: int) -> list[dict]:
    name, rule = HINT_LEVELS[level]
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"HINT LEVEL {level} ({name}): {rule}\n\nPROBLEM / QUESTION:\n{question}"},
    ]


# ---------------------------------------------------------------- page

st.set_page_config(page_title="CF Mentor", page_icon="🧭", layout="wide")
st.title("🧭 CF Mentor")
st.caption("Hint coach for Codeforces problems. Paste a problem, pick a hint level, get a nudge.")

with st.sidebar:
    st.header("Settings")
    level = st.radio(
        "Hint level",
        options=list(HINT_LEVELS),
        format_func=lambda n: f"{n}. {HINT_LEVELS[n][0]}",
        index=0,
    )
    st.caption(HINT_LEVELS[level][1])
    st.divider()
    try:
        llm = get_llm()
        st.caption(f"LLM: `{llm.model}` (local Ollama)")
    except Exception as e:  # noqa: BLE001
        st.error(f"LLM not available: {e}")
        st.stop()
    if st.button("Clear history"):
        st.session_state.history = []

if "history" not in st.session_state:
    st.session_state.history = []  # list of dicts: question, level, answer, latency, usage

# input form
with st.form("ask", clear_on_submit=False):
    question = st.text_area(
        "Problem statement or question",
        height=220,
        placeholder="Paste the problem statement here, and optionally what you already tried...",
    )
    submitted = st.form_submit_button("Get hint", type="primary")

if submitted:
    if not question.strip():
        st.warning("Please enter a problem or a question.")
    else:
        with st.spinner("Thinking... (a local model on CPU can take up to a minute)"):
            try:
                answer = llm.complete(build_messages(question, level))
            except Exception as e:  # noqa: BLE001
                st.error(f"LLM error: {e}")
                st.stop()
        st.session_state.history.insert(0, {
            "question": question,
            "level": level,
            "answer": answer,
            "latency": llm.last_latency,
            "usage": llm.last_usage,
        })

# results, newest first
for i, item in enumerate(st.session_state.history):
    with st.container(border=True):
        st.markdown(f"**Hint level {item['level']}: {HINT_LEVELS[item['level']][0]}**")
        st.markdown(item["answer"])
        st.caption(
            f"⏱ {item['latency']:.1f}s · tokens: {item['usage'].get('prompt_tokens')} in / "
            f"{item['usage'].get('completion_tokens')} out"
        )
        with st.expander("Your input"):
            st.text(item["question"])