import pytest

from app.routing_features import COLUMNS, extract
from app.routing_features_v2 import COLUMNS as NEW
from app.routing_features_v2 import candidate


@pytest.mark.parametrize(
    ("text", "n"),
    [
        ("Sales 2026-01-01 to 2026/02/01", 2),
        ("From 2 March 2026 through Apr 4th, 2026", 2),
        ("Sales Q2 2026", 0),
        ("Sales for November 2026", 0),
        ("Items over 1000", 0),
    ],
)
def test_date(text, n):
    assert candidate(text).explicit_date_count == n


@pytest.mark.parametrize(
    ("text", "flag"),
    [
        ("Change from March to April 2025", True),
        ("Q2 vs Q3", True),
        ("Compare branches in 2025", False),
        ("Compare stores in June 2025", False),
        ("June and July combined", False),
        ("Sales week-over-week", True),
        ("Before and after a campaign", True),
    ],
)
def test_compare(text, flag):
    assert candidate(text).period_comparison == flag


@pytest.mark.parametrize(
    ("text", "flag"),
    [
        ("Moving 7-day average", True),
        ("Trailing 3 month sales", True),
        ("Running total by store", True),
        ("What are the lead products?", False),
        ("How many running shoes?", False),
        ("Top 5 shops", False),
        ("Dense rank by customer", True),
    ],
)
def test_window(text, flag):
    assert candidate(text).window == flag


def test_extension():
    q = "Weekly totals by return date within 10 days of purchase"
    row = candidate(q)
    assert row.elapsed_time and row.return_date_basis and row.time_breakdown
    assert not candidate("Revenue by sale date").return_date_basis
    assert NEW[: len(COLUMNS)] == COLUMNS and len(row.vector()) == 19
    assert extract("Compare regions in 2025").period_comparison
    assert candidate("Ｑ１ vs Q2") == candidate("Q1 vs Q2")


def test_period_is_not_full_date():
    assert candidate("Sales in Q1 2026").calendar_period
    assert not candidate("May I see item prices?").calendar_period
    assert not candidate("Sales on 2026-01-01").calendar_period


def test_elapsed_requires_duration():
    assert candidate("Returns two weeks after purchase").elapsed_time
    assert candidate("Delivery 14 days after dispatch").elapsed_time
    assert not candidate("Gross sales last month before discounts").elapsed_time
