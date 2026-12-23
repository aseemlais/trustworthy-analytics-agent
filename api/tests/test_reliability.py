import pytest

from app import agent, llm, sql_guard
from app.metrics import metric_sql
from app.reliability import repair_arithmetic
from app.replay_policy import Replay


@pytest.mark.parametrize(
    "denominator",
    [
        "COUNT(*)",
        "COUNT(*)::numeric",
        "COUNT(DISTINCT store_id)",
        "COUNT(*) FILTER (WHERE status='pending')",
    ],
)
def test_ratio(monkeypatch, denominator):
    candidate = f"SELECT 100.0 / {denominator} AS ratio FROM orders"
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setenv("GROQ_MODEL", "fake")
    monkeypatch.setattr(
        llm, "plan", lambda *a, **kw: (llm.Plan(status="answerable", sql=candidate), 10)
    )
    executed = []
    monkeypatch.setattr(
        sql_guard, "execute_sql", lambda q: executed.append(q) or [{"ratio": None}]
    )
    replay = Replay()
    run = agent.ask("Show ratios", replay=replay)
    assert run.status == "ok" and "NULLIF" in run.sql
    assert executed == [replay.attempts[0]["sql"]]
    assert repair_arithmetic(executed[0]) == executed[0]


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1 / NULLIF(COUNT(*),0) FROM orders",
        "SELECT 10 / 2 FROM orders",
        "SELECT SUM(r.quantity*i.unit_price) FROM returns r JOIN order_items i USING(order_item_id)",
        "SELECT SUM(r.quantity*i.unit_price) FILTER (WHERE r.reason='Fit') FROM order_items i LEFT JOIN returns r USING(order_item_id)",
    ],
)
def test_leave_unchanged(sql):
    assert repair_arithmetic(sql) == sql


def test_strict_periods():
    question = "Compare gross sales by store city for 2025-01-01 to before 2025-02-01 vs 2025-05-01 to before 2025-06-01"
    assert sql_guard.validate_sql(metric_sql(question)).count("FILTER(") == 2
    for bad in (
        question + " excluding Pune",
        question.replace("05-01", "01-15"),
        question.replace("02-01", "02-31"),
        question.replace("store city", "city"),
    ):
        assert metric_sql(bad) is None


def test_private_pair():
    from robustness import replay_pair

    cases = [
        {"id": "a", "split": "dev", "type": "answerable", "question": "Order ratio"}
    ]
    saved = {"a": "SELECT 2.0/COUNT(*) AS ratio FROM orders"}
    pair = replay_pair(cases, saved)
    assert "NULLIF" in pair["manual"]["a"]
    assert "NULLIF" not in pair["saved"]["a"]
    with pytest.raises(ValueError):
        replay_pair(cases, {"outside": "SELECT 2 FROM orders"})
