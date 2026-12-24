import json
from unittest.mock import Mock

import httpx
import pytest

import paired_training as p


def test_pause_pair_and_resume(tmp_path, monkeypatch):
    path = tmp_path / "pair.json"
    cases = [
        {"id": "example", "type": "ambiguous", "question": "Which products qualify?"}
    ]
    reply = httpx.Response(
        200,
        json={"choices": [{"message": {"content": '{"status":"ambiguous","sql":""}'}}]},
    )
    post = Mock(
        side_effect=[reply, httpx.Response(429, headers={"Retry-After": "90"}), reply]
    )
    monkeypatch.setattr(httpx.Client, "post", post)
    monkeypatch.setattr(p.evaluate, "configure_reader", lambda: None)
    monkeypatch.setattr(p, "getpass", lambda _: "secret123")
    monkeypatch.setattr(p.time, "sleep", lambda _: None)
    p.batch(cases, path, check=True)
    assert post.call_count == 0
    p.batch(cases, path, 1)
    p.batch(cases, path)
    state = json.loads(path.read_text())
    assert len(state["results"]) == len(state["interruptions"]) == 1
    p.batch(cases, path)
    assert post.call_count == 2
    monkeypatch.setattr(p.time, "time", lambda: state["resume_after"] + 1)
    p.batch(cases, path)
    p.batch(cases, path)
    assert post.call_count == 3
    assert "secret123" not in path.read_text() and "products" not in path.read_text()
    assert all(r["passed"] for r in json.loads(path.read_text())["results"].values())
    monkeypatch.setitem(p.MODELS, "fast", "new-model")
    with pytest.raises(ValueError):
        p.batch(cases, path)


def test_bad_pack(tmp_path, monkeypatch):
    monkeypatch.setattr(p, "__file__", str(tmp_path / "paired_training.py"))
    (tmp_path / "training-cases.json").write_text("[]")
    with pytest.raises(SystemExit):
        p.load()
