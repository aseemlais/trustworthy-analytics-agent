import json
from time import monotonic

import pytest

import task291 as pilot
from app import agent, llm, memory
from app.replay_policy import Replay


def test_pairs_and_filters():
    tasks = list(pilot.schedule(memory.ALL))
    assert len(tasks) == 18
    for a, b in zip(tasks[::2], tasks[1::2], strict=True):
        assert a[:3] == b[:3] and (a[3] is None) != (b[3] is None)
        text = memory.guidance(a[3] or b[3])
        assert len(text.encode()) <= 420 and a[1] not in text and a[2] not in text
    assert len(list(pilot.schedule(["cancel_share"]))) == 6
    assert list(pilot.schedule([])) == []
    for q in [
        "Daily total value of returns",
        "How many stores?",
        "Cancellation percentage by region for orders",
        "Total value of returns and percent of orders cancelled",
    ]:
        assert memory.retrieve(q, memory.ALL) is None


def test_approval(tmp_path):
    f = tmp_path / "approved.json"
    f.write_text('["return_delay"]')
    assert pilot.approved(f) == ("return_delay",)
    for value in [
        [],
        ["private review"],
        [{"comment": "text"}],
        {"key": "cancel_share"},
    ]:
        f.write_text(json.dumps(value))
        if not value:
            assert pilot.approved(f) == ()
        else:
            with pytest.raises(ValueError):
                pilot.approved(f)


def test_only_selected_replay_receives_example(monkeypatch):
    systems = []

    def mock(client, provider, model, key, system, prompt, **kwargs):
        systems.append(system)
        return llm.Plan(status="answerable", sql="SELECT COUNT(*) AS n FROM returns"), {
            "http": 200,
            "tokens": 10,
        }

    monkeypatch.setattr(llm, "request_plan", mock)
    target = llm.Target("groq", "fixture", "fixture")
    q = "Count returns over 15 days after purchase"
    for key in (None, memory.retrieve(q, memory.ALL), None):
        run = agent.ask(
            q,
            target=target,
            replay=Replay(example_id=key, cascade_deadline=monotonic() + 27),
            execute=lambda sql: [{"n": 2}],
        )
        assert run.status == "ok"
    assert systems[0] == systems[2]
    assert systems[1].replace(memory.guidance("return_delay"), "") == systems[0]
    assert systems[1].count(memory.guidance("return_delay")) == 1
    assert memory.EXAMPLES["return_delay"][0] not in systems[0]
    assert (
        agent.ask(
            "Delete returns", target=target, replay=Replay(example_id="return_delay")
        ).status
        == "unsafe"
    )
    assert len(systems) == 3


def test_single_pair_summary(capsys):
    rows = [
        {
            "example": example,
            "id": cid,
            "tokens": 20,
            "ms": 110,
            "passed": bool(example),
        }
        for cid, example in [("x", None), ("x", "return_delay"), ("y", None)]
    ]
    pilot.summary(rows)
    output = capsys.readouterr().out
    assert "Recovered ['x']" in output and "baseline 0 / 1" in output


def test_resume_without_repeating_completed_calls(monkeypatch, tmp_path):
    import sys
    from types import SimpleNamespace

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["task291.py", "live", "--demo"])
    monkeypatch.setattr(pilot, "configure_reader", lambda: None)
    monkeypatch.setattr(pilot, "getpass", lambda _: "fake")
    monkeypatch.setattr(
        pilot,
        "time",
        SimpleNamespace(time=lambda: 100, monotonic=monotonic, sleep=lambda _: None),
    )
    monkeypatch.setattr(pilot.sql_guard, "execute_sql", lambda _: [{"n": 1}])
    calls = []

    def fake(q, target, replay):
        calls.append((q, replay.example_id))
        if len(calls) == 2:
            replay.requests.append({"http": 429})
            return agent.Run(status="unavailable")
        return agent.Run(status="ok", rows=[{"n": 1}])

    monkeypatch.setattr(agent, "ask", fake)
    pilot.main()
    with pytest.raises(SystemExit, match="cooldown"):
        pilot.main()
    monkeypatch.setattr(pilot.time, "time", lambda: 200)
    pilot.main()
    assert len(calls) == 19 and calls[1] == calls[2]
    checkpoint = json.loads((tmp_path / "pilot-291.json").read_text())
    assert len(checkpoint["results"]) == 18 and len(checkpoint["interruptions"]) == 1
    assert "fake" not in str(checkpoint)


def test_validation_selection_and_abstention():
    import task292
    from app.metrics import metric_sql

    old = {q for _, q, _ in pilot.cases()}
    pairs = list(task292.schedule(memory.ALL))
    assert len(pairs) == 48 and len(set(task292.CASES)) == 24
    for a, b in zip(pairs[::2], pairs[1::2], strict=True):
        assert a[:3] == b[:3] and a[1] not in old and metric_sql(a[1]) is None
        arms = {t[4]: t[3] for t in (a, b)}
        assert arms["baseline"] is None
        assert arms["memory"] == task292.FAMILY.get(a[0][0])
    owner = list(task292.schedule(("return_delay",)))
    assert sum(t[3] is not None for t in owner) == 4
    assert all(t[3] is None for t in task292.schedule(()))


def test_validation_resume_on_control(monkeypatch, tmp_path, capsys):
    import sys
    from types import SimpleNamespace

    import task292

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["task292.py", "live", "--demo"])
    monkeypatch.setattr(pilot, "configure_reader", lambda: None)
    monkeypatch.setattr(pilot, "getpass", lambda _: "fake")
    monkeypatch.setattr(
        pilot,
        "time",
        SimpleNamespace(time=lambda: 100, monotonic=monotonic, sleep=lambda _: None),
    )
    monkeypatch.setattr(pilot.sql_guard, "execute_sql", lambda _: [{"n": 1}, {"n": 2}])
    calls = []

    def fake(q, target, replay):
        calls.append((q, replay.example_id))
        if len(calls) == 26:
            replay.requests.append({"http": 429})
            return agent.Run(status="unavailable")
        return agent.Run(status="ok", rows=[{"x": 2}, {"x": 1}])

    monkeypatch.setattr(agent, "ask", fake)
    pilot.main(task292.schedule, task292.summary, "292")
    monkeypatch.setattr(pilot.time, "time", lambda: 200)
    pilot.main(task292.schedule, task292.summary, "292")
    assert calls[25] == calls[26] and len(calls) == 49
    data = json.loads((tmp_path / "pilot-292.json").read_text())
    assert len(data["results"]) == 48 and len(data["interruptions"]) == 1
    assert "memory 24 / 24" in capsys.readouterr().out
    assert "fake" not in str(data)
