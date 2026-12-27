import asyncio
from unittest.mock import AsyncMock

import pytest

from app import analysis26 as a
from app import metrics

Q = "Rank regions by sales in November 2026 versus October 2026"
DETAIL = Q + " and show the top store in the leading region"


@pytest.mark.parametrize(
    "extra",
    [
        "; DELETE FROM stores",
        " for cancelled orders",
        " excluding East",
        " order by city",
    ],
)
def test_refuse_before_read(extra):
    reader = AsyncMock()
    with pytest.raises(ValueError):
        asyncio.run(a.analyze(Q + extra, reader))
    reader.call_tool.assert_not_called()


def test_scope():
    q = "compare net revenue by store id " + a.PERIODS
    assert metrics.comparison_sql(q, region="West' OR true") is None
    assert "r.name='North'" in metrics.comparison_sql(q, region="North")


@pytest.mark.parametrize("bad", [True, False])
def test_follow_leader(monkeypatch, bad):
    regions = [
        {"region": r, "period_1": "20", "period_2": "15" if r == "East" else "3"}
        for r in a.REGIONS
    ]
    stores = [{"store_id": 7, "period_1": "21" if bad else "20", "period_2": "15"}]
    fetch = AsyncMock(side_effect=[regions, stores])
    monkeypatch.setattr(a, "fetch", fetch)
    if bad:
        with pytest.raises(ValueError, match="Totals disagree"):
            asyncio.run(a.analyze(DETAIL, None))
    else:
        result = asyncio.run(a.analyze(DETAIL, None))
        assert result["top_store"]["change"] == -5
        assert result["trace"]["reads"] == 2
    fetch.assert_called_with(None, "net revenue", "East")


def test_missing_period():
    with pytest.raises(ValueError):
        a.rank([{"store_id": 1, "period_1": None, "period_2": "12"}], "store_id")


def test_tie():
    rows = [{"store_id": i, "period_1": "12", "period_2": "20"} for i in (5, 2)]
    assert a.rank(rows, "store_id")[0]["store_id"] == 2
