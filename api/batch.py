"""Resumable private evaluation. Never send reference data to a provider."""

import argparse
import hashlib
import json
import math
import os
import time
import warnings
from collections import defaultdict
from getpass import GetPassWarning, getpass
from pathlib import Path

import psycopg

import evaluate
from app import agent, llm
from app.replay_policy import Replay

SPACING = {"groq": 10, "gemini": 6, "nvidia": 6}
INTERRUPTED = {"unavailable", "timeout"}
VERSION = 2  # Separate runs after arithmetic and period routing changes.


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, allow_nan=False), encoding="utf8")
    temporary.replace(path)


def config(provider, model, thinking):
    return {
        "version": VERSION,
        "benchmark_sha256": evaluate.APPROVED_SHA,
        "provider": provider,
        "model": model,
        "thinking": thinking if provider == "nvidia" else None,
    }


def folder(settings):
    tag = hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()[:12]
    return Path("runs192") / (settings["provider"] + "-" + tag)


def load(path, settings, cases):
    state = (
        json.loads(path.read_text())
        if path.exists()
        else {"config": settings, "attempts": [], "resume_after": 0}
    )
    if state["config"] != settings:
        raise SystemExit(
            "Different model or benchmark edition. Preserve this checkpoint."
        )
    indexed = {c["id"]: c for c in cases}
    history = defaultdict(list)
    for row in state["attempts"]:
        case = indexed[row["id"]]
        prior = history[row["id"]]
        if (
            row["attempt"] != len(prior) + 1
            or row["model"] not in (None, settings["model"])
            or any(row[k] != case[k] for k in ("type", "difficulty", "split"))
            or (prior and not retryable(prior[-1]))
            or (row.get("sql") and case["split"] != "dev")
        ):
            raise SystemExit("Inconsistent checkpoint. Preserve this file for review.")
        prior.append(row)
    return state, history


def retryable(row):
    # Quota/configuration interruptions may span days. Bound other recovery.
    return row["status"] in INTERRUPTED and (row["pause"] or row["attempt"] < 2)


def measure(case, target, attempt):
    gold = None
    if case["type"] == "answerable":
        gold = evaluate.execute_sql(case["gold_sql"])
        if len(gold) >= evaluate.MAX_ROWS:
            raise SystemExit("Reference reached row cap. Stopping before generation.")
    replay = Replay()
    run = agent.ask(case["question"], target=target, replay=replay)
    last = replay.requests[-1] if replay.requests else {}
    code = last.get("http")
    pause = run.status in INTERRUPTED and (
        code in {400, 401, 402, 403, 404, 405, 422, 429}
        or (run.status == "unavailable" and code in (None, 200))
    )
    row = {k: case[k] for k in ("id", "split", "type", "difficulty")}
    row.update(
        attempt=attempt,
        status=run.status,
        passed=evaluate.score(case, run, gold),
        model=run.model,
        tokens=run.tokens,
        latency_ms=run.latency_ms,
        requests=replay.requests,
        repairs=max(0, len(replay.attempts) - 1),
        pause=pause,
    )
    if case["split"] == "dev" and case["type"] == "answerable" and replay.attempts:
        row["sql"] = replay.attempts[-1]["sql"]
    return row


def stats(rows):
    if not rows:
        return {}
    groups = {}
    for key in ("split", "type", "difficulty"):
        groups[key] = {
            v: evaluate.summary([r for r in rows if r[key] == v])
            for v in sorted({r[key] for r in rows})
        }
    return {"overall": evaluate.summary(rows), **groups}


def export(directory, state, history, cases):
    entries = [history[c["id"]] for c in cases if history.get(c["id"])]
    latest = [h[-1] for h in entries]
    remaining = len(cases) - len(entries) + sum(retryable(r) for r in latest)
    report = {
        **state["config"],
        "remaining": remaining,
        "complete": remaining == 0,
        "first": stats([h[0] for h in entries]),
        "latest": stats(latest),
        "attempts": [
            {
                k: r[k]
                for k in (
                    "id",
                    "attempt",
                    "split",
                    "type",
                    "difficulty",
                    "status",
                    "passed",
                    "model",
                    "tokens",
                    "latency_ms",
                    "requests",
                    "repairs",
                    "pause",
                )
            }
            for r in state["attempts"]
        ],
    }
    save(directory / f"{directory.name}-report.json", report)
    save(
        directory / "private-dev.json",
        {
            "saved": {
                r["id"]: r["sql"]
                for r in latest
                if r.get("sql") and r["split"] == "dev"
            }
        },
    )
    print("Remaining", remaining, "of", len(cases), directory, flush=True)
    return report


