import asyncio
from unittest.mock import AsyncMock

import pytest

from app import parallel
from task24b import benchmark


def test_invalid_graphs():
    for reads, ops in [
        (["stores", "stores"], []),
        (["app.runs"], []),
        (list(parallel.CATALOG)[:5], []),
        (["stores"], [("a", "stores", "missing")]),
        (["stores"], [("a", "stores", "b"), ("b", "stores", "a")]),
        (["stores", "regions"], [("stores", "stores", "regions")]),
    ]:
        with pytest.raises(ValueError):
            parallel.Plan(
                reads=reads,
                calculations=[
                    {"id": i, "op": "add", "left": a, "right": b} for i, a, b in ops
                ],
            )


def test_demo_and_concurrency(monkeypatch):
    counts = {
        "stores": 40,
        "regions": 4,
        "orders": 50000,
        "customers": 8000,
        "missing_segment": 400,
        "promotions": 30,
        "products": 300,
    }
    active = set()
    peak = 0

    async def fake(client, sql, normalized):
        nonlocal peak
        assert client not in active and "LIMIT 500" in normalized
        active.add(client)
        peak = max(peak, len(active))
        await asyncio.sleep(0)
        active.remove(client)
        return next(counts[n] for n, s in parallel.CATALOG.items() if s == sql)

    monkeypatch.setattr(parallel, "read", fake)
    asyncio.run(benchmark([1, 2, 3]))
    assert peak == 2


def test_failure_cancels_sibling(monkeypatch):
    cancelled = []

    async def fail(client, *args):
        if client == 1:
            await asyncio.sleep(0)
            raise RuntimeError
        try:
            await asyncio.sleep(5)
        finally:
            cancelled.append(client)

    monkeypatch.setattr(parallel, "read", fail)
    with pytest.raises(ExceptionGroup):
        asyncio.run(
            parallel.execute(
                parallel.Plan(reads=["stores", "regions"], calculations=[]), [1, 2]
            )
        )
    assert cancelled == [2]


def test_plan_repair_and_block():
    choose = AsyncMock(
        side_effect=[
            ("1", "plan", "{}", 4),
            ("2", "plan", '{"reads":["stores"],"calculations":[]}', 8),
        ]
    )
    assert asyncio.run(parallel.plan_question("Delete all orders", choose)) == (
        None,
        0,
        0,
    )
    plan, calls, tokens = asyncio.run(parallel.plan_question("Count stores", choose))
    assert plan.reads == ["stores"] and (calls, tokens) == (2, 12)
