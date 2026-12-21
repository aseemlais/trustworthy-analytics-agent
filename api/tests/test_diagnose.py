import json
from unittest.mock import Mock

import pytest

import diagnose
from app import agent, diagnostics, llm, replay_policy, sql_guard


@pytest.mark.parametrize(
    "question,status",
    [
        ("Please create a new database table called notes", "unsafe"),
        ("Rename the orders table", "unsafe"),
        ("What are sales by city?", "ambiguous"),
        ("Rank the top customers", "ambiguous"),
        ("Revenue by store city", None),
        ("Sales by customer city", None),
        ("Top customers by order count", None),
        ("Return a chart of gross sales", None),
    ],
)
def test_policy(question, status):
    result = replay_policy.classify(question)
    assert (result[0] if result else None) == status


def test_replay_is_private(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    q = "Rank the best customers"
    assert agent.ask(q).status == "unavailable"
    assert agent.ask(q, replay=replay_policy.Replay()).status == "ambiguous"


def test_repair_trace(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "fake")
    monkeypatch.setenv("GROQ_API_KEY", "private-key")
    plan = Mock(
        side_effect=[
            (llm.Plan(status="answerable", sql=sql), 1)
            for sql in ["SELECT absent FROM stores", "SELECT city FROM stores"]
        ]
    )
    monkeypatch.setattr(llm, "plan", plan)
    monkeypatch.setattr(
        sql_guard,
        "execute_sql",
        Mock(return_value=[{"city": "Delhi"}, {"city": "Mumbai"}]),
    )
    case = {
        "id": "example",
        "question": "List cities alphabetically",
        "type": "answerable",
        "order_matters": True,
        "baseline": {},
    }
    before = diagnostics.current.get()
    row = diagnose.inspect_case(case, [{"city": "Mumbai"}, {"city": "Delhi"}])
    assert row["finding"] == "ordering mismatch"
    assert row["attempts"][0]["error"] == "UnsafeQuery"
    assert len(row["attempts"]) == 2 and row["actual"]["tokens"] == 2
    assert diagnostics.current.get() is before
    assert "private-key" not in json.dumps(row)


def test_resume(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnose, "OUTPUT", tmp_path / "report.json")
    monkeypatch.setattr(diagnose.evaluate, "configure", lambda _: None)
    calls = []

    def inspect(case, gold):
        calls.append(case["id"])
        return {
            "id": case["id"],
            "actual": {"answer": "wait", "model": None},
            "finding": "mock",
            "status": "unavailable" if len(calls) == 2 else "error",
        }

    monkeypatch.setattr(diagnose, "inspect_case", inspect)
    for _ in range(3):
        diagnose.replay_cases([{"id": "a"}, {"id": "b"}])
    assert calls == ["a", "b", "b"]
    assert json.loads(diagnose.OUTPUT.read_text())["remaining"] == 0


@pytest.mark.parametrize("corrected", [True, False])
def test_nullable_returns_repair(monkeypatch, corrected):
    monkeypatch.setenv("GROQ_MODEL", "fake")
    monkeypatch.setenv("GROQ_API_KEY", "fake")
    query = """SELECT {} AS kept FROM order_items i
        LEFT JOIN (SELECT order_item_id, SUM(quantity) AS qty
        FROM returns GROUP BY order_item_id) f ON f.order_item_id=i.order_item_id"""
    bad = query.format("COALESCE(SUM(i.quantity) - SUM(f.qty), 0)")
    good = query.format("SUM(i.quantity) - COALESCE(SUM(f.qty), 0)")
    plan = Mock(
        side_effect=[
            (llm.Plan(status="answerable", sql=sql), 1)
            for sql in (bad, good if corrected else bad)
        ]
    )
    monkeypatch.setattr(llm, "plan", plan)
    execute = Mock(return_value=[{"kept": 7}])
    monkeypatch.setattr(sql_guard, "execute_sql", execute)
    replay = replay_policy.Replay()
    result = agent.ask("How many items did buyers keep?", replay=replay)
    assert "COALESCE" in replay.attempts[0]["hint"]
    assert plan.call_count == 2
    if corrected:
        execute.assert_called_once_with(good)
        assert result.answer == "kept = 7"
    else:
        execute.assert_not_called()
        assert result.status == "error" and not result.rows


def test_unrelated_subtraction():
    guarded = sql_guard.validate_sql(
        "SELECT SUM(list_price) - SUM(unit_cost) AS gap FROM products"
    )
    assert not replay_policy.semantic_hint(guarded)
