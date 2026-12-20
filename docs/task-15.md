# Task 15 — Reproducing the Neon benchmark

The earlier comparison found 21 different results among 26 answerable cases. The same seed was used with two different algorithms. The generator from commit 36c3b7c reproduces the live tables. Commit 334110a introduced staggered store openings, different prices, basket sizes, pending orders and split returns. Those changes alter the sequence of random draws. Both versions have 50,000 orders, so counts alone missed this difference.

## How to reproduce the benchmark

From the repository root with Python 3.11 and uv installed, run

```sh
uv sync --project api --frozen
uv run --project api --frozen python -m data.benchmark
```

This writes eight CSV files under data/generated/benchmark and prints a monthly report. It uses local DuckDB and requires no credentials. The notebook continues to read the newer exploratory CSVs directly under data/generated. The one-time loader for empty databases now selects the frozen benchmark generator and gathers planner statistics. Do not reload the existing Neon database.

## Verification

With PostgreSQL binaries on PATH under Linux, run

```sh
cd api
uv run --frozen pytest -qs tests/test_postgres.py
```

Look for the line confirming 8 tables and 26 references. A skipped test means PostgreSQL was unavailable. The test creates a disposable local cluster. Each fingerprint covers every column of every row, using PostgreSQL row_to_json in primary key order, ISO dates, newline separators and SHA-256 over UTF-8. The stored fingerprints came from a single read-only transaction as retail_reader on Neon. The test does not contact Neon. Future live data changes require a fresh comparison before using a new snapshot.

All eight tables matched. The restricted local reader reproduced all 26 approved SQL results using the existing SQL guard and five-second timeout. Dates and exact decimals use the review file's string format. Unordered comparisons preserve duplicate rows. The other 14 cases require no SQL.

The original review files retain their historical comparison with the exploratory generator so saved decisions still restore. No changes were made to Neon data, permissions, benchmark questions, reference answers or recorded model scores. This resolves reproducibility. The historical q030 model miss remains unexplained.
