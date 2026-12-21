"""Private replay for Task 18 development misses only. Does not update scores."""

import argparse
import hashlib
import json
import os
import time
from pathlib import Path

import psycopg

import evaluate
from app import agent, diagnostics, replay_policy

DIGEST = "e7c7362ce315ed537972c864f0fb38bf5b28bda1f15d0c5b91d86e5b860b7fdf"
OUTPUT = Path("diagnostics-dev.json")
RETRY = {"timeout", "unavailable"}


def load_cases():
    raw = Path("dev185.json").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Use the original private development file.")
    return json.loads(raw)


def inspect_case(case, gold):
    replay = replay_policy.Replay()
    trace = diagnostics.Trace()
    token = diagnostics.current.set(trace)
    try:
        run = agent.ask(case["question"], replay=replay)
    finally:
        diagnostics.current.reset(token)
    passed = evaluate.score(case, run, gold)
    if passed:
        finding = "matched"
    elif run.status in RETRY:
        finding = "interrupted"
    elif run.status == "error":
        finding = "processing error"
    elif case["type"] != "answerable" or run.status != "ok":
        finding = "classification mismatch"
    elif len(run.rows) != len(gold):
        finding = "row count mismatch"
    elif case["order_matters"] and evaluate.matches(gold, run.rows, False):
        finding = "ordering mismatch"
    else:
        finding = "column or value mismatch"
    return {
        "id": case["id"],
        "expected": case["type"],
        "status": run.status,
        "passed": passed,
        "finding": finding,
        "question": case["question"],
        "baseline": case["baseline"],
        "reference_sql": case.get("gold_sql"),
        "reference_rows": gold,
        "attempts": replay.attempts,
        "steps": trace.steps,
        "actual": run.model_dump(),
    }


def replay_cases(cases, offline=False):
    state = (
        json.loads(OUTPUT.read_text())
        if OUTPUT.exists()
        else {"source": DIGEST, "runs": []}
    )
    if state["source"] != DIGEST:
        raise ValueError("Different checkpoint")
    done = {r["id"] for r in state["runs"] if r["status"] not in RETRY}
    pending = [c for c in cases if c["id"] not in done]
    if offline:
        pending = [c for c in pending if replay_policy.classify(c["question"])]
    elif pending:
        os.environ["GROQ_MODEL"] = "openai/gpt-oss-120b"
        evaluate.configure(False)
    refs = {
        c["id"]: evaluate.execute_sql(c["gold_sql"])
        for c in pending
        if c.get("gold_sql")
    }
    if any(len(rows) >= evaluate.MAX_ROWS for rows in refs.values()):
        raise ValueError("Reference at row cap")
    for i, c in enumerate(pending):
        r = inspect_case(c, refs.get(c["id"]))
        state["runs"].append(r)
        if r["status"] not in RETRY:
            done.add(c["id"])
        state["remaining"] = len(cases) - len(done)
        tmp = OUTPUT.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, default=str, indent=2))
        tmp.replace(OUTPUT)
        print(c["id"], r["finding"], flush=True)
        if r["status"] in RETRY:
            print(r["actual"]["answer"])
            break
        if r["actual"]["model"] and i + 1 < len(pending):
            time.sleep(10)
    print("Remaining:", len(cases) - len(done))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline", action="store_true", help="Run only deterministic routing checks"
    )
    try:
        replay_cases(load_cases(), parser.parse_args().offline)
    except (psycopg.Error, PermissionError, TimeoutError) as exc:
        raise SystemExit(f"Reader check failed ({type(exc).__name__}).") from None
