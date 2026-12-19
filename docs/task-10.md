# Task 10 — Langfuse tracing

## Connect the free project

1. Open [Langfuse Cloud](https://cloud.langfuse.com/), select Hobby and create a private project called Trustworthy Retail. Use the US or EU region.
2. Go to Settings → API Keys and create a project key pair. Keep both values in your password manager.
3. In the [Render API environment](https://dashboard.render.com/web/srv-dcigt9rncjis73b6ad50/env), choose Edit. Keep the existing variables and add the three below. Enter the values alone without quotes.
4. Save and deploy. When the deploy is live, check its [Render logs](https://dashboard.render.com/web/srv-dcigt9rncjis73b6ad50/logs). Look for “Langfuse verified” and a trace ID. An accepted upload by itself only confirms ingestion.
5. Open Tracing → Traces in the same Langfuse project. Find retail.probe by ID and expand route, guard, database and summarize. The probe asks for last month's regional sales using the read-only database and local rules. It runs once per configured Render startup, skips Groq and creates no Neon history record.

| Render key | Value |
| --- | --- |
| LANGFUSE_BASE_URL | https://cloud.langfuse.com for EU or https://us.cloud.langfuse.com for US |
| LANGFUSE_PUBLIC_KEY | Project public key beginning with pk-lf- |
| LANGFUSE_SECRET_KEY | Matching secret beginning with sk-lf- |

Keep keys off Vercel and out of chat, screenshots and Git. No changes to Groq or Neon are needed.

## Investigate a question

1. Submit a synthetic question in the [demo](https://trustworthy-retail.vercel.app). The initial sample does not contact the API.
2. Copy the Run ID and remove its hyphens to get the 32-character Langfuse trace ID. Find the retail.ask trace. Keep the hyphens for the [Neon owner lookup](task-9.md).
3. Read the root outcome, model when applicable, total reported tokens, retries and latency. Expand child spans. A local route skips the model. A cache hit skips the remote request. A refusal can end at classify. A provider_http_429 followed by backoff and a successful provider span indicates recovery. A database_timeout points to the reader query.

## Privacy and reliability

Only the run identifier, operation names, times, controlled outcomes, model identifier and counts are exported. Questions, prompts, SQL, results, answers, browser identifiers, credentials and raw exceptions are excluded from trace content. The keys authenticate the API request. Keep the Langfuse project private. Langfuse retention and quotas follow its project settings, independently of the Neon cleanup policy.

One OpenTelemetry batch is sent after each enabled API response. Durations use the rounded stage timings from Task 9. Delivery is best effort. A process restart, quota limit or network failure may drop a trace. The normal API answer and Neon diagnostic path remain available. Offline evaluations are excluded.

## Troubleshooting

- Disabled or incomplete means an environment value is missing, malformed or uses an unsupported host. Check the deployed Render service.
- HTTP 401 or 403 means check the project, key pair, region and permissions. HTTP 429 means check quota before retrying.
- Readback unconfirmed means check the trace ID in Langfuse after indexing. The startup check makes three bounded attempts.
- To disable tracing, remove LANGFUSE_BASE_URL and redeploy. Revoke the pair in Langfuse if it was exposed.

## Local checks

Run `uv run --frozen pytest -q` from api with PostgreSQL binaries on PATH. The tests decode the protobuf request, check the parent and child IDs, inspect omitted content and simulate delivery failures. Test credentials and HTTP calls are mocked.
