"""Rebuild the aggregate Task 19 dashboard from four v1 reports and a replay CSV."""

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import compare_batches
import evaluate
from robustness import FIXTURES

MODELS = {
    "openai/gpt-oss-120b": "groq",
    "openai/gpt-oss-20b": "groq",
    "gemini-3.1-flash-lite": "gemini",
    "nvidia/nemotron-3.5-super-vl-120b-a12b": "nvidia",
}


def aggregate(rows):
    summary = evaluate.summary(rows)
    failures = Counter()
    for r in rows:
        if not r["passed"]:
            status = r["status"]
            if status == "ok" and r["type"] == "answerable":
                failures["result"] += 1
            elif status in ("timeout", "unavailable", "error"):
                failures[status] += 1
            else:
                failures["classification"] += 1
    return dict(
        **summary,
        failures=dict(failures),
        difficulty=[
            sum(r["passed"] for r in rows if r["difficulty"] == level)
            for level in ("easy", "medium", "hard")
        ],
    )


def build(reports, checks):
    cases = evaluate.approved_cases()
    list(compare_batches.comparison(reports, cases, version=1))
    by_model = {d["model"]: d for d in reports}
    if len(reports) != 4 or {m: d["provider"] for m, d in by_model.items()} != MODELS:
        raise ValueError("Expected the four matched models")
    data = {}
    expected = set()
    for m, provider in MODELS.items():
        attempts = by_model[m]["attempts"]
        latest = {a["id"]: a for a in attempts}
        first = {a["id"]: a for a in reversed(attempts)}
        if provider != "nvidia":
            expected.update(
                (m, i)
                for i, r in latest.items()
                if r["passed"]
                and r["model"]
                and r["type"] == "answerable"
                and r["split"] == "dev"
            )
        data[m] = {
            stage: [
                aggregate([r for r in rows.values() if split in ("all", r["split"])])
                for split in ("all", "dev", "test")
            ]
            for stage, rows in (("first", first), ("latest", latest))
        }
    datasets = ["original", *FIXTURES]
    pairs = defaultdict(dict)
    for row in checks:
        pair = pairs[row["model"], row["id"]]
        name = row["dataset"]
        if (
            name in pair
            or name not in datasets
            or any(
                row[k] not in ("match", "mismatch", "DivisionByZero")
                for k in ("before", "after")
            )
        ):
            raise ValueError("Invalid replay row")
        pair[name] = [row[k] == "match" for k in ("before", "after")]
    if set(pairs) != expected or any(len(p) != len(datasets) for p in pairs.values()):
        raise ValueError("Incomplete replay")
    return {
        "models": data,
        "counts": [
            [
                sum(
                    c["difficulty"] == level and split in ("all", c["split"])
                    for c in cases
                )
                for level in ("easy", "medium", "hard")
            ]
            for split in ("all", "dev", "test")
        ],
        "replay": {
            "total": len(pairs),
            "robust": [
                sum(all(v[j] for v in p.values()) for p in pairs.values())
                for j in range(2)
            ],
            "datasets": [
                [sum(p[name][j] for p in pairs.values()) for j in range(2)]
                for name in datasets
            ],
        },
    }


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf8") as f:
        result = build(
            [json.loads(Path(p).read_text()) for p in sys.argv[2:]], csv.DictReader(f)
        )
    print(json.dumps(result, indent=2))
