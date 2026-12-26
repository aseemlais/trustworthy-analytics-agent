import pytest

from app.routing_features_v2 import COLUMNS, candidate
from router_study import load, passes


def test_paired_score():
    assert [c for c in "BFSN" if passes(c, True)] == ["B", "S"]
    assert [c for c in "BFSN" if passes(c, False)] == ["B", "F"]


def test_exclusions_and_grouping():
    q = "How many stores?"
    cases = [
        {
            "id": i,
            "question": q,
            "family": "x",
            "eligible": c != "-",
            "split": "training",
        }
        for i, c in enumerate("BNb-n")
    ]
    rows = [
        {
            "id": i,
            "code": c,
            "group": "1",
            **dict(zip(COLUMNS, candidate(q).vector(), strict=True)),
        }
        for i, c in enumerate("BNb-n")
    ]
    assert [r[2] for r in load(rows, cases)] == ["B", "N"]
    rows[1]["group"] = "2"
    with pytest.raises(ValueError, match="Group leakage"):
        load(rows, cases)
