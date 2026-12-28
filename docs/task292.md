# Task 29.2 · Selective memory validation

## Run the private comparison

Extract the ZIP into a new folder. In Git Bash inside its api folder, run these commands with Python 3.11 and uv installed.

```bash
unset VIRTUAL_ENV RETAIL_READER_DATABASE_URL
export UV_LINK_MODE=copy
export GROQ_MODEL=openai/gpt-oss-20b
uv run --frozen --no-dev python task292.py check
uv run --frozen --no-dev python task292.py live --demo
uv run --frozen --no-dev python task292.py summary
```

The offline check needs no keys. The live command asks for a current Neon retail_reader URL with TLS and a free Groq key in hidden prompts. Never paste credentials into chat. If a previous reader URL was shared, rotate it and update dependent services first. If the old Conda SSL_CERT_FILE points to a missing file, unset that variable in this shell before running uv.

Expect 48 scheduled calls, about 11–15 minutes with normal service. The runner spaces attempts by 12 seconds after each response. If interrupted, keep pilot-292.json and repeat the live command in the same folder after cooldown and quota recovery. Pauses can add attempts. Only share pilot-292.json. It contains metadata, no questions, generated SQL, raw errors, rows or keys.

## What changed since the first pilot

Task 29.1 recovered three return-delay questions in a nine-pair synthetic study. The wider set uses 24 new questions. IDs belong to this study only.

| IDs | Questions | Expected selection with all examples available |
| --- | ---: | --- |
| v1–v4 | 4 | One total at paid prices, different return periods |
| d1–d4 | 4 | Date subtraction with inclusive, exact and strict comparisons |
| c1–c4 | 4 | Percentage cancelled across different order windows |
| near1–near6 | 6 | No example for different grouping, population or polarity |
| other1–other6 | 6 | No example for unrelated requests |

The selector receives the question and enabled pattern IDs only. Expected selections are assertions. A mismatch stops the experiment before provider calls. Each question runs twice with alternating order. Both arms use the same Groq model, a single planning attempt and guarded PostgreSQL execution. On controls both receive identical prompts. Differences there reflect run variability and should be reported separately from retrieval gains. SQL references execute locally against the reader and never enter a model prompt.

The summary includes only complete pairs. Compare passes, recoveries, regressions, reported tokens and mean latency by family. Interrupted attempts are separate. SQL errors include a safe error class and SQLSTATE when available. Result comparisons ignore aliases and row order and apply the existing numeric tolerance of 0.01.

## Optional owner-selected study

The demo uses synthetic examples. To test a real owner selection, first follow the corrected-review mapping in Task29.1.md. Keep only the selected pattern IDs in approved-291.json. An owner approval is a manual decision. The script does not authenticate a reviewer or fetch production feedback.

```bash
uv run --frozen --no-dev python task292.py check --approved approved-291.json
uv run --frozen --no-dev python task292.py live --approved approved-291.json
uv run --frozen --no-dev python task292.py summary --approved approved-291.json
```

This is a separate experiment with its own pilot-292-owner.json. Disabled patterns abstain. Do not run both studies unless you want a second 48-call comparison. Never export review text or database credentials.

## Rollout decision

Production retrieval remains off. Evaluate each pattern separately. Keep the simpler baseline for ties. Investigate regressions and retest any apparent gain that could be explained by ordinary run variability. Check actual owner selection before enabling any pattern. Results apply to a targeted single-model study, not the official 200-question benchmark or the full production cascade.
