# CF Mentor — a RAG-based hint coach for Codeforces problems

## 1. Main idea

**CF Mentor** helps competitive programmers when they get stuck on an algorithmic problem.
The user pastes a problem statement or describes it in their own words, optionally adds
what they have already tried, and asks for help. CF Mentor:

1. finds similar, already-solved Codeforces problems in its knowledge base;
2. reads their official editorials (solution explanations written by the problem authors);
3. gives **graded hints**, from a small nudge to a full solution outline, grounded in
   those editorials. It does not just hand over code.

The goal is to help the user solve the problem themselves and learn which known
technique the problem reduces to.

### Target users

- Beginner and intermediate competitive programmers (Codeforces rating ~800–2000).
- Students preparing for olympiads or algorithmic interviews.

---

## 2. Concepts

- **RAG (Retrieval-Augmented Generation):** the user query is converted into an embedding
  vector, the most similar chunks are found in a vector database, and they are passed to the
  LLM together with the original query in one context window.
- **Embedding:** a numeric vector that represents the meaning of a text. Texts with similar
  meaning have vectors that are close by cosine similarity.
- **Chunk:** a searchable piece of text with metadata (a problem statement or part of an editorial).
- **Parent-document retrieval:** the search runs over _statement_ chunks, because user queries
  look like statements. Then the _editorial_ of each found problem is fetched by `problem_id`
  and given to the LLM.
- **Hint ladder:** four levels of help chosen by the user:
  1. **Observation:** a key property of the problem ("the answer is monotonic in k").
  2. **Technique:** the name of the algorithm or data structure ("binary search on the answer").
  3. **Approach outline:** solution steps in plain language, with complexity.
  4. **Detailed solution:** full explanation (code only if explicitly requested).
- **Grounding and citations:** the LLM uses the retrieved material and must cite the
  problem IDs it relied on.
- **Self-match:** if the pasted problem is itself in the knowledge base, its own editorial is
  retrieved. The hint level controls how much of it is revealed.

---

## 3. Design details

### 3.1 Architecture

```
 Ingestion (offline)
 HF dataset ──► select & clean ──► chunk ──► embeddings client ──► upsert ──► vector DB

 Query (online)
 User (UI) ──► query + hint level ──► embeddings client ──► vector search (statements, top-k)
                                                                   │
                                         fetch editorials by problem_id
                                                                   │
                                   prompt builder (rules + hint level + context)
                                                                   │
                                         LLM client (DIAL) ──► answer + sources ──► UI
```

### 3.2 Components

| Component                   | Responsibility                                                                           |
| --------------------------- | ---------------------------------------------------------------------------------------- |
| `ingest/prepare_dataset.py` | download from Hugging Face, filter, deduplicate, clean, sample, save `problems.jsonl`    |
| `ingest/chunker.py`         | build statement and editorial chunks with metadata                                       |
| `ingest/load_db.py`         | embed chunks in batches, (re)create the Qdrant collection, upsert points. Safe to re-run |
| `core/embeddings.py`        | embeddings client: `embed_documents(texts)`, `embed_query(text)`, batching, local cache  |
| `core/vector_store.py`      | Qdrant access: `upsert`, `search(vector, k, filters)`, `get_by_problem_ids`              |
| `core/llm.py`               | LLM client: `complete(messages) -> str`                                                  |
| `core/retriever.py`         | query → embedding → vector search → fetch editorials → context                           |
| `core/prompts.py`           | system prompt, hint-level rules, context formatting                                      |
| `core/pipeline.py`          | `answer(query, hint_level, filters) -> text, sources`                                    |
| `app/streamlit_app.py`      | user interface                                                                           |
| `config.yaml`, `.env`       | models, k, chunk sizes, Qdrant URL and collection name. API keys only in `.env`          |

### 3.3 Query flow

1. The user enters a statement or description, optionally what they tried, and picks a
   hint level (1–4). Optional filters: rating range, tags.
2. The query is embedded with the **same model** used for the knowledge base.
3. Vector search over statement chunks returns the top-k (default 5) problems with
   similarity scores.
