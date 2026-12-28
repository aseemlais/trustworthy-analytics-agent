from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import main, sql_guard
from app import workspace as w


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "_clients", main.OrderedDict())
    with TestClient(main.app) as c:
        yield c


@pytest.mark.parametrize(
    "index,strategy", list(enumerate(["combined", "dag", "sequential"]))
)
def test_count_mcp(index, strategy, client, monkeypatch):
    def read(sql):
        sql_guard.validate_sql(sql, require_retail=True)
        if strategy == "combined":
            return [{"stores": 40, "regions": 4}]
        return [{"n": 40 if "stores" in sql else 4}]

    monkeypatch.setattr(sql_guard, "execute_sql", read)
    response = client.post(
        "/analysis", json={"mode": "counts", "question": w.COUNTS[index]}
    )
    assert (
        response.status_code == 200 and "no-store" in response.headers["cache-control"]
    )
    r = response.json()
    assert r["trace"]["strategy"] == strategy
    assert r["data"]["regions"] == 4 and r["tokens"] == 0


def test_decline_and_rate(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy")
    monkeypatch.setenv("ROUTER_STRONG_MODEL", "demo")
    choose = AsyncMock()
    monkeypatch.setattr(w.llm, "tool_turn", choose)
    for _ in range(10):
        assert (
            client.post(
                "/analysis", json={"mode": "regional", "question": "Delete all orders"}
            ).status_code
            == 422
        )
    choose.assert_not_awaited()
    assert client.post("/analysis", json={"mode": "investigate"}).status_code == 429


def test_no_tool_input(client):
    assert (
        client.post("/analysis", json={"mode": "counts", "sql": "select 1"}).status_code
        == 422
    )


def test_failure_hidden(client, monkeypatch):
    monkeypatch.setattr(
        w, "execute", AsyncMock(side_effect=RuntimeError("private detail"))
    )
    r = client.post("/analysis", json={"mode": "investigate"})
    assert r.status_code == 503 and "private detail" not in r.text


def test_custom(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy")
    monkeypatch.setenv("ROUTER_STRONG_MODEL", "demo")
    monkeypatch.setattr(
        w.llm,
        "tool_turn",
        AsyncMock(
            return_value=("id", "plan", '{"reads":["stores"],"calculations":[]}', 42)
        ),
    )
    monkeypatch.setattr(sql_guard, "execute_sql", lambda sql: [{"n": 40}])
    r = client.post(
        "/analysis", json={"mode": "counts", "question": "How many stores?"}
    ).json()
    assert r["tokens"] == 42 and r["data"] == {"stores": 40}
