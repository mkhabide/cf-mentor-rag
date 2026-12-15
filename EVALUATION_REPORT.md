# CF Mentor: Evaluation and Improvement Report

This report shows how I measured the quality of CF Mentor, what I improved and how much it helped.

- **Part 1: Plan**: what I measure, why, and how (written before any changes).
- **Part 2: Baseline**: results of the original system.
- **Part 3: Improvements**: each change, why I chose it, and its results.
- **Part 4: Conclusions**.

---

## Part 1. Plan

### 1.1 How the system works (baseline)

1. The user pastes a problem or describes it.
2. The question is turned into a vector (Qwen3-Embedding-0.6B).
3. Qdrant finds the **3 most similar problems**. Only problem **statements** are searched.
4. The statements and official solutions (editorials) of these 3 problems are sent to the AI
   (Ollama, `qwen3:4b`) together with the question.
5. The AI writes a hint.

The knowledge base has about 1000 Codeforces problems with editorials.

### 1.2 What matters most

The hint is only as good as the problems that were found.

- Right problems found → the AI sees a solution of a similar problem → **good hint**.
- Wrong problems found → the AI sees unrelated solutions → **wrong or useless hint**.

So the most important part to measure and improve is **search**: does the system find the right problems?

### 1.3 Metrics I considered

| Group  | Metric                | What it shows                                       |
| ------ | --------------------- | --------------------------------------------------- |
| Search | **Hit Rate@k**        | how often the right problem is in the top k results |
| Search | **MRR**               | how high the right problem is in the list           |
| Search | Precision@k           | how many of the found problems are relevant         |
| Answer | Faithfulness          | is the hint based on the found solutions            |
| Answer | Hint-level compliance | does the hint avoid revealing too much              |
| System | Latency               | how long the user waits                             |

### 1.4 Metrics I chose

> **Update after the full baseline (see 2.4):** the main metric is now Hit Rate@3 on questions written
> in the user's own language (paraphrase + vague + typo). The reasons are explained in 2.3–2.4.

#### Main metric: Hit Rate@3

**The share of questions where the right problem is in the top 3 results.**

Example with 4 test questions:

| Question | Place of the right problem | Hit? |
| -------- | -------------------------- | :--: |
| Q1       | 1st                        |  ✅  |
| Q2       | 2nd                        |  ✅  |
| Q3       | 7th                        |  ❌  |
| Q4       | not found                  |  ❌  |

Hit Rate@3 = 2 / 4 = **0.50 (50%)**

**Why:** the system sends exactly **3** problems to the AI. This number shows how often the AI
gets the right solution to build a hint from.

#### Second metric: MRR@10

**A score for how high the right problem is.** 1st place = 1 point, 2nd = 1/2, 3rd = 1/3, …,
10th = 1/10, not in the top 10 = 0. The final score is the average over all questions.

For the example above: (1 + 1/2 + 1/7 + 0) / 4 = **0.41**

**Why:** Hit Rate is only yes or no. If a change moves the right problem from 7th to 4th place,
Hit Rate@3 stays the same, but MRR grows. So MRR shows progress that Hit Rate misses.

#### Why these two

- **Search is the weakest link.** A perfect AI cannot write a good hint from the wrong solution.
- **They are objective.** The right answer is known in advance, so I just count. No AI has to
  judge the answers, which would be slow and unreliable with a small local model.
- **They can be measured many times quickly**, for every change I try.

#### Extra numbers I watch (they must not get worse)

- Hit Rate@3 on questions that copy the original problem text (should stay near 100%).
- Hit Rate@1, @5, @10.
- Search time: should stay under 2 seconds.

### 1.5 Test questions

To test search, I need questions where **I know the right answer**.

**How:** I take a problem from the knowledge base and write questions about it in different
words. The right answer is that problem.

Example for the problem _"1063A Oh Those Palindromes"_:

| Type         | Example question                                                                          | Simulates                                  |
| ------------ | ----------------------------------------------------------------------------------------- | ------------------------------------------ |
| `paraphrase` | the same task told as a new story with different names                                    | the same task in another contest           |
| `vague`      | "I remember a problem about rearranging letters to get many palindromes"                  | the user remembers only the idea           |
| `technique`  | "Given a string, reorder its characters to maximize the number of palindromic substrings" | the user describes only the task, no story |
| `exact`      | the first sentences of the original statement                                             | the user pastes the original text          |
| `typo`       | a `paraphrase` with typing mistakes                                                       | careless typing                            |

**Main metric = only `paraphrase`, `vague` and `technique` questions.** Why:

- The knowledge base has only ~1000 of 10,000+ Codeforces problems. A real user's problem is
  usually **not** in it, and they describe it in **their own words**. The system must find a
  problem with the **same task, even if the story and words are different**.
- With `exact` questions the system is already almost perfect. They cannot show improvement,
  so I only use them as a check.

**Size:** 60 problems × 3 types = **180 questions** for the main metric, plus 60 `exact` and 60
`typo` for checks.

**Fair test:** the questions are written by a **different AI model** (`llama3.2:3b`) than the one
I may use later to improve the data (`qwen3:4b`). Otherwise both would use the same style of
words, and the score would look better than it really is. I also read ~20% of the questions by hand.

The question set is created **once** and used for **every** test, so results can be compared.

### 1.6 Conditions I test

| Condition            | Values                                    |
| -------------------- | ----------------------------------------- |
| Question type        | paraphrase, vague, technique, exact, typo |
| How many results (k) | 1, 3, 5, 10                               |
| Problem difficulty   | 800–1100, 1200–1500, 1600–2000            |
| Search time          | measured for every question               |

### 1.7 Goal and how I prove it is real

**Goal:** increase **Hit Rate@3 by at least 30%** compared to the baseline.
Example: from 0.40 to 0.52 or more (0.52 / 0.40 = 1.30).

**Is the gain real or luck?** The score depends a little on which questions happen to be in the
test set. To measure this natural variation:

1. **Confidence interval.** I randomly re-pick the questions 1000 times (bootstrap) and recompute
   the score. This gives a range, e.g. "0.40, most likely between 0.33 and 0.47".
2. **Before vs. after on the same questions.** The same re-picking is done for the difference
   between the old and new system. If the whole range of the difference is above zero, the gain
   is real.
3. **Stability check.** I run the baseline twice and on two halves of the question set to see
   how much the score changes without any improvement.

The goal counts as reached when the gain is **at least +30%** and **clearly bigger than the
natural variation**.

### 1.8 What I expect to improve, and how

**The main problem I expect: story vs. technique.**
Codeforces statements are written as **stories**: frogs, robots, shops. Users describe the
**task** or the **technique** ("count pairs in an array", "shortest path"). The baseline searches
only the stories, so a question with the same idea but different words may not match.

**Improvements, from cheapest to most expensive:**

| #   | Improvement                           | What it does                                                                                                                        | Why it should help                                                                  |
| --- | ------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| E1  | **Also search solutions**             | search the editorials too, not only the statements                                                                                  | editorials describe the task and the technique in plain words                       |
| E2  | **Annotate every problem with AI** ⭐ | an AI writes a short summary of each problem **without the story**, plus its key technique. These summaries are added to the search | the summaries use the same kind of words as the users, which removes the root cause |
| E3  | **Rewrite the user's question**       | before searching, the AI rewrites the question into the same story-free form                                                        | makes the question and the summaries even more alike                                |
| E4  | **Reranking**                         | take the top 20 results and sort them again with a more precise model                                                               | puts the right problem higher in the list                                           |

E2 is the main improvement because it targets the root cause. E3 and E4 are used if E2 is not enough.

**Not chosen: keyword search (BM25).** It finds texts with the **same words**. My problem is the
opposite: **different words for the same idea**. It would mostly help `exact` questions, which
already work.

### 1.9 Steps

1. Create the test questions: `python3 -m eval.build_eval_set`
2. Measure a version of the system: `python3 -m eval.run_eval --config <name>`
3. Compare with the baseline: `python3 -m eval.compare --base baseline --new <name>`

After each step, the results are added to this report.

---

## Part 2. Baseline

### 2.1 Pilot study: finding what to improve

Before building the full test system, I ran a small manual test (`eval/quick_check.py`) to see
**where** search fails. I wrote 27 questions about 9 problems that are in the knowledge base,
3 per problem (paraphrase, vague, technique), and checked the place of the right problem.

**Results**

| Type       | Questions |  Hit@1   | **Hit@3** |  MRR@10  |
| ---------- | :-------: | :------: | :-------: | :------: |
| paraphrase |     9     |   0.67   | **0.78**  |   0.72   |
| vague      |     9     |   0.22   | **0.56**  |   0.42   |
| technique  |     9     |   0.56   | **0.67**  |   0.65   |
| **all**    |  **27**   | **0.48** | **0.67**  | **0.60** |

**Place of the right problem, per question** (`>10` = not found in the top 10)

| Problem                          | Topic   | paraphrase | vague  | technique |
| -------------------------------- | ------- | :--------: | :----: | :-------: |
| 1063A Oh Those Palindromes       | strings |    ✅ 1    |  ✅ 2  |   ✅ 1    |
| 1326D2 Prefix-Suffix Palindrome  | strings |    ✅ 1    |  ✅ 1  |   ✅ 1    |
| 835D Palindromic characteristics | strings |    ✅ 1    |  ✅ 3  |   ✅ 2    |
| 776C Molly's Chemicals           | math    |    ✅ 2    |  ✅ 1  |   ✅ 1    |
| 839C Journey                     | trees   |    ✅ 1    |  ✅ 2  |   ✅ 1    |
| 1692G 2^Sort                     | arrays  |    ✅ 1    |  ❌ 7  |   ✅ 1    |
| 1319D Navigation System          | graphs  |    ✅ 1    | ❌ 10  |   ❌ 6    |
| 1081D Maximum Distance           | graphs  |   ❌ >10   |  ❌ 6  |   ❌ 5    |
| 1593C Save More Mice             | greedy  |   ❌ >10   | ❌ >10 |  ❌ >10   |

