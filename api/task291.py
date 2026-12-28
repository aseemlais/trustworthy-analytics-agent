"""Private paired experiment. No writes to the application or its benchmark."""

import argparse
import hashlib
import json
import os
import time
from getpass import getpass
from pathlib import Path
from statistics import mean

import psycopg

from app import agent, llm, memory, sql_guard
from app.replay_policy import Replay
from evaluate import configure_reader, matches


def cases():
    # Separate reference queries. These never enter the example catalog.
    for n, (name, start, end, days) in enumerate(
        [
            ("April 2025", "2025-04-01", "2025-04-30", 9),
            ("August 2026", "2026-08-01", "2026-08-31", 17),
            ("March 2026", "2026-03-01", "2026-03-31", 11),
        ],
        1,
    ):
        yield (
            f"v{n}",
            (
                f"Give the overall returned value at paid prices for {name}, using return dates.",
                f"Using dates of returns in {name}, find their combined worth at paid prices.",
                f"For returns made during {name}, show one total value using actual unit prices.",
            )[n - 1],
            f"SELECT SUM(i.unit_price*r.quantity) FROM order_items i JOIN returns r ON i.order_item_id=r.order_item_id WHERE r.return_date BETWEEN DATE '{start}' AND DATE '{end}'",
        )
        yield (
            f"d{n}",
            (
                f"How many return records occurred over {days} days after the order date?",
                f"Count returns more than {days} days after purchase.",
                f"Find the number of returns logged later than {days} days after their order.",
            )[n - 1],
            f"SELECT COUNT(r.return_id) FROM orders o JOIN order_items i ON i.order_id=o.order_id JOIN returns r ON r.order_item_id=i.order_item_id WHERE o.order_date+{days}<r.return_date",
        )
        yield (
            f"c{n}",
            (
                f"Of all orders placed in {name}, what percent were cancelled?",
                f"Calculate the cancellation percentage among all {name} orders.",
                f"What percentage of orders were canceled in {name}, based on order date?",
            )[n - 1],
            f"SELECT AVG(CASE WHEN status='cancelled' THEN 100.0 ELSE 0.0 END) FROM orders WHERE order_date BETWEEN DATE '{start}' AND DATE '{end}'",
        )


def approved(path):
    if path is None:
        return memory.ALL
    keys = json.loads(path.read_text())
    if not isinstance(keys, list) or any(k not in memory.ALL for k in keys):
        raise ValueError("Invalid pattern list")
    return tuple(sorted(set(keys)))


def schedule(keys):
    for i, (cid, q, sql) in enumerate(cases()):
        key = memory.retrieve(q, keys)
        if key:
            pair = [None, key]
            for example in pair[:: (-1 if i % 2 else 1)]:
                yield cid, q, sql, example


def summary(rows):
    paired = {r["id"] for r in rows if r["example"]} & {
        r["id"] for r in rows if not r["example"]
    }
    scores = {}
    for arm in ("baseline", "memory"):
        group = [
            r
            for r in rows
            if r["id"] in paired and bool(r["example"]) == (arm == "memory")
        ]
        if group:
            scores[arm] = {r["id"] for r in group if r["passed"]}
            print(
                arm,
                len(scores[arm]),
                "/",
                len(group),
                "mean ms",
                round(mean(r["ms"] for r in group), 1),
                "tokens",
                sum(r["tokens"] for r in group),
            )
    if paired:
        print(
            "Recovered",
            sorted(scores["memory"] - scores["baseline"]),
            "Regressed",
            sorted(scores["baseline"] - scores["memory"]),
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["check", "live", "summary"])
    parser.add_argument(
        "--approved", type=Path, help="Local JSON array of owner-selected catalog IDs"
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Explicitly opt into synthetic demonstrations",
    )
    args = parser.parse_args()
    if (
        args.demo
        and args.approved
        or args.mode == "live"
        and not (args.demo or args.approved)
    ):
        parser.error("For live calls choose --demo or --approved FILE")
    keys = approved(args.approved)
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
    tasks = list(schedule(keys))
    if not tasks:
        raise SystemExit("No enabled examples. No calls made.")
    print(
        model, "Owner selection" if args.approved else "Synthetic demonstration", keys
    )
    for key in keys:
        print(key, len(memory.guidance(key).encode()), "prompt bytes")
    for _, _, sql, _ in tasks:
        sql_guard.validate_sql(sql, require_retail=True)
    if args.mode == "check":
        print(len(tasks), "scheduled calls. Offline checks passed.")
        return
    fingerprint = hashlib.sha256(
        json.dumps([model, keys, tasks, memory.EXAMPLES, 1]).encode()
    ).hexdigest()
    path = Path("pilot-291-owner.json" if args.approved else "pilot-291.json")
    state = (
        json.loads(path.read_text())
        if path.exists()
        else {
            "config": fingerprint,
            "model": model,
            "patterns": keys,
            "results": [],
            "interruptions": [],
        }
    )
    if state["config"] != fingerprint:
        raise SystemExit("Configuration changed. Use a separate folder.")
    rows = state["results"]
    if len(rows) > len(tasks) or any(
        (r["id"], r["example"]) != (t[0], t[3])
        for r, t in zip(rows, tasks, strict=False)
    ):
        raise ValueError("Unexpected checkpoint order")
    print("Remaining", len(tasks) - len(rows))
    if args.mode == "summary" or len(rows) == len(tasks):
        return summary(rows)
    if time.time() < state.get("resume_after", 0):
        raise SystemExit("Wait for the cooldown before resuming.")
    configure_reader()
    target = llm.Target("groq", model, getpass("Free Groq key (hidden): ").strip())
    for cid, q, sql, key in tasks[len(rows) :]:
        gold = sql_guard.execute_sql(sql)
        if len(gold) != 1 or None in gold[0].values():
            raise ValueError("Bad reference")
        time.sleep(max(0, state.get("next_call", 0) - time.time()))
        replay = Replay(cascade_deadline=time.monotonic() + 27, example_id=key)
        run = agent.ask(q, target=target, replay=replay)
        info = replay.requests[-1] if replay.requests else {}
        row = {
            "id": cid,
            "example": key,
            "status": run.status,
            "http": info.get("http"),
            "tokens": run.tokens,
            "ms": run.latency_ms,
            "passed": run.status == "ok" and matches(gold, run.rows, False),
        }
        pause = run.status in ("unavailable", "timeout")
        state["interruptions" if pause else "results"].append(row)
        state["next_call"] = time.time() + 12
        if pause:
            state["resume_after"] = time.time() + max(60, info.get("retry_after") or 0)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2))
        tmp.replace(path)
        print(
            cid,
            key or "baseline",
            run.status,
            row["http"],
            "PAUSED" if pause else "PASS" if row["passed"] else "FAIL",
            flush=True,
        )
        if pause:
            print(
                "Resume after",
                round(state["resume_after"] - time.time()),
                "seconds or when quota returns.",
            )
            break
    print(
        "Remaining",
        len(tasks) - len(rows),
        "Interruptions",
        len(state["interruptions"]),
    )
    summary(rows)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, psycopg.Error, OSError, TimeoutError) as exc:
        raise SystemExit(
            f"Stopped ({type(exc).__name__}). Check configuration, checkpoint and reader."
        ) from None
