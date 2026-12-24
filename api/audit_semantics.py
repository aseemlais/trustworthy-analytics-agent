"""Replay private development SQL with no network model calls or local shortcuts."""

import argparse
import json
import time
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import evaluate
from app import agent, llm, sql_guard
from app.replay_policy import Replay


def audit(diagnostics, history):
    cases = {
        c["id"]: c
        for c in evaluate.approved_cases()
        if c["split"] == "dev" and c["type"] == "answerable"
    }
    samples = [
        ("diagnostic", r["tier"], r["id"], r["sql"])
        for r in diagnostics["results"].values()
        if r.get("sql")
    ]
    samples.extend(
        ("history", model, key, sql)
        for model, queries in history.items()
        for key, sql in queries.items()
    )
    target = llm.Target("groq", "offline", "unused")
    for group, model, key, sql in samples:
        case = cases[key]
        gold = sql_guard.execute_sql(case["gold_sql"])
        try:
            sql_guard.validate_sql(sql, require_retail=True)
            before = evaluate.matches(
                gold, sql_guard.execute_sql(sql), case["order_matters"]
            )
        except sql_guard.UnsafeQuery:
            before = False
        replay = Replay(cascade_deadline=time.monotonic() + 27)
        plan = llm.Plan(status="answerable", sql=sql)
        with (
            patch.object(agent, "metric_sql", return_value=None),
            patch.object(llm, "plan", return_value=(plan, 0)),
        ):
            run = agent.ask(case["question"], target=target, replay=replay)
        attempt = replay.attempts[-1]
        outcome = (
            "match"
            if evaluate.score(case, run, gold)
            else attempt.get("issue") or attempt.get("error") or run.status
        )
        yield {
            "group": group,
            "model": model,
            "id": key,
            "before": before,
            "outcome": outcome,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("diagnostics", type=Path)
    parser.add_argument("history", type=Path)
    args = parser.parse_args()
    rows = list(
        audit(
            json.loads(args.diagnostics.read_bytes()),
            json.loads(args.history.read_bytes()),
        )
    )
    print(json.dumps(rows, indent=2))
    print(Counter((r["group"], r["before"], r["outcome"]) for r in rows))
