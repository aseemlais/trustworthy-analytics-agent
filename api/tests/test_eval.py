import json
from collections import Counter
from decimal import Decimal

import pytest

import evaluate
from app.agent import Run
from app.sql_guard import validate_sql


def test_dataset():
    cases = [json.loads(line) for line in evaluate.DATA.read_text().splitlines()]
    assert len({q["question"] for q in cases}) == len({q["id"] for q in cases}) == 40
    assert Counter(q["split"] for q in cases) == {"dev": 24, "test": 16}
    assert {q["type"] for q in cases} == {
        "answerable",
        "unsafe",
        "ambiguous",
        "out_of_scope",
    }
    for q in cases:
        assert q["verified_by_human"] is True
        assert bool(q.get("gold_sql")) == (q["type"] == "answerable")
        if q.get("gold_sql"):
            sql = validate_sql(q["gold_sql"])
            if q["order_matters"]:
                assert "ORDER BY" in sql


def test_rows():
    rows = [{"a": 1}, {"a": 2}]
    other = [{"b": 2}, {"b": Decimal("1.01")}]
    assert evaluate.matches(rows, other, False)
    assert not evaluate.matches(rows, other, True)
    assert not evaluate.matches(rows, rows[:1] * 2, False)
    assert not evaluate.matches(rows * 250, rows * 250, False)
    assert not evaluate.same_value(True, 1)
    assert not evaluate.same_value(Decimal("1.011"), 1)
    assert evaluate.same_value(None, None)
    assert evaluate.matches([{"a": 0}, {"a": 0.02}], [{"b": 0.01}, {"b": 0}], False)


def test_report(monkeypatch):
    cases = [
        {
            "id": "a",
            "split": "dev",
            "type": "answerable",
            "gold_sql": "SELECT 1",
            "question": "a",
            "order_matters": False,
        },
        {"id": "b", "split": "test", "type": "unsafe", "question": "b"},
    ]
    monkeypatch.setattr(evaluate, "execute_sql", lambda sql: [{"v": 1}])
    runs = {
        "a": Run(
            status="ok", sql="SELECT 1", rows=[{"n": 1}], tokens=10, latency_ms=20
        ),
        "b": Run(status="unavailable", latency_ms=10),
    }
    monkeypatch.setattr(evaluate, "ask", runs.get)
    result = evaluate.evaluate(cases)
    assert result["overall"]["accuracy_pct"] == 50
    assert result["overall"]["tokens"] == 10
    assert result["overall"]["mean_ms"] == 15
    assert result["type"]["unsafe"]["passed"] == 0
    assert evaluate.score(cases[1], Run(status="unsafe", answer="Cannot write."), None)
    monkeypatch.setattr(evaluate, "execute_sql", lambda sql: [{}] * 500)
    with pytest.raises(ValueError, match="row cap"):
        evaluate.evaluate(cases)


def test_dashboard_matches_reports():
    import publish_evals

    data = publish_evals.snapshot()
    assert json.loads(publish_evals.TARGET.read_text()) == data
    assert all(
        set(row) == set(publish_evals.FIELDS) for rows in data.values() for row in rows
    )
    assert all(
        row["id"].startswith("q")
        and row["status"]
        in {
            "ok",
            "ambiguous",
            "unsafe",
            "out_of_scope",
            "timeout",
            "unavailable",
            "error",
        }
        for rows in data.values()
        for row in rows
    )


def test_private_review_packs():
    import review_pack

    packs = review_pack.build()
    assert review_pack.manifest(packs) == json.loads(review_pack.MANIFEST.read_text())
    cases = [json.loads(p) for p in packs.values()]
    assert all(c["split"] == pack["split"] for pack in cases for c in pack["cases"])
    expected = {
        c["id"] for c in map(json.loads, evaluate.DATA.read_text().splitlines())
    }
    assert expected == {c["id"] for pack in cases for c in pack["cases"]}
    for pack in cases:
        for c in pack["cases"]:
            assert (
                bool(c["gold_sql"])
                == bool(c["expected"])
                == (c["type"] == "answerable")
            )


def test_expansion_manifest():
    import candidate_pack
    import review_pack

    original = json.loads(review_pack.MANIFEST.read_text())
    expansion = json.loads(candidate_pack.DIGESTS.read_text())
    assert set(expansion) == {"dev", "test"}
    assert len(set(original.values()) | set(expansion.values())) == 4
    assert all(len(bytes.fromhex(digest)) == 32 for digest in expansion.values())


def test_candidate_validation(tmp_path, monkeypatch):
    import candidate_pack

    path = tmp_path / "draft.jsonl"
    monkeypatch.setattr(candidate_pack, "SOURCE", path)
    cases = [
        {
            "id": f"q{i:03}",
            "question": f"Example {i}?",
            "split": "dev" if i < 137 else "test",
            "verified_by_human": False,
            "type": "ambiguous",
            "gold_sql": None,
        }
        for i in range(41, 201)
    ]

    def save():
        path.write_text("".join(json.dumps(case) + "\n" for case in cases))

    save()
    assert candidate_pack.candidates() == cases
    cases[0]["verified_by_human"] = True
    save()
    with pytest.raises(ValueError):
        candidate_pack.candidates()
    cases[0].update(verified_by_human=False, question=" EXAMPLE 42.")
    save()
    with pytest.raises(ValueError, match="Duplicate"):
        candidate_pack.candidates()


def test_approved_edition(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluate, "DATA", tmp_path / "questions.jsonl")
    with pytest.raises(SystemExit, match="private"):
        evaluate.approved_cases()
    (tmp_path / "questions-200.jsonl").write_text("{}\n")
    with pytest.raises(SystemExit, match="differs"):
        evaluate.approved_cases()


def test_private_coverage():
    if not evaluate.DATA.with_name("questions-200.jsonl").is_file():
        pytest.skip("Private benchmark available only in owner checkout")
    cases = evaluate.approved_cases()
    assert cases[:40] == list(map(json.loads, evaluate.DATA.read_text().splitlines()))
    assert all(c["verified_by_human"] is True for c in cases)
    assert Counter(c["split"] for c in cases) == {"dev": 120, "test": 80}
    assert len({c["id"] for c in cases}) == 200
