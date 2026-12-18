# Week 1, Task 5 — SQL guard

**Result: passed.** The [SQL guard](../api/app/sql_guard.py) rejects writes, multiple statements and unknown tables before opening a database connection. PostgreSQL cancels statements that exceed five seconds. We verified cancellation on a temporary local PostgreSQL server. Direct application login to Neon remains unverified.

## Why the agent needs a guard

A model can produce valid SQL that changes data, reads an unrelated table or takes too long to run. The guard checks the query structure before execution. The [read-only role from Task 4](week-1-task-4.md) provides a second layer of protection inside PostgreSQL.

The guard cannot tell whether a query answers the business question correctly. For example, a query that counts canceled orders can pass validation even if the user asked for completed orders.

## Follow a query through the guard

Suppose the model generates this query.

```sql
SELECT order_id FROM orders LIMIT 1000
```

Calling `validate_sql()` returns the following SQL without connecting to a database.

```sql
SELECT "orders"."order_id" AS "order_id" FROM "public"."orders" AS "orders" LIMIT 500
```

1. **Parse the statement.** SQLGlot reads PostgreSQL syntax and builds a tree of operations. The guard requires one top-level SELECT and checks nested queries, including common table expressions introduced by WITH.
2. **Check the data sources.** The guard resolves aliases against the eight retail tables in the [schema](../data/schema.sql). It expands wildcards into approved columns and rejects unknown or ambiguous columns. Physical tables get an explicit public schema.
3. **Protect the result.** The guard adds a 500-row limit when missing, caps larger limits and preserves smaller ones. It rejects duplicate output names because one value would overwrite another in a Python dictionary.
4. **Execute under restricted permissions.** `execute_sql()` calls the validator, opens a fresh read-only transaction with Psycopg, sets a five-second statement timeout and restricts the search path to `pg_catalog`. It checks that the active role is `retail_reader` before sending the regenerated SQL as a prepared statement. It returns a list of dictionaries.

A row limit controls how much data comes back. A query that returns one count can still scan millions of combinations in a join. The database timeout limits that work.

## Examples and expected behavior

| Model output | Guard decision |
| --- | --- |
| `SELECT count(*) AS total FROM orders` | Allow the aggregate |
| `SELECT 'delete; drop' AS note` | Allow quoted text because it is a value |
| `DELETE FROM orders` | Reject a write |
| `SELECT 1; SELECT 2` | Reject multiple statements |
| `SELECT * FROM app.runs` | Reject access outside the retail schema |
| `SELECT email FROM customers` | Reject an unknown column |
| `SELECT pg_sleep(10)` | Reject an unsupported function before execution |

## Using the guard in the API

Route model-generated SQL through `execute_sql()`. Use `validate_sql()` independently when previewing or testing a query.

```python
from app.sql_guard import execute_sql

rows = execute_sql("SELECT count(*) AS total FROM orders")
```

Execution requires the `RETAIL_READER_DATABASE_URL` environment variable listed in [the environment template](../.env.example). Store the reader connection string as a secret. Never substitute owner credentials.

| Error | Meaning | Caller response |
| --- | --- | --- |
| `UnsafeQuery` | Validation rejected the SQL | Stop execution and review the query |
| `PermissionError` | The connected role is wrong | Correct the connection configuration |
| `TimeoutError` | PostgreSQL canceled the query | Narrow the request or simplify the query |

## Verification

The [automated tests](../api/tests/test_sql_guard.py) compare the allowlist with the schema, exercise the [retail revenue query](../data/revenue.sql), and verify that rejected queries never connect. They use a mock connection for role checks and cancellation handling. No live Neon credentials are needed.

Run these commands from the repository root.

```sh
cd api
uv sync --frozen
uv run --frozen pytest -q tests/test_sql_guard.py
uv run --frozen pytest -q
uv run --frozen ruff check . ../data
uv run --frozen ruff format --check . ../data
```

At Task 5 completion, all 46 API tests passed, including 38 guard tests. Ruff lint and formatting checks passed.

A separate local PostgreSQL exercise verified that the executor rejected an owner connection, returned 500 rows from a 1,000-row table and canceled a slow three-way join after about 5.01 seconds.

**Remaining Neon check.** Once the reader credentials are configured, run the count example against the Task 4 database. The unchanged dataset should return 50,000 orders. Keep the slow-query exercise on a disposable local database.

See [design decisions](decisions.md) for the reasons behind the parser, role check and server timeout.
