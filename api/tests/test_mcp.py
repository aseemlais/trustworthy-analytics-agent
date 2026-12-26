import asyncio
from decimal import Decimal

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from app import mcp_server as server
from check_mcp import check


def test_stdio_without_reader():
    assert asyncio.run(asyncio.wait_for(check(), 45)) is None


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM orders",
        "SELECT * FROM app.steps",
        "SELECT * FROM pg_catalog.pg_roles",
        "SELECT 1",
        "SELECT nonexistent FROM stores",
        "SELECT * FROM orders; DROP TABLE stores",
    ],
)
def test_guard_before_execution(monkeypatch, sql):
    monkeypatch.setattr(server.sql_guard, "execute_sql", lambda _: pytest.fail())
    for fn in (server.validate_retail_sql, server.run_retail_sql):
        with pytest.raises(ToolError, match="Rejected"):
            fn(sql)


def test_reader_errors_and_values(monkeypatch):
    sql = "SELECT unit_price FROM order_items"

    def fail(_):
        raise PermissionError("private details")

    monkeypatch.setattr(server.sql_guard, "execute_sql", fail)
    with pytest.raises(ToolError) as exc:
        server.run_retail_sql(sql)
    assert "private" not in str(exc.value)
    monkeypatch.setattr(
        server.sql_guard, "execute_sql", lambda _: [{"unit_price": Decimal("2.30")}]
    )
    assert server.run_retail_sql(sql)["rows"] == [{"unit_price": "2.30"}]
