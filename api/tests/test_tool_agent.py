import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app import agent, llm, sql_guard, tool_agent
from task24 import STORES

SCHEMA = {
    "tables": {k: v.split() for k, v in sql_guard.COLUMNS.items()},
    "definitions": agent.DEFINITIONS,
}
VALIDATE = ("validate_retail_sql", json.dumps({"sql": STORES}))
READ = ("run_retail_sql", "{}")
START = ("retail_schema", "{}")


def exercise(*calls):
    client = AsyncMock()
    client.call_tool.side_effect = [
        SimpleNamespace(
            isError=False,
            structuredContent={"normalized_sql": sql_guard.validate_sql(STORES)},
        ),
        SimpleNamespace(
            isError=False,
            structuredContent={"rows": [{"secret_value": 4321}], "at_row_cap": False},
        ),
    ]
    actions = iter(enumerate(calls))

    async def choose(messages, tools):
        assert "secret_value" not in json.dumps(messages)
        assert "4321" not in json.dumps(messages)
        i, (name, raw) = next(actions)
        return str(i), name, raw, 7

    report = asyncio.run(tool_agent.run(client, SCHEMA, "How many stores?", choose))
    return report, client.call_tool.await_args_list


def test_recovery_and_row_isolation():
    report, calls = exercise(
        ("retail_schema", "{"), START, VALIDATE, READ, ("finish", "{}")
    )
    assert report["tokens"] == 35 and report["results"] == [[{"secret_value": 4321}]]
    assert [call.args[1] for call in calls] == [{"sql": STORES}] * 2


@pytest.mark.parametrize(
    ("actions", "status", "count"),
    [
        ([READ], "invalid_call", 0),
        (
            [START, ("validate_retail_sql", '{"sql":"DELETE FROM orders"}')],
            "rejected",
            0,
        ),
        (
            [
                START,
                VALIDATE,
                ("run_retail_sql", '{"sql":"SELECT 1"}'),
                ("run_retail_sql", "[]"),
            ],
            "invalid_arguments",
            1,
        ),
        ([START, VALIDATE, READ, VALIDATE], "repeated_query", 2),
        ([START, ("finish", "{}")], "invalid_call", 0),
        ([START, ("unknown", "{}")], "invalid_call", 0),
    ],
)
def test_stop(actions, status, count):
    report, calls = exercise(*actions)
    assert (
        report["status"] == status and len(calls) == count and "results" not in report
    )


def test_difference():
    assert tool_agent.difference([[{"a": "1.20"}], [{"b": "0.10"}]]) == "1.10"
    assert tool_agent.difference([[{"a": None}], [{"b": 1}]]) is None


def test_native_call():
    target = llm.Target("groq", "test", "mock")
    client = AsyncMock()
    msg = {
        "type": "function",
        "id": "call_1",
        "function": {"name": "retail_schema", "arguments": "{}"},
    }
    client.post.return_value = httpx.Response(
        200,
        json={
            "choices": [{"message": {"tool_calls": [msg]}}],
            "usage": {"total_tokens": 21},
        },
    )
    assert asyncio.run(llm.tool_turn(client, target, [], [])) == (
        "call_1",
        "retail_schema",
        "{}",
        21,
    )
    client.post.return_value = httpx.Response(429, headers={"retry-after": "20"})
    with pytest.raises(llm.ModelUnavailable, match="provider_http_429"):
        asyncio.run(llm.tool_turn(client, target, [], []))
