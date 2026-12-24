"""Private training only. Compare two independent single plans per eligible case."""

import argparse
import hashlib
import json
import math
import os
import random
import time
import warnings
from collections import Counter
from getpass import GetPassWarning, getpass
from pathlib import Path

import evaluate
from app import agent, llm
from app.replay_policy import Replay
from batch import save

PACK = "4533630bd4df13a94fa4979b6d5a1571805c621a364933b111a78fbdb82b1741"
REPORT = Path("paired-training.json")
MODELS = {
    "fast": os.getenv("ROUTER_FAST_MODEL", "openai/gpt-oss-20b"),
    "strong": os.getenv("ROUTER_STRONG_MODEL", "openai/gpt-oss-120b"),
}


def load():
    raw = (
        Path(__file__)
        .with_name("training-cases.json")
        .read_bytes()
        .replace(b"\r\n", b"\n")
    )
    if hashlib.sha256(raw).hexdigest() != PACK:
        raise SystemExit("Changed training pack")
    cases = json.loads(raw)
    if (
        len(cases) != 300
        or len({c["id"] for c in cases}) != 300
        or any(c["split"] != "training" or c["verified_by_human"] for c in cases)
    ):
        raise ValueError("Expected private candidates")
    return [c for c in cases if c["eligible"]]


def measure(case, tier, key, gold):
    replay = Replay(cascade_deadline=time.monotonic() + 27)
    run = agent.ask(
        case["question"], target=llm.Target("groq", MODELS[tier], key), replay=replay
    )
    if len(replay.requests) != 1:
        raise ValueError("Unexpected local route or retries")
    req = replay.requests[0]
    attempt = replay.attempts[-1] if replay.attempts else {}
    return {
        "id": case["id"],
        "tier": tier,
        "passed": evaluate.score(case, run, gold),
        "status": run.status,
        "http": req.get("http"),
        "tokens": run.tokens,
        "ms": run.latency_ms,
        "issue": attempt.get("issue") or attempt.get("error") or req.get("status"),
        "retry_after": req.get("retry_after"),
    }


def summary(rows):
    counts = Counter()
    for r in rows.values():
        if r["tier"] != "fast":
            continue
        other = rows.get(r["id"] + "-strong")
        if other:
            counts[
                ("neither", "strong_only", "fast_only", "both")[
                    2 * int(r["passed"]) + int(other["passed"])
                ]
            ] += 1
    print(
        "Pairs",
        sum(counts.values()),
        dict(counts),
        "Tokens",
        sum(r["tokens"] for r in rows.values()),
    )


def batch(cases, path, limit=None, check=False, confirmed=None):
    if len(set(MODELS.values())) != 2:
        raise ValueError("Models must differ")
    config = {"pack": PACK, "models": MODELS, "version": 1}
    state = (
        json.loads(path.read_bytes())
        if path.exists()
        else {"config": config, "results": {}, "interruptions": []}
    )
    rows = state["results"]
    order = list(cases)
    random.Random(212).shuffle(order)
    tasks = {
        c["id"] + "-" + t: (c, t)
        for i, c in enumerate(order)
        for t in (("fast", "strong") if i % 2 == 0 else ("strong", "fast"))
    }
    if (
        config != state["config"]
        or not rows.keys() <= tasks.keys()
        or any(
            (r["id"], r["tier"]) != (tasks[k][0]["id"], tasks[k][1])
            or type(r["passed"]) is not bool
            for k, r in rows.items()
        )
    ):
        raise ValueError("Incompatible checkpoint")
    # Older checkpoints did not save SQLSTATE. Require an explicit diagnostic.
    if confirmed and confirmed not in rows:
        last_row = state["interruptions"][-1] if state["interruptions"] else {}
        if (
            confirmed not in tasks
            or confirmed != f"{last_row.get('id')}-{last_row.get('tier')}"
            or last_row.get("http") != 200
            or last_row.get("issue") != "valid_plan"
            or last_row.get("status") != "unavailable"
            or last_row.get("passed") is not False
        ):
            raise ValueError("No matching interruption")
        backup = path.with_suffix(".before-0A000.bak")
        with backup.open("xb") as f:
            f.write(path.read_bytes())
        rows[confirmed] = last_row | {
            "status": "error",
            "issue": "FeatureNotSupported",
            "sqlstate": "0A000",
            "source": "confirmed_interruption",
        }
        save(path, state)
        print("Recorded", confirmed, "as failed (0A000). Backup:", backup)
    pending = [k for k in tasks if k not in rows]
    print(MODELS, "Remaining", len(pending), "of", len(tasks))
    summary(rows)
    wait = math.ceil(state.get("resume_after", 0) - time.time())
    if wait > 0:
        print("Wait at least", wait, "seconds before resuming.")
    if check or not pending or wait > 0:
        return
    os.environ.pop("RETAIL_READER_DATABASE_URL", None)
    evaluate.configure_reader()
    key = getpass("Free Groq key (hidden): ").strip()
    if not key:
        raise SystemExit("Key required")
    last = None
    for name in pending[:limit]:
        case, tier = tasks[name]
        if case["id"] != last:
            gold = (
                evaluate.execute_sql(case["gold_sql"])
                if case["type"] == "answerable"
                else None
            )
            if gold is not None and not 0 < len(gold) < evaluate.MAX_ROWS:
                raise ValueError("Check reader data")
            last = case["id"]
        time.sleep(max(0, state.get("next", 0) - time.time()))
        row = measure(case, tier, key, gold)
        state["next"] = time.time() + 10
        pause = row["http"] != 200 or row["status"] in ("unavailable", "timeout")
        if pause:
            state["interruptions"].append(row)
            state["resume_after"] = time.time() + max(60, row["retry_after"] or 0)
        else:
            rows[name] = row
        save(path, state)
        print(
            name,
            row["http"],
            "PAUSED" if pause else "PASS" if row["passed"] else "FAIL",
            row["status"],
            flush=True,
        )
        if pause:
            print(
                "Rate limit. Minimum wait"
                if row["http"] == 429
                else "Check provider or database. Minimum wait",
                math.ceil(state["resume_after"] - time.time()),
                "seconds.",
            )
            break
    print("Remaining", len(tasks) - len(rows))
    summary(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--limit", type=int, help="Maximum additional provider requests"
    )
    parser.add_argument(
        "--confirm-0A000",
        dest="confirmed",
        metavar="ID-TIER",
        help="Recover the last externally diagnosed unsupported query and exit",
    )
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("Use a positive limit")
    warnings.simplefilter("error", GetPassWarning)
    try:
        batch(
            load(),
            REPORT,
            args.limit,
            args.check or bool(args.confirmed),
            args.confirmed,
        )
    except KeyboardInterrupt:
        raise SystemExit("Stopped. Resume in the same folder.") from None
    except Exception as exc:  # noqa: BLE001 - keep secrets out of CLI errors
        raise SystemExit(
            f"Stopped ({type(exc).__name__}). Check the reader, model settings and checkpoint."
        ) from None
