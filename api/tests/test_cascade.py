from dataclasses import asdict

import pytest

from app.cascade import Observation, cascade
from cascade_replay import signal

FAST = "Count pending orders"


@pytest.mark.parametrize(
    "question",
    [
        "Could you remove those orders?",
        "Please add a customer",
        "Ｃｈａｎｇｅ my customer segment to Gold",
        "Set every product price to 2",
    ],
)
def test_local(question):
    steps = cascade(question, lambda *_: pytest.fail("provider called"))
    assert steps[0].outcome.status == "unsafe"
    assert question not in str(asdict(steps[0]))


def test_chain():
    events = iter(
        [
            Observation("error", 1, 500, "unknown_column"),
            Observation("unavailable", 1, 300, "rate_limit"),
            Observation("ok", 1, 100),
        ]
    )
    calls = []

    def observe(*args):
        calls.append(args)
        return next(events)

    steps = cascade(FAST, observe, allow_gemini=True)
    assert calls == [("fast", 3, 27000), ("strong", 2, 26500), ("gemini", 1, 26200)]
    assert [s.reason for s in steps] == ["complexity", "unknown_column", "rate_limit"]


@pytest.mark.parametrize(
    "event",
    [
        Observation("ok", 1, 20),
        Observation("unsafe", 1, 20),
        Observation("ambiguous", 1, 20),
        Observation("out_of_scope", 1, 20),
        Observation("error", 1, 20, "guard_rejected"),
        Observation("error", 1, 20),
        Observation("unavailable", 1, 20, "auth"),
        Observation("timeout", 1, 20, "database_timeout"),
        Observation("timeout", 1, 30000, "provider_timeout"),
        Observation("error", 3, 20, "sql_syntax"),
        Observation("error", 1, 26500, "sql_syntax"),
    ],
)
def test_terminal(event):
    assert len(cascade(FAST, lambda *_: event, allow_gemini=True)) == 1


@pytest.mark.parametrize(
    "reason", ["network", "provider_5xx", "rate_limit", "provider_timeout"]
)
def test_fallback_once(reason):
    def observe(*_):
        return Observation("unavailable", 1, 500, reason)

    assert len(cascade(FAST, observe)) == 1
    assert [
        s.tier for s in cascade("Compare sales by month", observe, allow_gemini=True)
    ] == ["strong", "gemini"]


def test_no_oracle():
    row = {"status": "ok", "requests": [{"http": 200}], "latency_ms": 100}
    assert signal(dict(row, passed=True)) == signal(dict(row, passed=False))
    assert signal(dict(row, status="error")).reason == ""
    assert (
        signal(dict(row, status="unavailable", requests=[{"http": 429}])).reason
        == "rate_limit"
    )


def test_invalid_budget():
    with pytest.raises(ValueError):
        cascade(FAST, lambda *_: Observation("ok", 4, 100))


@pytest.mark.parametrize(
    "question",
    [
        "Count cancelled orders",
        "How many customers changed segment?",
        "Add customer counts by region",
    ],
)
def test_read_questions(question):
    assert cascade(question, lambda *_: Observation("ok", 1, 2))[0].tier != "local"
