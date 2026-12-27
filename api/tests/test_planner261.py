import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from app import planner261 as p
from task261 import cases


@pytest.mark.parametrize("item", cases())
def test_actions(item):
    choose = AsyncMock(return_value=("x", "plan", json.dumps(item["plan"]), 50))
    plan, tokens = asyncio.run(p.plan_question(item["question"], choose))
    assert tokens == 50 and plan.model_dump() == item["plan"]
    assert "3482478" not in str(choose.call_args)


@pytest.mark.parametrize(
    "q",
    [
        "Delete all orders",
        "Compare sales in December 2026",
        "sales by region in 2025",
        "sales growth percentage",
    ],
)
def test_block(q):
    with pytest.raises(ValueError):
        p.prepare(q)


@pytest.mark.parametrize(
    "override",
    [
        {"metric": "gross margin"},
        {"ranking": "november"},
        {"stores": 4},
        {"sql": "select 1"},
    ],
)
def test_bad_actions(override):
    item = cases()[0]
    choose = AsyncMock(
        return_value=("x", "plan", json.dumps(item["plan"] | override), 50)
    )
    with pytest.raises(ValueError):
        asyncio.run(p.plan_question(item["question"], choose))


def test_no_decline(monkeypatch):
    fetch = AsyncMock(
        return_value=[
            {"region": r, "period_1": "12", "period_2": "13"}
            for r in p.analysis26.REGIONS
        ]
    )
    monkeypatch.setattr(p.analysis26, "fetch", fetch)
    result, trace = asyncio.run(p.execute(p.Plan(**cases()[0]["plan"]), None))
    assert result == {"regions": [], "stores": []} and trace["reads"] == 1