**What I learned**

1. **Distinctive words work.** Palindrome problems are found every time: "palindrome" is a rare
   word, so the question and the statement match.
2. **Shared vocabulary fails.** Graph problems all use "vertices, edges, path, distance". Search
   recognises _a graph problem_, but not _which one_. The same generic graph problems
   (813C The Tag Game, 862B Mahmoud and Ehab and the bipartiteness) appear for many different
   graph questions and push the right problem down.
3. **Short descriptions of the idea are the weakest (vague: 0.56).** A one-sentence summary of
   _what to compute_ does not match a long _story_. This is the story vs. idea gap from 1.8.
4. **The ranking is fragile.** The right problem often loses by about 0.01 in similarity
   (e.g. 0.607 vs 0.604), so a small extra signal can move it into the top 3.
5. **One problem was never found** (1593C), not even with its own story words. Its stored
   statement text should be checked for data-quality issues.

**Conclusion.** Failures happen when the question says **what to compute**, but the statement is a
story with generic words. The best candidates are E1 (editorials describe what is computed) and E2
(AI-written task + technique summaries, which separate similar problems better than stories).

**Limits of the pilot.** 27 questions is too few: one question changes the score by ~4 points.
I wrote the questions myself, knowing the problems, so they contain key words ("palindrome",
"power of k") more often than real users would. The pilot is used only to choose the direction;
the full test in 2.2 is used for the baseline and the 30% goal.

### 2.2 Full baseline measurement

Commands: `python3 -m eval.run_eval` and a second identical run
`python3 -m eval.run_eval --name baseline_run2` (stability check). The generated results follow.

<!-- auto:results-baseline:start -->

### Results: `baseline`

Strategy `baseline` · 300 questions · 2026-12-14 23:12

