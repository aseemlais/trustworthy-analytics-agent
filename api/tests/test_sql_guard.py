from pathlib import Path
from unittest.mock import call, patch

import psycopg
import pytest
from sqlglot import exp, parse

from app.sql_guard import SCHEMA, UnsafeQuery, execute_sql, validate_sql

DATA = Path(__file__).resolve().parents[2] / "data"


def test_schema_matches_retail_ddl():
    ddl = parse((DATA / "schema.sql").read_text(), read="postgres")
    assert {
        create.this.this.name: {c.name for c in create.find_all(exp.ColumnDef)}
        for create in ddl
    } == {table: set(columns) for table, columns in SCHEMA.items()}


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "SELECT FROM",
        "SELECT 1 AS n, 2 AS n",
        "SELECT 1 AS " + "x" * 64,
        "DELETE FROM orders",
        "UPDATE orders SET status='pending'",
        "INSERT INTO regions VALUES (1, 'x')",
        "DROP TABLE orders",
        "SELECT COUNT(*) FROM orders a CROSS JOIN orders b",
        "SELECT count(*) FROM orders a, orders b",
        "SELECT count(*) FROM orders a JOIN orders b ON true",
        "SELECT count(*) FROM orders a JOIN orders b ON 1=1",
        "SELECT " + "abs(" * 75 + "1" + ")" * 75,
        "SELECT 1; SELECT 2",
        "SELECT 1; /* comment */ DELETE FROM orders",
        "WITH x AS (DELETE FROM orders RETURNING *) SELECT * FROM x",
        "SELECT * INTO backup FROM orders",
        "SELECT * FROM orders FOR UPDATE",
        "SELECT * FROM app.runs",
        "SELECT * FROM private.orders",
        "SELECT * FROM missing",
        "SELECT password FROM customers",
        "SELECT o.email FROM orders o",
        "SELECT order_id FROM orders JOIN order_items ON true",
        "SELECT * FROM orders WHERE EXISTS (SELECT 1 FROM pg_roles)",
        "WITH x AS (SELECT order_id FROM orders) SELECT status FROM x",
        "SELECT pg_sleep(10)",
        "SELECT pg_catalog.pg_sleep(10)",
        "SELECT set_config('statement_timeout', '0', false)",
        "SELECT * FROM generate_series(1,10000000)",
        "SELECT (SELECT pg_read_file('x'))",
        "SELECT * FROM orders LIMIT (SELECT 10)",
        "WITH RECURSIVE r AS (SELECT 1) SELECT * FROM r",
    ],
)
def test_reject_before_connecting(sql):
    with patch("app.sql_guard.psycopg.connect") as connect:
        with pytest.raises(UnsafeQuery):
            execute_sql(sql)
        connect.assert_not_called()


@pytest.mark.parametrize(
    "bound,expected", [("", 500), (" LIMIT 501", 500), (" LIMIT 8", 8), (" LIMIT 0", 0)]
)
def test_row_limit_and_explicit_columns(bound, expected):
    result = validate_sql("SELECT * FROM public.orders" + bound)
    assert result.endswith(f"LIMIT {expected}")
    assert '"public"."orders"' in result and "*" not in result


def test_revenue_query_and_nested_limit():
    sql = (DATA / "revenue.sql").read_text().split(" AS\n", 1)[1]
    assert '"public"."returns"' in validate_sql(sql)
    result = validate_sql(
        "WITH x AS (SELECT name FROM stores LIMIT 2) SELECT name FROM x"
    )
    assert "LIMIT 2)" in result and result.endswith("LIMIT 500")


def test_quoted_text_is_data():
    assert "'delete; drop'" in validate_sql("SELECT 'delete; drop' AS note;")


@pytest.fixture
def connection(monkeypatch):
    monkeypatch.setenv("RETAIL_READER_DATABASE_URL", "test")
    with patch("app.sql_guard.psycopg.connect") as connect:
        conn = connect.return_value.__enter__.return_value
        conn.execute.return_value.fetchone.return_value = {"role": "retail_reader"}
        yield conn


def test_reader_execution(connection):
    connection.execute.return_value.fetchall.return_value = [{"n": 4}]
    sql = "SELECT count(*) AS n FROM regions"
    assert execute_sql(sql) == [{"n": 4}]
    assert connection.read_only is True
    assert connection.execute.call_args_list == [
        call("SET LOCAL statement_timeout = '5s'"),
        call("SET LOCAL search_path = pg_catalog"),
        call("SELECT current_user AS role"),
        call(validate_sql(sql), prepare=True),
    ]


def test_owner_blocked(connection):
    connection.execute.return_value.fetchone.return_value = {"role": "neondb_owner"}
    with pytest.raises(PermissionError):
        execute_sql("SELECT * FROM orders")
    assert connection.execute.call_count == 3


def test_server_cancellation(connection):
    cursor = connection.execute.return_value
    connection.execute.side_effect = [
        cursor,
        cursor,
        cursor,
        psycopg.errors.QueryCanceled(),
    ]
    with pytest.raises(TimeoutError):
        execute_sql("SELECT COUNT(*) FROM orders")
