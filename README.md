task - 2:
python3 -m ingest.prepare_dataset

task - 4:
python3 -m scripts.embed_demo

Output:
Model: Qwen/Qwen3-Embedding-0.6B | dimension: 1024
0.6xx dijkstra
0.4xx bfs_grid
...
OK: the most similar document is the shortest-path problem.

task - 5
docker compose up -d
curl http://localhost:6333 # should return version info

python3 -m ingest.load_db #Load the data with one command, from the project root

Output:
Query: shortest path between two cities in a weighted graph
0.544 1319D Navigation System ['dfs and similar', 'graphs', 'shortest paths']
0.543 839C Journey ['dfs and similar', 'dp', 'graphs', 'probabilities', 'trees']
0.497 1081D Maximum Distance ['dsu', 'graphs', 'shortest paths', 'sortings']
INFO Embedded 1 new query texts in 0.1s (0 from cache)
INFO HTTP Request: POST http://localhost:6333/collections/cf_chunks/points/query "HTTP/1.1 200 OK"

Query: count subarrays whose sum is at most k
0.608 1593C Save More Mice ['binary search', 'greedy', 'greedy']
0.598 1692G 2^Sort ['data structures', 'dp', 'sortings', 'two pointers']
0.594 776C Molly's Chemicals ['binary search', 'brute force', 'data structures', 'implementation', 'math']
INFO Embedded 1 new query texts in 0.1s (0 from cache)
INFO HTTP Request: POST http://localhost:6333/collections/cf_chunks/points/query "HTTP/1.1 200 OK"

Query: check if a string can be rearranged into a palindrome
0.748 1063A Oh Those Palindromes ['constructive algorithms', 'strings']
0.661 1326D2 Prefix-Suffix Palindrome (Hard version) ['binary search', 'greedy', 'hashing', 'string suffix structures', 'strings']
0.640 835D Palindromic characteristics ['brute force', 'dp', 'hashing', 'strings']

Report saved to data/processed/load_report.json

task - 6
ollama pull qwen3:4b
ollama run qwen3:4b "hello"

python3 -m scripts.llm_smoke_test

task - 7
ollama list  
streamlit run app/streamlit_app.py. # A browser tab opens at http://localhost:8501.

Try it

Paste a short problem, for example: "Given an array of n integers, count pairs i < j with a[j] − a[i] = j − i."
Choose hint level 1, click Get hint, then try level 3 and compare the answers.
Take a screenshot for your README or a docs/ folder.

task - 8

Make sure everything is running:

docker compose up -d # Qdrant
curl http://localhost:6333/collections # cf_chunks should be listed (data from step 5)
ollama list

Quick test from the terminal:
python3 -m scripts.ask "Given an array a of n integers, count pairs i<j such that a[j]-a[i] = j-i" --level 2
python3 -m scripts.ask "same question" --level 2 --no-rag # compare without RAG

Run the UI:
streamlit run app/streamlit_app.py
