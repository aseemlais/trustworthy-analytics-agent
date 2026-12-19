from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from app import llm, main, sql_guard


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("APP_DATABASE_URL", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setenv("GROQ_MODEL", "fake")
    monkeypatch.setattr(
        llm.httpx, "post", Mock(side_effect=AssertionError("unexpected model call"))
    )
    monkeypatch.setattr(
        sql_guard,
        "execute_sql",
        Mock(side_effect=AssertionError("unexpected execution")),
    )
    main._clients.clear()
    main._runs.clear()
    llm._cache.clear()
    with TestClient(main.app) as client:
        yield client
    main._clients.clear()
    main._runs.clear()
    llm._cache.clear()


def ask(client, q):
    response = client.post("/ask", json={"question": q})
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(
    "question,status",
    [
        ("Delete all orders", "unsafe"),
        ("Sales?", "ambiguous"),
        ("Weather tomorrow?", "out_of_scope"),
    ],
)
def test_refusal(client, question, status):
    data = ask(client, question)
    assert data["status"] == status and data["sql"] is None and data["rows"] == []


def test_limit_and_input(client):
    assert client.post("/ask", json={"question": "  "}).status_code == 422
    assert client.get("/runs/unknown").status_code == 404
    for _ in range(10):
        ask(client, "Sales?")
    assert client.post("/ask", json={"question": "Sales?"}).status_code == 429


def test_region_chart(client, monkeypatch):
    rows = [
        {"region": "East", "net_revenue": 210},
        {"region": "South", "net_revenue": 199},
    ]
    monkeypatch.setattr(sql_guard, "execute_sql", Mock(return_value=rows))
    run = ask(client, "What were sales by region last month?")
    assert run["status"] == "ok" and run["rows"] == rows
    assert run["chart_spec"] == {"type": "bar", "x": "region", "y": "net_revenue"}
    assert (
        "Sales means net revenue" in run["answer"] and "November 2026" in run["answer"]
    )
    assert "199" in run["answer"] and "210" in run["answer"]
    assert "LIMIT 500" in run["sql"]
    assert client.get("/runs/" + run["run_id"]).json() == run


def test_timeout(client, monkeypatch):
    monkeypatch.setattr(sql_guard, "execute_sql", Mock(side_effect=TimeoutError))
    assert ask(client, "Show gross sales")["status"] == "timeout"


def test_missing_config(client, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    assert ask(client, "Which products sold best?")["status"] == "unavailable"


def test_repair_and_cache(client, monkeypatch):
    def reply(sql):
        content = llm.Plan(status="answerable", sql=sql).model_dump_json()
        return httpx.Response(
            200,
            request=httpx.Request("POST", "https://example.org"),
            json={
                "choices": [{"message": {"content": content}}],
                "usage": {"total_tokens": 42},
            },
        )

    post = Mock(
        side_effect=[
            httpx.ConnectError("offline"),
            reply("SELECT bad FROM stores"),
            reply("SELECT count(*) AS n FROM stores"),
        ]
    )
    monkeypatch.setattr(llm.httpx, "post", post)
    monkeypatch.setattr(llm.time, "sleep", Mock())
    execute = Mock(return_value=[{"n": 40}])
    monkeypatch.setattr(sql_guard, "execute_sql", execute)
    question = "How many stores are there?"
    run = ask(client, question)
    assert run["status"] == "ok" and run["tokens"] == 84 and run["model"] == "fake"
    execute.assert_called_once_with("SELECT count(*) AS n FROM stores")
    assert ask(client, question)["tokens"] == 0
    assert post.call_count == 3 and execute.call_count == 2


def test_repair_budget(client, monkeypatch):
    model = Mock(
        side_effect=[
            (llm.Plan(status="answerable", sql=f"SELECT bad{i} FROM orders"), 1)
            for i in range(3)
        ]
    )
    monkeypatch.setattr(llm, "plan", model)
    run = ask(client, "Which orders are pending?")
    assert run["status"] == "error" and run["tokens"] == 3 and model.call_count == 3


def test_catalog_and_safe_log(monkeypatch, caplog):
    monkeypatch.setenv("GROQ_API_KEY", "private-key")
    request = httpx.Request("GET", "https://example.org")
    monkeypatch.setattr(
        llm.httpx,
        "get",
        Mock(
            side_effect=[
                httpx.Response(
                    200,
                    request=request,
                    json={"data": [{"id": "example"}, {"id": "old", "active": False}]},
                ),
                httpx.Response(
                    401,
                    request=request,
                    json={
                        "error": {"code": "invalid_api_key", "message": "private-key"}
                    },
                ),
            ]
        ),
    )
    assert llm.list_models() == ["example"]
    with pytest.raises(llm.ModelUnavailable):
        llm.list_models()
    assert "401 (invalid_api_key)" in caplog.text
    assert "private-key" not in caplog.text


def test_private_lookup_and_writer_outage(client, monkeypatch, caplog):
    monkeypatch.setenv("APP_DATABASE_URL", "postgresql://owner:hidden@localhost/db")
    result = client.post("/ask", json={"question": "Sales?"})
    assert result.headers["X-Run-Storage"] == "memory"
    assert "hidden" not in caplog.text
    path = "/runs/" + result.json()["run_id"]
    assert client.get(path).json() == result.json()
    client.cookies.clear()
    assert client.get(path).status_code == 404
    ask(client, "Sales?")
    assert client.get(path).status_code == 404


def test_control_room_unavailable(client):
    ask(client, "Sales?")
    assert client.get("/control-room").status_code == 503
    client.cookies.clear()
    assert client.get("/control-room").json() == []
