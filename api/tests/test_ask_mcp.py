import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app import llm, sql_guard
from ask_mcp import answer, query


def reply(**data):
    return SimpleNamespace(isError=False, structuredContent=data)


def test_uses_mcp_for_both_steps(monkeypatch):
    monkeypatch.setattr(sql_guard, "execute_sql", lambda *a: pytest.fail())
    client = AsyncMock()
    client.call_tool.side_effect = [
        reply(normalized_sql="preview"),
        reply(rows=[{"store_count": 40}]),
    ]
    run = asyncio.run(answer(client, "How many stores are there?"))
    assert run.status == "ok" and "40" in run.answer
    first, second = client.call_tool.call_args_list
    assert first.args[0] == "validate_retail_sql"
    assert second.args[0] == "run_retail_sql"
    assert first.args[1] == second.args[1]


def test_rejection():
    client = AsyncMock()
    client.call_tool.return_value = SimpleNamespace(isError=True)
    with pytest.raises(sql_guard.UnsafeQuery):
        asyncio.run(query(client, "SELECT 1"))
    assert client.call_tool.await_count == 1


def test_provider_opt_in(monkeypatch):
    client = AsyncMock()
    q = "How many customers have a NULL segment?"
    with pytest.raises(ValueError):
        asyncio.run(answer(client, q))
    for k, v in {
        "GROQ_API_KEY": "mock",
        "ROUTER_FAST_MODEL": "fast",
        "ROUTER_STRONG_MODEL": "strong",
    }.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(
        llm,
        "request_plan",
        lambda *a, **k: (
            llm.Plan(
                status="answerable",
                sql="SELECT COUNT(*) AS n FROM customers WHERE segment IS NULL",
            ),
            {"http": 200, "tokens": 30},
        ),
    )
    client.call_tool.side_effect = [
        reply(normalized_sql="preview"),
        reply(rows=[{"n": 5}]),
    ]
    run = asyncio.run(answer(client, q, groq=True))
    assert run.model == "fast" and run.rows == [{"n": 5}]
