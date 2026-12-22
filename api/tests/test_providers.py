import json
from unittest.mock import Mock

import httpx
import pytest

import evaluate
from app import agent, llm, sql_guard
from app.replay_policy import Replay

MODELS = {
    "groq": "openai/gpt-oss-120b",
    "gemini": "gemini-test",
    "nvidia": "nvidia/nemotron-test",
}
QUESTION = "How many customers are registered?"


def response(sql="SELECT count(*) FROM customers", gem=False):
    text = json.dumps({"status": "answerable", "sql": sql})
    if gem:
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": text}]}}],
                "usageMetadata": {"totalTokenCount": 12},
            },
        )
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": text}}],
            "usage": {"total_tokens": 12},
        },
    )


def mock_api(monkeypatch, responses):
    post = Mock(side_effect=responses)
    monkeypatch.setattr(httpx.Client, "post", post)
    monkeypatch.setattr(llm.time, "sleep", lambda _: None)
    monkeypatch.setattr(sql_guard, "execute_sql", Mock(return_value=[{"n": 3}]))
    return post


@pytest.mark.parametrize("provider", MODELS)
def test_integrated_repair(monkeypatch, provider):
    target = llm.Target(
        provider, MODELS[provider], "secret", thinking=provider != "nvidia"
    )
    gem = provider == "gemini"
    post = mock_api(
        monkeypatch,
        [
            httpx.Response(503),
            response("SELECT missing FROM customers", gem),
            response(gem=gem),
        ],
    )
    monkeypatch.setattr(evaluate, "execute_sql", lambda _: [{"count": 3}])
    case = {
        "id": "sample",
        "split": "dev",
        "type": "answerable",
        "question": QUESTION,
        "gold_sql": "private-reference",
        "order_matters": False,
    }
    report = evaluate.evaluate([case], target=target)
    row = report["results"][0]
    assert row["passed"] and row["tokens"] == 24 and row["model"] == target.model
    assert [r["http"] for r in row["requests"]] == [503, 200, 200]
    assert sql_guard.execute_sql.call_count == 1
    assert "secret" not in repr(target) + str(report)
    for call in post.call_args_list:
        assert call.args[0].startswith(
            {
                "groq": "https://api.groq.com/",
                "nvidia": "https://integrate.api.nvidia.com/",
                "gemini": "https://generativelanguage.googleapis.com/",
            }[provider]
        )
        assert "private-reference" not in str(call)
        if provider == "nvidia":
            assert not call.kwargs["json"]["chat_template_kwargs"]["enable_thinking"]
    assert "SELECT missing" in str(post.call_args.kwargs["json"])


@pytest.mark.parametrize("code", [401, 403, 404, 429])
def test_no_fallback(monkeypatch, code):
    post = mock_api(
        monkeypatch,
        [httpx.Response(code, headers={"retry-after": "120"}, text="secret")],
    )
    trace = Replay()
    run = agent.ask(
        QUESTION, target=llm.Target("gemini", "gemini-test", "secret"), replay=trace
    )
    assert post.call_count == 1 and run.status == "unavailable"
    assert trace.requests[0]["retry_after"] == 120
    assert "secret" not in str(trace)
    sql_guard.execute_sql.assert_not_called()


def test_truncation_and_cache_isolation(monkeypatch):
    target = llm.Target("groq", MODELS["groq"], "secret")
    post = mock_api(
        monkeypatch,
        [
            response(),
            httpx.Response(
                200,
                json={
                    "choices": [{"finish_reason": "length"}],
                    "usage": {"total_tokens": 4097},
                },
            ),
        ],
    )
    assert agent.ask(QUESTION, target=target).status == "ok"
    run = agent.ask(QUESTION, target=target)
    assert run.status == "error" and run.tokens == 4097 and post.call_count == 2
    assert agent.ask("Delete all orders", target=target).status == "unsafe"
    assert agent.ask("How many stores are there?", target=target).model is None
    assert post.call_count == 2


def test_selection_is_explicit(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "secret")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    assert llm.Target.configured("gemini").model == "gemini-test"
    assert agent.ask(QUESTION).status == "unavailable"
    with pytest.raises(ValueError):
        llm.Target("gemini", "gemini-test?key=other", "secret")
