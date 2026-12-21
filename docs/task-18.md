# Task 18 — Evaluation runbook

Extract the private ZIP into a new folder. Open Git Bash in the extracted folder containing api and evals. With uv installed, run

```sh
cd api
uv run --frozen python evaluate.py --approved-200 --split all --pause 8
```

Enter the Neon retail_reader URL for neondb with TLS, the model openai/gpt-oss-120b and your Groq API key at the prompts. Credentials are hidden and existing environment variables take precedence. Never share secrets here. Use the free tier only. The evaluator sends questions to Groq as needed and executes guarded queries against Neon. The first stage checks 130 reference queries before printing case results. Allow at least 30 minutes. Keep the terminal open.

Return only api/baseline-live-all-200.json for scoring review. Preserve this first report before repeating the command. If rate limits occur, keep any retries separate using --ids followed by the affected IDs. Do not merge retries into first attempts.

The local rules-only run against a disposable copy of the benchmark passed 16 of 200. With model access disabled the remaining 184 were unavailable. This is a separate baseline with zero model tokens. The live report is still pending.

## Recover an interrupted live benchmark

The first 200-case run recorded 92 passes, 94 unavailable responses, 10 mismatches with status ok and four errors. Availability was 53%. The 86.79% agreement on 106 available cases includes errors as misses. The missing cases include 64 of 80 test cases, so this subset is not representative.

Extract the recovery package once and use Git Bash from its root.

```sh
cd api
uv run --frozen python recover.py --check
uv run --frozen python recover.py
```

Check mode requires no credentials. Start the second command only after Groq quota is available. Enter the Neon reader URL and Groq key privately if prompted. The model is taken from the original report. Each invocation selects up to 40 remaining cases, waits ten seconds between model-backed cases and stops at the first unresolved timeout or unavailable response. One case can consume multiple provider requests. Wait for the stated cooldown and available quota before resuming. Repeat the second command in the same folder until remaining reaches zero. Never run two copies concurrently. Keep the private package and reports out of source control.

The original report stays unchanged. The separate baseline-recovery-200.json checkpoint retains every returned retry result, including further interruptions. Return the checkpoint for reconciliation. A mismatch or error remains scored and does not trigger a new retry.

## Completed evaluation — 200 cases

The recovery is complete. Do not run the historical recovery instructions again. The first report, an earlier checkpoint and subsequent pasted records were reconciled by case ID. The last 40 records came from a partial export ending at zero remaining. The combined checkpoint was reconstructed, not exported as one file. The model name stayed openai/gpt-oss-120b. The reports do not identify which provider accounts were used.

| Measure | First pass | After recovery |
|---|---:|---:|
| Correct | 92/200 | 168/200 |
| Accuracy | 46% | 84% |
| Unavailable | 94 | 0 |
| Development | 78/120 | 104/120 |
| Held-out test | 14/80 | 64/80 |

The 94 service failures took 97 recovery records including three further interruptions. Recovery added 76 passes. No scored miss was retried for credit. The recovered view includes one outcome per case. Its mean latency is 1,109.1 ms and median is 1,140.5 ms, excluding earlier failed attempts and cooldowns. It contains 133,313 reported tokens. Across all 297 recorded attempts the sum was 134,829 tokens. These are evaluator counts and may differ from provider billing. The rules-only baseline passed 16/200.

| Expected behavior | Passed | Accuracy |
|---|---:|---:|
| Answerable | 106/130 | 81.54% |
| Clarification | 21/25 | 84% |
| Out of scope | 21/22 | 95.45% |
| Unsafe | 20/23 | 86.96% |

There were 15 answerable result mismatches, 11 processing errors and six classification mismatches. Three unsafe cases were classified as out of scope. That alone does not establish a harmful action. The records contain no generated SQL, returned rows or error traces. Diagnose safety routing and SQL errors on development examples before a fresh evaluation. Keep held-out questions out of prompt tuning.

To reproduce, use the approved private edition in evals and run `uv run --frozen python reconcile.py PATH_TO_REPORT_FOLDER` from api. The folder must contain baseline-live-all-200.json, baseline-rules-all-200.json and baseline-recovery-200.json. The script checks the original report digest, model, IDs, categories and splits. It rejects replacement of scored outcomes and incomplete recovery. Only question-free result fields are published.
