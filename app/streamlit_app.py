"""CF Mentor - Streamlit UI with the full RAG flow.

Run from the project root:
    streamlit run app/streamlit_app.py

Flow for every question:
  user input -> embedding (Qwen3) -> vector search (Qdrant) -> similar problems + editorials
  -> one prompt with the user input and the found documents -> local LLM (Ollama) -> answer
"""

import sys
from pathlib import Path

import streamlit as st

# make `core` importable when Streamlit runs this file
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.pipeline import build_pipeline  # noqa: E402
from core.prompts import HINT_LEVELS  # noqa: E402

TAGS = [
    "greedy", "math", "implementation", "dp", "constructive algorithms", "sortings",
    "binary search", "brute force", "graphs", "strings", "number theory",
    "two pointers", "data structures",
]


@st.cache_resource(show_spinner="Loading embedding model and connecting to Qdrant...")
def get_pipeline():
    return build_pipeline()  # created once, reused between reruns


# ---------------------------------------------------------------- page

st.set_page_config(page_title="CF Mentor", page_icon="🧭", layout="wide")
st.title("🧭 CF Mentor")
st.caption("Hint coach for Codeforces problems, grounded in official editorials of similar problems.")

try:
    rag = get_pipeline()
except Exception as e:  # noqa: BLE001
    st.error(f"Could not start the pipeline: {e}\n\nIs Qdrant running (docker compose up -d) "
             "and Ollama running with the model pulled?")
    st.stop()

with st.sidebar:
    st.header("Hint")
    level = st.radio("Hint level", list(HINT_LEVELS),
                     format_func=lambda n: f"{n}. {HINT_LEVELS[n][0]}", index=0)
    st.caption(HINT_LEVELS[level][1])

    st.header("Retrieval")
    use_rag = st.toggle("Use RAG (search similar problems)", value=True)
    k = st.slider("Problems to retrieve (k)", 1, 10, rag.retriever.top_k, disabled=not use_rag)
    min_score = st.slider("Minimum similarity", 0.0, 1.0, rag.retriever.min_score, 0.05,
                          disabled=not use_rag)
    rating = st.slider("Rating range", 800, 2000, (800, 2000), 100, disabled=not use_rag)
    tags = st.multiselect("Only problems with tags (any)", TAGS, disabled=not use_rag)

    st.divider()
    st.caption(f"Retrieval: `{rag.retriever.mode}`  \n"
               f"Embeddings: `{rag.retriever.embedder.model_name}`  \n"
               f"Vector DB: `{rag.retriever.store.collection}`  \n"
               f"LLM: `{rag.llm.model}`")
    if st.button("Clear history"):
        st.session_state.history = []

if "history" not in st.session_state:
    st.session_state.history = []

with st.form("ask"):
    question = st.text_area(
        "Problem statement or question", height=220,
        placeholder="Paste the problem statement here, and optionally what you already tried...",
    )
    submitted = st.form_submit_button("Get hint", type="primary")

if submitted:
    if not question.strip():
        st.warning("Please enter a problem or a question.")
    else:
        with st.spinner("Searching similar problems and asking the LLM..."):
            try:
                ans = rag.answer(
                    question, hint_level=level, use_rag=use_rag, k=k, min_score=min_score,
                    rating_min=rating[0], rating_max=rating[1], tags=tags or None,
                )
            except Exception as e:  # noqa: BLE001
                st.error(f"Error: {e}")
                st.stop()
        st.session_state.history.insert(0, {"question": question, "level": level, "ans": ans})

# results, newest first
for item in st.session_state.history:
    ans, dbg = item["ans"], item["ans"].debug
    with st.container(border=True):
        mode = "RAG" if dbg["use_rag"] else "LLM only"
        st.markdown(f"**Hint level {item['level']}: {HINT_LEVELS[item['level']][0]}** · _{mode}_")
        st.markdown(ans.text)

        if dbg["use_rag"]:
            if ans.sources:
                st.markdown("**Similar problems used:**")
                for s in ans.sources:
                    st.markdown(f"- [{s.problem_id} · {s.title}]({s.url}) · rating {s.rating} · "
                                f"{', '.join(s.tags)} · similarity **{s.score:.2f}**")
            else:
                st.info("No similar problems above the similarity threshold.")

        st.caption(f"⏱ search {dbg['retrieval_s']}s · LLM {dbg['llm_s']}s · "
                   f"prompt {dbg['prompt_chars']} chars · tokens {dbg['usage']}")

        with st.expander("Debug: retrieved chunks and full prompt"):
            st.write(f"Retrieval mode: `{dbg.get('retrieval_mode', 'dense')}` · "
                     f"found: {dbg['found']} · below threshold: {dbg['below_min_score']}")
            if dbg.get("rewritten_query"):
                st.markdown(f"**Rewritten query used for search:** {dbg['rewritten_query']}")
            for s in ans.sources:
                st.markdown(f"**{s.problem_id}** (score {s.score:.3f})")
                st.text(s.text[:800] + ("..." if len(s.text) > 800 else ""))
            st.markdown("**Prompt sent to the LLM:**")
            for m in dbg["messages"]:
                st.markdown(f"`{m['role']}`")
                st.text(m["content"])