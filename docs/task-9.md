# Task 9 · Private run diagnostics

## Find an incident

1. Copy the run ID below a live answer at [Trustworthy](https://trustworthy-retail.vercel.app). The initial sample has no ID.
2. Open the [Neon project](https://console.neon.tech/app/projects/raspy-violet-86700395) and choose SQL Editor, production branch `br-flat-glade-bim0fc6x`, database `neondb`, role `neondb_owner`.
3. Replace the UUID in both queries. Keep the returned text private.

```sql
SELECT created_at, question, sql_text, status, model, tokens, latency_ms, retries, error_code
FROM app.runs WHERE run_id = '00000000-0000-0000-0000-000000000000';

SELECT position, stage, outcome, latency_ms
FROM app.steps WHERE run_id = '00000000-0000-0000-0000-000000000000'
ORDER BY position;
```

A provider_http_429 step means Groq rate-limited a call. A later successful step indicates recovery. database_unavailable points to the retail connection or reader permissions. database_timeout marks a canceled query. invalid_sql marks guard rejection. Retries count provider backoffs and SQL repair attempts. Tokens reflect usage returned with parsed plans. Agent latency excludes persistence, network delivery and browser rendering.

## Access and lifecycle

- Apply api/migrations/009.sql once as owner in a transaction on a fresh installation. Set the app_writer login password securely and configure APP_DATABASE_URL only on the API. Leave RETAIL_READER_DATABASE_URL unchanged. No additional service is required.
- Render checks the writer at startup by inserting and looking up a probe, then rolling it back. Look for “Private writer check ok”. X-Run-Storage on /ask reports stored or memory. An outage does not prevent delivery of an answer. Missed diagnostics cannot be backfilled.
- Use /api/runs/{id} on the website from the original browser. The API uses a 30-day HttpOnly cookie and keeps only its hash in Neon. An unrelated browser gets 404. Keep the cookie private. Clearing it loses access. The latest 50 runs may return full results from process memory for up to one day. After restart or eviction, only ID, status, model, tokens and latency are available through this route. The History and Saved panels remain page-local.
- Only use synthetic retail questions. Unsafe questions and common secret patterns suppress question and SQL storage. Redaction is heuristic. Validated SQL may contain literal values. Never enter private data. No answer, result rows, provider bodies, connection strings or raw exceptions belong in the diagnostic tables.
- Summaries expire after 30 days. Startup and successful writes purge expired runs with dependent steps and reviews. While idle, physical deletion waits for the next cleanup. An owner can run SELECT app.expire_runs() to purge overdue records. For an approved early deletion, delete the specific run by UUID as owner and restart the API to clear transient results. Clearing the History panel only clears the page.
- app.reviews is reserved for later feedback work. There is no public log listing or review endpoint. Offline benchmarks remain separate.
