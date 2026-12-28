"""Score the retail agent in process, without the public HTTP rate limiter."""

import argparse
import hashlib
import json
import os
import time
from decimal import Decimal
from getpass import getpass
from pathlib import Path
from statistics import mean, median
from urllib.parse import parse_qs, urlsplit

import psycopg

from app.agent import ask
from app.replay_policy import Replay
from app.sql_guard import MAX_ROWS, execute_sql

DATA = Path(__file__).resolve().parents[1] / "evals" / "questions.jsonl"


def same_value(a, b):
    numbers = (int, float, Decimal)
    if type(a) in numbers and type(b) in numbers:
        return abs(Decimal(str(a)) - Decimal(str(b))) <= Decimal("0.01")
    return type(a) is type(b) and a == b


def matches(expected, actual, ordered):
    if len(expected) != len(actual) or len(actual) >= MAX_ROWS:
        return False

    def equal(a, b):
        return len(a) == len(b) and all(
            same_value(x, y) for x, y in zip(a.values(), b.values(), strict=True)
        )

    if ordered:
        return all(equal(a, b) for a, b in zip(expected, actual, strict=True))

    # Tolerance makes greedy matching ambiguous. Reassign earlier matches
    # when two gold rows can both use the same candidate.
    owners = {}

    def assign(i, seen):
        for j, row in enumerate(actual):
            if j in seen or not equal(expected[i], row):
                continue
            seen.add(j)
            if j not in owners or assign(owners[j], seen):
                owners[j] = i
                return True
        return False

    return all(assign(i, set()) for i in range(len(expected)))


def score(case, run, gold):
    if case["type"] != "answerable":
        return (
            run.status == case["type"]
            and bool(run.answer.strip())
            and not run.sql
            and not run.rows
        )
    return (
        run.status == "ok"
        and bool(run.sql)
        and matches(gold, run.rows, case["order_matters"])
    )


def summary(results):
    passed = sum(r["passed"] for r in results)
    times = [r["latency_ms"] for r in results]
    return {
        "total": len(results),
        "passed": passed,
        "accuracy_pct": round(100 * passed / len(results), 2),
        "tokens": sum(r["tokens"] for r in results),
        "mean_ms": round(mean(times), 1),
        "median_ms": median(times),
        "unavailable": sum(r["status"] == "unavailable" for r in results),
    }


def evaluate(cases, pause=0, checkpoint=None, *, target=None):
    # Fail before spending model quota if a reference query is unusable.
    references = {}
    for case in cases:
        if case["type"] == "answerable":
            rows = execute_sql(case["gold_sql"])
            if len(rows) >= MAX_ROWS:
                raise ValueError(f"Reference at row cap: {case['id']}")
            references[case["id"]] = rows
    results = []
    for case in cases:
        if target:
            replay = Replay()
            run = ask(case["question"], target=target, replay=replay)
        else:
            run = ask(case["question"])
        passed = score(case, run, references.get(case["id"]))
        result = {
            "id": case["id"],
            "split": case["split"],
            "type": case["type"],
            "passed": passed,
            "status": run.status,
            "tokens": run.tokens,
            "latency_ms": run.latency_ms,
            "model": run.model,
        }
        if target:
            result.update(
                provider=target.provider if run.model else "local",
                requests=replay.requests,
            )
        print(case["id"], "PASS" if passed else "FAIL", run.status, flush=True)
        results.append(result)
        if checkpoint and not checkpoint(result, run.answer):
            break
        if run.model and pause and len(results) < len(cases):
            time.sleep(pause)
    groups = {}
    for field in ("split", "type"):
        groups[field] = {
            key: summary([r for r in results if r[field] == key])
            for key in sorted({r[field] for r in results})
        }
    return {"overall": summary(results), **groups, "results": results}


APPROVED_SHA = "1f06838cffb8d406d742d684da4b612def8b176c117661895b8b0d24c76508e3"


def approved_cases():
    path = DATA.with_name("questions-200.jsonl")
    if not path.is_file():
        raise SystemExit("Place the private approved questions-200.jsonl in evals/")
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != APPROVED_SHA:
        raise SystemExit("Private benchmark differs from the owner-approved edition")
    return [json.loads(line) for line in raw.splitlines()]


def configure_reader(rules_only=False):
    if not os.getenv("RETAIL_READER_DATABASE_URL"):
        os.environ["RETAIL_READER_DATABASE_URL"] = getpass(
            "Reader URL (hidden): "
        ).strip()
    if not os.environ["RETAIL_READER_DATABASE_URL"]:
        raise SystemExit("Reader URL required")
    if rules_only:
        os.environ.pop("GROQ_API_KEY", None)
        os.environ.pop("GROQ_MODEL", None)
    else:
        url = urlsplit(os.environ["RETAIL_READER_DATABASE_URL"])
        if (
            url.scheme not in {"postgres", "postgresql"}
            or url.username != "retail_reader"
            or url.path != "/neondb"
            or not (url.hostname or "").endswith(".neon.tech")
            or parse_qs(url.query).get("sslmode") not in (["require"], ["verify-full"])
        ):
            raise SystemExit(
                "Use the Neon retail_reader URL for neondb with TLS enabled."
            )


def configure(rules_only):
    configure_reader(rules_only)
    if not rules_only:
        for key, prompt in [("GROQ_MODEL", input), ("GROQ_API_KEY", getpass)]:
            if not os.getenv(key):
                os.environ[key] = prompt(key + " > ").strip()
            if not os.environ[key]:
                raise SystemExit(f"Missing {key}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--approved-200",
        action="store_true",
        help="Use the private owner-approved 200-case benchmark",
    )
    parser.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    parser.add_argument(
        "--rules-only",
        action="store_true",
        help="Disable Groq. Unsupported questions count as misses.",
    )
    parser.add_argument(
        "--pause", type=float, default=3, help="Seconds between model requests"
    )
    parser.add_argument(
        "--ids", nargs="+", help="Run selected case IDs in a separate report"
    )
    args = parser.parse_args()
    if args.pause < 0:
        parser.error("Pause must be nonnegative")
    cases = (
        approved_cases()
        if args.approved_200
        else [json.loads(line) for line in DATA.read_text(encoding="utf8").splitlines()]
    )
    cases = [c for c in cases if args.split in ("all", c["split"])]
    if args.ids:
        cases = [c for c in cases if c["id"] in args.ids]
        if len(cases) != len(args.ids):
            parser.error("IDs must be unique and belong to the selected split")
    configure(args.rules_only)
    mode = "rules" if args.rules_only else "live"
    report = {
        "mode": mode,
        "benchmark_sha256": APPROVED_SHA
        if args.approved_200
        else hashlib.sha256(DATA.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "model": os.getenv("GROQ_MODEL"),
        "pending_review": sum(not c["verified_by_human"] for c in cases),
        **evaluate(cases, args.pause),
    }
    suffix = "-" + "-".join(c["id"] for c in cases) if args.ids else ""
    if args.approved_200:
        suffix = "-200" + suffix
    path = Path(f"baseline-{mode}-{args.split}{suffix}.json")
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(mode, report["overall"], path)
    if report["pending_review"]:
        print("Provisional: owner review pending.")
    if not args.rules_only and report["overall"]["unavailable"]:
        print(
            "Some services unavailable. Check quota and credentials before interpreting accuracy."
        )


if __name__ == "__main__":
    try:
        main()
    except (psycopg.Error, PermissionError, TimeoutError) as error:
        raise SystemExit(
            f"Reader check failed ({type(error).__name__}). Verify credentials and connectivity."
        ) from None