4. The editorial chunks of these problems are fetched by `problem_id`.
5. The prompt is built from:
   - system rules (role, stay at the chosen hint level, use the context, cite problem IDs,
     say so when the context doesn't help);
   - the user query;
   - context blocks, e.g. `[1520D | rating 1200 | tags: ...] statement + editorial`.
6. The LLM answers. The UI shows the hint, a **"Similar problems"** list with links,
   and an expandable panel with retrieved chunks and scores.

### 3.4 Prompt rules

- Answer only at the requested hint level, never above it.
- No full code unless level 4 **and** the user asks for it.
- Base hints on the retrieved editorials. If they don't match the user's problem, say so and
  give only general guidance.
- Cite problem IDs, e.g. `(see 1520D)`.
- Keep it short: levels 1–2 at most 3 sentences, level 3 at most 10 bullet points.

---

## 4. Dataset concept

### 4.1 Source

- **Dataset:** [`open-r1/codeforces`](https://huggingface.co/datasets/open-r1/codeforces)
  on Hugging Face, `default` subset, `train` split (~9.5k problems).
- **License:** attribution license (the dataset card says ODC-By, the page metadata says
  CC BY 4.0). The project credits the dataset and the Codeforces problem authors, and
  each answer links to the original problem.

### 4.2 Fields used

| Field                                                              | Use                                                                               |
| ------------------------------------------------------------------ | --------------------------------------------------------------------------------- |
| `id`, `contest_id`, `index`                                        | problem identifier, link `codeforces.com/problemset/problem/{contest_id}/{index}` |
| `aliases`                                                          | other IDs of the same problem (Div. 1 / Div. 2 copies), used for deduplication    |
| `title`, `description`, `input_format`, `output_format`, `note`    | statement chunk text                                                              |
| `examples`                                                         | stored as metadata, not embedded                                                  |
| `editorial`                                                        | editorial chunks, the main source for hints                                       |
| `rating`                                                           | difficulty, metadata and filter                                                   |
| `tags`                                                             | techniques, metadata and filter                                                   |
| `contest_name`, `contest_start_year`, `time_limit`, `memory_limit` | display metadata                                                                  |
| `interaction_format`                                               | used only to exclude interactive problems                                         |

### 4.3 Subset selection

The knowledge base is a curated subset of **~800–1000 problems**:

- editorial present and meaningful (more than ~200 characters);
- rating from **800 to 2000**;
- non-interactive problems only;
- one record per problem (duplicates removed using `aliases`);
- balanced across ~12 common tags: `greedy`, `math`, `implementation`, `dp`,
  `constructive algorithms`, `sortings`, `binary search`, `brute force`, `graphs`,
  `strings`, `number theory`, `two pointers`, `data structures`;
- even spread over rating groups (800–1100, 1200–1500, 1600–2000).

Sampling uses a fixed random seed, so the subset can be rebuilt exactly. The result is saved
as `data/processed/problems.jsonl`, with simple statistics (problems per tag and per rating
group) in `data/README.md`.

### 4.4 Chunking

Each problem gives:

- **1 statement chunk:** `title + description + input_format + output_format (+ note)`.
  The text is cleaned: LaTeX markers like `$n \le 10^5$` become plain text and extra
  whitespace is removed.
- **1..N editorial chunks:** the editorial split by paragraphs into ~300–500 tokens with
  ~50 tokens overlap. Short editorials stay as one chunk.

### 4.5 Chunk annotation (schema)

```json
{
  "chunk_id": "1520D#statement",
  "problem_id": "1520D",
  "type": "statement",
  "part": 0,
  "title": "Same Differences",
  "text": "...",
  "rating": 1200,
  "tags": ["data structures", "hashing", "math"],
  "contest_name": "Codeforces Round #719 (Div. 3)",
  "year": 2021,
  "url": "https://codeforces.com/problemset/problem/1520/D"
}
```

`type` is `statement` or `editorial`. `part` is the editorial part number.
_(The values only show the format.)_

---

## 5. System technical details

| Area         | Choice                                                                                                            | Alternative                                       |
| ------------ | ----------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- |
| Language     | Python 3.11+                                                                                                      | —                                                 |
| Vector DB    | **Qdrant** in Docker (`qdrant/qdrant`, pinned version), HNSW index, cosine distance                               | PostgreSQL + pgvector                             |
| Embeddings   | **`Qwen/Qwen3-Embedding-0.6B`**, run locally with `sentence-transformers` (free, Apache 2.0), **1024** dimensions | `microsoft/harrier-oss-v1-0.6b` (1024 dimensions) |
| LLM          | GPT-4o-class chat model via DIAL (OpenAI-compatible API)                                                          | any OpenAI-compatible provider                    |
| UI           | Streamlit                                                                                                         | CLI                                               |
| DB client    | `qdrant-client` (Python)                                                                                          | REST API                                          |
| Data loading | `datasets`, `pandas`                                                                                              | —                                                 |
| Config       | `python-dotenv`, `config.yaml`                                                                                    | —                                                 |

**Why Qdrant:** it is an open-source database built for vector search. Each point stores
a vector together with a JSON payload (the chunk metadata), and searches can be filtered by
payload fields such as rating or tags. It runs locally with one Docker command and has a
web dashboard for looking at the stored data.

**Why Qwen3-Embedding-0.6B:** a recent (2025) open model that is free to run locally, accepts
long inputs (up to 32k tokens, so long statements are not cut off) and was trained on code as
well as text. 1024 dimensions is a good balance: about 4k chunks take only ~16 MB of vectors.
Documents are embedded as they are. Queries get a short task instruction
(`Instruct: <task>\nQuery:<query>`), as the model card recommends. Vectors are normalized
to unit length and cached on disk, so re-running the ingestion does not embed the same text twice.

### Running Qdrant

- Docker image `qdrant/qdrant`, ports `6333` (REST API and dashboard at
  `http://localhost:6333/dashboard`) and `6334` (gRPC).
- Data is stored in a mounted volume (`./qdrant_storage:/qdrant/storage`), so it survives
  restarts. The folder is excluded from Git.

### Collection design

One collection, `cf_chunks`, holds all statement and editorial chunks.

| Setting         | Value                                                                                                              |
| --------------- | ------------------------------------------------------------------------------------------------------------------ |
| Vector          | named vector `dense`, size **1024**, distance **Cosine**                                                           |
| Point ID        | UUID built from `chunk_id` with `uuid5`, so re-running the ingestion overwrites points instead of duplicating them |
| Payload         | `chunk_id`, `problem_id`, `type`, `part`, `title`, `text`, `rating`, `tags`, `contest_name`, `year`, `url`         |
| Payload indexes | `problem_id`, `type`, `tags` as keyword. `rating` as integer                                                       |

A point looks like this:

```json
{
  "id": "6f1c2e9a-...",
  "vector": { "dense": [0.012, -0.034, "... 1024 values"] },
  "payload": {
    "chunk_id": "1520D#statement",
    "problem_id": "1520D",
    "type": "statement",
    "rating": 1200,
    "tags": ["data structures", "hashing", "math"],
    "text": "...",
    "url": "https://codeforces.com/problemset/problem/1520/D"
  }
}
```

### Queries

1. **Find similar problems:** `query_points` with the query vector (`using="dense"`, `limit=k`)
   and a filter: `type = "statement"`, optionally `rating` in a range and `tags` matching any
   of the chosen tags. Returns problems with similarity scores and payloads.
2. **Fetch editorials:** `scroll` with a filter `type = "editorial"` and `problem_id` matching
   any of the IDs found in step 1.

### Project structure

```
cf-mentor-rag/
├── PROJECT_DESCRIPTION.md
├── README.md
├── docker-compose.yml
├── db/smoke_test.py
├── config.yaml
├── .env.example
├── requirements.txt
├── data/
│   ├── README.md
│   └── processed/ (problems.jsonl, chunks.jsonl)
├── ingest/ (prepare_dataset.py, chunker.py, load_db.py)
├── core/   (embeddings.py, vector_store.py, llm.py, retriever.py, prompts.py, pipeline.py)
└── app/    (streamlit_app.py)
```

---

## 6. Requirements

### Functional

- **FR1.** One command builds the knowledge base from `open-r1/codeforces` (prepare data,
  chunk, embed, load). It can be re-run safely.
- **FR2.** The user can enter a problem statement or a free-text description and pick a
  hint level from 1 to 4.
- **FR3.** The user query is converted to an embedding and the top-k most similar problems
  are found by vector search.
- **FR4.** The found problems are shown with title, rating, tags, similarity score and a
  Codeforces link.
- **FR5.** The user query and the retrieved statements and editorials are sent to the LLM in
  one prompt. The answer is shown in the UI with cited problem IDs.
- **FR6.** Optional filters: rating range and tags.
- **FR7.** If no result is similar enough (score below a threshold), the system says it found
  nothing relevant instead of inventing a hint.

### Non-functional

- **NFR1.** Response time: retrieval at most 2 s, full answer at most ~10 s on a laptop.
- **NFR2.** Building the knowledge base of ~1000 problems takes less than 10 minutes.
- **NFR3.** API keys are stored only in `.env` and never committed.
- **NFR4.** Models, k, chunk sizes and thresholds are set in config, not hard-coded.
- **NFR5.** Everything runs locally: the database in Docker, the rest in Python.

---

## 7. Limitations

- **Coverage:** ~1000 of 10k+ problems, ratings 800–2000, English only. Problems with rare
  techniques may have no good similar problem in the knowledge base.
- **Editorials:** only ~60% of dataset problems have one. Some are very short, refer to other
  problems ("as in problem C"), or contain only code.
- **Story vs. technique:** statements describe stories, not algorithms. Two problems that need
  the same technique can have very different text, so vector search on raw statements can
  miss them.
- **Spoilers:** if the user's problem is in the knowledge base, its own editorial is retrieved.
  Only the prompt rules stop the LLM from revealing too much, and the LLM may not always
  follow them.
- **Correctness:** hints can still be wrong or mix up ideas from different problems. Nothing
  is checked by running code.
- **Text noise:** formulas and LaTeX can reduce embedding quality even after cleaning.
- **Scope:** no images, no interactive problems, no conversation memory between questions.
- **External dependency:** answer generation needs DIAL to be available. Embeddings run
  locally, so building the knowledge base and searching work offline.
- **Local compute:** the embedding model (~0.6B parameters) runs on CPU. Embedding the
  knowledge base takes tens of minutes the first time, so vectors are cached on disk.
- **Licensing:** the data is used for an educational, non-commercial project with
  attribution. The built knowledge base is not published.
