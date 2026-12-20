"""One-time seed-42 import into an approved, empty Neon database."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import psycopg
from dotenv import load_dotenv
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from data import benchmark
from data.generate import ROOT, load

READER = "retail_reader"
TABLES = (
    "regions",
    "stores",
    "customers",
    "products",
    "promotions",
    "orders",
    "order_items",
    "returns",
)


def counts(db):
    return {
        table: db.execute(f"SELECT count(*) FROM public.{table}").fetchone()[0]
        for table in TABLES
    }


def install(admin, password):
    """Use one transaction. Never replace existing objects or reset an existing login."""
    if len(password) < 24:
        raise ValueError("Use a new random reader password of at least 24 characters.")
    with admin.transaction():
        admin.execute("SET LOCAL search_path = public")
        if admin.execute("""
            SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema'
            LIMIT 1
        """).fetchone():
            raise ValueError("Target database is not empty.")
        if admin.execute(
            "SELECT 1 FROM pg_roles WHERE rolname=%s", (READER,)
        ).fetchone():
            raise ValueError("Reader already exists. Refusing to reuse or modify it.")

        with TemporaryDirectory() as tmp, duckdb.connect(":memory:") as local:
            folder = Path(tmp)
            load(local, folder, seed=42, generator=benchmark.generate)
            admin.execute((ROOT / "schema.sql").read_text())
            expected = {}
            for table in TABLES:
                expected[table] = local.execute(
                    f"SELECT count(*) FROM {table}"
                ).fetchone()[0]
                with admin.cursor().copy(
                    f"COPY public.{table} FROM STDIN WITH (FORMAT CSV, HEADER)"
                ) as copy:
                    copy.write((folder / f"{table}.csv").read_bytes())
            if counts(admin) != expected:
                raise RuntimeError("Row count mismatch")
            # Collect planner statistics before the first time-limited benchmark query.
            for table in TABLES:
                admin.execute(f"ANALYZE public.{table}")

        # Only send the SCRAM verifier in SQL, never the plaintext password.
        verifier = admin.pgconn.encrypt_password(
            password.encode(), READER.encode(), b"scram-sha-256"
        )
        admin.execute(
            sql.SQL("CREATE ROLE retail_reader LOGIN NOINHERIT PASSWORD {}").format(
                sql.Literal(verifier.decode())
            )
        )
        admin.execute("GRANT USAGE ON SCHEMA public TO retail_reader")
        for table in TABLES:
            admin.execute(f"GRANT SELECT ON public.{table} TO retail_reader")
        admin.execute("ALTER ROLE retail_reader SET statement_timeout = '5s'")
        check_grants(admin)
    return expected


def check_grants(db):
    if db.execute("""
        SELECT has_schema_privilege('retail_reader','public','CREATE')
            OR has_database_privilege('retail_reader', current_database(), 'CREATE')
    """).fetchone()[0]:
        raise RuntimeError("Reader inherits CREATE rights. Check database defaults.")
    for table in TABLES:
        if db.execute(
            """
            SELECT has_table_privilege('retail_reader', %s,
              'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
        """,
            (f"public.{table}",),
        ).fetchone()[0]:
            raise RuntimeError(f"Unexpected write grants on {table}")


def verify(reader, expected):
    if reader.execute("SELECT current_user, session_user").fetchone() != (
        READER,
        READER,
    ):
        raise RuntimeError("Expected a direct retail_reader login")
    check_grants(reader)
    if counts(reader) != expected:
        raise RuntimeError("Reader count mismatch")
    try:
        with reader.transaction():
            reader.execute("UPDATE public.orders SET status=status WHERE false")
    except psycopg.errors.InsufficientPrivilege:
        return
    raise RuntimeError("Reader unexpectedly permitted UPDATE")


def main():
    load_dotenv(ROOT.parent / ".env", interpolate=False)
    url = os.getenv("NEON_ADMIN_URL")
    password = os.getenv("NEON_READER_PASSWORD")
    if not url or not password:
        raise SystemExit("Missing NEON_ADMIN_URL or NEON_READER_PASSWORD")
    options = conninfo_to_dict(url)
    host = options.get("host", "")
    if (
        not host.endswith(".neon.tech")
        or "-pooler." in host
        or "," in host
        or "hostaddr" in options
    ):
        raise ValueError("Use the direct Neon endpoint")
    options.update(sslmode="verify-full", sslrootcert="system", connect_timeout=15)
    with psycopg.connect(**options) as admin:
        expected = install(admin, password)
    print("Import committed. Checking the separate reader login.")
    options.update(user=READER, password=password)
    with psycopg.connect(**options) as reader:
        verify(reader, expected)
    print(expected)
    print("Reader SELECT succeeded and UPDATE was denied (42501).")


if __name__ == "__main__":
    try:
        main()
    except (psycopg.Error, ValueError, RuntimeError) as exc:
        # Connection and SQL exceptions may contain sensitive values.
        raise SystemExit(
            f"Setup failed: {type(exc).__name__}, SQLSTATE {getattr(exc, 'sqlstate', None)}"
        ) from None
