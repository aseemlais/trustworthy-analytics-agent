import asyncio
from decimal import Decimal as D
from unittest.mock import AsyncMock

import pytest

from app import investigate as inv


def example():
    region = {"region": "South", "october": D(100), "november": D(60)}
    stores = [{"store_id": 11, **region}]
    amounts = [
        {
            "store_id": 11,
            "sale_month": m,
            "completed_count": n,
            "gross": str(v),
            "refunded": "10",
        }
        for m, n, v in zip(inv.MONTHS, [10, 5], [110, 70], strict=True)
    ]
    categories = [{"category": "Home", "period_1": "100", "period_2": "60"}]
    return region, stores, amounts, categories


@pytest.mark.parametrize(
    "bad", ["category", "missing", "duplicate", "orders", "refund", "total"]
)
def test_bad_evidence(bad):
    region, stores, amounts, categories = example()
    if bad == "category":
        categories[0]["period_2"] = "61"
    if bad == "missing":
        amounts.pop()
    if bad == "duplicate":
        amounts.append(amounts[0])
    if bad == "orders":
        amounts[0]["completed_count"] = 0
    if bad == "refund":
        amounts[0]["refunded"] = "120"
    if bad == "total":
        region["october"] = D(101)
    with pytest.raises(ValueError):
        inv.reconcile(region, stores, amounts, categories)


def test_reconcile():
    report = inv.findings(*inv.reconcile(*example()))
    assert report["order_volume_component"] == -50
    assert report["aov_component"] == 10
    assert (
        report["gross_change"] + report["return_offset"] == report["net_change"] == -40
    )


def test_parallel_followup(monkeypatch):
    _, _, amounts, categories = example()
    regions = [
        {
            "region": name,
            "period_1": "100",
            "period_2": "60" if name == "South" else "101",
        }
        for name in inv.base.REGIONS
    ]
    stores = [{"store_id": 11, "period_1": "100", "period_2": "60"}]
    monkeypatch.setattr(inv.base, "fetch", AsyncMock(side_effect=[regions, stores]))
    both = asyncio.Event()
    seen = set()

    async def read(client, sql):
        assert "South" in sql
        seen.add(client)
        if len(seen) == 2:
            both.set()
        await asyncio.wait_for(both.wait(), 1)
        return amounts if client == 1 else categories

    monkeypatch.setattr(inv.base, "guarded_rows", read)
    _, report = asyncio.run(inv.investigate(inv.decline_plan(), 1, 2))
    assert "South" in inv.explain(report)
    assert report["trace"]["reads"] == 4


def test_invalid_region():
    with pytest.raises(ValueError):
        inv.store_sql("Other")
