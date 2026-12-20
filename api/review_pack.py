"""Package the frozen review references. Never publish the packs with the web app."""

import argparse
import hashlib
import json
import re
from pathlib import Path

import sqlglot
import yaml

from evaluate import DATA

ROOT = DATA.parents[1]
MANIFEST = ROOT / "web/app/review/manifest.json"


def build():
    audit = json.loads(DATA.with_name("review-check.json").read_text())
    if (
        audit["source"]
        != hashlib.sha256(
            DATA.read_bytes().replace(b"\r\n", b"\n")
            + DATA.with_name("review.md").read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
    ):
        raise ValueError(
            "Recheck references against the selected database after benchmark edits"
        )
    sections = dict(
        re.findall(
            r"^## (q\d+) · (.*?)(?=^## |\Z)",
            DATA.with_name("review.md").read_text(encoding="utf8"),
            re.MULTILINE | re.DOTALL,
        )
    )
    rules = yaml.safe_load((ROOT / "api/app/definitions.yaml").read_text())
    packs = {"dev": [], "test": []}
    for case in map(json.loads, DATA.read_text(encoding="utf8").splitlines()):
        key = case["id"]
        section = sections.pop(key)
        if not section.startswith(
            f"{case['split']} · {case['type']}\n\n{case['question']}\n"
        ):
            raise ValueError(f"Review text mismatch for {key}")
        sql = case.get("gold_sql")
        results = []
        if sql:
            block = re.search(
                r"```sql\n(.*?)\n```\s*```json\n(.*?)\n```", section, re.DOTALL
            )
            if (
                not block
                or sqlglot.parse_one(sql, read="postgres").sql(
                    dialect="postgres", pretty=True
                )
                != block[1]
            ):
                raise ValueError(f"SQL mismatch for {key}")
            results = json.loads(block[2])
            sql = block[1]
        packs[case["split"]].append(
            {
                **case,
                # Version 1 packs predate approval. Preserve their exact bytes for Restore.
                "verified_by_human": False,
                "local_differs": key in audit["local_differences"],
                "gold_sql": sql,
                "expected": results,
            }
        )
    if sections:
        raise ValueError("Unexpected review cases")
    return {
        split: json.dumps(
            {
                "version": 1,
                "snapshot": audit["snapshot"],
                "split": split,
                "rules": rules,
                "cases": cases,
            },
            ensure_ascii=False,
            indent=2,
        ).encode()
        for split, cases in packs.items()
    }


def manifest(packs):
    return {
        split: hashlib.sha256(payload).hexdigest() for split, payload in packs.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    dest = args.directory.resolve()
    if dest.is_relative_to(ROOT):
        parser.error("Choose a private directory outside this repository")
    packs = build()
    dest.mkdir(parents=True, exist_ok=True)
    for split, payload in packs.items():
        path = dest / f"review-{split}.json"
        path.write_bytes(payload)
        print(split, len(json.loads(payload)["cases"]), path)
    MANIFEST.write_text(json.dumps(manifest(packs), indent=2) + "\n")
