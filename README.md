# Trustworthy AI · Agentic Text-to-SQL Analytics

[Ask AI](https://trustworthy-retail.vercel.app/) · [Watch the 39-second demo](https://github.com/aseemlais/trustworthy-analytics-agent/raw/refs/heads/main/docs/Trustworthy-demo.mp4) · [Evaluations](https://trustworthy-retail.vercel.app/evaluations) · [Interview guide](docs/task31.md) · [CI](https://github.com/aseemlais/trustworthy-analytics-agent/actions/workflows/ci.yml)

A retail manager asks **“Where did sales fall most, and what changed?”** Trustworthy compares regions, selects South, checks its stores and categories and reconciles both views to the regional total. Completed orders fell from 1,021 to 619 while average order value rose. A manager can inspect the SQL and see which stores to investigate next.

Try **“Why did sales decline in West?”** West actually gained ₹535,094.10. The agent checks the premise and stops before attributing a decline.

![Ask AI showing the South investigation on the seeded local database](docs/retail-investigation.png)

The dataset contains 184,374 synthetic records across eight PostgreSQL tables. The reporting date is fixed at 1 December 2026. Sales means net revenue after returns, attributed to the original order month. The free API may need time to wake up. Use synthetic questions only.

## Architecture

```mermaid
flowchart TD
  UI[Next.js on Vercel] --> API[FastAPI on Render]
  API --> I{Safety and intent}
  I -->|Unsafe or unclear| Stop[Refuse or clarify]
  I -->|Known metric| T[Fixed SQL]
  I -->|Custom question| R[Rule-based model router]
  R --> G[Groq GPT-OSS 20B or 120B]
  G -. Temporary provider failure .-> F[Optional Gemini fallback]
  I -->|Supported analysis| P[Built-in plan or routed Groq plan]
  P --> M[Private in-process MCP tools]
  T --> S[SQLGlot validation]
  G --> S
  F --> S
  M --> S
  S --> DB[(Neon read-only retail data)]
  DB --> V[Check results and reconcile reports]
  V --> UI
  API -. Restricted writer .-> D[(Private runs and feedback)]
  API -. Operational metadata .-> L[Langfuse]
```

| Decision | Implementation |
| --- | --- |
| What is the user asking? | [Intent handling](api/app/orchestrator.py) recognizes definitions, comparisons, count plans and regional investigations. Ordinary questions use the [SQL agent](api/app/agent.py). |
| Which model should plan it? | [Rules](api/app/router.py) score features such as ranking and period comparisons. Three or more points select the strong tier. Fast plans can escalate once on selected failures. [Gemini fallback](docs/task-22.md) covers temporary Groq failures on the ordinary SQL route. |
| How should it execute? | [Private MCP sessions](api/app/workspace.py) support controlled operations. Combine compatible counts, run up to two independent reads concurrently or wait for a prerequisite. [Local stdio MCP](docs/task-23.md) is available for trusted clients. |
| What protects the database? | The [SQL guard](api/app/sql_guard.py) inspects the parsed query, limits results to 500 rows and uses a read-only role with a five-second statement timeout. SQL safety alone cannot establish business correctness. |
| How is it monitored? | [Control Room](https://trustworthy-retail.vercel.app/control-room) shows this browser's stored runs. [Router](https://trustworthy-retail.vercel.app/router) shows recent route choices in this tab. Langfuse receives operational metadata separately. |

## Evidence

The [approved benchmark](docs/task-17.md) contains 120 development and 80 held-out questions. Of 200 cases, 130 compare query results and 70 check clarification or refusal. Independent pandas calculations matched all 548 rows across the 104 added answerable references.

Historical [model comparison](web/app/evaluations/models.json) across all 200 cases, including local answers and failures

| Pipeline model | First pass | Latest recorded pass | First mean latency |
| --- | ---: | ---: | ---: |
| GPT-OSS-120B | 175/200 | 177/200 | 1,609 ms |
| GPT-OSS-20B | 169/200 | 170/200 | 1,211 ms |
| Gemini 3.1 Flash Lite | 150/200 | 154/200 | 4,019 ms |
| Nemotron 3.5 Super VL 120B | 145/200 | 154/200 | 12,869 ms |

Latest results include targeted retries and omit superseded attempt time. These [historical experiments](docs/task-19.2.md) predate the deployed routing policy. They cannot establish its current accuracy. The private benchmark stays outside Git.

[Continuous evaluation](docs/task30.md) reruns the original 40 cases without model credentials in isolated PostgreSQL. A previously passing case that fails blocks CI even if total passes stay constant. Live runs are manual. [Human feedback](docs/task29.md) goes through owner review and separate testing before an [approved example](docs/task293.md) can enter a matching prompt.

## Run locally

Use Node.js 24, Python 3.11 and uv. For a quick UI preview, run these commands with RETAIL_API_URL unset and choose a sample at http://localhost:3000.

```sh
cd web
npm ci
npm run dev
```

For connected mode, start a second terminal at the repository root. Export RETAIL_READER_DATABASE_URL for a provisioned retail reader in the API shell. See the [environment template](.env.example), [database setup](docs/week-1-task-4.md) and [benchmark reproduction guide](docs/task-15.md). Use the benchmark generator for comparable results. The exploratory notebook uses a different generator.

```sh
cd api
uv sync --frozen
uv run --frozen uvicorn app.main:app --port 8000
```

Restart the web process with RETAIL_API_URL set to http://localhost:8000. Ask “How many stores are there?” and expect 40. For custom planning, configure GROQ_API_KEY, ROUTER_FAST_MODEL and ROUTER_STRONG_MODEL in the API environment. Durable diagnostics and feedback require APP_DATABASE_URL and [migrations](api/migrations). Keep credentials out of client code, logs and commits.

## Verify changes

From the repository root after installing both components

```sh
(cd api && uv run --frozen ruff check . ../data && uv run --frozen ruff format --check . ../data && uv run --frozen pytest)
(cd web && npm run lint && npm run typecheck && npm run build)
```

The PostgreSQL integration test requires initdb and pg_ctl on PATH and an unprivileged user. CI supplies PostgreSQL. See [release checks and limitations](docs/task31.md), [design decisions](docs/decisions.md) and the [original specification](SPEC.md).
