import pytest

from tune_router import attempts, select


def test_pick_accuracy_then_fewer_strong():
    rows = [{"start": 0, "passed": p, "strong": s} for p, s in [(1, 0), (2, 3), (2, 1)]]
    assert select(rows) == rows[-1]


def test_replay_rejects_gaps_and_digest_changes():
    cases = {"a": {"split": "test"}}
    record = {"attempt": 1, "id": "a", "split": "test", "model": None, "passed": True}
    report = {
        "attempts": [record],
        "complete": True,
        "benchmark_sha256": "abc",
        "model": "fast",
    }
    assert attempts(report, "abc", cases, "fast") == {"a": [record]}
    with pytest.raises(ValueError):
        attempts(report, "other", cases, "fast")
    record["attempt"] = 2
    with pytest.raises(ValueError):
        attempts(report, "abc", cases, "fast")
