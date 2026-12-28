# Trustworthy

[Ask AI](https://trustworthy-retail.vercel.app/) answers retail questions, compares regions and investigates sales declines on synthetic PostgreSQL data. See the [workflow and interview guide](docs/task28.md).

## Local development

Use Python 3.11 with uv and Node.js 24 with npm. Start each component from the repository root in a separate terminal.

```sh
cd api
uv sync --frozen
uv run uvicorn app.main:app --reload
```

GET /health on port 8000 returns HTTP 200 with `{"status":"ok"}`.

```sh
cd web
npm ci
npm run dev
```

Open the homepage on port 3000. For connected queries, set RETAIL_API_URL=http://localhost:8000 in the web environment and RETAIL_READER_DATABASE_URL in the API environment. Custom model planning also needs the provider settings in the environment examples.

## Checks

After installation, run these commands from the repository root. GitHub Actions runs the same checks on pushes and pull requests to main.

```sh
(cd api && uv run --frozen ruff check . ../data && uv run --frozen ruff format --check . ../data && uv run --frozen pytest)
(cd web && npm run lint && npm run typecheck && npm run build)
```

See [the specification](SPEC.md) and [design decisions](docs/decisions.md).

See [local data generation](data/README.md) for the seeded retail dataset and report.
