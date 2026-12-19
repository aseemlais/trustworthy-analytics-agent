# Task 11 — Control Room and run traces

[Open the Control Room](https://trustworthy-retail.vercel.app/control-room) · [Ask AI](https://trustworthy-retail.vercel.app/)

## Inspect a run

1. Ask “What were sales by region last month?” in the demo. The initial preview is excluded. Choose **View trace** below the answer to open its timeline.
2. Select **Slowest first** and choose a run. The highlighted row controls the trace panel. On a phone, tap a row to scroll to its steps.
3. Inspect the longest step, durations, retry count and outcomes. A failed step can precede a successful retry. The run badge gives the final result.
4. Use **All failures** to investigate errors. Search for an error code, a question, a model or an ID. Reset restores the default filters. Refresh loads a new snapshot.
5. To investigate in Langfuse, copy the trace ID. It is the run UUID without hyphens. The dashboard reads Neon, so the timeline still works when a Langfuse export is missing.

## Read the metrics

| Metric | Meaning |
| --- | --- |
| Total runs | All runs matching the current filters. Failures include error, timeout and unavailable. |
| Success rate | Count with status ok divided by total filtered runs. No percentage is shown for an empty selection. |
| Average latency | Mean agent time in milliseconds, excluding storage and network delivery. |
| Total tokens | Sum of reported model tokens. A local or cached response can use zero. |

A safe refusal, clarification or out-of-scope response lowers the success rate without counting as a technical failure. Accuracy is measured separately. The time window applies to the most recent 100 stored runs from this browser within 30 days. No automatic polling occurs. The timeline uses recorded stage durations rounded to milliseconds.

## Diagnose a failure

| Outcome | What to inspect |
| --- | --- |
| provider_http_429 | Rate limiting and backoff steps. Check provider quota. |
| provider_config | Model configuration on Render. Keep credentials private. |
| invalid_sql | SQL guard rejection and subsequent repair attempts. |
| database_timeout | Query duration and scope. Try a narrower date range. |
| database_unavailable | Neon availability and reader permissions. |

## Privacy and operation

Only the originating browser cookie grants access. Other browsers and private windows have separate histories. Anyone using the same browser profile can see its stored questions. Clearing the cookie loses access. Clearing the page History panel leaves the stored diagnostics in place. Use synthetic data only.

Next.js forwards only the browser cookie to GET /control-room through GET /api/control-room. Both responses are private and uncached. Migration 011 adds an index and app.recent_runs(text). The database function returns question text subject to Task 9 redaction, timing, model, status, counts, error code and ordered stages. It excludes SQL, answers, result rows, cookies and hashes. Existing environment variables suffice.

If storage fails, the answer shows “Trace unavailable”. A missing or expired cookie returns an empty list. A database outage with a valid cookie shows a retry message. No cross-browser owner dashboard was provisioned.
