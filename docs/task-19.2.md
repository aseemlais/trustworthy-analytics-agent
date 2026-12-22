# Task 19.2 • Local multi-model benchmark

Use the private ZIP in a fresh folder outside your repository. Keep the entire
folder private. It includes the approved development and held-out questions and
reference SQL. Open Git Bash in the extracted folder containing api and evals.
Use your own free-tier accounts. Check the exact model quota and confirm that
billing is disabled. The script cannot determine pricing or remaining daily quota.
Rotate the previously exposed retail_reader password and update Render if still
pending. Enter the new Neon reader URL and provider keys only at hidden prompts.
Existing RETAIL_READER_DATABASE_URL and provider API key environment values take
precedence. Unset stale values before starting.

## First run

Run one model at a time. A five-case check is optional and counts toward the run.

```bash
cd api
export GEMINI_MODEL=gemini-3.1-flash-lite
uv run --frozen python batch.py gemini --limit 5
uv run --frozen python batch.py gemini
```

Then run these pairs individually from the same api folder.

```bash
export NVIDIA_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b
uv run --frozen python batch.py nvidia

export GROQ_MODEL=openai/gpt-oss-120b
uv run --frozen python batch.py groq
```

Optional additional configurations, only if included on your free plan. NVIDIA
support for disabling thinking is unconfirmed. Start with a small limit.

```bash
export GROQ_MODEL=openai/gpt-oss-20b
uv run --frozen python batch.py groq

export NVIDIA_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b
uv run --frozen python batch.py nvidia --no-thinking --limit 5
```

## Recovery

Use the same extraction, model export and flags each time. Omit --limit to
continue through the remaining cases. The limit counts agent attempts, each
with up to three provider calls including retries and SQL repairs. No provider
switches occur. A fresh terminal needs the export again. To inspect without
making requests, append --check to the model command. This also regenerates
the reports from the checkpoint after Ctrl+C.

A 429 stops the run. Wait for the printed minimum and your quota to recover.
An unknown reset time may require waiting until the next day. A 401 or 403
requires checking your key or project access. Stop on 400 or 404 and verify
the model ID. Three consecutive unavailable cases also pause the run.
Restart the same command to resume. A case in progress during an abrupt exit
may need to run again. Never launch concurrent copies for the same configuration.

## Results

Each runs192 subfolder contains a uniquely named *-report.json for sharing,
private-state.json for resumption and private-dev.json for Task 19.3. Keep
both private files locally. The latter contains the last SQL candidate for
development questions where one was produced, including candidates that may
fail validation. It must only be replayed through the SQL guard.

Run the following from api to build runs192/comparison.csv for completed runs.

```bash
uv run --frozen python compare_batches.py
```

Share only the *-report.json files and optional comparison.csv. If blocked,
send the partial report and short error without any credentials.

First means the first full agent invocation per case, including internal repairs.
Latest uses the last recorded attempt for that case. A failed result match is
final. Ordinary timeouts and transient outages get at most one additional pass.
Remaining zero means evaluation ended, even if some outcomes still failed.
Partial reports summarize attempted cases only. The 200 cases include 120
development and 80 held-out questions. Local routes count toward pipeline
accuracy. The 27-second planning budget can affect slower models.

Token and latency summaries use the selected attempt for each case. Individual
request records preserve prior interruptions and reported usage. Missing token
counts contribute zero to sums. Intentional batch spacing is excluded from
agent latency. Groq waits ten seconds per request after each case, Gemini and
NVIDIA six. Internal retries can occur sooner. The delay is conservative pacing,
not a guarantee against provider throttling.
