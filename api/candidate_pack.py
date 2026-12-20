"""Generate private review files from a local benchmark reader. No model calls."""

import argparse
import json
from collections import Counter
from pathlib import Path

import sqlglot
import yaml

from app.sql_guard import MAX_ROWS, execute_sql
from review_pack import DATA, MANIFEST, ROOT, manifest

SOURCE = DATA.with_name("candidates.jsonl")
DIGESTS = MANIFEST.with_name("candidates.json")


def candidates():
    existing = list(map(json.loads, DATA.read_text().splitlines()))
    cases = list(map(json.loads, SOURCE.read_text().splitlines()))
    if [c["id"] for c in cases] != [f"q{i:03}" for i in range(41, 201)]:
        raise ValueError("Unexpected candidate IDs")
    if Counter(c["split"] for c in cases) != {"dev": 96, "test": 64}:
        raise ValueError("Invalid split")
    seen = set()
    for c in existing + cases:
        key = " ".join(c["question"].lower().split()).rstrip("?.")
        if key in seen:
            raise ValueError(f"Duplicate question {c['id']}")
        seen.add(key)
    for c in cases:
        if c["verified_by_human"] is not False or bool(c["gold_sql"]) != (
            c["type"] == "answerable"
        ):
            raise ValueError(c["id"])
    return cases


def build():
    groups = {"dev": [], "test": []}
    for case in candidates():
        rows = []
        sql = case["gold_sql"]
        if sql:
            sql = sqlglot.parse_one(sql, read="postgres").sql(
                dialect="postgres", pretty=True
            )
            rows = execute_sql(sql)
            if not 0 < len(rows) < MAX_ROWS:
                raise ValueError(case["id"])
            if not case["order_matters"]:
                rows.sort(key=lambda row: json.dumps(row, default=str))
        groups[case["split"]].append({**case, "gold_sql": sql, "expected": rows})
    rules = yaml.safe_load((ROOT / "api/app/definitions.yaml").read_text())
    return {
        split: json.dumps(
            {
                "version": 1,
                "batch": "expansion",
                "split": split,
                "snapshot": "Task 16 · Local benchmark",
                "rules": rules,
                "cases": group,
            },
            default=str,
            indent=2,
        ).encode()
        for split, group in groups.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    dest = parser.parse_args().directory.resolve()
    if dest.is_relative_to(ROOT):
        parser.error("Use a private directory outside the repository")
    dest.mkdir(parents=True, exist_ok=True)
    packs = build()
    for split, content in packs.items():
        (dest / f"review-expansion-{split}.json").write_bytes(content)
        print(split, Counter(c["type"] for c in json.loads(content)["cases"]))
    DIGESTS.write_text(json.dumps(manifest(packs), indent=2) + "\n")
