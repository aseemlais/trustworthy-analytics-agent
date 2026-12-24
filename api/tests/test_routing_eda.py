import pytest

from app.routing_features import COLUMNS, VERSION, extract
from routing_eda import folds, overview, records


def test_connected_groups():
    rows = [
        ((i,), str(i), "easy", "strong_only" if i < 3 else "both") for i in range(10)
    ]
    rows.extend([((3,), "4", "easy", "fast_only"), ((4,), "5", "easy", "strong_only")])
    parts = folds(rows)
    assert sorted(i for p in parts for i in p) == list(range(12))
    assert any({3, 4, 5, 10, 11} <= set(p) for p in parts)
    assert overview(rows)["conflicts"] == 1
    with pytest.raises(ValueError):
        folds(rows[:2])


def test_check_export():
    case = {
        "id": "a",
        "question": "Count stores",
        "split": "dev",
        "tags": ["catalog"],
        "difficulty": "easy",
    }
    data = {
        "features": {
            "columns": COLUMNS,
            "version": VERSION,
            "ids": ["a"],
            "rows": [list(extract(case["question"]).vector())],
        },
        "excluded": {},
        "stage": "first",
        "outcomes": ["both"],
        "strong_only": [0],
    }
    assert len(records(data, [case])) == 1
    with pytest.raises(ValueError):
        records(data, [{**case, "split": "test"}])
    data["features"]["rows"][0][0] += 1
    with pytest.raises(ValueError):
        records(data, [case])
