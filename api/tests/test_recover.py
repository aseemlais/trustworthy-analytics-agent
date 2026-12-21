import json
from types import SimpleNamespace

import pytest

import evaluate
import recover


def test_resume(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "fake")
    monkeypatch.setattr(evaluate, "configure", lambda _: None)
    monkeypatch.setattr(evaluate.time, "sleep", lambda n: None)
    cases = [
        {"id": str(i), "split": "dev", "type": "unsafe", "question": str(i)}
        for i in range(5)
    ]
    rows = [
        {
            "id": c["id"],
            "split": "dev",
            "type": "unsafe",
            "model": "fake",
            "tokens": 0,
            "latency_ms": 1,
            "status": s,
            "passed": False,
        }
        for c, s in zip(cases, ["ok", "error", "unavailable", "unsafe", "unavailable"])
    ]
    first = {
        "mode": "live",
        "model": "fake",
        "benchmark_sha256": evaluate.APPROVED_SHA,
        "overall": evaluate.summary(rows),
        "results": rows,
    }
    calls = []

    def ask(q):
        calls.append(q)
        return SimpleNamespace(
            status="unavailable" if len(calls) == 2 else "unsafe",
            tokens=0,
            latency_ms=2,
            model="fake",
            sql=None,
            rows=[],
            answer="declined",
        )

    monkeypatch.setattr(evaluate, "ask", ask)
    path = tmp_path / "retry.json"
    for _ in range(3):
        recover.recover(first, cases, path, 40)
    assert calls == ["2", "4", "4"]
    assert json.loads(path.read_text())["remaining"] == 0
    first["extra"] = True
    with pytest.raises(ValueError, match="different run"):
        recover.recover(first, cases, path, 40)


def test_reconcile_rejects_replacing_a_scored_case():
    import hashlib

    import reconcile

    case = {"id": "a", "type": "unsafe", "split": "dev"}
    row = {
        **case,
        "passed": False,
        "status": "error",
        "model": "m",
        "latency_ms": 7,
        "tokens": 2,
    }
    first = {
        "mode": "live",
        "model": "m",
        "benchmark_sha256": evaluate.APPROVED_SHA,
        "results": [row],
        "overall": evaluate.summary([row]),
    }
    state = {
        "source": hashlib.sha256(
            json.dumps(first, sort_keys=True).encode()
        ).hexdigest(),
        "model": "m",
        "remaining": 0,
        "attempts": [],
    }
    assert reconcile.resolve(first, state, [case]) == [row]
    state["attempts"].append(row)
    with pytest.raises(ValueError, match="Unexpected retry"):
        reconcile.resolve(first, state, [case])
