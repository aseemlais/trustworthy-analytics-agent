# Local retail dataset

## Neon benchmark

Run `uv run --project api --frozen python -m data.benchmark` from the repository root for the approved dataset in `data/generated/benchmark/`. See [Task 15](../docs/task-15.md) for verification.

## Exploratory notebook dataset

The following generator uses a different algorithm with the same seed. Use these files only for exploratory analysis.

From the repository root run the following commands with Python 3.11 and uv.

```sh
cd api
uv sync --frozen
uv run python ../data/generate.py
uv run pytest tests/test_data.py
```

Seed 42 recreates eight UTF-8 CSVs in the ignored directory `data/generated/`.
Empty fields denote NULL. The script loads the files into an in-memory DuckDB
database using the PostgreSQL-compatible schema and prints counts and monthly
net revenue in INR. No database server or credentials are needed.

List prices in 20-paise steps and discounts in five-point increments yield exact paise.
Use decimal arithmetic, format money to two places only for display and
return NULL for a zero denominator. Aggregate returns by item before deducting
them from completed sales in the original order month. Cross-table rules
for dates, status and cumulative returns are checked in the integrity suite.

## Planted patterns

- October and November receive a store-specific multiplier from 1.40 to 2.25. Both months
  lead each year in North, East and West.
- South stores 11 and 12 (Chennai 1 and Bengaluru 1) usually have triple
  weight. A sharp cut in November 2026 reduces their completed orders and
  drives most of the regional revenue decline from October.
- A seeded sample of 400 customers has no segment.
- Cancelled orders retain their items. Completed orders can have partial
  returns on separate dates, including in later months, through November 30, 2026.
  As regression checks, cancelled value must exceed 5% of completed gross
  sales and refunds must exceed 1%.

## Exploring the data

Regenerate the CSVs before running `eda.ipynb` with the API development
environment. Stores open between January and June 2025, so early regional
totals cover fewer active stores. Pending orders are limited to the last
seven days. Random basket boundaries preserve 120,000 items in 50,000 orders.
Recent sales have less time to accumulate returns before the cutoff.

## One-time Neon import

Use only an approved empty database on an existing Neon project. The owner
must have permission to create roles and tables. Use a direct endpoint
without the pooler. Set NEON_ADMIN_URL to the owner connection URI and
NEON_READER_PASSWORD to a new random password of at least 24 ASCII
characters in the process environment or a private ignored repository-root
`.env`. Never commit these values or deploy owner credentials to the API.

From the repository root run `uv run --project api python -m data.load_neon`.
The loader enforces certificate verification, creates the eight existing
tables and loads fresh seed-42 data in one transaction. It refuses existing
tables or a pre-existing retail_reader. It leaves logging permissions alone.

After commit the loader connects separately as retail_reader, counts every
table and expects permission denied (42501) on a zero-row UPDATE. If this
second step fails, the import remains committed. Investigate the reader
connection before making any further changes. Do not clear the database.

For local verification run `uv run --project api pytest api/tests/test_postgres.py`
with PostgreSQL's bin directory on PATH. The test uses a temporary private
Unix socket with password authentication. It never reads Neon credentials.
