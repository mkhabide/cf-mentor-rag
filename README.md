## 🚀 Quick start

### Prerequisites

- Python 3.11+
- [Docker](https://www.docker.com/) (on Windows: Docker Desktop with WSL2)
- [Ollama](https://ollama.com/download)

### Installation

```bash
git clone <your-repo-url> cf-mentor-rag
cd cf-mentor-rag
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

### Run everything

```bash
docker compose up -d                    # 1. start Qdrant
ollama pull qwen3:4b                    # 2. download the LLM (once)
python3 -m ingest.prepare_dataset       # 3. build the dataset
python3 -m ingest.load_db               # 4. embed and load into Qdrant
streamlit run app/streamlit_app.py      # 5. open http://localhost:8501
```

---

## 🪜 Implementation steps

<details open>
<summary><b>Step 1: Project description</b></summary>

<br>

See **[PROJECT_DESCRIPTION.md](PROJECT_DESCRIPTION.md)**: main idea, concepts, design,
dataset concept, technical details, requirements and limitations.

</details>

<details open>
<summary><b>Step 2: Dataset</b></summary>

<br>

```bash
python3 -m ingest.prepare_dataset
```

Gathers ~1000 problems from `open-r1/codeforces`: rating 800–2000, with editorials,
non-interactive, duplicates removed, balanced across 3 rating groups × 13 tags (fixed seed).

📄 Output: `data/processed/problems.jsonl` · 📊 [`data/STATS.md`](data/STATS.md) ·
📘 [`data/README.md`](data/README.md)

</details>

<details open>
<summary><b>Step 3: Vector database (Qdrant)</b></summary>

<br>

```bash
docker compose up -d
curl http://localhost:6333              # returns version info
```

Dashboard: **http://localhost:6333/dashboard**

</details>

<details open>
<summary><b>Step 4: Embeddings client</b></summary>

<br>

```bash
python3 -m scripts.embed_demo
```

```text
Model: Qwen/Qwen3-Embedding-0.6B | dimension: 1024
  0.6xx  dijkstra
  0.4xx  bfs_grid
  ...
OK: the most similar document is the shortest-path problem.
```

`core/embeddings.py`: local model, 1024-dimension normalized vectors, separate
`embed_documents()` / `embed_query()` (with instruction), batching and disk cache.

</details>

<details open>
<summary><b>Step 5: Fill the database</b></summary>

<br>

```bash
python3 -m ingest.load_db               # chunk → embed → upload, one command
```

Sample searches run after loading:

```text
Query: shortest path between two cities in a weighted graph
  0.544   1319D  Navigation System        ['dfs and similar', 'graphs', 'shortest paths']
  0.543    839C  Journey                  ['dfs and similar', 'dp', 'graphs', 'probabilities', 'trees']
  0.497   1081D  Maximum Distance         ['dsu', 'graphs', 'shortest paths', 'sortings']

Query: count subarrays whose sum is at most k
  0.608   1593C  Save More Mice           ['binary search', 'greedy']
  0.598   1692G  2^Sort                   ['data structures', 'dp', 'sortings', 'two pointers']
  0.594    776C  Molly's Chemicals        ['binary search', 'brute force', 'data structures', 'implementation', 'math']

Query: check if a string can be rearranged into a palindrome
  0.748   1063A  Oh Those Palindromes     ['constructive algorithms', 'strings']
  0.661  1326D2  Prefix-Suffix Palindrome (Hard version)  ['binary search', 'greedy', 'hashing', 'string suffix structures', 'strings']
  0.640    835D  Palindromic characteristics  ['brute force', 'dp', 'hashing', 'strings']

Report saved to data/processed/load_report.json
```

> **Observation:** graph and string queries find clearly related problems. The abstract
> "count subarrays" query is matched less precisely, because statements describe _stories_,
> not algorithms. This is the main target for improvement in Task 2.

</details>

<details open>
<summary><b>Step 6: LLM client</b></summary>

<br>

```bash
ollama pull qwen3:4b
ollama run qwen3:4b "hello"             # quick check, Ctrl+D to exit
python3 -m scripts.llm_smoke_test
```

`core/llm.py`: local Ollama client with simple request → response (`ask()`, `complete()`),
8k context window, retries and clear error messages.

</details>

<details open>
<summary><b>Step 7: User interface</b></summary>

<br>

```bash
ollama list                             # qwen3:4b should be listed
streamlit run app/streamlit_app.py      # opens http://localhost:8501
```

**Try it:** paste _"Given an array of n integers, count pairs i < j with a[j] − a[i] = j − i"_,
choose hint level 1 → **Get hint**, then try level 3 and compare.

<!-- ![UI screenshot](docs/ui.png) -->

</details>

<details open>
<summary><b>Step 8: Full RAG system</b></summary>

<br>

Make sure everything is running:

```bash
docker compose up -d                    # Qdrant
curl http://localhost:6333/collections  # cf_chunks should be listed
ollama list                             # LLM is available
```

From the terminal:

```bash
python3 -m scripts.ask "Given an array a of n integers, count pairs i<j such that a[j]-a[i] = j-i" --level 2
python3 -m scripts.ask "Given an array a of n integers, count pairs i<j such that a[j]-a[i] = j-i" --level 2 --no-rag
```

In the UI:

```bash
streamlit run app/streamlit_app.py
```

| RAG stage                           | Implementation                                                                 |
| ----------------------------------- | ------------------------------------------------------------------------------ |
| UI                                  | Streamlit: question, hint level, k, similarity threshold, rating & tag filters |
| User input → embedding              | `Retriever` → `embedder.embed_query()`                                         |
| Vector search                       | `QdrantStore.search_statements()` + editorials by `problem_id`                 |
| Question + documents → LLM → answer | `prompts.build_messages()` → `OllamaLLM.complete()` → shown with sources       |

Each answer shows the **similar problems used** (links, tags, similarity) and a **Debug** panel
with the retrieved chunks and the full prompt sent to the LLM.

<!-- ![RAG answer](docs/rag_answer.png) -->

</details>

<details open>
<summary><b>Step 9: Demo video</b></summary>

<br>

🎬 [Watch the demo](#) <!-- add your video link -->

</details>

---

## ⚙️ Configuration (`.env`)

| Variable            | Default                  | Description                                 |
| ------------------- | ------------------------ | ------------------------------------------- |
| `OLLAMA_HOST`       | `http://localhost:11434` | Ollama server                               |
| `OLLAMA_MODEL`      | `qwen3:4b`               | chat model (must be pulled)                 |
| `OLLAMA_NUM_CTX`    | `8192`                   | context window, keep ≥ 8192 for RAG prompts |
| `OLLAMA_THINK`      | `false`                  | thinking mode for qwen3 models              |
| `QDRANT_URL`        | `http://localhost:6333`  | Qdrant server                               |
| `QDRANT_COLLECTION` | `cf_chunks`              | collection name                             |
| `RAG_TOP_K`         | `3`                      | problems retrieved per question             |
| `RAG_MIN_SCORE`     | `0.25`                   | minimum similarity to use a problem         |

## 🛠️ Troubleshooting

| Problem                              | Fix                                                          |
| ------------------------------------ | ------------------------------------------------------------ |
| `Connection refused` on port 6333    | `docker compose up -d`                                       |
| `Model 'qwen3:4b' is not downloaded` | `ollama pull qwen3:4b`                                       |
| Wrong vector size in Qdrant          | `python3 -m ingest.load_db --recreate`                       |
| `ModuleNotFoundError: core`          | run commands from the project root                           |
| Slow answers                         | normal on CPU. Use k = 1–2 or a smaller model (`qwen3:1.7b`) |

## ⚠️ Limitations

- Knowledge base covers ~1000 problems (rating 800–2000, English only).
- Statements describe stories, not algorithms, so vector search can miss problems with the same technique.
- A local 4B model is slower and weaker than cloud LLMs, and hints may contain mistakes.
- Spoiler control relies on prompt rules only.

## 📜 Credits

- Dataset: [`open-r1/codeforces`](https://huggingface.co/datasets/open-r1/codeforces) (attribution license).
  Problems and editorials belong to their [Codeforces](https://codeforces.com) authors.
- Models: [Qwen3-Embedding](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B), [Qwen3](https://ollama.com/library/qwen3) via Ollama.
