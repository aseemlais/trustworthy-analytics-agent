# Task 21.2B — Private paired training collection

The training pack is separate from the 200 approved questions. It contains 300 synthetic candidates. The owner requested skipping independent pandas verification and manual review. All records retain verified_by_human=false. SQL execution checks do not certify the intended meaning of every question. Treat resulting labels as provisional.

## Run in Git Bash

Extract Task21.2B.zip into Downloads/Task21.2B. Use a fresh directory. Check free access and current provider quotas first. A key with billing enabled can incur charges.

    cd ~/Downloads/Task21.2B/api
    unset SSL_CERT_FILE SSL_CERT_DIR VIRTUAL_ENV
    unset ROUTER_FAST_MODEL ROUTER_STRONG_MODEL
    uv run --frozen python paired_training.py --check
    uv run --frozen python paired_training.py --limit 6

Expect 576 remaining initially. At the hidden prompts enter the current Neon retail_reader URL and the free Groq key. Never paste credentials into chat. Check that the models are openai/gpt-oss-20b and openai/gpt-oss-120b. A completed pilot leaves 570 requests. Scored failures are useful observations. Continue in the same folder.

    uv run --frozen python paired_training.py

Run one copy at a time. To cap a session use --limit 100 for up to 100 additional calls across both models. Check progress offline with --check. Keep paired-training.json and resume with the same command. Ctrl+C between calls is safe. A call interrupted before its checkpoint may be repeated. A 429 pauses both models. Wait for the displayed minimum and for quota to return. A daily limit may take much longer. For 401/403 check credentials. Stop on 402 and check free access. For repeated timeouts or other persistent failures share the checkpoint for diagnosis. Share only paired-training.json privately. It contains no question text, SQL, rows, credentials or raw provider messages.

## Method

The generator uses 53 SQL template families with five variants each and 35 classification prompts. Split related variants together in later experiments. Keep category, family and IDs outside model predictors. No training example is added to the official benchmark.

All 265 SQL references ran through the guard on temporary synthetic PostgreSQL. The other cases expect clarification (20), out of scope (8) or unsafe (7). The local policy handled 12 of 300 correctly. The other 288 get one independent plan per Groq model, without cascade or Gemini. The fixed shuffled order alternates which model goes first. Each reference is executed on the reader for scoring. Only synthetic question and schema guidance reach the model, never reference answers.

Requests are spaced by at least ten seconds after completion. At 100 requests per model per day, allow at least three quota windows assuming unused independent quotas. Rate limits, network errors and timeouts are recorded separately for analysis and may increase total calls. The displayed token sum covers completed observations. No retry replaces a scored miss. Keep interruptions separate from first-attempt comparisons and exclude interrupted pairs from clean training analyses. Cases where neither model succeeds have no binary preference label.

## Reproducibility

The private archive includes training-cases.json in api. For an offline audit in the source checkout, place that file under api, install the approved private benchmark in evals, and configure the isolated synthetic retail_reader connection. Run uv run --frozen python training_audit.py from api. It verifies exact normalized question disjointness, reference execution, eligibility and local scores. It does not call providers. Near-duplicates and shared reasoning patterns remain possible. Avoid treating variants as independent samples. No change to the approved benchmark or the live service.

## Recovery for a confirmed unsupported query

Only when diagnostics show FeatureNotSupported SQLSTATE 0A000 on the last generated query, run the following with its actual ID and tier.

    uv run --frozen python paired_training.py --confirm-0A000 ID-TIER

This offline operation creates paired-training.before-0A000.bak before recording the failed attempt. It preserves any cooldown. Resume with the normal command. Future unsupported generated queries in this version are recorded as failures without retry.
