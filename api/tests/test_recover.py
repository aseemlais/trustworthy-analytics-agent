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