def batch(cases, settings, directory, connect, *, limit=None, check=False):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "private-state.json"
    state, history = load(path, settings, cases)
    report = export(directory, state, history, cases)
    if check or report["complete"]:
        return report
    delay = math.ceil(state["resume_after"] - time.time())
    if delay > 0:
        print("Provider cooldown. Wait at least", delay, "seconds.")
        return report
    target = connect()
    if config(target.provider, target.model, target.thinking) != settings:
        raise ValueError("Target mismatch")
    # Resume a blocking interruption before consuming more IDs on a depleted quota.
    # Give other transient failures one recovery pass after unseen cases.
    count = 0
    outages = 0
    for phase in ("blocked", "new", "recover"):
        for c in cases:
            prior = history[c["id"]]
            if prior and not retryable(prior[-1]):
                continue
            kind = (
                "new" if not prior else ("blocked" if prior[-1]["pause"] else "recover")
            )
            if kind != phase:
                continue
            if limit and count >= limit:
                return export(directory, state, history, cases)
            time.sleep(max(0, state.get("next_call", 0) - time.time()))
            row = measure(c, target, len(prior) + 1)
            count += 1
            prior.append(row)
            state["attempts"].append(row)
            requests = row["requests"]
            last = requests[-1] if requests else {}
            code = last.get("http")
            outages = outages + 1 if row["status"] == "unavailable" else 0
            # Charge internal repair calls to the spacing before the next case.
            delay = max(
                SPACING[target.provider] * len(requests), last.get("retry_after") or 0
            )
            stop = row["pause"] or outages >= 3
            if stop:
                delay = max(delay, 60 if code == 429 or outages >= 3 else 0)
                state["resume_after"] = time.time() + delay
            state["next_call"] = time.time() + delay
            save(path, state)
            print(
                row["id"],
                "PASS" if row["passed"] else "FAIL",
                row["status"],
                code or "-",
                flush=True,
            )
            if stop:
                print(
                    "Paused. Check provider and reader access. Minimum wait",
                    math.ceil(delay),
                    "seconds.",
                )
                return export(directory, state, history, cases)
    return export(directory, state, history, cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=llm.PROVIDERS)
    parser.add_argument("--no-thinking", action="store_true")
    parser.add_argument(
        "--limit", type=int, help="Maximum case attempts in this invocation"
    )
    parser.add_argument(
        "--check", action="store_true", help="Rebuild reports without network access"
    )
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("Use a positive limit")
    if args.no_thinking and args.provider != "nvidia":
        parser.error("--no-thinking is for NVIDIA only")
    prefix = args.provider.upper()
    model = os.getenv(prefix + "_MODEL", "").strip()
    if not model:
        parser.error(f"Set {prefix}_MODEL first")
    settings = config(args.provider, model, not args.no_thinking)
    warnings.simplefilter("error", GetPassWarning)
    print(args.provider, model)

    def connect():
        evaluate.configure_reader()
        key = (
            os.getenv(prefix + "_API_KEY")
            or getpass(f"{prefix} API key (hidden): ").strip()
        )
        return llm.Target.configured(
            args.provider, key=key, thinking=not args.no_thinking
        )

    result = batch(
        evaluate.approved_cases(),
        settings,
        folder(settings),
        connect,
        limit=args.limit,
        check=args.check,
    )
    if result["complete"]:
        print("First", result["first"]["overall"])
        print("Latest", result["latest"]["overall"])


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Stopped. Resume with the same command.") from None
    except (
        GetPassWarning,
        EOFError,
        ValueError,
        KeyError,
        TypeError,
        psycopg.Error,
        PermissionError,
        TimeoutError,
        OSError,
    ) as exc:
        raise SystemExit(
            f"Stopped ({type(exc).__name__}). Check reader, configuration and checkpoint. Resume in the same folder."
        ) from None
