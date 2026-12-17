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

## Task 3

- Replace whole-rupee pricing with 20-paise increments. Unlike arbitrary paise endings, these keep every five-point discount and cost percentage exact at two decimals.
- Weight each store by open days and vary festive demand by store and month instead of doubling every store's volume. Restrict pending status to the final week to model outstanding orders at the cutoff.
- Randomly partition the fixed item total instead of repeating four basket sizes. Split some multi-unit refunds across dates to exercise return aggregation without changing the quantity limit.

## Task 4

- Generate seed 42 in a temporary directory to avoid stale local CSVs. Use transactional PostgreSQL COPY and reject nonempty targets instead of replacing data.
- Grant SELECT explicitly on the eight retail tables. A schema-wide grant could expose future application tables. Keep logging permissions separate.
- Test a fresh reader login and require PostgreSQL error 42501 on a zero-row UPDATE. A connection failure or a read-only transaction would not prove table permissions.
