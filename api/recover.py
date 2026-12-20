"""Resume an interrupted approved benchmark without overwriting its first attempt."""

import argparse
import hashlib
import json
import os
import re
import time
from pathlib import Path

import psycopg

import evaluate

FIRST = Path("baseline-live-all-200.json")
STATE = Path("baseline-recovery-200.json")
RETRYABLE = {"timeout", "unavailable"}


def targets(first, cases):
    rows = first["results"]
    if (
        first["mode"] != "live"
        or not first["model"]
        or first["benchmark_sha256"] != evaluate.APPROVED_SHA
        or len(rows) != len(cases)
        or first["overall"] != evaluate.summary(rows)
    ):
        raise ValueError("Invalid first report")
    by_id = {r["id"]: r for r in rows}
    result = []
    for case in cases:
        r = by_id[case["id"]]
        if r["model"] not in (None, first["model"]) or any(
            r[k] != case[k] for k in ("split", "type")
        ):
            raise ValueError("Inconsistent first report")
        if r["status"] in RETRYABLE:
            result.append(case)
    return result


def recover(first, cases, path, limit, run=True):
    selected = targets(first, cases)
    source = hashlib.sha256(json.dumps(first, sort_keys=True).encode()).hexdigest()
    state = (
        json.loads(path.read_text())
        if path.exists()
        else {"source": source, "model": first["model"], "attempts": []}
    )
    if state["source"] != source or state["model"] != first["model"]:
        raise ValueError("Checkpoint belongs to a different run")
    done = set()
    allowed = {c["id"] for c in selected}
    for r in state["attempts"]:
        if r["id"] not in allowed - done or r["model"] not in (None, first["model"]):
            raise ValueError("Unexpected retry record")
        if r["status"] not in RETRYABLE:
            done.add(r["id"])
    pending = [c for c in selected if c["id"] not in done]
    print(len(pending), "remaining of", len(selected))
    if not pending or not run:
        return
    if time.time() < state.get("resume_after", 0):
        print("Wait for the provider cooldown before resuming.")
        return
    os.environ["GROQ_MODEL"] = first["model"]
    evaluate.configure(False)

    def checkpoint(row, answer):
        state["attempts"].append(row)
        stop = row["status"] in RETRYABLE
        if not stop:
            done.add(row["id"])
        # Respect the wait advertised by the existing agent without storing the answer.
        wait = re.search(r"Try again in (\d+) seconds", answer) if stop else None
        state["resume_after"] = time.time() + int(wait[1]) if wait else 0
        state["remaining"] = len(selected) - len(done)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2))
        tmp.replace(path)
        if stop:
            print("Paused at", row["id"], "Check service availability before resuming.")
            if wait:
                print("Wait at least", wait[1], "seconds.")
        return not stop

    evaluate.evaluate(pending[:limit], pause=10, checkpoint=checkpoint)
    print("Remaining:", state["remaining"], "Saved:", path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--limit", type=int, default=40, choices=range(1, 95), metavar="1-94"
    )
    args = parser.parse_args()
    try:
        recover(
            json.loads(FIRST.read_text()),
            evaluate.approved_cases(),
            STATE,
            args.limit,
            not args.check,
        )
    except (psycopg.Error, PermissionError, TimeoutError) as exc:
        raise SystemExit(
            f"Reader check failed ({type(exc).__name__}). Check connectivity."
        ) from None
