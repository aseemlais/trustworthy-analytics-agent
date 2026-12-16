# Local retail dataset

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

Whole-rupee list prices and integer percentage discounts yield exact paise.
Use decimal arithmetic, format money to two places only for display and
return NULL for a zero denominator. Aggregate returns by item before deducting
them from completed sales in the original order month. Cross-table rules
for dates, status and cumulative returns are checked in the integrity suite.

## Planted patterns

- October and November receive twice the usual order weight. Both months
  lead each year in North, East and West.
- South stores 11 and 12 (Chennai 1 and Bengaluru 1) usually have triple
  weight. A sharp cut in November 2026 reduces their completed orders and
  drives most of the regional revenue decline from October.
- A seeded sample of 400 customers has no segment.
- Cancelled orders retain their items. Completed orders can have partial
  returns, including in later months, through November 30, 2026.
  As regression checks, cancelled value must exceed 5% of completed gross
  sales and refunds must exceed 1%.
