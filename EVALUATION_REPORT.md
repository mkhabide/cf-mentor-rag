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

| Metric | Value | 95% interval |
|---|:---:|:---:|
| **Hit Rate@3** | **0.60** | 0.53 – 0.67 |
| **MRR@10** | **0.52** | 0.45 – 0.58 |

Natural variation: Hit Rate@3 on two random halves of the questions = 0.61 and 0.59.  
Original kick-off set (paraphrase + vague + technique, n = 180): Hit Rate@3 = 0.70, MRR@10 = 0.62.

**By question type**

| Type | n | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR@10 |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| paraphrase (main) | 60 | 0.43 | 0.65 | 0.68 | 0.78 | 0.55 |
| vague (main) | 60 | 0.37 | 0.52 | 0.60 | 0.70 | 0.46 |
| typo (main) | 60 | 0.42 | 0.63 | 0.73 | 0.80 | 0.54 |
| technique (check) | 60 | 0.80 | 0.93 | 0.93 | 0.97 | 0.86 |
| exact (check) | 60 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |

**By problem difficulty** (main questions)

| Rating | n | Hit@3 | MRR@10 |
|---|:---:|:---:|:---:|
| 1200-1500 | 60 | 0.57 | 0.53 |
| 1600-2000 | 60 | 0.65 | 0.57 |
| 800-1100 | 60 | 0.58 | 0.45 |

**Search time:** median 241 ms · 95th percentile 632 ms

**Examples of misses** (72 main questions missed the top 3; first 8 shown)

| Question | Right problem | Place | Found instead (top 3) |
|---|---|:---:|---|
| 1776H-vague | 1776H | 5 | 807A, 722A, 1220C |
| 930A-vague | 930A | >10 | 1910C, 1553C, 1389C |
| 1136C-paraphrase | 1136C | 6 | 1703E, 1534A, 1863D |
| 1136C-vague | 1136C | 8 | 1413B, 1986B, 1439A2 |
| 1136C-typo | 1136C | >10 | 1703E, 1534A, 1863D |
| 1553D-paraphrase | 1553D | 10 | 1397A, 1759A, 765B |
| 1553D-vague | 1553D | 5 | 1137B, 1203D2, 825D |
| 1553D-typo | 1553D | 8 | 1397A, 1759A, 765B |
<!-- auto:results-baseline:end -->

<!-- auto:results-baseline_run2:start -->
### Results: `baseline_run2`

Strategy `baseline` · 300 questions · 2026-12-14 23:14

**Main metrics** (questions in the user's own language: paraphrase + vague + typo, n = 180)

| Metric | Value | 95% interval |
|---|:---:|:---:|
| **Hit Rate@3** | **0.60** | 0.53 – 0.67 |
| **MRR@10** | **0.52** | 0.45 – 0.58 |

Natural variation: Hit Rate@3 on two random halves of the questions = 0.61 and 0.59.  
Original kick-off set (paraphrase + vague + technique, n = 180): Hit Rate@3 = 0.70, MRR@10 = 0.62.

**By question type**

| Type | n | Hit@1 | Hit@3 | Hit@5 | Hit@10 | MRR@10 |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| paraphrase (main) | 60 | 0.43 | 0.65 | 0.68 | 0.78 | 0.55 |
| vague (main) | 60 | 0.37 | 0.52 | 0.60 | 0.70 | 0.46 |
| typo (main) | 60 | 0.42 | 0.63 | 0.73 | 0.80 | 0.54 |
| technique (check) | 60 | 0.80 | 0.93 | 0.93 | 0.97 | 0.86 |
| exact (check) | 60 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |

**By problem difficulty** (main questions)

| Rating | n | Hit@3 | MRR@10 |
|---|:---:|:---:|:---:|
| 1200-1500 | 60 | 0.57 | 0.53 |
| 1600-2000 | 60 | 0.65 | 0.57 |
| 800-1100 | 60 | 0.58 | 0.45 |

**Search time:** median 242 ms · 95th percentile 645 ms

**Examples of misses** (72 main questions missed the top 3; first 8 shown)

| Question | Right problem | Place | Found instead (top 3) |
|---|---|:---:|---|
| 1776H-vague | 1776H | 5 | 807A, 722A, 1220C |
| 930A-vague | 930A | >10 | 1910C, 1553C, 1389C |
| 1136C-paraphrase | 1136C | 6 | 1703E, 1534A, 1863D |
| 1136C-vague | 1136C | 8 | 1413B, 1986B, 1439A2 |
| 1136C-typo | 1136C | >10 | 1703E, 1534A, 1863D |
| 1553D-paraphrase | 1553D | 10 | 1397A, 1759A, 765B |
| 1553D-vague | 1553D | 5 | 1137B, 1203D2, 825D |
| 1553D-typo | 1553D | 8 | 1397A, 1759A, 765B |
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

## Part 4. Conclusions

_Written at the end._
