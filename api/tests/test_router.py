from dataclasses import asdict

import pytest

import evaluate
from app.router import Rules
from app.routing_features import extract
from route_replay import replay


@pytest.mark.parametrize(
    "q,tier",
    [
        ("Count pending orders", "fast"),
        ("Count orders by store", "fast"),
        ("Compare net revenue by quarter", "strong"),
        ("What is the rolling average order value?", "strong"),
        ("Tell me more", "strong"),
    ],
)
def test_routes(q, tier):
    f = extract(q)
    d = Rules().decide(f)
    assert d.tier == tier
    assert d.score == sum(points for _, points in d.reasons)
    assert d == Rules().decide(f)
    assert q not in str(asdict(d))


def test_boundary():
    f = extract("Compare orders last month vs this month")
    assert Rules(3).decide(f).tier == "strong"
    assert Rules(4).decide(f).tier == "fast"
    for value in [0, -1, False, 1.2]:
        with pytest.raises(ValueError):
            Rules(value)


def sample(size):
    model = f"openai/gpt-oss-{size}"
    rows = [
        {
            "id": str(i),
            "split": "dev",
            "type": "answerable",
            "attempt": 1,
            "model": model if i else None,
            "passed": i == 0 or (i == 1) == (size == "20b"),
            "status": "ok",
            "latency_ms": 10,
            "tokens": 10,
        }
        for i in range(3)
    ]
    summary = {"split": {"dev": evaluate.summary(rows)}}
    return {
        "version": 1,
        "provider": "groq",
        "model": model,
        "benchmark_sha256": evaluate.APPROVED_SHA,
        "complete": True,
        "attempts": rows,
        "first": summary,
        "latest": summary,
    }


CASES = [
    {"id": str(i), "split": "dev", "type": "answerable", "question": q}
    for i, q in enumerate(["", "Count orders", "Compare sales by quarter"])
] + [{"split": "test"}]


def test_counterfactual():
    small, large = sample("20b"), sample("120b")
    small["attempts"].reverse()
    result = replay(CASES, small, large, Rules())
    assert result["routes"] == {"local": 1, "fast": 1, "strong": 1}
    assert result["first"]["rules"]["passed"] == 3
    assert (
        result["latest"]["fast"]["passed"] == result["latest"]["strong"]["passed"] == 2
    )


@pytest.mark.parametrize(
    "change", ["version", "missing", "duplicate", "local", "digest", "model"]
)
def test_incompatible(change):
    a, b = sample("20b"), sample("120b")
    if change == "version":
        b["version"] = 2
    if change == "missing":
        b["attempts"].pop()
    if change == "duplicate":
        b["attempts"].append(b["attempts"][0])
    if change == "local":
        b["attempts"][0]["model"] = b["model"]
    if change == "digest":
        a["benchmark_sha256"] = "other"
    if change == "model":
        a["model"] = b["model"]
    with pytest.raises(ValueError):
        replay(CASES, a, b, Rules())
