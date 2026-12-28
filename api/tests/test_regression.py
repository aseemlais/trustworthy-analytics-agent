import pytest

from regression import compare

A = {
    "id": "q001",
    "split": "dev",
    "type": "answerable",
    "passed": True,
    "status": "ok",
    "tokens": 0,
}
B = dict(A, id="q002", passed=False, status="unavailable")


def test_even_trade_still_regresses():
    assert compare([A, B], [dict(A, id="q002"), dict(B, id="q001")]) == {
        "gains": ["q002"],
        "regressions": ["q001"],
        "unexpected": [],
    }


@pytest.mark.parametrize(
    "rows", [[A], [A, A], [A, dict(B, split="test")], [A, dict(B, type="unsafe")]]
)
def test_scope_mismatch(rows):
    with pytest.raises(ValueError):
        compare([A, B], rows)


def test_unexpected_failure_and_model_usage():
    assert compare([A, B], [dict(A, tokens=1), dict(B, status="error")])[
        "unexpected"
    ] == ["q001", "q002"]
