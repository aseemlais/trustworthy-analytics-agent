import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app import hybrid, parallel
from task25 import case


def test_policy():
    _, plan, _ = case("stores regions")
    assert hybrid.strategy(plan) == "combined"
    assert hybrid.strategy(plan, "Separate queries") == "dag"
    assert hybrid.strategy(plan, "Separate queries", 1) == "sequential"
    assert (
        hybrid.strategy(plan, "First count stores then separately count regions")
        == "sequential"
    )
    assert hybrid.strategy(case("stores")[1]) == "single"


def test_dependency_order():
    plan = parallel.Plan(
        reads=["stores", "regions"],
        calculations=[
            {"id": "gap", "op": "subtract", "left": "stores", "right": "pair"},
            {"id": "pair", "op": "add", "left": "regions", "right": "stores"},
        ],
    )

    async def tool(name, args):
        assert "pair" not in args["sql"]
        return SimpleNamespace(
            isError=False,
            structuredContent={
                "normalized_sql": parallel.sql_guard.validate_sql(
                    args["sql"], require_retail=True
                ),
                "rows": [{"stores": 40, "regions": 4}],
            },
        )

    events = []
    result = asyncio.run(
        hybrid.execute(plan, [SimpleNamespace(call_tool=tool)], trace=events.append)
    )
    assert result["values"]["gap"] == -4
    assert events[0]["reads"] == 1 and "stores" not in str(events)


def test_rejected_preview():
    client = AsyncMock()
    client.call_tool.return_value = SimpleNamespace(isError=True)
    with pytest.raises(ValueError):
        asyncio.run(hybrid.execute(case("stores regions")[1], [client]))
    assert client.call_tool.await_count == 1


def test_timeout(monkeypatch):
    async def stall(*args):
        raise TimeoutError

    monkeypatch.setattr(hybrid, "combined", stall)
    events = []
    with pytest.raises(TimeoutError):
        asyncio.run(hybrid.execute(case("stores regions")[1], [1], trace=events.append))
    assert events[0]["status"] == "timeout"
