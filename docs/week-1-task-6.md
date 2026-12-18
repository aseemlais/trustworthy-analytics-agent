# Week 1, Task 6 — Ask a retail question

**Five sample questions passed end to end on local PostgreSQL.** FastAPI received each question, the agent selected a metric, the SQL guard validated and executed the query as `retail_reader`, and the API returned the result and a run ID. The free-form Groq path was tested with simulated responses. Live Groq and direct Neon login remain unverified.

## Verified answers

The [smoke test](../api/smoke_ask.py) independently calculates expected results from the seed 42 Python records. It compares every returned row with those calculations, checks the values in the answer and retrieves the stored run. All five questions use the built-in metric rules. No model calls contribute to these results.

| Question | Verified answer |
| --- | --- |
| What were sales by region last month? | East 6,637,225.80 · North 6,567,470.10 · South 5,545,924.90 · West 6,729,901.20 |
| What was average order value in the South region last month? | 8,959.49 |
| What was gross margin? | 174,750,363.22 |
| What were gross sales? | 397,476,193.60 |
| How many completed orders? | 42,955 |

The [business definitions](../api/app/definitions.yaml) fix today at December 1, 2026. Last month means November 2026. Questions without a period use the full dataset. Sales means net revenue, so returned quantities reduce sales on the original order date. Gross sales use completed orders before returns.

## How a question becomes an answer

1. [FastAPI](../api/app/main.py) accepts a trimmed question of 1–500 characters and allows ten requests per client IP per rolling minute. Invalid input returns HTTP 422. Rate limiting returns 429.
2. The [agent](../api/app/agent.py) checks common unsafe, ambiguous and unrelated requests. The [metric rules](../api/app/metrics.py) match specific English phrases for the five measures, optional region and November 2026 filters.
3. Other questions go to [one Groq model](../api/app/llm.py) with the schema and definitions. It classifies the question and proposes SQL when answerable. The client caches plans, retries transient failures with backoff and records token usage. Database results are queried afresh.
4. Both paths use the [Task 5 SQL guard](week-1-task-5.md). The model gets up to two attempts to repair invalid SQL. The agent stops on a timeout. It never switches to owner credentials.
5. The agent formats the first five result rows directly into text. It suggests a bar chart for multirow, two-column results with a numeric second column. The answer reproduces the query output. A valid query can still use the wrong business definition, which is a reason for Task 7 evaluation.

## Run locally

From the repository root, enter the API directory and install the locked dependencies.

```sh
cd api
uv sync --frozen
```

Set `RETAIL_READER_DATABASE_URL` in the server environment to a PostgreSQL connection string for the [Task 4 reader](week-1-task-4.md). For free-form questions, also set `GROQ_API_KEY` and `GROQ_MODEL` to use a Groq model supporting JSON output. The [environment template](../.env.example) lists the names. Do not commit credentials. Free-form questions, schema, definitions and any SQL being repaired are sent to Groq. Result rows stay on the application side.

```sh
uv run --frozen uvicorn app.main:app
```

In a second terminal, send a question.

```sh
curl -X POST http://127.0.0.1:8000/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"What were sales by region last month?"}'
```

Check `status` even for HTTP 200. The response includes `run_id`, `status`, `answer`, `assumptions`, `sql`, `columns`, `rows`, `chart_spec`, `model`, `tokens` and `latency_ms`. Decimal amounts serialize as strings to preserve precision. Built-in metrics return a null model and zero tokens.

| Status | Meaning |
| --- | --- |
| `ok` | The query ran successfully. An empty result is possible. |
| `ambiguous` | Supply a more specific question. |
| `unsafe` or `out_of_scope` | The agent declined the request. |
| `unavailable` | Check the model configuration, provider or reader connection. |
| `timeout` | Narrow the query. |
| `error` | The agent could not produce a valid query. |

Retrieve the response with `GET /runs/{run_id}`. Each worker retains its last 50 runs in memory. A restart clears them, and a missing run returns 404. The prototype has no user authentication or durable audit log. Keep it private. `GET /health` only checks the API process.

## Repeat verification

Run these commands from the API directory. The final command needs a reader connection to a database containing the unchanged seed 42 dataset.

```sh
uv run --frozen ruff check . ../data
uv run --frozen ruff format --check . ../data
uv run --frozen pytest -q
PYTHONPATH=.. uv run --frozen python smoke_ask.py
```

All 55 tests passed. [Agent tests](../api/tests/test_agent.py) simulate model responses, transient failures and database calls. The separate smoke test uses FastAPI's HTTP test client and real PostgreSQL. To check live model access separately, ask “How many stores are there?” and verify the configured model appears in the response and the Task 4 dataset returns 40 stores.
