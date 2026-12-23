import json

import pytest

from app.routing_features import COLUMNS, VERSION, extract
from routing_dataset import matrix


def test_contract():
    assert VERSION == 1
    assert COLUMNS == (
        "word_count",
        "explicit_date_count",
        "estimated_tables",
        "aggregate",
        "distinct",
        "grouping",
        "ranking",
        "window",
        "temporal",
        "comparison",
        "period_comparison",
        "ratio",
        "return_adjustment",
        "missing_values",
        "monetary",
    )
    assert extract("How many stores are there?").vector() == (
        5,
        0,
        1,
        1,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
    )


@pytest.mark.parametrize(
    "question,tables",
    [
        ("Count stores by region", 2),
        ("Gross sales by region", 4),
        ("Sales by region", 5),
        ("Net revenue by customer segment", 4),
        ("Gross margin by category", 4),
        ("How many distinct product categories?", 1),
        ("What time is it?", 0),
    ],
)
def test_schema_paths(question, tables):
    assert extract(question).estimated_tables == tables


def test_normalization():
    row = extract("TOP 5 regions by net revenue last month")
    assert row == extract("ＴＯＰ  5 regions by net re\u200bvenue LAST month?")
    assert row.temporal and row.ranking and row.return_adjustment and row.grouping
    assert not row.period_comparison
    assert not extract("Gross sales").return_adjustment
    assert not extract("List product prices").aggregate


def test_time_and_windows():
    row = extract("Compare rolling monthly averages for 2025-01-01 vs 2026-01-01")
    assert row.window and row.period_comparison and row.explicit_date_count == 2
    row = extract("Which customers increased spending by 20% last quarter?")
    assert row.ratio and row.comparison and not row.grouping
    row = extract("Count distinct missing segments")
    assert row.distinct and row.missing_values and not row.temporal


@pytest.mark.parametrize("text", ["", "   ", "%%%", "\u200b", "x" * 501, None])
def test_invalid(text):
    with pytest.raises(ValueError):
        extract(text)


def test_private_inputs():
    dev = {
        "id": "d",
        "split": "dev",
        "question": "Count customers",
        "gold_sql": "hidden",
    }
    data = matrix([dev, {"split": "test"}])
    assert data == matrix(
        [dict(dev, difficulty="hard", gold_sql="different", passed=True)]
    )
    assert data["rows"] == [extract(dev["question"]).vector()]
    assert "hidden" not in json.dumps(data) and "Count customers" not in json.dumps(
        data
    )
    with pytest.raises(ValueError):
        matrix([dev, dev])
    with pytest.raises(ValueError):
        matrix([{"split": "test"}])
