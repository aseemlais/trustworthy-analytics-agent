# Week 1, Task 4 — Load Neon and verify read-only access

**Result: passed.** PostgreSQL let `retail_reader` read all 184,374 rows across eight retail tables and rejected a test update. This meets the [Task 4 acceptance criterion](../SPEC.md#7-week-1-tasks). Direct application login still needs credentials.

## Database used

| Setting | Value |
| --- | --- |
| Neon project | `raspy-violet-86700395` |
| Branch | `br-flat-glade-bim0fc6x` |
| Database and schema | `neondb` / `public` |
| Import role | `neondb_owner` |
| Analytics role | `retail_reader` |

## How we loaded the data

1. Authenticated through the Neon connector. Confirmed that the branch had one database, `neondb`, with no user tables.
2. Generated synthetic retail data with [generate.py](../data/generate.py) using seed 42. We checked the staged CSVs against a fresh DuckDB run of the generator. All eight files matched byte for byte.
3. The connector rejected the full import because the request was too large. We confirmed that the database was still empty, then applied [schema.sql](../data/schema.sql) and loaded the data in smaller transactions. We loaded parent records first so every foreign key could resolve.
4. Counted rows in Neon as `retail_reader` and compared each count with the source.

Each batch committed separately. If a future import stops midway, check which batches committed before retrying. Replaying the full load against populated tables can cause duplicate primary keys.

## Verified row counts

| Table | Source rows | Neon rows |
| --- | ---: | ---: |
| regions | 4 | 4 |
| stores | 40 | 40 |
| customers | 8,000 | 8,000 |
| products | 300 | 300 |
| promotions | 30 | 30 |
| orders | 50,000 | 50,000 |
| order_items | 120,000 | 120,000 |
| returns | 6,000 | 6,000 |
| **Total** | **184,374** | **184,374** |

## How the role protects retail data

The owner created a separate analytics role so PostgreSQL can enforce access limits even if an unsafe query reaches the database. The following SQL records the setup already applied.

```sql
CREATE ROLE retail_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
GRANT USAGE ON SCHEMA public TO retail_reader;
GRANT SELECT ON public.regions, public.stores, public.customers,
    public.products, public.promotions, public.orders,
    public.order_items, public.returns TO retail_reader;
ALTER ROLE retail_reader SET statement_timeout = '5s';
```

The grants cover the eight named tables. Future tables require a separate access decision. The five-second timeout is a login default. Switching roles inside an existing session does not apply that default.

## Evidence from PostgreSQL

Direct login through the connector required a password. To test permissions, we temporarily granted the owner permission to switch roles and used `SET LOCAL ROLE retail_reader` inside a transaction. We revoked the temporary membership after successful checks. The failed write transaction rolled back its temporary grant.

The read check returned `retail_reader` and `50000`.

```sql
SELECT current_user, count(*) FROM public.orders;
```

The write check targeted zero rows. PostgreSQL still checks the caller's privileges, so even an unexpected success would leave the data unchanged.

```sql
UPDATE public.regions SET name = name WHERE false;
```

```text
permission denied for table regions
SQLSTATE: 42501
```

A separate privilege check confirmed SELECT on all eight tables and no INSERT, UPDATE, DELETE, TRUNCATE, TRIGGER or REFERENCES privileges on any of them. The role also lacked CREATE on the public schema.

Ruff passed and all eight local tests passed. The live Neon checks above were separate from the local tests.

## Before connecting the application

Configure a password for `retail_reader` through a secure credential workflow and store the connection string in the application's secret store. Keep owner credentials out of the analytics query path. In a fresh reader connection, run the following checks and repeat the zero-row update above.

```sql
SELECT current_database(), current_user, count(*) FROM public.orders;
SHOW statement_timeout;
```

Expect `neondb`, `retail_reader`, 50,000 orders for this dataset, a five-second timeout and SQLSTATE `42501` for the update.
