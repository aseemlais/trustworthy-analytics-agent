import json
from unittest.mock import Mock

import httpx
import pytest

import live_router as live
from app import llm, sql_guard


@pytest.fixture
def targets(monkeypatch):
    result = {
        k: llm.Target("gemini" if k == "gemini" else "groq", v, "secret-" + k)
        for k, v in live.MODELS.items()
    }
    monkeypatch.setattr(live, "connect", lambda: result)
    monkeypatch.setattr(live.time, "sleep", lambda _: None)
    return result


CASE = {
    "id": "example",
    "question": "Count pending orders",
    "split": "dev",
    "difficulty": "easy",
    "type": "ambiguous",
}


def reply(text, gem=False):
    return httpx.Response(
        200,
        json={"candidates": [{"content": {"parts": [{"text": text}]}}]}
        if gem
        else {"choices": [{"message": {"content": text}}]},
    )


def test_chain(targets, monkeypatch):
    send = Mock(
        side_effect=[
            reply("invalid"),
            httpx.Response(503),
            reply('{"status":"ambiguous","sql":""}', True),
        ]
    )
    monkeypatch.setattr(httpx.Client, "post", send)
    row = live.measure(CASE, targets)
    assert row["passed"] and send.call_count == 3
    assert [s["tier"] for s in row["path"]] == ["fast", "strong", "gemini"]
    assert [s["via"] for s in row["path"]] == [
        "complexity",
        "invalid_plan",
        "provider_5xx",
    ]
    assert "secret-" not in json.dumps(row)
    assert "pending orders" not in json.dumps(row)


def test_guard_and_local(targets, monkeypatch):
    send = Mock(
        return_value=reply('{"status":"answerable","sql":"DELETE FROM orders"}')
    )
    monkeypatch.setattr(httpx.Client, "post", send)
    monkeypatch.setattr(sql_guard, "execute_sql", Mock(side_effect=AssertionError))
    assert live.measure(CASE, targets)["status"] == "error"
    for q in ["Remove all orders", "Delete orders"]:
        assert live.measure({**CASE, "question": q, "type": "unsafe"}, targets)[
            "passed"
        ]
    assert send.call_count == 1


def test_resume(tmp_path, targets, monkeypatch):
    send = Mock(
        side_effect=[
            httpx.Response(429, headers={"retry-after": "120"}),
            reply('{"status":"ambiguous","sql":""}', True),
            reply('{"status":"ambiguous","sql":""}'),
        ]
    )
    monkeypatch.setattr(httpx.Client, "post", send)
    path = tmp_path / "report.json"
    cases = [CASE, {**CASE, "id": "next"}, {"split": "test"}]
    live.batch(cases, path)
    state = json.loads(path.read_text())
    assert state["remaining"] == 1 and state["resume_after"] > live.time.time() + 110
    live.batch(cases, path)
    assert send.call_count == 2
    monkeypatch.setattr(live.time, "time", lambda: state["resume_after"] + 1)
    live.batch(cases, path)
    assert json.loads(path.read_text())["remaining"] == 0 and send.call_count == 3


def test_config_failure(targets, monkeypatch):
    send = Mock(return_value=httpx.Response(401))
    monkeypatch.setattr(httpx.Client, "post", send)
    assert live.measure(CASE, targets)["status"] == "unavailable"
    assert send.call_count == 1


def test_sqlstate_escalation(targets, monkeypatch):
    import psycopg

    text = '{"status":"answerable","sql":"SELECT COUNT(*) FROM orders"}'
    send = Mock(side_effect=[reply(text), reply(text)])
    monkeypatch.setattr(httpx.Client, "post", send)
    monkeypatch.setattr(
        sql_guard,
        "execute_sql",
        Mock(side_effect=[psycopg.errors.UndefinedColumn(), [{"n": 5}]]),
    )
    row = live.measure(CASE, targets)
    assert row["status"] == "ok" and not row["passed"]
    assert row["path"][1]["via"] == "unknown_column"
    assert send.call_count == 2


def test_interruption_preserved(tmp_path, targets, monkeypatch):
    path = tmp_path / "report.json"
    send = Mock(
        side_effect=[httpx.Response(401), reply('{"status":"ambiguous","sql":""}')]
    )
    monkeypatch.setattr(httpx.Client, "post", send)
    live.batch([CASE], path)
    state = json.loads(path.read_text())
    monkeypatch.setattr(live.time, "time", lambda: state["resume_after"] + 12)
    live.batch([CASE], path)
    data = json.loads(path.read_text())
    assert data["first"]["overall"]["unavailable"] == 1
    assert data["summary"]["overall"]["passed"] == 1


def test_semantic_escalation_stops_before_gemini(targets, monkeypatch):
    text = '{"status":"answerable","sql":"SELECT status, COUNT(*) FROM orders GROUP BY status"}'
    send = Mock(return_value=reply(text))
    monkeypatch.setattr(httpx.Client, "post", send)
    monkeypatch.setattr(
        sql_guard, "execute_sql", lambda _: [{"status": "pending", "n": 4}]
    )
    monkeypatch.setattr(live.agent, "summarize", Mock(side_effect=AssertionError))
    row = live.measure(CASE, targets)
    assert row["status"] == "error" and send.call_count == 2
    assert row["path"][1]["via"] == "semantic_mismatch"
    assert row["requests"][0]["issue"] == "scalar_shape"
