# Task 29.1 · Private correction memory pilot

## Run the synthetic comparison first

Extract the ZIP into a fresh directory. Open Git Bash inside its api directory. Python 3.11 and uv are required.

```bash
unset VIRTUAL_ENV RETAIL_READER_DATABASE_URL
export UV_LINK_MODE=copy
export GROQ_MODEL=openai/gpt-oss-20b
uv run --frozen --no-dev python task291.py check
uv run --frozen --no-dev python task291.py live --demo
uv run --frozen --no-dev python task291.py summary
```

Only unset SSL_CERT_FILE if the old Conda certificate path is invalid. Keep any required organization certificate configuration. The live command prompts privately for a Neon retail_reader URL with TLS and a Groq free-tier key. Never paste either into chat. Check the model printed before proceeding. The offline command needs no credentials. The demo does not require feedback records.

The first run schedules 18 calls spaced at least 12 seconds apart after each response. A timeout or provider interruption pauses the pilot. Wait for the displayed cooldown and check quota. Repeat the same live command in the same directory to resume. Keep pilot-291.json intact. Only completed pairs contribute to the comparison. Interruptions are separate. Upload only pilot-291.json for analysis. No prompts, model SQL, rows, keys, or comments are written to that file.

## What this measures

Nine synthetic questions use varied wording and different filters from the three examples. Each runs with the same model and safeguards, once without memory and once with one relevant example. The first arm alternates to reduce ordering bias. Each arm uses one planning attempt. No model switching or automatic SQL regeneration. The ordinary validator, semantic checks and read-only executor still run. Reference queries execute separately and never enter prompts. Compare actual results with the project's numeric tolerance of 0.01. The summary reports passed cases, mean agent latency in milliseconds, reported tokens, recoveries and regressions. Waiting, reference execution and interrupted attempts are outside these totals.

The matcher requires all concept groups for a single pattern and rejects conflicting or grouped requests. A match adds a fixed synthetic question and SQL demonstration capped at 420 ASCII bytes. This byte ceiling controls prompt size. Actual token usage comes from the provider. No match leaves the normal prompt alone. The pilot schedules only matching cases. Negative controls are tested offline. No embeddings, new service or training are required.

## Mapping a verified Task 29 correction

Only the owner should do this. First verify the issue and record a corrected decision using the Task 29 guide. In the Neon owner SQL editor, map an eligible correction to a reviewed pattern. Replace the sample UUID and choose the matching pattern. Add more pairs to VALUES as needed. Never use a held-out benchmark example as a source.

```sql
WITH choices(run_id, pattern) AS (
  VALUES ('00000000-0000-0000-0000-000000000000'::uuid, 'return_value')
)
SELECT coalesce(json_agg(DISTINCT c.pattern), '[]'::json) AS approved
FROM choices c JOIN app.reviews f USING(run_id) JOIN app.runs r USING(run_id)
WHERE f.decision='corrected' AND f.correction IS NOT NULL
  AND r.created_at >= now()-interval '30 days'
  AND c.pattern IN ('return_value','return_delay','cancel_share');
```

- return_value teaches one monetary total using return dates and paid unit prices.
- return_delay teaches date subtraction with a strict elapsed-day threshold.
- cancel_share teaches dividing cancellations by all orders in the same period.

Save only the returned JSON array as approved-291.json inside api. The list is a manual owner selection, not cryptographic proof of review. The pilot never reads Neon reviews. An empty list enables nothing. Re-export before each study to reflect expiration or revocation. Remove an ID to disable it. Use a new directory for a changed selection.

```bash
uv run --frozen --no-dev python task291.py check --approved approved-291.json
uv run --frozen --no-dev python task291.py live --approved approved-291.json
uv run --frozen --no-dev python task291.py summary --approved approved-291.json
```

Owner mode writes pilot-291-owner.json. It tests the selected patterns on synthetic variants only. Neither mode sends actual feedback, user questions or corrections to Groq. The official benchmark is unchanged.

## Decision

Production retrieval remains off. This targeted pilot can expose regressions but cannot prove general improvement. Compare gains with regressions, token cost and latency. If gains are promising, repeat with broader unseen requests and unrelated controls before rollout. A tie favors keeping the simpler baseline.

## Interview explanation

I translate verified mistakes into reusable patterns. A rule matches the new question to an approved example. The model sees how to solve a similar problem, and the application validates its SQL and checks the resulting values. This changes inference context without updating model weights.
