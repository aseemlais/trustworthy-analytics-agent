from decimal import Decimal

import pytest

from app import semantics, sql_guard


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("SELECT count(*) FROM orders WHERE status='PENDING'", "'pending'"),
        ("SELECT count(*) FROM returns r WHERE r.reason='FIT'", "'Fit'"),
        ("SELECT count(*) FROM returns WHERE reason='lost'", "'lost'"),
        ("SELECT count(*) FROM returns WHERE lower(reason)='fit'", "'fit'"),
        ("SELECT count(*) FROM returns WHERE reason LIKE 'fit%'", "'fit%'"),
    ],
)
def test_ground(sql, expected):
    guarded = sql_guard.validate_sql(sql, require_retail=True)
    assert expected in sql_guard.validate_sql(
        semantics.ground(guarded), require_retail=True
    )


@pytest.mark.parametrize(
    ("question", "rows", "expected"),
    [
        ("How many products?", [{"id": 1}, {"id": 2}], "scalar_shape"),
        ("How many products per category?", [{"id": 1}, {"id": 2}], None),
        (
            "What percentage of orders are pending?",
            [{"p": Decimal(101)}],
            "share_range",
        ),
        ("What percentage of orders are pending?", [{"p": 100}], None),
        ("Growth as a percentage of prior sales?", [{"p": 200}], None),
        ("Top promotion IDs?", [{"promotion_id": None}], "missing_rank_key"),
        ("Top promotion IDs including missing?", [{"promotion_id": None}], None),
        ("Returned value by city", [{"city": "A", "net_sales": 3}], "returned_measure"),
        (
            "Returned value and gross sales by city",
            [{"city": "A", "gross_sales": 3, "returns": 2}],
            None,
        ),
    ],
)
def test_shape(question, rows, expected):
    assert semantics.mismatch(question, "SELECT 1", rows) == expected


def test_null_key():
    sql = "SELECT a.segment FROM customers a JOIN customers b ON a.segment=b.segment"
    assert (
        semantics.mismatch("Count per segment including missing", sql, [{"n": 1}])
        == "nullable_equality"
    )
    assert semantics.mismatch("Count per segment", sql, [{"n": 1}]) is None
