from fastapi.testclient import TestClient

from app import llm, main, memory, tracing
from task292 import CASES

MODEL = "openai/gpt-oss-20b"
SETTING = "return_delay_v1"


def test_production_scope():
    selected = [
        k for k, (q, _) in CASES.items() if memory.approved_delay(q, MODEL, SETTING)
    ]
    assert selected == ["d1", "d2", "d3", "d4"]
    for q in [
        "Count orders with returns over 10 days after purchase",
        "Count returns over 5 days after purchase by store",
        "Count returns over 5 days after order and under 10 days after order",
    ]:
        assert not memory.approved_delay(q, MODEL, SETTING)
    q = CASES["d1"][0]
    assert not memory.approved_delay(q, "other", SETTING)
    assert not memory.approved_delay(q, MODEL, "cancel_share")


def test_opt_in_and_fallback(monkeypatch):
    for k, v in {
        "GROQ_API_KEY": "mock",
        "GEMINI_API_KEY": "mock",
        "ROUTER_FAST_MODEL": MODEL,
        "ROUTER_STRONG_MODEL": "strong",
        "ROUTER_FALLBACK_MODEL": "gemini-lite",
    }.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("ROUTER_MEMORY", raising=False)
    monkeypatch.setattr(main, "_clients", main.OrderedDict())
    monkeypatch.setattr(tracing, "config", lambda: None)
    monkeypatch.delenv("APP_DATABASE_URL", raising=False)
    prompts = []

    def request(client, provider, model, key, system, prompt, **kw):
        prompts.append(system)
        if len(prompts) == 2:
            return None, {"status": "http_error", "http": 429}
        return llm.Plan(status="ambiguous"), {"http": 200}

    monkeypatch.setattr(llm, "request_plan", request)
    q = CASES["d3"][0]
    with TestClient(main.app) as client:

        def ask():
            return client.post("/ask", json={"question": q}).json()

        ask()
        monkeypatch.setenv("ROUTER_MEMORY", SETTING)
        r = ask()
        assert [x["tier"] for x in r["routing"]] == ["fast", "gemini"]
        assert "approved return-delay" in r["routing"][0]["reason"]
        assert "approved return-delay" not in r["routing"][1]["reason"]
        example = memory.guidance("return_delay")
        assert prompts[1].replace(example, "") == prompts[0] == prompts[2]
        assert prompts[1].count(example) == 1
        monkeypatch.setattr(
            memory, "guidance", lambda _: (_ for _ in ()).throw(ValueError())
        )
        ask()
        assert prompts[-1] == prompts[0]
        monkeypatch.setenv("ROUTER_MEMORY", "off")
        ask()
        assert prompts[-1] == prompts[0]
