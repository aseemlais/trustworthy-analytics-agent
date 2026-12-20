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
