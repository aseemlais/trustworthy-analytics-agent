# Task 18 — Evaluation runbook

Extract the private ZIP into a new folder. Open Git Bash in the extracted folder containing api and evals. With uv installed, run

```sh
cd api
uv run --frozen python evaluate.py --approved-200 --split all --pause 8
```

Enter the Neon retail_reader URL for neondb with TLS, the model openai/gpt-oss-120b and your Groq API key at the prompts. Credentials are hidden and existing environment variables take precedence. Never share secrets here. Use the free tier only. The evaluator sends questions to Groq as needed and executes guarded queries against Neon. The first stage checks 130 reference queries before printing case results. Allow at least 30 minutes. Keep the terminal open.

Return only api/baseline-live-all-200.json for scoring review. Preserve this first report before repeating the command. If rate limits occur, keep any retries separate using --ids followed by the affected IDs. Do not merge retries into first attempts.

The local rules-only run against a disposable copy of the benchmark passed 16 of 200. With model access disabled the remaining 184 were unavailable. This is a separate baseline with zero model tokens. The live report is still pending.
