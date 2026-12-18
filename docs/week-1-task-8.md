# Week 1, Task 8 — Ask page and deployment

## What works

The Next.js Ask page accepts plain English retail questions and displays the answer, an interactive bar chart for supported two-column results, a table, generated SQL, CSV download, and runtime details. Hover over or focus a bar for its exact value. History holds up to 20 responses. Reloading clears history and saved answers.

The initial card is a labeled example from the synthetic retail database. Without RETAIL_API_URL the four suggestion buttons use saved examples. Custom questions require the API. With the API configured, submitted questions go through the Next.js server to FastAPI. Errors never trigger a silent fallback to sample data.

## Local verification

The production Next.js build, type check, ESLint, Python lint, formatting and 63 API tests passed. Browser checks at 1360 and 375 pixels covered the page layout. The desktop flow included a chart, table, SQL, bookmark and write refusal. Four suggestion queries matched the saved SQL and rows against local PostgreSQL using retail_reader. This exercise did not call live Groq.

To run locally, open two terminals from the repository root. Supply the three API environment variables listed below in the first terminal.

```bash
cd api
uv sync --frozen
uv run --frozen uvicorn app.main:app
```

In the second terminal, set RETAIL_API_URL=http://127.0.0.1:8000 in web/.env.local for live queries, then run the following commands and visit http://localhost:3000.

```bash
cd web
npm ci
npm run dev
```

## Publish on the free tiers

Use [the repository](https://github.com/aseemlais/trustworthy-analytics-agent) on the branch containing this guide. Check for an existing project before creating a duplicate. Stop if a paid plan is required.

1. Sign into [Render](https://dashboard.render.com/) with GitHub. Choose New → Web Service, select the repository, and use root directory `api`, runtime Python and instance Free.
2. Set build command `uv sync --frozen --no-dev`, start command `.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT`, and health check path `/health`. Use Python 3.11 via the included .python-version.
3. Add the three server variables below in Render's Environment settings. Deploy and check that /health returns an ok status. Copy the HTTPS service origin without /health.
4. Sign into [Vercel](https://vercel.com/new) with GitHub. Import the same repository using Hobby, select Next.js, choose root directory `web`, and keep automatic build settings.
5. Set `RETAIL_API_URL` on Vercel to the Render origin from step 3. Deploy. If you change the setting later, redeploy. Keep Groq and Neon credentials on Render only.
6. Open the Vercel production URL. Ask “How many stores are there?” and confirm 40 stores, the model ID, token count and timing. Click Sales by region and confirm four rows, chart, SQL and CSV download. A cold Render service can take a minute to wake up. Retry after /health responds.

| Render name | Value |
| --- | --- |
| RETAIL_READER_DATABASE_URL | TLS connection string for retail_reader on the existing production branch, database neondb |
| GROQ_MODEL | openai/gpt-oss-120b |
| GROQ_API_KEY | Existing Groq key from Task 6.5 |

## Operational limits

This is an unauthenticated synthetic-data demo. Anyone with the public URL can use the free quota. FastAPI retains the last 50 runs in memory and exposes them by run ID. Never enter private data or credentials in the question box. Pause the Render service if the demo is abused. The browser does not need any private credentials.

The original Neon import and saved examples used generator revision 36c3b7c. The subsequent upstream data generator has different scheduling and pricing. Do not reload Neon to deploy this UI. The historical smoke checks and benchmark results refer to the existing dataset.

Public deployment is verified only after the live checks in step 6.
