# Week 1 · Repository setup

| Decision | Reason | Alternative considered |
| --- | --- | --- |
| uv with a lockfile | Reproduce the Python environment in CI and development | Manually pinned pip requirements |
| Ruff for lint and formatting | Keep both checks in one configuration | Flake8 and Black |
| npm with a lockfile | Ships with Node.js and supports clean installs | pnpm |
| Next.js App Router | Shared layouts and generated route types | Pages Router |
| Independent API and web jobs | Surface failures in either component even if the other fails | One sequential job |
| Native development tools | The skeleton needs no supporting services | Docker Compose |
| Process-only health check | Verify that the API can serve requests without credentials | Database readiness probe |

## Task 2

- Use embedded DuckDB for local schema checks and reporting. SQLite numeric affinity can convert fractional prices to binary floats. DuckDB preserves fixed-point columns without a server.
- Allocate the fixed order total with cumulative integer weights. Independent random draws could obscure the two-store decline. Randomize dates, baskets and customers within the allocation.
- Use integer-rupee list prices and percentage discounts so the paid price fits two decimal places without intermediate rounding.
