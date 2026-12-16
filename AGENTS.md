# AGENTS.md

## Project
A retail analytics agent with a control room. Users ask questions in English and get safe SQL, results, a chart and a grounded answer. Read `SPEC.md` before any task.

## Stack (free tiers only)
- `web/`: Next.js + TypeScript (Vercel Hobby)
- `api/`: Python 3.11, FastAPI, Pydantic (Render free, 512 MB RAM)
- Database: Neon Postgres
- Models: Groq and Gemini free tiers
- Tracing: Langfuse Hobby (from week 2)
- CI: GitHub Actions

## Rules
- Never add a paid service. Ask before adding any new service.
- Never commit secrets. Keep `.env.example` up to date.
- Do not load large local models in `api/`.
- LLM-generated SQL runs only through `api/app/sql_guard.py`, using the read-only database role.
- All model calls go through `api/app/llm.py`: caching, retries, backoff and token logging.
- Model names come from environment variables.
- Do not edit `evals/questions.jsonl` to make a test pass. Only the project owner approves changes.
- Unit tests must not call real model APIs.
- Never invent metrics. Report only numbers produced by a script in this repo.

## Working method
- One task at a time. State the plan, implement, test, summarise.
- Before marking a task done: `ruff check`, `pytest`, and `npm run build` if `web/` changed.
- Record design decisions in `docs/decisions.md`, with the reason and the alternative rejected.
- Explain non-obvious code so the owner can defend it in an interview.
