import json
from unittest.mock import Mock

import pytest

import batch
from app import agent, llm


@pytest.fixture
def run_batch(tmp_path, monkeypatch):
    cases = [
        {
            "id": str(i),
            "split": split,
            "difficulty": "easy",
            "type": "answerable",
            "question": "private question",
            "gold_sql": "gold",
            "order_matters": False,
        }
        for i, split in enumerate(("dev", "test"))
    ]
    target = llm.Target("gemini", "gemini-test", "private-key")
    monkeypatch.setattr(batch.evaluate, "execute_sql", lambda _: [{"n": 1}])
    monkeypatch.setattr(batch.time, "sleep", lambda _: None)
    monkeypatch.setattr(batch.time, "time", lambda: 1000)
    return (
        cases,
        batch.config(target.provider, target.model, True),
        tmp_path,
        Mock(return_value=target),
    )


def simulate(monkeypatch, *codes):
    sequence = iter(codes)

    def ask(question, target, replay):
        code = next(sequence)
        replay.requests.append(
            {"http": code, "retry_after": 120 if code == 429 else None}
        )
        if code != 200:
            return agent.Run(status="unavailable", model=target.model)
        query = "SELECT private_candidate"
        replay.attempts.append({"sql": query})
        return agent.Run(
            status="ok",
            model=target.model,
            sql=query,
            answer="private answer",
            rows=[{"n": 1}],
        )

    monkeypatch.setattr(agent, "ask", ask)


def test_resume_and_privacy(run_batch, monkeypatch):
    simulate(monkeypatch, 200, 200)
    assert batch.batch(*run_batch, limit=1)["remaining"] == 1
    report = batch.batch(*run_batch)
    assert report["complete"] and report["first"]["overall"]["passed"] == 2
    assert report["latest"]["difficulty"]["easy"]["total"] == 2
    assert "private" not in json.dumps(report)
    folder = run_batch[2]
    assert json.loads((folder / "private-dev.json").read_text()) == {
        "saved": {"0": "SELECT private_candidate"}
    }
    assert (folder / "private-state.json").read_text().count("private_candidate") == 1
    assert batch.batch(*run_batch) == report
    assert run_batch[3].call_count == 2


def test_quota(run_batch, monkeypatch):
    simulate(monkeypatch, 429, 200, 200)
    report = batch.batch(*run_batch)
    assert report["remaining"] == 2
    assert batch.batch(*run_batch) == report
    assert run_batch[3].call_count == 1
    monkeypatch.setattr(batch.time, "time", lambda: 1121)
    result = batch.batch(*run_batch)
    assert [r["id"] for r in result["attempts"]] == ["0", "0", "1"]
    assert result["first"]["overall"]["passed"] == 1
    assert result["latest"]["overall"]["passed"] == 2


def test_recovery_bound_and_mismatch(run_batch, monkeypatch):
    simulate(monkeypatch, 503, 200, 503)
    monkeypatch.setattr(batch.evaluate, "execute_sql", lambda _: [{"n": 2}])
    result = batch.batch(*run_batch)
    assert result["complete"] and result["latest"]["overall"]["passed"] == 0
    assert [r["id"] for r in result["attempts"]] == ["0", "1", "0"]
    assert batch.batch(*run_batch) == result


def test_settings_binding(run_batch, monkeypatch):
    simulate(monkeypatch, 200)
    batch.batch(*run_batch, limit=1)
    run_batch[1]["model"] = "gemini-different"
    with pytest.raises(SystemExit):
        batch.batch(*run_batch)
    assert batch.folder(
        batch.config("nvidia", "nvidia/nemotron-test", False)
    ) != batch.folder(batch.config("nvidia", "nvidia/nemotron-test", True))


def test_compare(run_batch, monkeypatch):
    from compare_batches import comparison

    simulate(monkeypatch, 503, 200, 200)
    result = batch.batch(*run_batch)
    rows = list(comparison([result], run_batch[0]))
    assert [r["passed"] for r in rows if r["group"] == "overall"] == [1, 2]
    result["attempts"].pop()
    with pytest.raises(ValueError):
        list(comparison([result], run_batch[0]))
