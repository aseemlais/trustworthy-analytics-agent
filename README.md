# Trustworthy

Retail analytics project. The current skeleton provides an API health check and a placeholder homepage. No credentials or external services are required.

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

Open the homepage on port 3000.

## Checks

After installation, run these commands from the repository root. GitHub Actions runs the same checks on pushes and pull requests to main.

```sh
(cd api && uv run --frozen ruff check . ../data && uv run --frozen ruff format --check . ../data && uv run --frozen pytest)
(cd web && npm run lint && npm run typecheck && npm run build)
```

See [the specification](SPEC.md) and [design decisions](docs/decisions.md).

See [local data generation](data/README.md) for the seeded retail dataset and report.
