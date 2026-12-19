from unittest.mock import Mock
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main, sql_guard, tracing
from app.agent import Run
from app.diagnostics import Trace


@pytest.fixture
def cloud(monkeypatch):
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com/")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")
    monkeypatch.delenv("APP_DATABASE_URL", raising=False)
    main._clients.clear()
    post = Mock(return_value=httpx.Response(200, content=b""))
    monkeypatch.setattr(tracing.httpx, "post", post)
    yield post
    main._clients.clear()
    main._runs.clear()


def spans(body):
    batch = tracing.ExportTraceServiceRequest.FromString(body)
    return batch.resource_spans[0].scope_spans[0].spans


def test_actual_question_and_query_stay_private(cloud, monkeypatch):
    monkeypatch.setattr(
        sql_guard, "execute_sql", lambda sql: [{"secret_column": 123456789}]
    )
    result = TestClient(main.app).post(
        "/ask", json={"question": "What were sales by region last month?"}
    )
    run = result.json()
    assert run["status"] == "ok" and run["sql"]
    cloud.assert_called_once()
    assert cloud.call_args.args == (
        "https://cloud.langfuse.com/api/public/otel/v1/traces",
    )
    args = cloud.call_args.kwargs
    assert args["auth"] == ("pk-lf-test", "sk-lf-test")
    body = args["content"]
    for value in (
        "sales by region",
        "secret_column",
        "123456789",
        "SELECT",
        "sk-lf-test",
        result.cookies["retail_browser"],
        run["answer"],
        run["sql"],
    ):
        assert value.encode() not in body
    root, *children = spans(body)
    assert root.trace_id == UUID(run["run_id"]).bytes
    assert root.name == "retail.ask"
    assert [child.name for child in children] == [
        "route",
        "guard",
        "database",
        "summarize",
    ]
    for child in children:
        assert child.parent_span_id == root.span_id
        assert child.trace_id == root.trace_id
        assert (
            root.start_time_unix_nano
            <= child.start_time_unix_nano
            <= child.end_time_unix_nano
            <= root.end_time_unix_nano
        )


def test_retries_and_unknown_fields():
    trace = Trace(
        steps=[
            ("provider", 30, "provider_http_429"),
            ("backoff", 500, "ok"),
            ("private", 2, "private"),
        ],
        retries=1,
        sql="private",
    )
    root, provider, backoff, unknown = spans(
        tracing.payload(
            Run(status="unavailable", model="openai/gpt-oss-120b", tokens=45), trace
        )
    )
    assert provider.status.code == tracing.Status.STATUS_CODE_ERROR
    assert b"provider_http_429" in provider.SerializeToString()
    assert backoff.end_time_unix_nano - backoff.start_time_unix_nano == 500_000_000
    assert b"private" not in unknown.SerializeToString()
    meta = {attr.key: attr.value.string_value for attr in root.attributes}
    assert meta["langfuse.trace.metadata.retries"] == "1"
    assert meta["langfuse.trace.metadata.tokens"] == "45"
    assert meta["langfuse.trace.metadata.model"] == "openai/gpt-oss-120b"


@pytest.mark.parametrize(
    "failure",
    [
        httpx.TimeoutException("private"),
        httpx.Response(401, text="private"),
        httpx.Response(429, text="private"),
        httpx.Response(200, content=b"bad"),
    ],
)
def test_export_failure_isolated(cloud, failure, caplog):
    cloud.side_effect = [failure]
    response = TestClient(main.app).post("/ask", json={"question": "Sales?"})
    assert response.json()["status"] == "ambiguous"
    assert "Langfuse export" in caplog.text and "private" not in caplog.text


def test_config_rejects_other_destinations(cloud, monkeypatch):
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com.evil.example")
    tracing.export(Run(), Trace())
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://us.cloud.langfuse.com")
    assert tracing.config()
    monkeypatch.delenv("LANGFUSE_SECRET_KEY")
    tracing.export(Run(), Trace())
    cloud.assert_not_called()


@pytest.mark.parametrize("same_trace", [True, False])
def test_probe_requires_readback(cloud, monkeypatch, caplog, same_trace):
    monkeypatch.setattr(sql_guard, "execute_sql", lambda sql: [{"region": "private"}])
    monkeypatch.setattr(tracing.time, "sleep", Mock())

    def read(url, **kwargs):
        root, *steps = spans(cloud.call_args.kwargs["content"])
        assert root.name == "retail.probe"
        assert url.endswith("/api/public/v2/observations")
        assert kwargs["params"]["traceId"] == root.trace_id.hex()
        assert kwargs["params"]["fields"] == "core,basic"
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "traceId": root.trace_id.hex() if same_trace else "other",
                        "name": s.name,
                    }
                    for s in steps
                ],
            },
        )

    monkeypatch.setattr(tracing.httpx, "get", read)
    with caplog.at_level("INFO", logger="uvicorn.error"):
        tracing.verify()
    assert ("Langfuse verified" in caplog.text) is same_trace


@pytest.mark.parametrize(
    "base",
    [
        "cloud.langfuse.com",
        'LANGFUSE_BASE_URL="https://cloud.langfuse.com/"',
        "https://cloud.langfuse.com/project/example/settings",
    ],
)
def test_pasted_settings(cloud, monkeypatch, base):
    monkeypatch.setenv("LANGFUSE_BASE_URL", base)
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "LANGFUSE_SECRET_KEY='sk-lf-test'")
    assert tracing.config() == (
        "https://cloud.langfuse.com",
        ("pk-lf-test", "sk-lf-test"),
    )


def test_diagnosis_only_logs_key_names(cloud, monkeypatch, caplog):
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "invalid-private")
    with caplog.at_level("INFO", logger="uvicorn.error"):
        tracing.verify()
    assert "LANGFUSE_SECRET_KEY" in caplog.text
    assert "LANGFUSE_PUBLIC_KEY" not in caplog.text
    assert "invalid-private" not in caplog.text
    cloud.assert_not_called()


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"success": True}, "accepted"),
        ({"partialSuccess": {}}, "accepted"),
        ({}, "accepted"),
        ({"partialSuccess": {"rejectedSpans": "1"}}, "partial"),
        ({"error": "private"}, "rejected"),
    ],
)
def test_json_acknowledgements(cloud, body, expected):
    cloud.return_value = httpx.Response(200, json=body)
    assert tracing.send(*tracing.config(), Run(), Trace()) == expected


def test_probe_errors_log_only_stage_and_category(cloud, monkeypatch, caplog):
    monkeypatch.setattr(sql_guard, "execute_sql", lambda sql: [{"region": "private"}])
    cloud.side_effect = httpx.ReadTimeout("private")
    tracing.verify()
    assert "stage=upload category=ReadTimeout" in caplog.text
    assert "private" not in caplog.text