**Main metrics** (questions in the user's own language: paraphrase + vague + typo, n = 180)

| Metric         |  Value   | 95% interval |
| -------------- | :------: | :----------: |
| **Hit Rate@3** | **0.60** | 0.53 – 0.67  |
| **MRR@10**     | **0.52** | 0.45 – 0.58  |

Natural variation: Hit Rate@3 on two random halves of the questions = 0.61 and 0.59.  
Original kick-off set (paraphrase + vague + technique, n = 180): Hit Rate@3 = 0.70, MRR@10 = 0.62.

**By question type**

| Type              |  n  | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR@10 |
| ----------------- | :-: | :---: | :---: | :---: | :----: | :----: |
| paraphrase (main) | 60  | 0.43  | 0.65  | 0.68  |  0.78  |  0.55  |
| vague (main)      | 60  | 0.37  | 0.52  | 0.60  |  0.70  |  0.46  |
| typo (main)       | 60  | 0.42  | 0.63  | 0.73  |  0.80  |  0.54  |
| technique (check) | 60  | 0.80  | 0.93  | 0.93  |  0.97  |  0.86  |
| exact (check)     | 60  | 1.00  | 1.00  | 1.00  |  1.00  |  1.00  |

**By problem difficulty** (main questions)

| Rating    |  n  | Hit@3 | MRR@10 |
| --------- | :-: | :---: | :----: |
| 1200-1500 | 60  | 0.57  |  0.53  |
| 1600-2000 | 60  | 0.65  |  0.57  |
| 800-1100  | 60  | 0.58  |  0.45  |

**Search time:** median 241 ms · 95th percentile 632 ms

**Examples of misses** (72 main questions missed the top 3; first 8 shown)

| Question         | Right problem | Place | Found instead (top 3) |
| ---------------- | ------------- | :---: | --------------------- |
| 1776H-vague      | 1776H         |   5   | 807A, 722A, 1220C     |
| 930A-vague       | 930A          |  >10  | 1910C, 1553C, 1389C   |
| 1136C-paraphrase | 1136C         |   6   | 1703E, 1534A, 1863D   |
| 1136C-vague      | 1136C         |   8   | 1413B, 1986B, 1439A2  |
| 1136C-typo       | 1136C         |  >10  | 1703E, 1534A, 1863D   |
| 1553D-paraphrase | 1553D         |  10   | 1397A, 1759A, 765B    |
| 1553D-vague      | 1553D         |   5   | 1137B, 1203D2, 825D   |
| 1553D-typo       | 1553D         |   8   | 1397A, 1759A, 765B    |

<!-- auto:results-baseline:end -->

<!-- auto:results-baseline_run2:start -->

### Results: `baseline_run2`

Strategy `baseline` · 300 questions · 2026-12-14 23:14

**Main metrics** (questions in the user's own language: paraphrase + vague + typo, n = 180)

| Metric         |  Value   | 95% interval |
| -------------- | :------: | :----------: |
| **Hit Rate@3** | **0.60** | 0.53 – 0.67  |
| **MRR@10**     | **0.52** | 0.45 – 0.58  |

Natural variation: Hit Rate@3 on two random halves of the questions = 0.61 and 0.59.  
Original kick-off set (paraphrase + vague + technique, n = 180): Hit Rate@3 = 0.70, MRR@10 = 0.62.

**By question type**

| Type              |  n  | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR@10 |
| ----------------- | :-: | :---: | :---: | :---: | :----: | :----: |
| paraphrase (main) | 60  | 0.43  | 0.65  | 0.68  |  0.78  |  0.55  |
| vague (main)      | 60  | 0.37  | 0.52  | 0.60  |  0.70  |  0.46  |
| typo (main)       | 60  | 0.42  | 0.63  | 0.73  |  0.80  |  0.54  |
| technique (check) | 60  | 0.80  | 0.93  | 0.93  |  0.97  |  0.86  |
| exact (check)     | 60  | 1.00  | 1.00  | 1.00  |  1.00  |  1.00  |

**By problem difficulty** (main questions)

| Rating    |  n  | Hit@3 | MRR@10 |
| --------- | :-: | :---: | :----: |
| 1200-1500 | 60  | 0.57  |  0.53  |
| 1600-2000 | 60  | 0.65  |  0.57  |
| 800-1100  | 60  | 0.58  |  0.45  |

**Search time:** median 242 ms · 95th percentile 645 ms

**Examples of misses** (72 main questions missed the top 3; first 8 shown)

| Question         | Right problem | Place | Found instead (top 3) |
| ---------------- | ------------- | :---: | --------------------- |
| 1776H-vague      | 1776H         |   5   | 807A, 722A, 1220C     |
| 930A-vague       | 930A          |  >10  | 1910C, 1553C, 1389C   |
| 1136C-paraphrase | 1136C         |   6   | 1703E, 1534A, 1863D   |
| 1136C-vague      | 1136C         |   8   | 1413B, 1986B, 1439A2  |
| 1136C-typo       | 1136C         |  >10  | 1703E, 1534A, 1863D   |
| 1553D-paraphrase | 1553D         |  10   | 1397A, 1759A, 765B    |
| 1553D-vague      | 1553D         |   5   | 1137B, 1203D2, 825D   |
| 1553D-typo       | 1553D         |   8   | 1397A, 1759A, 765B    |

<!-- auto:results-baseline_run2:end -->

### 2.3 What the full baseline showed

First run (eval set v1, 300 questions):

| Question type                               | Hit@1 |  Hit@3   | Hit@10 |
| ------------------------------------------- | :---: | :------: | :----: |
| technique (bare task, no story)             | 0.80  | **0.93** |  0.97  |
| paraphrase (new story)                      | 0.43  | **0.65** |  0.78  |
| typo (paraphrase + mistakes)                | 0.42  | **0.63** |  0.80  |
| vague ("I remember…")                       | 0.37  | **0.52** |  0.70  |
| exact v1 (first ~25 words of the statement) | 0.32  | **0.50** |  0.68  |

1. **The system already understands task descriptions.** When the question states _what to
   compute_ ("find the largest team where skills differ by at most 5"), the right problem is in
   the top 3 in **93%** of cases. My kick-off hypothesis (technique questions are the weak spot)
   was **wrong**.
2. **It fails on the user's own language.** Stories, vague memories and typos are found only in
   52–65% of cases. In ~25% of them the right problem is not even in the top 10.
3. **Unique story words are mostly ignored.** Even _"Beppa … SwerChat"_ (a unique story) was not
   found from the opening sentences. The embedding is asked to look for "problems with the same
   technique", so text without a task gets matched poorly.
4. **Search is fully deterministic:** two runs gave identical results. The only "natural
   variation" comes from which questions are in the set, measured by the 95% interval
   (about ±0.07).
5. **I checked whether the LLM leaked story words into the questions.** Questions sharing ≥ 2 rare
   words with the statement are _not_ found more often (technique: 0.95 vs 0.90; vague: 0.44 vs
   0.62), so the high technique score is not caused by leaked words.

### 2.4 Decision: main metric re-scoped

With the kick-off main metric (paraphrase + vague + technique = **0.70**), +30% would mean **0.91**.
Technique questions are already at 0.93 and cannot grow, so the metric is dominated by a solved
case (ceiling effect).

**New main metric: Hit Rate@3 on questions in the user's own language: paraphrase + vague + typo**
(180 questions). **Baseline 0.60, goal ≥ 0.78.**

Why this is the valuable metric, not cherry-picking:

- CF Mentor's users are **stuck**. A user who can already write the bare task ("given an array,
  find the largest subset with differences ≤ 5") has mostly understood the problem. Stuck users
  paste the story or describe it in their own words, and that is where search fails.
- The decision is stated openly here, after the full baseline, with the numbers that caused it.
- The original kick-off number (paraphrase + vague + technique) is **still reported** in every
  result and comparison.
- Technique and exact questions remain **checks that must not get worse**.

### 2.5 Fixes to the test setup

| Problem found                                                                                                                       | Fix                                                                                                                                                                |
| ----------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Run 2 showed search time 3 ms instead of 173 ms: questions were cached after run 1, so it was not a real search                     | questions are no longer cached; every run measures real search time                                                                                                |
| "exact" (first ~25 words) contained only the setup of the story, not the task, so it did not simulate "the user pastes the problem" | "exact" = the **full statement** (text + input + output), as a user pastes it (eval set v2). Only this check type changed; the main-metric questions are unchanged |

The baseline was re-run on eval set v2 (results above, section `baseline`).

## Part 3. Improvements

### 3.1 Iteration 1: query rewriting

**Choice.** Before searching, a local LLM rewrites the user's question into a short, story-free
description of the task, and the search uses that description.

**Why this one.** The baseline (2.3) gives direct evidence: the search finds **93%** of problems
when the question is a task description, but only **52–65%** when it is a story, a vague memory or
has typos. Rewriting turns the weak case into the strong one. It is the "rephrasing input
queries" technique. This changes the order of the kick-off plan: query rewriting (E3 there) comes
first, because the data points to the query side, not the data side.

**Approach** (`core/query_rewriter.py`, `core/retriever.py`)

1. The question goes to the local LLM (`qwen3:4b`, temperature 0) with a fixed instruction:
   remove characters, names and places; describe only the abstract input and what to compute;
   fix spelling; if vague, write the most likely task; no solution.
2. The rewritten text is embedded and searched exactly like before.
3. Two variants are tested:
   - **`rewrite`**: search only with the rewritten question;
   - **`rewrite_fusion`**: search with **both** the original and the rewritten question (top 20 each)
     and merge the two lists with **Reciprocal Rank Fusion**. This keeps unique story words
     (e.g. _SwerChat_) that rewriting removes.
4. The question writer for the eval set (`llama3.2:3b`) is a different model from the rewriter
   (`qwen3:4b`), so the rewriter cannot just reproduce the test questions' wording.

**Cost.** One extra LLM call per question (expected 1–5 s on a laptop CPU). The search-time check
from 1.4 (≤ 2 s) does not hold for an LLM step, so it is replaced by a product check: the extra
time must stay small compared with generating the hint itself (10–60 s locally). Rewrites are
cached in the evaluation with their real LLM time, and that time is added to the measured
latency, so repeated runs still report the true cost.

**In the app.** Set `RAG_RETRIEVAL_MODE=rewrite` or `rewrite_fusion` in `.env`. The Debug panel
shows the rewritten question.

**Commands**

```bash
python3 -m eval.run_eval --strategy rewrite
python3 -m eval.compare --base baseline --new rewrite
python3 -m eval.run_eval --strategy rewrite_fusion
python3 -m eval.compare --base baseline --new rewrite_fusion
```

The generated results and comparisons follow.

<!-- auto:results-rewrite:start -->

### Results: `rewrite`

Strategy `rewrite` · 300 questions · 2026-12-15 00:39

**Main metrics** (questions in the user's own language: paraphrase + vague + typo, n = 180)

| Metric         |  Value   | 95% interval |
| -------------- | :------: | :----------: |
| **Hit Rate@3** | **0.44** | 0.36 – 0.51  |
| **MRR@10**     | **0.40** | 0.33 – 0.46  |

Natural variation: Hit Rate@3 on two random halves of the questions = 0.44 and 0.43.  
Original kick-off set (paraphrase + vague + technique, n = 180): Hit Rate@3 = 0.59, MRR@10 = 0.54.

**By question type**

| Type              |  n  | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR@10 |
| ----------------- | :-: | :---: | :---: | :---: | :----: | :----: |
| paraphrase (main) | 60  | 0.32  | 0.47  | 0.55  |  0.63  |  0.40  |
| vague (main)      | 60  | 0.35  | 0.50  | 0.58  |  0.65  |  0.44  |
| typo (main)       | 60  | 0.27  | 0.35  | 0.43  |  0.55  |  0.34  |
| technique (check) | 60  | 0.72  | 0.82  | 0.88  |  0.93  |  0.78  |
| exact (check)     | 60  | 0.92  | 0.98  | 0.98  |  0.98  |  0.95  |

**By problem difficulty** (main questions)

| Rating    |  n  | Hit@3 | MRR@10 |
| --------- | :-: | :---: | :----: |
| 1200-1500 | 60  | 0.45  |  0.41  |
| 1600-2000 | 60  | 0.48  |  0.43  |
| 800-1100  | 60  | 0.38  |  0.34  |

**Search time:** median 11710 ms · 95th percentile 18747 ms

**Examples of rewritten questions**

| Question         | Rewritten for search                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Place |
| ---------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :---: |
| 1776H-paraphrase | Okay, let's try to figure out this problem. The user wants me to rewrite their text as the core computational task in one or two sentences, following the rules. First, the original text talks about a city called Azura, the Council of Sages, guild members with unique IDs representing ranks. When a new member joins, their ID is inserted in descending order based on previous ranking. Then there are two lists: morning list sorted by morning rankings and evening list sorted by evening rankings. The Council wants to find the minimum number of members active between 10:00 and 2. No two members online at the same time, and no members online when the lists are updated. Hmm, the key points here are the two lists |   1   |
| 1776H-vague      | Okay, let's tackle this problem. The user mentioned a "SwerChat group chat problem with Beppa opening twice and observing members in different orders at 9:00 and 22:00". Hmm, first I need to parse this. First, "SwerChat" is probably a group chat name, so that's a name of a group. "Beppa" is a name here, maybe a person. The key points are "opening twice" and "observing members in different orders at 9:00 and 22:...". Wait, the time is 9:00 and 22:00, which is 9 AM and 10 PM. The                                                                                                                                                                                                                                      |   7   |
| 1776H-typo       | Okay, let's tackle this problem. The user wants me to rewrite their text into a core computational task following specific rules. First, I need to understand what they're asking. The original text is a bit messy with typos. Let me read through it again. It talks about a city called Azura, the Council of ages, gulid members (probably "guild" members?), unique IDs representing rank. When a new member joins, their ID is inserted into the list in descending order based on previous ranking. Then there are two lists: morning list sorted by morning ranking, evening list sorted by evening ranking. The Council wants the minimum number of members active between 10:00 and 2:00 (wait, the                           |   1   |
| 930A-paraphrase  | Okay, let's tackle this problem. The user wants me to rewrite their text as the core computational task in one or two sentences, following specific rules. First, I need to remove all the story elements. The original text talks about a "mystical Forest of Whispers," "ancient Tree of Life," "50,000 nodes," "glowing crystal," "radiate energy," "shift in a predetermined sequence," "collecting crystals," "extinguish each other when two or more in the same node," and "calculate the total number of crystals collected from the first node during the annual Harvest of the Ancients." So, the key points here are: there are 50,0.00                                                                                      |  >10  |
| 930A-vague       | Okay, let's see. The user wrote: "apple tree rolling down branches annihilating apples". Hmm, I need to rewrite this as the core computational task in one or two sentences. First, I should remove all the story elements. So "apple tree", "rolling down branches", "annihilating apples" – these are all part of a story. The task is to find the abstract input and what must be computed. Wait, the problem says to fix spelling mistakes. Let me check the original text. The user's text is "apple tree rolling down branches annihilating apples". Maybe "annihilating" is a typo? Like maybe "annihilating" should be "annihilating" but in competitive programming terms, perhaps                                             |  >10  |

**Examples of misses** (101 main questions missed the top 3; first 8 shown)

| Question         | Right problem | Place | Found instead (top 3) |
| ---------------- | ------------- | :---: | --------------------- |
| 1776H-vague      | 1776H         |   7   | 722A, 1493B, 807A     |
| 930A-paraphrase  | 930A          |  >10  | 904C, 747E, 713A      |
| 930A-vague       | 930A          |  >10  | 1251A, 1688C, 1560E   |
| 930A-typo        | 930A          |   8   | 1107B, 747E, 1811E    |
| 1136C-typo       | 1136C         |  >10  | 1703E, 1534A, 1881C   |
| 1195D1-typo      | 1195D1        |   7   | 1573A, 1932E, 991E    |
| 1553D-paraphrase | 1553D         |  >10  | 1537E1, 1251A, 774K   |
| 1553D-typo       | 1553D         |  >10  | 1251A, 1389C, 1840A   |

<!-- auto:results-rewrite:end -->

<!-- auto:compare-rewrite-vs-baseline:start -->

### Comparison: `rewrite` vs `baseline`

| Main metric                       | Base | New  | Change | Relative | 95% interval of change |
| --------------------------------- | :--: | :--: | :----: | :------: | :--------------------: |
| **Hit Rate@3**                    | 0.60 | 0.44 | -0.16  | **-27%** |     -0.23 … -0.10      |
| MRR@10                            | 0.52 | 0.40 | -0.12  |   -23%   |     -0.17 … -0.07      |
| Hit Rate@3, original kick-off set | 0.70 | 0.59 | -0.11  |   -15%   |     -0.16 … -0.05      |

Main metric = questions in the user's own language (paraphrase + vague + typo).

Relative gain of Hit Rate@3, 95% interval: -37% … -17%. Share of bootstrap samples with no gain: 1.000.

Questions moved into the top 3: **7** · moved out of the top 3: **36** (of 180).

❌ **Significantly worse than the base**: the whole 95% interval of the change is below zero.

**By question type (Hit Rate@3)**

| Type       |  n  | Base | New  | Relative |
| ---------- | :-: | :--: | :--: | :------: |
| paraphrase | 60  | 0.65 | 0.47 |   -28%   |
| vague      | 60  | 0.52 | 0.50 |   -3%    |
| typo       | 60  | 0.63 | 0.35 |   -45%   |
| technique  | 60  | 0.93 | 0.82 |   -12%   |
| exact      | 60  | 1.00 | 0.98 |   -2%    |

**Search time p95:** 632 ms → 18747 ms

<!-- auto:compare-rewrite-vs-baseline:end -->

### 3.2 Why iteration 1 failed

**Result.** Hit Rate@3 on the main questions dropped from **0.60 to 0.44 (−27%)**. The whole 95%
interval of the change (−0.23 … −0.10) is below zero, so the system became **reliably worse**,
not just unlucky. 36 questions dropped out of the top 3, and only 7 moved in. The average
rewrite took **12 s**.

**Cause: an implementation defect, not the idea.** I read the rewritten questions stored for all
302 rewrites. **Every one of them** was the beginning of the model's own reasoning instead of a
task description, for example:

| User question (start)                                                                      | What was used for search                                                                                                                                                              |
| ------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| _In the mystical Forest of Whispers, the ancient Tree of Life produces a glowing crystal…_ | _Okay, let's tackle this problem. The user wants me to rewrite their text as the core computational task in one or two sentences, following specific rules. First, I need to remove…_ |
| _On the planet Zoravth, the infamous Timekeeer Zehpyr…_ (typo)                             | _We are given a text that describes a problem on a planet. We need to extract the core computational task. Steps: 1. Remove all story elements…_                                      |

`qwen3:4b` has a "thinking" mode. It was not switched off for this call, so the model started
reasoning in plain text, and the 150-token limit cut it before any answer. The search then
looked for problems similar to _"Okay, let's tackle this problem…"_. This also explains the 12 s
per rewrite: the model was generating long reasoning.

This explains the pattern of the results:

- **typo** lost the most (−45%): the reasoning text copies the misspelled story, and the
  original wording that still worked partly was replaced;
- **exact** barely changed (1.00 → 0.98): reasoning about a full statement quotes a lot of it,
  so the right problem was still found.

The second variant of iteration 1 (`rewrite_fusion`) was also run with the same broken rewrites
(`eval/results/rewrite_fusion.json`): Hit Rate@3 = **0.55**. It lost less than `rewrite` (0.44)
because it still searches with the original question too, and the broken list only adds noise.
It is not analysed further, because it measures the same broken text.

**So iteration 1 did not test the hypothesis**: the search never received a task description.
The evidence for the idea from the baseline is unchanged: questions written as task
descriptions are found in **93%** of cases.

**What I learned for the next attempt**

1. The output of an LLM step must be **checked before it is used**. One look at a few rewrites
   would have shown the problem before the full run.
2. A rewrite must **never be worse than no rewrite**: if the output is not a valid task, the
   original question should be used.

### 3.3 Iteration 2: query rewriting, fixed

**First fix attempt (v2), stopped after 3 rewrites.** I switched thinking off (`think=False` and
`/no_think`), required a one-line answer `TASK: …`, added an output check and a fallback to the
original question. Before running the full test, I inspected the first rewrites, as planned in
3.2. They were still reasoning text. The check even accepted `TASK: <the task description>`, a
placeholder the model copied from my instruction while reasoning about it.

**Real cause.** In Ollama, `qwen3:4b` is the **thinking-only** model Qwen3-4B-Thinking-2507. It
always reasons before answering and ignores both switches. So the problem was the **choice of
model** for this step, not the instruction.

**Final fix (v3)** (`core/query_rewriter.py`)

| Problem                             | Fix                                                                                                                                                  |
| ----------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| thinking-only model                 | rewriting uses the **non-thinking** `qwen3:4b-instruct-2507-q4_K_M` (same size, answers directly). The hint generator is unchanged                   |
| free-form answer                    | the answer must be one line `TASK: …`; the instruction includes an example                                                                           |
| no output check                     | the answer is validated: no reasoning text ("Okay, let's…", "We are given…"), no placeholders like `<task description>`, not empty, at most 80 words |
| a bad rewrite replaced the question | **fallback:** if the check fails, the original question is used                                                                                      |

The validator rejects **all 302** stored v1 outputs and the v2 placeholders. Every result now also
reports how many questions fell back to the original. The rewriting model (Qwen) is still
different from the model that wrote the test questions (`llama3.2:3b`).

The approach, the two variants (`rewrite`, `rewrite_fusion`), the eval set and the metrics are
unchanged from 3.1, so the results are directly comparable.

**Commands**

```bash
ollama pull qwen3:4b-instruct-2507-q4_K_M
python3 -m eval.run_eval --strategy rewrite --name rewrite_v3
python3 -m eval.compare --base baseline --new rewrite_v3
python3 -m eval.run_eval --strategy rewrite_fusion --name rewrite_fusion_v3
python3 -m eval.compare --base baseline --new rewrite_fusion_v3
```

The generated results and comparisons follow.

<!-- auto:results-rewrite_v3:start -->

### Results: `rewrite_v3`

Strategy `rewrite` · 300 questions · 2026-12-15 01:22

**Main metrics** (questions in the user's own language: paraphrase + vague + typo, n = 180)

| Metric         |  Value   | 95% interval |
| -------------- | :------: | :----------: |
| **Hit Rate@3** | **0.58** | 0.51 – 0.65  |
| **MRR@10**     | **0.52** | 0.45 – 0.58  |

Natural variation: Hit Rate@3 on two random halves of the questions = 0.53 and 0.62.  
Original kick-off set (paraphrase + vague + technique, n = 180): Hit Rate@3 = 0.69, MRR@10 = 0.62.

**By question type**

| Type              |  n  | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR@10 |
| ----------------- | :-: | :---: | :---: | :---: | :----: | :----: |
| paraphrase (main) | 60  | 0.45  | 0.63  | 0.68  |  0.72  |  0.54  |
| vague (main)      | 60  | 0.40  | 0.53  | 0.62  |  0.73  |  0.50  |
| typo (main)       | 60  | 0.42  | 0.57  | 0.65  |  0.73  |  0.51  |
| technique (check) | 60  | 0.75  | 0.90  | 0.92  |  0.95  |  0.83  |
| exact (check)     | 60  | 0.92  | 0.98  | 1.00  |  1.00  |  0.95  |

**By problem difficulty** (main questions)

| Rating    |  n  | Hit@3 | MRR@10 |
| --------- | :-: | :---: | :----: |
| 1200-1500 | 60  | 0.60  |  0.53  |
| 1600-2000 | 60  | 0.63  |  0.57  |
| 800-1100  | 60  | 0.50  |  0.45  |

**Search time:** median 4305 ms · 95th percentile 8350 ms

**Rewriter:** 300 questions rewritten · 0 fell back to the original question · statuses: ok 300

**Examples of rewritten questions**

| Question         | Rewritten for search                                                                                                                                                                                                                                                 | Place |
| ---------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :---: |
| 1776H-paraphrase | Given two sorted lists of IDs representing morning and evening rankings, find the minimum number of distinct IDs that appear in both lists, assuming no member is online at the same time and lists are updated only at specific times.                              |   1   |
| 1776H-vague      | Given two observation sequences of members in a group chat at two different times, determine if the same member opened the chat twice and identify the order of members observed at each time.                                                                       |   4   |
| 1776H-typo       | Given two sorted lists of IDs representing member rankings at morning and evening, find the minimum number of distinct members present in both lists, assuming no member is online at the same time and lists are updated only when members are active.              |   1   |
| 930A-paraphrase  | Given a sequence of 50,000 node states, each initially containing one crystal, determine the total number of crystals that remain after pairwise annihilation when two or more crystals occupy the same node, focusing only on the first node's final crystal count. |   1   |
| 930A-vague       | Given a sequence of apples on a tree branch, each second one apple is removed and the branch rolls down; determine the number of apples that survive until the end of the process.                                                                                   |   1   |

**Examples of misses** (76 main questions missed the top 3; first 8 shown)

| Question         | Right problem | Place | Found instead (top 3) |
| ---------------- | ------------- | :---: | --------------------- |
| 1776H-vague      | 1776H         |   4   | 807A, 1681A, 1220C    |
| 1136C-paraphrase | 1136C         |  >10  | 1703E, 1534A, 1863D   |
| 1136C-vague      | 1136C         |   7   | 1413B, 1986B, 1439A2  |
| 1136C-typo       | 1136C         |   9   | 1863D, 1703E, 1534A   |
| 1553D-paraphrase | 1553D         |  >10  | 1688C, 1537E1, 1095A  |
| 1553D-vague      | 1553D         |   8   | 1005B, 1203D2, 1137B  |
| 1553D-typo       | 1553D         |  >10  | 1688C, 1537E1, 1095A  |
| 1316B-vague      | 1316B         |   7   | 1616B, 1805B, 1063A   |

<!-- auto:results-rewrite_v3:end -->

<!-- auto:compare-rewrite_v3-vs-baseline:start -->

### Comparison: `rewrite_v3` vs `baseline`

| Main metric                       | Base | New  | Change | Relative | 95% interval of change |
| --------------------------------- | :--: | :--: | :----: | :------: | :--------------------: |
| **Hit Rate@3**                    | 0.60 | 0.58 | -0.02  | **-4%**  |     -0.08 … +0.03      |
| MRR@10                            | 0.52 | 0.52 | +0.00  |   +0%    |     -0.05 … +0.05      |
| Hit Rate@3, original kick-off set | 0.70 | 0.69 | -0.01  |   -2%    |     -0.06 … +0.03      |

Main metric = questions in the user's own language (paraphrase + vague + typo).

Relative gain of Hit Rate@3, 95% interval: -13% … +6%. Share of bootstrap samples with no gain: 0.788.

Questions moved into the top 3: **15** · moved out of the top 3: **19** (of 180).

❌ **No reliable change**: the 95% interval includes zero (could be luck).

**By question type (Hit Rate@3)**

| Type       |  n  | Base | New  | Relative |
| ---------- | :-: | :--: | :--: | :------: |
| paraphrase | 60  | 0.65 | 0.63 |   -3%    |
| vague      | 60  | 0.52 | 0.53 |   +3%    |
| typo       | 60  | 0.63 | 0.57 |   -11%   |
| technique  | 60  | 0.93 | 0.90 |   -4%    |
| exact      | 60  | 1.00 | 0.98 |   -2%    |

**Search time p95:** 632 ms → 8350 ms

<!-- auto:compare-rewrite_v3-vs-baseline:end -->

<!-- auto:results-rewrite_fusion_v3:start -->

### Results: `rewrite_fusion_v3`

Strategy `rewrite_fusion` · 300 questions · 2026-12-15 01:27

**Main metrics** (questions in the user's own language: paraphrase + vague + typo, n = 180)

| Metric         |  Value   | 95% interval |
| -------------- | :------: | :----------: |
| **Hit Rate@3** | **0.57** | 0.50 – 0.64  |
| **MRR@10**     | **0.53** | 0.46 – 0.59  |

Natural variation: Hit Rate@3 on two random halves of the questions = 0.57 and 0.58.  
Original kick-off set (paraphrase + vague + technique, n = 180): Hit Rate@3 = 0.68, MRR@10 = 0.63.

**By question type**

| Type              |  n  | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR@10 |
| ----------------- | :-: | :---: | :---: | :---: | :----: | :----: |
| paraphrase (main) | 60  | 0.43  | 0.60  | 0.68  |  0.77  |  0.54  |
| vague (main)      | 60  | 0.40  | 0.53  | 0.63  |  0.75  |  0.50  |
| typo (main)       | 60  | 0.45  | 0.58  | 0.70  |  0.78  |  0.55  |
| technique (check) | 60  | 0.77  | 0.92  | 0.95  |  0.97  |  0.84  |
| exact (check)     | 60  | 1.00  | 1.00  | 1.00  |  1.00  |  1.00  |

**By problem difficulty** (main questions)

| Rating    |  n  | Hit@3 | MRR@10 |
| --------- | :-: | :---: | :----: |
| 1200-1500 | 60  | 0.58  |  0.50  |
| 1600-2000 | 60  | 0.62  |  0.60  |
| 800-1100  | 60  | 0.52  |  0.49  |

**Search time:** median 4456 ms · 95th percentile 8883 ms

**Rewriter:** 300 questions rewritten · 0 fell back to the original question · statuses: ok 300

**Examples of rewritten questions**

| Question         | Rewritten for search                                                                                                                                                                                                                                                 | Place |
| ---------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :---: |
| 1776H-paraphrase | Given two sorted lists of IDs representing morning and evening rankings, find the minimum number of distinct IDs that appear in both lists, assuming no member is online at the same time and lists are updated only at specific times.                              |   1   |
| 1776H-vague      | Given two observation sequences of members in a group chat at two different times, determine if the same member opened the chat twice and identify the order of members observed at each time.                                                                       |   3   |
| 1776H-typo       | Given two sorted lists of IDs representing member rankings at morning and evening, find the minimum number of distinct members present in both lists, assuming no member is online at the same time and lists are updated only when members are active.              |   1   |
| 930A-paraphrase  | Given a sequence of 50,000 node states, each initially containing one crystal, determine the total number of crystals that remain after pairwise annihilation when two or more crystals occupy the same node, focusing only on the first node's final crystal count. |   1   |
| 930A-vague       | Given a sequence of apples on a tree branch, each second one apple is removed and the branch rolls down; determine the number of apples that survive until the end of the process.                                                                                   |   7   |

**Examples of misses** (77 main questions missed the top 3; first 8 shown)

| Question         | Right problem | Place | Found instead (top 3) |
| ---------------- | ------------- | :---: | --------------------- |
| 930A-vague       | 930A          |   7   | 1910C, 1428B, 1932E   |
| 1136C-paraphrase | 1136C         |  10   | 1703E, 1534A, 1863D   |
| 1136C-vague      | 1136C         |   8   | 1413B, 1986B, 1439A2  |
| 1136C-typo       | 1136C         |  >10  | 1703E, 1863D, 1534A   |
| 1553D-paraphrase | 1553D         |  >10  | 1579A, 1397A, 1688C   |
| 1553D-vague      | 1553D         |   4   | 1137B, 1203D2, 825D   |
| 1553D-typo       | 1553D         |  >10  | 1579A, 1397A, 1688C   |
| 1379B-typo       | 1379B         |   5   | 1511B, 1790B, 932B    |

<!-- auto:results-rewrite_fusion_v3:end -->

<!-- auto:compare-rewrite_fusion_v3-vs-baseline:start -->

### Comparison: `rewrite_fusion_v3` vs `baseline`

| Main metric                       | Base | New  | Change | Relative | 95% interval of change |
| --------------------------------- | :--: | :--: | :----: | :------: | :--------------------: |
| **Hit Rate@3**                    | 0.60 | 0.57 | -0.03  | **-5%**  |     -0.08 … +0.02      |
| MRR@10                            | 0.52 | 0.53 | +0.01  |   +2%    |     -0.03 … +0.04      |
| Hit Rate@3, original kick-off set | 0.70 | 0.68 | -0.02  |   -2%    |     -0.06 … +0.02      |

Main metric = questions in the user's own language (paraphrase + vague + typo).

Relative gain of Hit Rate@3, 95% interval: -13% … +4%. Share of bootstrap samples with no gain: 0.875.

Questions moved into the top 3: **9** · moved out of the top 3: **14** (of 180).

❌ **No reliable change**: the 95% interval includes zero (could be luck).

**By question type (Hit Rate@3)**

| Type       |  n  | Base | New  | Relative |
| ---------- | :-: | :--: | :--: | :------: |
| paraphrase | 60  | 0.65 | 0.60 |   -8%    |
| vague      | 60  | 0.52 | 0.53 |   +3%    |
| typo       | 60  | 0.63 | 0.58 |   -8%    |
| technique  | 60  | 0.93 | 0.92 |   -2%    |
| exact      | 60  | 1.00 | 1.00 |   +0%    |

**Search time p95:** 632 ms → 8883 ms

<!-- auto:compare-rewrite_fusion_v3-vs-baseline:end -->

### 3.4 Why query rewriting did not help

**Result of iteration 2.** The rewriter now works technically: all 300 rewrites passed the check,
at ~3.8 s each. But neither variant improved search:

| Version             | Hit Rate@3 (main) | Change | 95% interval of change |
| ------------------- | :---------------: | :----: | :--------------------: |
| baseline            |       0.60        |        |                        |
| `rewrite_v3`        |       0.58        |  −4%   |     −0.08 … +0.03      |
| `rewrite_fusion_v3` |       0.57        |  −5%   |     −0.08 … +0.02      |

Both changes are within normal variation, so there is **no reliable effect**.

**Question-by-question analysis** (baseline vs `rewrite_v3`, main questions)

| Type       | Found by both | Only by baseline | Only by rewrite | Found by either (top 3) | Found by either (top 10) |
| ---------- | :-----------: | :--------------: | :-------------: | :---------------------: | :----------------------: |
| paraphrase |      33       |        6         |        5        |          0.73           |           0.82           |
| vague      |      27       |        4         |        5        |          0.60           |           0.75           |
| typo       |      29       |        9         |        5        |          0.72           |           0.85           |
| **all**    |               |                  |                 |        **0.68**         |         **0.81**         |

**Why**

1. **Rewriting finds mostly the same problems** as the original question. Even a perfect choice
   between the two lists would reach only **0.68** (+13%), so this direction cannot reach +30%.
   This is why fusion did not help either: there is little new for it to add.
2. **The rewrites lose information.** A 4B model reading a _retold_ story often guesses the task
   slightly wrong (e.g. _"find the minimum number of distinct IDs that appear in both lists"_, which
   is not the real task). The test's technique questions were written from the **original**
   statement, which is why they score 0.93. The hypothesis was right about the _form_ (task
   descriptions are found easily), but a small model cannot reliably recover the task from a
   disguised story.
3. **Typo questions got worse (−11%).** The rewriter fixes spelling, but it also changes words that
   the original question shared with the statement.
4. **Cost:** search time grew from 0.6 s to ~8 s (p95) because of the LLM call.

**Key observation for the next step.** With either method the right problem is in the **top 10
for 81%** of questions, but in the **top 3 for only 60%**. The problem is mostly **ranking**, not
finding: the right statement is usually close, but ranked below generic problems with similar
vocabulary (as seen in the pilot, 2.1).

### 3.5 Iteration 3: cross-encoder reranking

**Choice.** Keep the fast vector search, but take a **wider list of candidates (top 30)** and
**re-order** them with a **cross-encoder** model. Return the new top 3.

**Why this one**

- 3.4 shows the right problem is usually already among the candidates, just ranked too low.
  Reranking targets exactly that.
- The vector search turns the question and each statement into vectors **separately** and compares
  them. A cross-encoder reads the question **and** one full statement **together**, so it can see
  that two different stories ("dogs and a kennel" vs. "mice and a hole") describe the same
  sequence of operations and the same goal. This is a qualitatively different, more precise way to
  judge relevance.
- It does not depend on an LLM rewriting the question, so the information loss from 3.4 does not
  apply: the reranker reads the user's original words.

**Upper limit first.** A reranker can only re-order the candidates it receives. Before building
it, I measure how often the right problem is among the top 10 / 20 / 30 / 50 candidates
(`eval/candidate_recall.py`). That number is the best result reranking can reach.

**Approach** (`core/reranker.py`, `core/retriever.py`)

1. Vector search returns the top 30 statements (one per problem).
2. The cross-encoder `BAAI/bge-reranker-v2-m3` (free, local, Apache 2.0) scores each pair
   _(user's original question, statement)_.
3. The candidates are sorted by that score, and the top 3 go to the hint generator.
4. Two variants:
   - **`rerank`**: candidates from the original question only (no LLM, faster);
   - **`rewrite_fusion_rerank`**: candidates from the original + rewritten question
     (more candidates, but includes the LLM time).

**Cost.** The cross-encoder reads 30 statements per question. Expected ~1–4 s on a laptop, without
any LLM call for `rerank`.

**In the app:** `RAG_RERANK=true` in `.env` (optionally `RAG_RERANK_DEPTH=30`).

**Commands**

```bash
python3 -m eval.candidate_recall
python3 -m eval.run_eval --strategy rerank
python3 -m eval.compare --base baseline --new rerank
python3 -m eval.run_eval --strategy rewrite_fusion_rerank
python3 -m eval.compare --base baseline --new rewrite_fusion_rerank
```

The generated results and comparisons follow.

<!-- auto:results-rerank:start -->

### Results: `rerank`

Strategy `rerank` · 300 questions · 2026-12-15 03:12

**Main metrics** (questions in the user's own language: paraphrase + vague + typo, n = 180)

| Metric         |  Value   | 95% interval |
| -------------- | :------: | :----------: |
| **Hit Rate@3** | **0.66** | 0.59 – 0.72  |
| **MRR@10**     | **0.59** | 0.53 – 0.65  |

Natural variation: Hit Rate@3 on two random halves of the questions = 0.70 and 0.61.  
Original kick-off set (paraphrase + vague + technique, n = 180): Hit Rate@3 = 0.78, MRR@10 = 0.74.

**By question type**

| Type              |  n  | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR@10 |
| ----------------- | :-: | :---: | :---: | :---: | :----: | :----: |
| paraphrase (main) | 60  | 0.43  | 0.63  | 0.75  |  0.85  |  0.56  |
| vague (main)      | 60  | 0.70  | 0.75  | 0.77  |  0.77  |  0.73  |
| typo (main)       | 60  | 0.35  | 0.58  | 0.63  |  0.72  |  0.48  |
| technique (check) | 60  | 0.92  | 0.97  | 0.97  |  0.97  |  0.94  |
| exact (check)     | 60  | 0.87  | 0.95  | 1.00  |  1.00  |  0.91  |

**By problem difficulty** (main questions)

| Rating    |  n  | Hit@3 | MRR@10 |
| --------- | :-: | :---: | :----: |
| 1200-1500 | 60  | 0.70  |  0.61  |
| 1600-2000 | 60  | 0.67  |  0.60  |
| 800-1100  | 60  | 0.60  |  0.56  |

**Search time:** median 17021 ms · 95th percentile 26548 ms

**Examples of misses** (62 main questions missed the top 3; first 8 shown)

| Question         | Right problem | Place | Found instead (top 3) |
| ---------------- | ------------- | :---: | --------------------- |
| 930A-vague       | 930A          |  >10  | 1669G, 1220C, 1932E   |
| 1136C-typo       | 1136C         |   6   | 1772B, 1980E, 1669G   |
| 1553D-paraphrase | 1553D         |   5   | 834B, 1800E2, 1610B   |
| 1553D-typo       | 1553D         |   5   | 834B, 1800E2, 1796A   |
| 926G-paraphrase  | 926G          |   4   | 1760E, 1800F, 1688B   |
| 1316B-paraphrase | 1316B         |   6   | 1076A, 1905C, 1616B   |
| 1316B-typo       | 1316B         |  >10  | 1821C, 1187B, 1076A   |
| 1560D-paraphrase | 1560D         |  >10  | 1159A, 713A, 816A     |

<!-- auto:results-rerank:end -->

<!-- auto:compare-rerank-vs-baseline:start -->

### Comparison: `rerank` vs `baseline`

| Main metric                       | Base | New  | Change | Relative | 95% interval of change |
| --------------------------------- | :--: | :--: | :----: | :------: | :--------------------: |
| **Hit Rate@3**                    | 0.60 | 0.66 | +0.06  | **+9%**  |     -0.03 … +0.14      |
| MRR@10                            | 0.52 | 0.59 | +0.07  |   +14%   |     -0.00 … +0.15      |
| Hit Rate@3, original kick-off set | 0.70 | 0.78 | +0.08  |   +12%   |     +0.02 … +0.16      |

Main metric = questions in the user's own language (paraphrase + vague + typo).

Relative gain of Hit Rate@3, 95% interval: -5% … +26%. Share of bootstrap samples with no gain: 0.115.

Questions moved into the top 3: **37** · moved out of the top 3: **27** (of 180).

❌ **No reliable change**: the 95% interval includes zero (could be luck).

**By question type (Hit Rate@3)**

| Type       |  n  | Base | New  | Relative |
| ---------- | :-: | :--: | :--: | :------: |
| paraphrase | 60  | 0.65 | 0.63 |   -3%    |
| vague      | 60  | 0.52 | 0.75 |   +45%   |
| typo       | 60  | 0.63 | 0.58 |   -8%    |
| technique  | 60  | 0.93 | 0.97 |   +4%    |
| exact      | 60  | 1.00 | 0.95 |   -5%    |

**Search time p95:** 632 ms → 26548 ms

<!-- auto:compare-rerank-vs-baseline:end -->

### 3.6 What reranking showed

**Upper limit measured before the run** (`eval/candidate_recall.py`, main questions):

| Candidates | Baseline | rewrite_fusion |
| ---------- | :------: | :------------: |
| top 3      |   0.60   |      0.57      |
| top 10     |   0.76   |      0.77      |
| top 20     |   0.83   |      0.83      |
| **top 30** | **0.86** |    **0.87**    |
| top 50     |   0.89   |      0.91      |

The right problem is in the top 30 for 86% of the questions, so reranking 30 candidates could reach
at most 0.86 (+43%). Rewriting adds almost no candidates (0.87 vs 0.86), so only the cheaper
`rerank` variant (no LLM) was run; `rewrite_fusion_rerank` was skipped (it would cost ~2 more hours
for at most +0.01 of candidates).

**Result of iteration 3 (`rerank`).** Hit Rate@3 **0.60 → 0.66 (+9%)**, interval −0.03 … +0.14, so not
yet reliable. On the original kick-off set (paraphrase + vague + technique) the gain **is** reliable:
0.70 → 0.78 (+12%, interval +0.02 … +0.16).

**The effect depends on the question length:**

| Type              | Words (median) | Baseline |     Rerank      | Found by **either** (top 3) |
| ----------------- | :------------: | :------: | :-------------: | :-------------------------: |
| vague             |       11       |   0.52   | **0.75 (+45%)** |            0.77             |
| paraphrase        |      ~98       | **0.65** |      0.63       |          **0.87**           |
| typo              |      ~98       | **0.63** |      0.58       |            0.78             |
| technique (check) |       37       |   0.93   |      0.97       |            0.97             |
| exact (check)     |      288       |   1.00   |      0.95       |            1.00             |
| **all main**      |                | **0.60** |    **0.66**     |          **0.81**           |

By length over all main questions: under 30 words 0.50 → **0.74**; 60–100 words 0.69 → 0.64;
over 100 words 0.59 → 0.55.

**Why**

1. **Short questions:** a one-sentence memory carries little information, and the vector search
   matches it to generic problems. The cross-encoder reads the whole statement against the question
   and finds the one that really matches. This is the qualitative gain expected in 3.5.
2. **Long story questions:** both texts are long stories. The cross-encoder also weighs how
   similar the _stories_ are, while the vector search was told to focus on the technique (see 1.1).
   So on long questions each method is right on different problems: for paraphrases they find
   **different** correct problems, and together they cover 0.87.
3. **The two signals are complementary.** Together they put the right problem in the top 3 for
   **0.81** of main questions, above the goal (0.78).

**Cost.** The cross-encoder reads 30 statements per question: median 17 s, p95 27 s on the
MacBook Air CPU. That is too slow for comfortable use and is addressed after the main metric (Part 4).

### 3.7 Iteration 4: combining vector search and reranker

**Choice.** Keep both signals: merge the **vector-search order** and the **cross-encoder order** of
the same 30 candidates with **Reciprocal Rank Fusion** (RRF). A problem that is high in either list,
or fairly high in both, ends up in the top 3.

**Why this one.** 3.6 shows that each method is right on different questions (short vs. long), and
that together they cover 0.81 of the main questions. RRF is the standard way to combine rankings
whose scores are not comparable (cosine similarity vs. cross-encoder logits).

**Avoiding overfitting.** The test set has been used for four iterations now, so tuning on it would
inflate the result. RRF is used **with its standard constant (k = 60) and equal weights, without
any tuning**. No routing rule by question length is fitted, although the data suggests one.

**Approach** (`core/retriever.py`, `core/reranker.py`)

1. Vector search returns the top 30 statements (same as `rerank`).
2. The cross-encoder scores them (same model and settings as iteration 3).
3. RRF merges the two orders; the top 3 go to the hint generator.
4. Cross-encoder scores are now cached on disk with their real time, so re-runs and variants do not
   recompute them, and the measured time still includes the real cost.

**In the app:** `RAG_RERANK=true` and `RAG_RERANK_FUSION=true` in `.env`.

**Commands**

```bash
python3 -m eval.run_eval --strategy rerank_fusion
python3 -m eval.compare --base baseline --new rerank_fusion
```

The generated results and comparisons follow.

<!-- auto:results-rerank_fusion:start -->

### Results: `rerank_fusion`

Strategy `rerank_fusion` · 300 questions · 2026-12-15 15:53

**Main metrics** (questions in the user's own language: paraphrase + vague + typo, n = 180)

| Metric         |  Value   | 95% interval |
| -------------- | :------: | :----------: |
| **Hit Rate@3** | **0.72** | 0.65 – 0.78  |
| **MRR@10**     | **0.64** | 0.58 – 0.70  |

Natural variation: Hit Rate@3 on two random halves of the questions = 0.74 and 0.69.  
Original kick-off set (paraphrase + vague + technique, n = 180): Hit Rate@3 = 0.81, MRR@10 = 0.74.

**By question type**

| Type              |  n  | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR@10 |
| ----------------- | :-: | :---: | :---: | :---: | :----: | :----: |
| paraphrase (main) | 60  | 0.57  | 0.75  | 0.82  |  0.88  |  0.67  |
| vague (main)      | 60  | 0.55  | 0.70  | 0.75  |  0.77  |  0.63  |
| typo (main)       | 60  | 0.52  | 0.70  | 0.77  |  0.85  |  0.63  |
| technique (check) | 60  | 0.88  | 0.97  | 0.97  |  0.97  |  0.92  |
| exact (check)     | 60  | 1.00  | 1.00  | 1.00  |  1.00  |  1.00  |

**By problem difficulty** (main questions)

| Rating    |  n  | Hit@3 | MRR@10 |
| --------- | :-: | :---: | :----: |
| 1200-1500 | 60  | 0.73  |  0.68  |
| 1600-2000 | 60  | 0.78  |  0.68  |
| 800-1100  | 60  | 0.63  |  0.57  |

**Search time:** median 14138 ms · 95th percentile 22655 ms

**Examples of misses** (51 main questions missed the top 3; first 8 shown)

| Question         | Right problem | Place | Found instead (top 3) |
| ---------------- | ------------- | :---: | --------------------- |
| 930A-vague       | 930A          |  >10  | 1932E, 1370C, 1910C   |
| 1136C-vague      | 1136C         |   4   | 1986B, 1980E, 1881C   |
| 1136C-typo       | 1136C         |   9   | 1534A, 1863D, 1772B   |
| 1553D-paraphrase | 1553D         |   5   | 834B, 1397A, 722B     |
| 1316B-typo       | 1316B         |   5   | 1616B, 1805B, 1844D   |
| 1560D-paraphrase | 1560D         |  >10  | 1791C, 1573A, 713A    |
| 1560D-typo       | 1560D         |  >10  | 1791C, 1202B, 1573A   |
| 964B-vague       | 964B          |  >10  | 1468D, 1315B, 1730A   |

<!-- auto:results-rerank_fusion:end -->

<!-- auto:compare-rerank_fusion-vs-baseline:start -->

### Comparison: `rerank_fusion` vs `baseline`

| Main metric                       | Base | New  | Change | Relative | 95% interval of change |
| --------------------------------- | :--: | :--: | :----: | :------: | :--------------------: |
| **Hit Rate@3**                    | 0.60 | 0.72 | +0.12  | **+19%** |     +0.06 … +0.18      |
| MRR@10                            | 0.52 | 0.64 | +0.12  |   +24%   |     +0.08 … +0.17      |
| Hit Rate@3, original kick-off set | 0.70 | 0.81 | +0.11  |   +15%   |     +0.06 … +0.16      |

Main metric = questions in the user's own language (paraphrase + vague + typo).

Relative gain of Hit Rate@3, 95% interval: +9% … +32%. Share of bootstrap samples with no gain: 0.000.

Questions moved into the top 3: **27** · moved out of the top 3: **6** (of 180).

⚠️ **Real gain, but below +30%.**

**By question type (Hit Rate@3)**

| Type       |  n  | Base | New  | Relative |
| ---------- | :-: | :--: | :--: | :------: |
| paraphrase | 60  | 0.65 | 0.75 |   +15%   |
| vague      | 60  | 0.52 | 0.70 |   +35%   |
| typo       | 60  | 0.63 | 0.70 |   +11%   |
| technique  | 60  | 0.93 | 0.97 |   +4%    |
| exact      | 60  | 1.00 | 1.00 |   +0%    |

**Search time p95:** 632 ms → 22655 ms

<!-- auto:compare-rerank_fusion-vs-baseline:end -->

### 3.8 What combining by rank showed

**Result of iteration 4 (`rerank_fusion`).** Hit Rate@3 **0.60 → 0.72 (+19%)**, 95% interval of the
change **+0.06 … +0.18**, so this is the **first reliable improvement**: 27 questions moved into the
top 3, 6 moved out. Every question type improved (paraphrase 0.65 → 0.75, vague 0.52 → 0.70,
typo 0.63 → 0.70), and the checks did not get worse (technique 0.97, exact 1.00). MRR@10 also
improved reliably (+24%). It is still below the goal (0.78).

**Headroom.** The right problem is among the 30 candidates for 86% of the questions, but in the top 3
for 72%. So the remaining loss is in **how the two signals are combined**.

**Why rank fusion leaves gain on the table.** RRF uses only the _positions_ in the two lists. If the
cross-encoder is very sure about one candidate (a big score gap) or barely prefers it (a tiny gap),
RRF treats both cases the same. The scores contain this confidence; the ranks do not.

To study this without re-running the slow cross-encoder for every idea, I exported the 30
candidates of every question with both scores (`eval/dump_candidates.py`, scores taken from the
cache) and compared combinations offline (`eval/fusion_analysis.py`).

### 3.9 Iteration 5: combining the two scores

**Choice.** For each question, **standardize** both scores over its 30 candidates (z-score: how far a
candidate is above or below the average candidate, in standard deviations) and add them with
**equal weights**. The 3 candidates with the highest sum go to the hint generator.

**Offline comparison** (`eval/fusion_analysis.py`, main questions, Hit Rate@3 by the weight of the
cross-encoder; 0 = vector search only, 1 = cross-encoder only)

| Weight of cross-encoder    | 0.0  | 0.2  | 0.3  | 0.4  | **0.5**  | 0.6  | 0.7  | 0.8  | 1.0  |
| -------------------------- | ---- | ---- | ---- | ---- | -------- | ---- | ---- | ---- | ---- |
| RRF (k = 60)               | 0.60 | 0.66 | 0.67 | 0.68 | 0.72     | 0.70 | 0.69 | 0.72 | 0.66 |
| **score fusion (z-score)** | 0.60 | 0.71 | 0.77 | 0.77 | **0.78** | 0.77 | 0.77 | 0.71 | 0.66 |

**Why this is not tuned to the test set**

1. **No fitted parameter.** Equal weights (0.5) is the natural default, the same choice as the
   untuned RRF in iteration 4.
2. **Not a knife-edge.** Any weight from 0.3 to 0.7 gives 0.77–0.78.
3. **The scaling method does not matter.** Min-max scaling instead of z-score gives the same 0.78.
4. **Cross-validation.** The weight was chosen on one half of the problems and measured on the other,
   unseen half (split by problem, repeated 20 times):

   | Family           | Out-of-sample Hit Rate@3 (mean, min – max) |
   | ---------------- | :----------------------------------------: |
   | RRF, k = 60      |             0.70 (0.67 – 0.72)             |
   | RRF, k = 10      |             0.71 (0.69 – 0.73)             |
   | **score fusion** |           **0.77 (0.75 – 0.78)**           |

   So the realistic out-of-sample estimate is **about 0.77 (+28%)**, and score fusion beats rank
   fusion in every repeat.

**By question type** (vector only / RRF / score fusion): paraphrase 0.65 / 0.75 / **0.82**,
vague 0.52 / 0.70 / **0.77**, typo 0.63 / 0.70 / **0.77**, technique 0.93 / 0.97 / 0.97,
exact 1.00 / 1.00 / 1.00.

**Speed vs. quality** (number of candidates the cross-encoder reads): 10 → 0.71, 20 → 0.75,
**30 → 0.78**. Fewer candidates make search faster, at a cost in quality.

**Approach** (`core/retriever.py`): same candidates and cross-encoder as iterations 3–4; only the
combination step changes (`rerank_fusion="score"`). The implementation was checked against the
offline analysis on the exported candidates: it gives exactly 0.656 / 0.717 / 0.783 for reranker
only / RRF / score fusion.

**In the app:** `RAG_RERANK=true` and `RAG_RERANK_FUSION=score` in `.env`.

**Commands** (fast: the cross-encoder scores come from the cache)

```bash
python3 -m eval.fusion_analysis
python3 -m eval.run_eval --strategy rerank_score_fusion
python3 -m eval.compare --base baseline --new rerank_score_fusion
```

The generated results and comparisons follow.

<!-- auto:results-rerank_score_fusion:start -->

### Results: `rerank_score_fusion`

Strategy `rerank_score_fusion` · 300 questions · 2026-12-15 16:11

**Main metrics** (questions in the user's own language: paraphrase + vague + typo, n = 180)

| Metric         |  Value   | 95% interval |
| -------------- | :------: | :----------: |
| **Hit Rate@3** | **0.78** | 0.72 – 0.84  |
| **MRR@10**     | **0.69** | 0.64 – 0.75  |

Natural variation: Hit Rate@3 on two random halves of the questions = 0.82 and 0.74.  
Original kick-off set (paraphrase + vague + technique, n = 180): Hit Rate@3 = 0.85, MRR@10 = 0.78.

**By question type**

| Type              |  n  | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR@10 |
| ----------------- | :-: | :---: | :---: | :---: | :----: | :----: |
| paraphrase (main) | 60  | 0.55  | 0.82  | 0.87  |  0.88  |  0.68  |
| vague (main)      | 60  | 0.73  | 0.77  | 0.77  |  0.78  |  0.75  |
| typo (main)       | 60  | 0.53  | 0.77  | 0.80  |  0.83  |  0.65  |
| technique (check) | 60  | 0.87  | 0.97  | 0.97  |  0.97  |  0.92  |
| exact (check)     | 60  | 0.98  | 1.00  | 1.00  |  1.00  |  0.99  |

**By problem difficulty** (main questions)

| Rating    |  n  | Hit@3 | MRR@10 |
| --------- | :-: | :---: | :----: |
| 1200-1500 | 60  | 0.80  |  0.66  |
| 1600-2000 | 60  | 0.82  |  0.76  |
| 800-1100  | 60  | 0.73  |  0.67  |

**Search time:** median 14078 ms · 95th percentile 22467 ms

**Examples of misses** (39 main questions missed the top 3; first 8 shown)

| Question         | Right problem | Place | Found instead (top 3) |
| ---------------- | ------------- | :---: | --------------------- |
| 930A-vague       | 930A          |  >10  | 1910C, 1669G, 1932E   |
| 1136C-typo       | 1136C         |  >10  | 1772B, 1534A, 1863D   |
| 1553D-paraphrase | 1553D         |   4   | 834B, 1800E2, 722B    |
| 1316B-typo       | 1316B         |   4   | 1821C, 1616B, 1799C   |
| 1560D-paraphrase | 1560D         |  >10  | 1159A, 1107D, 713A    |
| 1560D-typo       | 1560D         |  >10  | 1202B, 1107D, 1791C   |
| 964B-vague       | 964B          |  >10  | 1227D2, 756B, 1421D   |
| 954B-paraphrase  | 954B          |  >10  | 1746B, 1553C, 996A    |

<!-- auto:results-rerank_score_fusion:end -->

<!-- auto:compare-rerank_score_fusion-vs-baseline:start -->

### Comparison: `rerank_score_fusion` vs `baseline`

| Main metric                       | Base | New  | Change | Relative | 95% interval of change |
| --------------------------------- | :--: | :--: | :----: | :------: | :--------------------: |
| **Hit Rate@3**                    | 0.60 | 0.78 | +0.18  | **+31%** |     +0.12 … +0.24      |
| MRR@10                            | 0.52 | 0.69 | +0.18  |   +34%   |     +0.12 … +0.24      |
| Hit Rate@3, original kick-off set | 0.70 | 0.85 | +0.15  |   +21%   |     +0.09 … +0.21      |

Main metric = questions in the user's own language (paraphrase + vague + typo).

Relative gain of Hit Rate@3, 95% interval: +19% … +44%. Share of bootstrap samples with no gain: 0.000.

Questions moved into the top 3: **36** · moved out of the top 3: **3** (of 180).

✅ **Goal reached**: gain ≥ +30% and larger than natural variation.

**By question type (Hit Rate@3)**

| Type       |  n  | Base | New  | Relative |
| ---------- | :-: | :--: | :--: | :------: |
| paraphrase | 60  | 0.65 | 0.82 |   +26%   |
| vague      | 60  | 0.52 | 0.77 |   +48%   |
| typo       | 60  | 0.63 | 0.77 |   +21%   |
| technique  | 60  | 0.93 | 0.97 |   +4%    |
| exact      | 60  | 1.00 | 1.00 |   +0%    |

**Search time p95:** 632 ms → 22467 ms

<!-- auto:compare-rerank_score_fusion-vs-baseline:end -->

## Part 4. Conclusions

### 4.1 Summary of all iterations

Main metric: **Hit Rate@3 on questions in the user's own language** (paraphrase + vague + typo,
180 questions). Baseline **0.60**, goal **≥ 0.78 (+30%)**.

| #     | Version                   | What changed                                       | Hit Rate@3 |  Change  | Reliable? | Search time (p50) |
| ----- | ------------------------- | -------------------------------------------------- | :--------: | :------: | :-------: | :---------------: |
| –     | `baseline`                | vector search over statements                      |    0.60    |          |           |       0.2 s       |
| 1     | `rewrite`                 | LLM rewrites the question (broken: reasoning text) |    0.44    |   −27%   |   worse   |       12 s        |
| 2     | `rewrite_v3`              | rewriting fixed (non-thinking model, validation)   |    0.58    |   −4%    |    no     |       4.3 s       |
| 2     | `rewrite_fusion_v3`       | original + rewritten question, RRF                 |    0.57    |   −5%    |    no     |       4.5 s       |
| 3     | `rerank`                  | cross-encoder re-orders the top 30                 |    0.66    |   +9%    |    no     |       17 s        |
| 4     | `rerank_fusion`           | vector order + cross-encoder order, RRF            |    0.72    |   +19%   |    ✅     |       14 s        |
| **5** | **`rerank_score_fusion`** | **standardized scores, equal weights**             |  **0.78**  | **+31%** |    ✅     |       14 s        |

**Final result (iteration 5 vs. baseline, same 180 questions)**

| Metric                            | Baseline |  Final   | Relative | 95% interval of the change |
| --------------------------------- | :------: | :------: | :------: | :------------------------: |
| **Hit Rate@3** (main)             |   0.60   | **0.78** | **+31%** |       +0.12 … +0.24        |
| MRR@10 (main)                     |   0.52   |   0.69   |   +34%   |       +0.12 … +0.24        |
| Hit Rate@3, original kick-off set |   0.70   |   0.85   |   +21%   |       +0.09 … +0.21        |

- 36 questions moved into the top 3, 3 moved out. In no bootstrap sample was there no gain.
- Every main question type improved: vague **+48%** (0.52 → 0.77), paraphrase +26% (0.65 → 0.82),
  typo +21% (0.63 → 0.77).
- The checks did not get worse: technique 0.93 → 0.97, exact 1.00 → 1.00.

### 4.2 Was the goal reached?

**Yes, by the criterion set in 1.7:** the relative gain is **+31% (≥ +30%)**, and the whole 95% interval
of the change (+0.12 … +0.24) is above zero, so the gain is far larger than natural variation.
MRR@10, the second metric, also improved by +34%.

**How firm the +30% is, stated honestly:**

- The 95% interval of the _relative_ gain is +19% … +44%. The improvement is certainly real, but with
  180 questions the exact size cannot be pinned down more precisely than that.
- The final combination was found after four iterations on the same test set. To check for
  over-fitting, it uses **no fitted parameter** (equal weights), its result is stable for any weight
  from 0.3 to 0.7, and 2-fold cross-validation by problem gives **0.77 (+28%)** on unseen halves.
  The realistic expectation on new questions is therefore **about +28–31%**: at the goal, not far
  above it.

### 4.3 What I learned

1. **Measure before choosing.** The kick-off hypothesis (technique questions are the weak spot) was
   wrong (2.3). Without the full baseline I would have optimised a case that already worked (0.93).
2. **Check every LLM step before trusting a run.** Iteration 1 failed only because the model returned
   its reasoning instead of an answer. One look at a few outputs would have caught it; that check
   then caught the second problem (a thinking-only model) after 3 rewrites instead of 300.
3. **A small LLM cannot reliably recover the task from a disguised story.** Rewriting kept the
   form but lost information, so it found mostly the same problems (3.4).
4. **The bottleneck was ranking, not finding.** The right problem was already among the top 30
   candidates for 86% of questions (3.6). Measuring this upper limit first showed that reranking
   could reach the goal.
5. **Different models are right on different questions.** The cross-encoder is much better on short
   vague questions (+45%), the vector search on long stories. Combining them beats both.
6. **Combine scores, not only ranks.** Rank fusion loses how confident each model is. Adding
   standardized scores raised Hit Rate@3 from 0.72 to 0.78 with the same models and candidates (3.9).

### 4.4 Costs and limitations

- **Speed.** The cross-encoder reads 30 statements per question: search takes **~14 s (median)**
  instead of 0.2 s on the MacBook Air CPU, which breaks the 2 s search-time check from 1.4. The
  user waits for the hint anyway (10–60 s with the local LLM), but it is a noticeable delay.
  Options, measured offline (3.9): **20 candidates → 0.75 (+25%)** at about two thirds of the time,
  10 candidates → 0.71. On a GPU the same model would be much faster (not measured here).
- **Test set.** 60 problems, 300 questions, written by one LLM (`llama3.2:3b`) and spot-checked
  by hand. Real user questions may differ in style.
- **Repeated use of one test set.** Five iterations were evaluated on it. The risk of over-fitting is
  reduced by the untuned final setting and the cross-validation (4.2), but a fresh, independent test
  set would give the cleanest final estimate.
- **Only retrieval was measured.** The quality of the hints themselves (faithfulness, hint-level
  compliance) was not part of this work.

### 4.5 Final configuration

The app uses the final version with these `.env` settings:

```
RAG_RETRIEVAL_MODE=dense
RAG_RERANK=true
RAG_RERANK_FUSION=score
RAG_RERANK_DEPTH=30        # 20 for faster answers (quality 0.75 instead of 0.78)
```

### 4.6 Next steps

1. **Speed:** run the cross-encoder on the Apple GPU (MPS) or use a smaller reranker, and compare the
   time and quality with the same evaluation scripts.
2. **Fresh test set:** generate new questions with a different model to confirm the +30% without
   any reuse of the test set.
3. **Answer quality:** add generation metrics (faithfulness, hint-level compliance) with an
   LLM judge, now that the right problems reach the hint generator much more often.
