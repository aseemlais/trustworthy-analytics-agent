"""Offline reference check for the isolated PostgreSQL integration test."""

import hashlib
import json
import os
from pathlib import Path

from evaluate import DATA, evaluate, summary

BENCHMARK = "2f1c1d877483c338e91acb77acb679337fe44769f6b334ba152a55af940119e2"
FIELDS = ("id", "split", "type", "passed", "status", "tokens", "latency_ms")


def compare(before, after):
    def index(rows):
        return {(r["id"], r["split"], r["type"]): r["passed"] for r in rows}

    a, b = index(before), index(after)
    if (
        not a
        or a.keys() != b.keys()
        or len(a) != len(before)
        or len(b) != len(after)
        or len({key[0] for key in a}) != len(a)
    ):
        raise ValueError("Different or duplicate benchmark cases")
    return {
        "gains": sorted(k[0] for k in a if not a[k] and b[k]),
        "regressions": sorted(k[0] for k in a if a[k] and not b[k]),
        "unexpected": sorted(
            r["id"]
            for r in after
            if r["tokens"] or (not r["passed"] and r["status"] != "unavailable")
        ),
    }


def check_rules():
    raw = DATA.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != BENCHMARK:
        raise ValueError("Benchmark changed. Check the baseline before comparing.")
    before = json.loads(DATA.with_name("task13-rules-all.json").read_text())["results"]
    report = evaluate([json.loads(line) for line in raw.splitlines()])
    after = [{key: r[key] for key in FIELDS} for r in report["results"]]
    diff = compare(before, after)
    if path := os.getenv("REGRESSION_REPORT"):
        Path(path).write_text(
            json.dumps(
                dict(
                    mode="rules",
                    benchmark_sha256=BENCHMARK,
                    commit=os.getenv("GITHUB_SHA"),
                    results=after,
                    **diff,
                ),
                indent=2,
            )
            + "\n"
        )
    if path := os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(path).open("a") as f:
            print(
                "### Offline retail checks\n\nRules only. Model-dependent cases are unavailable by design.\n",
                file=f,
            )
            print("| Run | Passed | Mean ms | Tokens |\n|---|---|---|---|", file=f)
            for label, rows in [("Task 13", before), ("Candidate", after)]:
                s = summary(rows)
                print(
                    f"| {label} | {s['passed']}/{s['total']} | {s['mean_ms']} | {s['tokens']} |",
                    file=f,
                )
            for label, ids in diff.items():
                print(f"\n**{label.title()}** {', '.join(ids) or 'None'}", file=f)
    if diff["regressions"] or diff["unexpected"]:
        raise AssertionError(diff)
