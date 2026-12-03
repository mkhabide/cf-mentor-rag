# CF Mentor dataset

The knowledge base of CF Mentor: Codeforces problems with their official editorials,
filtered, cleaned and annotated for retrieval.

## Source and license

- Gathered from the public Hugging Face dataset
  [`open-r1/codeforces`](https://huggingface.co/datasets/open-r1/codeforces) (train split).
- License: attribution license (the dataset card says ODC-By, the page metadata says CC BY 4.0).
  Problem statements and editorials belong to their Codeforces authors. Each record links to
  the original problem.
- Used for an educational, non-commercial project.

## How to rebuild

```bash
pip install datasets
python3 -m ingest.prepare_dataset            # ~1000 problems, seed 42
```

The script downloads the source data, filters it, samples a balanced subset with a fixed seed
and writes the files below. Running it again with the same seed gives the same result.

## Files

| File                       | Content                                                                |
| -------------------------- | ---------------------------------------------------------------------- |
| `processed/problems.jsonl` | one annotated problem per line, the source data for the knowledge base |
| `processed/stats.json`     | statistics in machine-readable form                                    |
| `STATS.md`                 | statistics as tables: rating groups, tags, dropped rows                |

## Selection rules

| Rule                                           | Why                                                 |
| ---------------------------------------------- | --------------------------------------------------- |
| Rating 800–2000                                | matches the target users (beginner to intermediate) |
| Editorial present, at least 200 characters     | editorials are the source for hints                 |
| Not interactive                                | interactive problems need a different kind of help  |
| Duplicates removed using `aliases`             | the same problem appears in Div. 1 and Div. 2       |
| Balanced sample over 3 rating groups × 13 tags | every technique and difficulty level is represented |

Target tags: greedy, math, implementation, dp, constructive algorithms, sortings,
binary search, brute force, graphs, strings, number theory, two pointers, data structures.

## Record fields (`problems.jsonl`)

| Field                           | Type                  | Description                                         |
| ------------------------------- | --------------------- | --------------------------------------------------- |
| `problem_id`                    | str                   | `contest_id` + `index`, e.g. `1520D`. Main key      |
| `source_id`                     | str                   | ID in `open-r1/codeforces`                          |
| `aliases`                       | list[str]             | other IDs of the same problem                       |
| `contest_id`, `index`           | str                   | contest number and problem letter                   |
| `title`                         | str                   | problem title                                       |
| `url`                           | str                   | link to the problem on Codeforces                   |
| `contest_name`                  | str                   | contest name                                        |
| `year`                          | int                   | contest year                                        |
| `rating`                        | int                   | difficulty rating                                   |
| `rating_group`                  | str                   | `800-1100`, `1200-1500` or `1600-2000`              |
| `tags`                          | list[str]             | all Codeforces tags of the problem                  |
| `target_tags`                   | list[str]             | tags from the target list above                     |
| `time_limit`, `memory_limit`    | float                 | seconds, megabytes                                  |
| `description`                   | str                   | statement text (cleaned)                            |
| `input_format`, `output_format` | str                   | input and output description (cleaned)              |
| `note`                          | str                   | explanation of the examples (cleaned, may be empty) |
| `examples`                      | list[{input, output}] | sample tests, kept as is                            |
| `editorial`                     | str                   | official solution explanation (cleaned)             |
