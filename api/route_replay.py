"""Compare matched historical Groq development runs without provider calls."""

import argparse
import json
from collections import Counter
from pathlib import Path

import batch
import evaluate
from app.router import Router, Rules
from app.routing_features import extract


def outcomes(report, cases):
    expected = {c["id"]: c for c in cases}
    first, latest = {}, {}
    for row in report["attempts"]:
        if row["split"] != "dev":
            continue
        key = row["id"]
        prev = latest.get(key)
        if (
            key not in expected
            or row["type"] != expected[key]["type"]
            or row["model"] not in (None, report["model"])
            or row["attempt"] != (prev["attempt"] + 1 if prev else 1)
            or (prev and not batch.retryable(prev))
        ):
            raise ValueError("Invalid development attempt")
        first.setdefault(key, row)
        latest[key] = row
    if latest.keys() != expected.keys() or any(
        batch.retryable(r) for r in latest.values()
    ):
        raise ValueError("Incomplete development run")
    for stage, rows in (("first", first), ("latest", latest)):
        if evaluate.summary(list(rows.values())) != report[stage]["split"]["dev"]:
            raise ValueError("Development totals disagree")
    return {"first": first, "latest": latest}


def replay(cases, fast, strong, policy: Router):
    if fast["version"] != strong["version"] or fast["version"] not in (
        1,
        batch.VERSION,
    ):
        raise ValueError("Incompatible policies")
    for report, size in ((fast, "20b"), (strong, "120b")):
        if (
            not report["complete"]
            or report["benchmark_sha256"] != evaluate.APPROVED_SHA
            or report["provider"] != "groq"
            or report["model"] != f"openai/gpt-oss-{size}"
        ):
            raise ValueError("Expected matched Groq reports in 20B, 120B order")
    dev = [c for c in cases if c["split"] == "dev"]
    small, large = outcomes(fast, dev), outcomes(strong, dev)
    routes = {}
    for c in dev:
        key = c["id"]
        local = {
            rows[key]["model"] is None for rows in (*small.values(), *large.values())
        }
        if len(local) != 1:
            raise ValueError("Inconsistent local handling")
        if True in local:
            if any(
                (small[s][key]["passed"], small[s][key]["status"])
                != (large[s][key]["passed"], large[s][key]["status"])
                for s in small
            ):
                raise ValueError("Local outcomes disagree")
            routes[key] = "local"
        else:
            routes[key] = policy.decide(extract(c["question"])).tier
    result = {"version": fast["version"], "routes": dict(Counter(routes.values()))}
    for stage in small:
        # Hold local timing constant using the fast report for all policies.
        rows = {"fast": [], "strong": [], "rules": []}
        for key, tier in routes.items():
            low = small[stage][key]
            high = large[stage][key] if tier != "local" else low
            rows["fast"].append(low)
            rows["strong"].append(high)
            rows["rules"].append(high if tier == "strong" else low)
        result[stage] = {
            label: evaluate.summary(values) for label, values in rows.items()
        }
        result[stage + "_by_type"] = {
            label: {
                kind: evaluate.summary([r for r in values if r["type"] == kind])
                for kind in sorted({c["type"] for c in dev})
            }
            for label, values in rows.items()
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fast", type=Path)
    parser.add_argument("strong", type=Path)
    parser.add_argument("--threshold", type=int, default=3)
    args = parser.parse_args()
    print(
        json.dumps(
            {
                "threshold": args.threshold,
                **replay(
                    evaluate.approved_cases(),
                    json.loads(args.fast.read_text()),
                    json.loads(args.strong.read_text()),
                    Rules(args.threshold),
                ),
            },
            indent=2,
        )
    )
