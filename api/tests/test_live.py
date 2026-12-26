import pytest

from app import live, llm, sql_guard


@pytest.fixture
def route(monkeypatch):
    for name, value in {
        "GROQ_API_KEY": "mock",
        "GEMINI_API_KEY": "mock",
        "ROUTER_FAST_MODEL": "fast",
        "ROUTER_STRONG_MODEL": "strong",
        "ROUTER_FALLBACK_MODEL": "gemini-lite",
    }.items():
        monkeypatch.setenv(name, value)

    def run(*responses, question="How many customers have a NULL segment?"):
        it = iter(responses)
        monkeypatch.setattr(llm, "request_plan", lambda *a, **k: next(it))
        return live.ask(question)

    return run


CLARIFY = (llm.Plan(status="ambiguous", sql=""), {"http": 200, "tokens": 12})
LIMIT = (None, {"http": 429, "status": "http_error"})


def test_fallback(route):
    result = route((None, {"status": "invalid_response", "tokens": 3}), LIMIT, CLARIFY)
    assert [s.tier for s in result.routing] == ["fast", "strong", "gemini"]
    assert result.tokens == 15
    assert result.routing[-1].reason == "rate limit"


def test_no_key(route, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    assert route(LIMIT).status == "unavailable"


def test_guard(route, monkeypatch):
    monkeypatch.setattr(sql_guard, "execute_sql", lambda *a: pytest.fail())
    assert (
        route(
            (llm.Plan(status="answerable", sql="DELETE FROM orders"), {"http": 200})
        ).status
        == "error"
    )
    assert route(question="Delete all orders").routing[0].tier == "local"
    assert route((None, {"http": 401, "status": "http_error"})).status == "unavailable"


def test_strong(route):
    assert (
        route(CLARIFY, question="Compare quarterly gross margins by product category")
        .routing[0]
        .tier
        == "strong"
    )


def test_local(route, monkeypatch):
    monkeypatch.setattr(sql_guard, "execute_sql", lambda *a: [{"store_count": 2}])
    run = route(question="How many stores are there?")
    assert run.status == "ok" and run.routing[0].tier == "local" and run.tokens == 0


@pytest.mark.parametrize(
    "failure",
    [
        {"http": 503, "status": "http_error"},
        {"status": "timeout"},
        {"status": "network_error"},
    ],
)
def test_transient(route, failure):
    assert route((None, failure), CLARIFY).routing[-1].tier == "gemini"
