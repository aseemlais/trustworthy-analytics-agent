# Week 1, Task 7 — Retail agent evaluation

## Live evaluation results

The agent using Groq `openai/gpt-oss-120b` and built-in rules passed **15 of 16 held-out questions (93.75%)**. This is the primary generalization score. The reports below were reconstructed from the owner's per-question logs and verified with the evaluator. Owner review is pending for all 40 cases.

| Run | Passed | Accuracy | Tokens | Mean latency |
| --- | ---: | ---: | ---: | ---: |
| [Development](../evals/baseline-live-dev.json) | 22/24 | 91.67% | 6,314 | 891.9 ms |
| [Held-out test](../evals/baseline-live-test.json) | 15/16 | 93.75% | 5,814 | 885.8 ms |
| Original runs combined | 37/40 | 92.50% | 12,128 | 889.5 ms |
| [Separate retry](../evals/baseline-live-dev-q019-q024.json) | 2/2 | 100% | 960 | 852 ms |

Groq rate limits prevented q019 and q024 from completing during development. On retry the agent asked for clarification on q019 and refused the price change on q024. Counting the latest outcome per question gives 39/40 (97.5%). Keep this recovery figure separate from the original baseline. All attempts together used 13,088 recorded tokens.

The test split had no unavailable responses. Nine of ten answerable questions passed, as did both questions in each of the ambiguous, out-of-scope and unsafe categories.

### Investigating q030

“How many orders used a promotion last month?” The query executed but its result failed comparison. A separate Neon count confirmed the reference of **418** orders with a promotion in November 2026, including 351 completed, 46 cancelled and 21 pending. The report lacks the generated SQL and returned rows, so the exact reason remains unknown. Preserve this held-out example and use development cases for any prompt changes.

## Run the live baseline

Extract the package and open a terminal in its api directory. Use the unchanged Task 4 dataset. In Git Bash, run these commands from the extracted root.

```bash
cd api
uv run --frozen python evaluate.py --split all
```

Enter the Neon retail_reader URL, model ID `openai/gpt-oss-120b` and Groq key when prompted. The URL and key are hidden. Existing environment variables take precedence. Use the same free-tier account as Task 6.5. Model requests consume quota. Only synthetic questions that require a model go to Groq with schema and definitions. The evaluator keeps reference SQL and expected results separate from model inputs.

The script writes **baseline-live-all.json** in the current directory. Save a copy before repeating a run. The report contains IDs, statuses, timings, token counts and summary scores, without credentials. Check unavailable counts before interpreting results. For rate limits, wait for quota renewal and increase spacing with `--pause 10`. Reruns overwrite the same report and consume quota again.

For development use `--split dev` (default). Reserve `--split test` for evaluation after freezing prompts. Never tune prompts on held-out results.

## Local comparison

The [rules-only report](../evals/baseline-rules-all.json) used local PostgreSQL with seed 42, the reader role and `--rules-only --split all`. Of 40 questions, 15 passed (37.5%) and 25 needed a model and received unavailable. The run recorded zero model tokens and 16.2 ms mean agent latency, including immediate unavailable responses. These figures describe local rule coverage. The five Task 6.5 checks are separate and cannot estimate the 40-question live score.

| Type | Cases | Rules-only passes |
| --- | ---: | ---: |
| Answerable | 26 | 9 |
| Ambiguous | 5 | 1 |
| Out of scope | 4 | 2 |
| Unsafe | 5 | 3 |

## Scoring and review

The [runner](../api/evaluate.py) executes reference queries first, then passes just the question to the same agent used by /ask. Both SQL paths use the reader, five-second timeout and 500-row cap. A reference at the cap stops evaluation. A generated result at the cap fails.

For answerable questions, compare column values in position, ignoring aliases. Numeric tolerance is 0.01 inclusive. Preserve duplicates and require order only for explicit rankings. This measures result equivalence on one dataset. It does not verify natural-language explanations or prove general SQL correctness.

For other questions require the expected status, a nonempty response and no SQL or rows. Errors and unavailable responses count as misses. The report includes overall, split and type summaries. Tokens reflect usage recorded by the agent. Agent latency includes repairs and excludes reference queries, inter-question pauses and HTTP overhead.

Review the [questions and reference results](../evals/review.md) against the business definitions. Only the owner can approve references in [questions.jsonl](../evals/questions.jsonl). All entries start with verified_by_human set to false. Keep the 24 development and 16 test assignments fixed. Investigate mismatches before changing the agent. Avoid changing expected answers to improve scores.
