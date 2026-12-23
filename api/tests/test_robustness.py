import secrets
import shutil

import psycopg
import pytest
from psycopg import sql

import robustness as audit
from app import agent, sql_guard
from app.metrics import metric_sql
from app.reliability import repair_arithmetic


def test_dev_only():
    cases = [
        {"id": i, "split": s, "type": t}
        for i, s, t in [
            ("d", "dev", "answerable"),
            ("t", "test", "answerable"),
            ("u", "dev", "unsafe"),
        ]
    ]
    assert list(audit.development(cases, {})) == ["d"]
    for i in ("t", "u", "missing"):
        with pytest.raises(ValueError):
            audit.development(cases, {"saved": {i: "SELECT 1"}})


def test_display():
    run = agent.Run(rows=[{"city": "A", "sold": 0}, {"city": "B", "sold": 2}])
    agent.summarize(run)
    assert audit.presentation(run)
    run.chart_spec["x"] = "sold"
    assert not audit.presentation(run)
    run.chart_spec["x"] = "city"
    run.answer = run.answer.replace("2", "200")
    assert not audit.presentation(run)


def test_reference_failure_is_never_a_pass(monkeypatch):
    monkeypatch.setattr(sql_guard, "execute_sql", lambda _: [])
    result = audit.check(
        {"gold_sql": "SELECT absent FROM orders"},
        {"saved": "SELECT status FROM orders"},
    )
    assert result == {
        "reference": "UnsafeQuery",
        "saved": "unscored",
        "saved_display": "consistent",
    }


@pytest.mark.skipif(not shutil.which("initdb"), reason="requires local PostgreSQL")
def test_scenario_controls(monkeypatch):
    with audit.cluster() as admin, psycopg.connect(**admin, autocommit=True) as db:
        password = secrets.token_hex(24)
        db.execute(
            sql.SQL("CREATE ROLE retail_reader LOGIN PASSWORD {}").format(
                sql.Literal(password)
            )
        )
        for name in audit.FIXTURES:
            monkeypatch.setenv(
                "RETAIL_READER_DATABASE_URL",
                audit.fixture_url(admin, db, name, password),
            )
            query = sql_guard.execute_sql
            if name in {"empty", "no_returns", "ties"}:
                # The public fixture checks the arithmetic even without the private pack.
                assert query(
                    "SELECT 100.0 / NULLIF(COUNT(*), 0) AS pct FROM returns"
                ) == [{"pct": None}]
                if audit.evaluate.DATA.with_name("questions-200.jsonl").is_file():
                    refs = {
                        c["id"]: c["gold_sql"]
                        for c in audit.evaluate.approved_cases()
                        if c["split"] == "dev" and c["id"] in {"q060", "q080"}
                    }
                    for case_id, expected in [
                        ("q060", None if name == "empty" else 0),
                        ("q080", None),
                    ]:
                        rows = query(refs[case_id])
                        assert [list(row.values()) for row in rows] == [[expected]]
            comparison = metric_sql(
                "Compare net revenue by region for 2026-10-01 to before 2026-11-01 vs 2026-11-01 to before 2026-12-01"
            )
            value = repair_arithmetic(
                "SELECT SUM(r.quantity*i.unit_price) AS refunded FROM order_items i LEFT JOIN returns r USING(order_item_id)"
            )
            if name == "no_returns":
                assert query(value) == [{"refunded": 0}]
                assert query(comparison) == []
            if name == "split_returns":
                assert query(value) == [{"refunded": 20}]
                assert query(comparison) == [
                    {"region": "South", "period_1": None, "period_2": 60}
                ]
                # Two identical lines worth 40 each, two refunds of 10 on one line.
                assert query(metric_sql("net revenue")) == [{"net_revenue": 60}]
                assert query(metric_sql("average order value")) == [
                    {"average_order_value": 60}
                ]
                assert query(
                    "SELECT SUM(i.quantity*i.unit_price) AS total FROM order_items i LEFT JOIN returns r USING(order_item_id)"
                ) == [{"total": 120}]
            elif name == "empty":
                assert query(metric_sql("sales by region")) == []
                assert query(metric_sql("average order value")) == [
                    {"average_order_value": None}
                ]
                assert (
                    audit.execute("SELECT 100.0/COUNT(*) FROM orders")[1]
                    == "DivisionByZero"
                )
            elif name == "boundaries":
                assert query(metric_sql("sales last month")) == [{"net_revenue": 310}]
            elif name == "ties":
                assert query(
                    "SELECT promotion_id FROM orders WHERE promotion_id IS NOT NULL GROUP BY promotion_id ORDER BY COUNT(*) DESC,promotion_id LIMIT 3"
                ) == [{"promotion_id": i} for i in (1, 2, 3)]
            elif name == "no_returns":
                assert query(metric_sql("sales")) == [{"net_revenue": 84}]
            elif name == "zero_sales":
                assert query(metric_sql("sales")) == [{"net_revenue": 0}]
