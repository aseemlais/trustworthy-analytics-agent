"""Private, resumable, development-only evaluation of the experimental cascade."""

import argparse
import hashlib
import json
import math
import os
import time
import warnings
from getpass import GetPassWarning, getpass
from pathlib import Path

import evaluate
from app import agent, llm
from app.cascade import Observation, cascade
from app.replay_policy import Replay
from batch import save, stats
from cascade_replay import signal

REPORT = Path("task204b-report.json")
PILOT = ("q002", "q090", "q019", "q024", "q128")
MODELS = {
    "fast": os.getenv("ROUTER_FAST_MODEL", "openai/gpt-oss-20b"),
    "strong": os.getenv("ROUTER_STRONG_MODEL", "openai/gpt-oss-120b"),
    "gemini": os.getenv("ROUTER_FALLBACK_MODEL", "gemini-3.1-flash-lite"),
}


def development():
    path = Path(__file__).with_name("dev204.jsonl")
    if not path.exists():
        return [c for c in evaluate.approved_cases() if c["split"] == "dev"]
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    if (
        hashlib.sha256(raw).hexdigest()
        != "e60e1296ac742dd0705b7c6ebca2d2a9a0a5997748b682518147c6a8ea13e60b"
    ):
        raise SystemExit("Development pack changed. Extract a fresh copy.")
    return [json.loads(line) for line in raw.splitlines()]


def connect():
    os.environ.pop("RETAIL_READER_DATABASE_URL", None)
    evaluate.configure_reader()
    groq = getpass("Groq free-tier key (hidden): ").strip()
    gemini = getpass("Gemini free-tier key (hidden): ").strip()
    return {
        tier: llm.Target(
            "gemini" if tier == "gemini" else "groq",
            model,
            gemini if tier == "gemini" else groq,
        )
        for tier, model in MODELS.items()
    }


def measure(case, targets):
    gold = (
        evaluate.execute_sql(case["gold_sql"]) if case["type"] == "answerable" else None
    )
    if gold is not None and len(gold) >= evaluate.MAX_ROWS:
        raise ValueError("Reference reached row cap")
    question = case["question"]
    start = time.monotonic()
    runs = []
    requests = []

    def observe(tier, calls, ms):
        replay = Replay(cascade_deadline=start + 27)
        run = agent.ask(question, target=targets[tier], replay=replay)
        runs.append(run)
        if not replay.requests:
            return Observation(run.status, 0, run.latency_ms, "local")
        req = replay.requests[-1]
        requests.append(
            {
                "tier": tier,
                "http": req.get("http"),
                "tokens": run.tokens,
                "retry_after": req.get("retry_after"),
            }
        )
        event = signal(
            {
                "requests": replay.requests,
                "status": run.status,
                "latency_ms": run.latency_ms,
            }
        )
        if run.latency_ms > ms or time.monotonic() > start + 27:
            run.status = "timeout"
            return Observation("timeout", event.calls, event.elapsed_ms, "deadline")
        if run.status == "error":
            last = replay.attempts[-1] if replay.attempts else {}
            reason = {"42601": "sql_syntax", "42703": "unknown_column"}.get(
                last.get("sqlstate"), ""
            )
            if last.get("error") == "SemanticMismatch":
                reason = "semantic_mismatch"
                requests[-1]["issue"] = last["issue"]
            elif last.get("error") == "UnsafeQuery":
                reason = "guard_rejection"
            if req.get("status") in {"invalid_response", "truncated"}:
                reason = "invalid_plan"
            return Observation("error", event.calls, event.elapsed_ms, reason)
        return event

    steps = cascade(question, observe, allow_gemini=True)
    run = (
        runs[-1]
        if runs
        else agent.Run(status="unsafe", answer=agent.MESSAGES["unsafe"])
    )
    return {k: case[k] for k in ("id", "split", "difficulty", "type")} | {
        "status": run.status,
        "passed": evaluate.score(case, run, gold),
        "tokens": sum(r.tokens for r in runs),
        "latency_ms": round((time.monotonic() - start) * 1000),
        "path": [
            {
                "tier": s.tier,
                "via": s.reason,
                "status": s.outcome.status,
                "reason": s.outcome.reason,
                "ms": s.outcome.elapsed_ms,
            }
            for s in steps
        ],
        "requests": requests,
    }


def batch(cases, path, limit=None, check=False):
    cases = {c["id"]: c for c in cases if c["split"] == "dev"}
    config = {"version": 2, "benchmark": evaluate.APPROVED_SHA, "models": MODELS}
    state = (
        json.loads(path.read_text())
        if path.exists()
        else {"config": config, "results": [], "interruptions": [], "resume_after": 0}
    )
    rows = state["results"]
    done = {r["id"] for r in rows}
    if state["config"] != config or len(done) != len(rows) or not done <= cases.keys():
        raise ValueError("Incompatible checkpoint")
    pending = [
        i for i in dict.fromkeys([*PILOT, *cases]) if i in cases and i not in done
    ]
    print("Remaining", len(pending), "of", len(cases), path)
    print(MODELS)
    if check or not pending:
        print(stats(rows).get("overall", {}))
        return
    wait = math.ceil(state["resume_after"] - time.time())
    if wait > 0:
        print("Wait", wait, "seconds before resuming")
        return
    targets = connect()
    for i in pending[:limit]:
        time.sleep(max(0, state.get("next_call", 0) - time.time()))
        row = measure(cases[i], targets)
        reqs = row["requests"]
        quota = any(r["http"] == 429 for r in reqs)
        interrupted = row["status"] == "unavailable"
        if interrupted:
            state["interruptions"].append(row)
        else:
            rows.append(row)
        if reqs:
            state["next_call"] = time.time() + 10
        if quota or interrupted:
            state["resume_after"] = time.time() + max(
                [60 if quota else 10] + [r["retry_after"] or 0 for r in reqs]
            )
        first = {}
        for attempt in state["interruptions"] + rows:
            first.setdefault(attempt["id"], attempt)
        state.update(
            remaining=len(cases) - len(rows),
            first=stats(list(first.values())),
            summary=stats(rows),
        )
        save(path, state)
        print(
            i,
            "PASS" if row["passed"] else "FAIL",
            row["status"],
            [s["tier"] for s in row["path"]],
            [r["http"] for r in reqs],
            flush=True,
        )
        if quota or interrupted:
            print(
                "Paused. Check access or quota. Minimum wait",
                math.ceil(state["resume_after"] - time.time()),
                "seconds.",
            )
            break
    print("Remaining", state["remaining"], state["summary"].get("overall", {}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("Expected a positive limit")
    warnings.simplefilter("error", GetPassWarning)
    try:
        batch(development(), REPORT, args.limit, args.check)
    except Exception as exc:  # noqa: BLE001 - redact credential-bearing errors
        raise SystemExit(
            f"Stopped ({type(exc).__name__}). Check credentials, network and checkpoint. Resume in the same folder."
        ) from None
