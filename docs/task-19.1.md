# Task 19.1 • Multi-provider evaluation

The local agent and evaluator accept Groq, Gemini and NVIDIA through an explicit
target. Public requests still use the existing model configuration. No database
migration, deployment, live benchmark or production key change is part of this step.

## Optional single-case check

Use only your own free-tier project. Confirm the exposed Neon reader password
has been rotated and the Render reader connection updated before a live check.
The check uses the synthetic customer count question. It prompts privately
for the provider key and the Neon retail_reader URL unless supplied through
environment variables. Never put secrets in a command or share them in chat.

From the extracted folder in Git Bash choose one pair of commands after entering api.

```bash
cd api

export GEMINI_MODEL=gemini-3.1-flash-lite
uv run --frozen python check_provider.py gemini

export NVIDIA_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b
uv run --frozen python check_provider.py nvidia

export GROQ_MODEL=openai/gpt-oss-120b
uv run --frozen python check_provider.py groq
```

A successful check prints q002 PASS ok and a metadata report. The optional
NVIDIA flag `--no-thinking` requests disabled thinking. Endpoint support for
that flag is unverified. Each invocation can make up to three generation
requests. Stop on HTTP 429 and observe the provider cooldown. A missing token
count remains null in request metadata and contributes zero to the reported
token sum.

## What the comparison measures

Each selected model receives the same task instructions, schema and definitions.
Groq uses JSON mode and low reasoning effort for GPT-OSS, Gemini requests JSON,
and NVIDIA uses nonstreaming chat with thinking requested by default.
A shared strict parser checks classification and SQL consistency. The local
routes remain active. Local answers are labeled separately and make no model
request. The optional replay object keeps private attempts in memory.
Evaluation reports omit SQL, returned rows, credentials and reasoning text.

The three-request limit covers retries and repairs together. A 503 may be
retried within the budget. A 429 returns immediately. A truncated or malformed
plan is a processing error. Late model replies cannot trigger SQL execution.
The 27-second planning budget is checked around HTTP calls and before SQL.
It is not a hard wall-clock limit on the full database operation.

Task 19.2 will handle resumable batch runs. Historical Task 18 accuracy and
Task 18.8 pilot timings are separate because prompts, local routes, retry
settings and timeouts differ. Verify model-specific free quotas before a batch.
