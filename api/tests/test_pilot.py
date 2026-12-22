import json
from unittest.mock import Mock

import httpx
import pytest

import pilot
from app import llm


@pytest.mark.parametrize("provider", ["nvidia", "gemini"])
def test_pilot_response(provider):
    text = json.dumps({"status": "answerable", "sql": "SELECT count(*) FROM customers"})

    def reply(req):
        if provider == "gemini":
            assert req.headers["x-goog-api-key"] == "secret"
            body = {
                "usageMetadata": {"totalTokenCount": 10},
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"thought": True, "text": "private"},
                                {"text": text},
                            ]
                        }
                    }
                ],
            }
        else:
            assert req.headers["authorization"] == "Bearer secret"
            body = {
                "usage": {"total_tokens": 10},
                "choices": [
                    {"message": {"content": text, "reasoning_content": "private"}}
                ],
            }
        return httpx.Response(200, json=body)

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        plan, info = llm.pilot_call(client, provider, "model", "secret", "question", {})
    assert plan.sql and info["tokens"] == 10 and "private" not in str(info)


def test_pause_resume(tmp_path, monkeypatch):
    path = tmp_path / "pilot.json"
    monkeypatch.setattr(pilot.evaluate, "configure_reader", lambda: None)
    monkeypatch.setattr(pilot.sql_guard, "execute_sql", Mock(return_value=[{"n": 1}]))
    monkeypatch.setattr(pilot.time, "sleep", lambda _: None)
    mock = Mock(
        side_effect=[httpx.Response(429, headers={"retry-after": "90"}, text="private")]
        + [httpx.Response(200, json={}) for _ in pilot.IDS]
    )
    client = Mock(post=mock)
    args = (client, "nvidia", "model", "secret", path)
    pilot.run(*args)
    with pytest.raises(SystemExit):
        pilot.run(*args)
    assert mock.call_count == 1
    state = json.loads(path.read_text())
    assert state["interruptions"][0]["retry_after"] == 90
    state["resume_after"] = 0
    path.write_text(json.dumps(state))
    pilot.run(*args)
    pilot.run(*args)
    assert mock.call_count == 6
    assert "private" not in path.read_text() and "secret" not in path.read_text()
    assert json.loads(path.read_text())["remaining"] == 0


def test_rejected_sql(monkeypatch):
    monkeypatch.setattr(pilot.sql_guard, "execute_sql", lambda _: pytest.fail())
    assert (
        pilot.assess(
            {"type": "answerable"},
            llm.Plan(status="answerable", sql="DELETE FROM stores"),
            [],
        )
        == "guard_rejected"
    )


@pytest.mark.parametrize("listed", [True, False])
def test_nvidia_lookup(listed):
    def reply(req):
        assert req.headers["authorization"] == "Bearer secret"
        if req.method == "GET":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "nvidia/nemotron-test"
                            if listed
                            else "nvidia/nemotron-other"
                        }
                    ]
                },
            )
        assert listed and req.url.path == "/v1/chat/completions"
        return httpx.Response(404, text="model_not_found secret")

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        report = llm.nvidia_check(client, "nvidia/nemotron-test", "secret")
    assert report["listed"] == listed and "secret" not in str(report)
    assert report.get("hint") == ("model_lookup" if listed else None)
