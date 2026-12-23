"""Replay first development attempts. No SQL, answers or questions in output."""

import argparse
import json
from collections import Counter
from pathlib import Path

import evaluate
from app.cascade import Observation, cascade
from app.router import Rules
from route_replay import outcomes, replay


def signal(row):
    requests = row["requests"]
    last = requests[-1]
    code = last.get("http")
    reason = {
        429: "rate_limit",
        408: "provider_timeout",
        500: "provider_5xx",
        502: "provider_5xx",
        503: "provider_5xx",
        504: "provider_5xx",
    }.get(code, "")
    if not code:
        reason = {"timeout": "provider_timeout", "network_error": "network"}.get(
            last["status"], ""
        )
    # Generic errors may be guard rejections. Never infer a repair from a failed score.
    return Observation(row["status"], len(requests), row["latency_ms"], reason)


def simulate(cases, fast, strong, gemini):
    baseline = replay(cases, fast, strong, Rules())
    if (
        gemini["provider"] != "gemini"
        or gemini["model"] != "gemini-3.1-flash-lite"
        or gemini["version"] != fast["version"]
        or not gemini["complete"]
        or gemini["benchmark_sha256"] != evaluate.APPROVED_SHA
    ):
        raise ValueError("Incompatible Gemini report")
    dev = [c for c in cases if c["split"] == "dev"]
    runs = {
        k: outcomes(d, dev)["first"]
        for k, d in zip(
            ("fast", "strong", "gemini"), (fast, strong, gemini), strict=True
        )
    }
    paths = Counter()
    rows = []
    for c in dev:
        key = c["id"]
        first = runs["fast"][key]
        if first["model"] is None:
            paths["existing_local"] += 1
            rows.append(first)
            continue

        def observe(tier, calls, ms, key=key):
            row = runs[tier][key]
            if not row["model"] or not row["requests"]:
                raise ValueError("Expected a provider attempt")
            event = signal(row)
            if event.calls > calls or (
                event.elapsed_ms > ms and event.status != "timeout"
            ):
                raise ValueError("Cannot replay an attempt beyond the remaining budget")
            return event

        steps = cascade(c["question"], observe, allow_gemini=True)
        last = steps[-1]
        paths[" -> ".join(f"{s.tier} ({s.reason})" for s in steps)] += 1
        if last.tier == "local":
            rows.append(
                {
                    "type": c["type"],
                    "status": "unsafe",
                    "passed": c["type"] == "unsafe",
                    "latency_ms": 0,
                    "tokens": 0,
                }
            )
        else:
            rows.append(
                {
                    **runs[last.tier][key],
                    "latency_ms": sum(s.outcome.elapsed_ms for s in steps),
                    "tokens": sum(runs[s.tier][key]["tokens"] for s in steps),
                }
            )
    return {
        "first": baseline["first"] | {"cascade": evaluate.summary(rows)},
        "paths": dict(paths),
        "by_type": baseline["first_by_type"]
        | {
            "cascade": {
                kind: evaluate.summary([r for r in rows if r["type"] == kind])
                for kind in sorted({r["type"] for r in rows})
            }
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for role in ("fast", "strong", "gemini"):
        parser.add_argument(role, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            simulate(
                evaluate.approved_cases(),
                *(
                    json.loads(p.read_text())
                    for p in (args.fast, args.strong, args.gemini)
                ),
            ),
            indent=2,
        )
    )
