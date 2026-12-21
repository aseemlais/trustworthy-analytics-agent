"""Reconcile private first attempts and retries without replacing scored failures."""

import argparse
import hashlib
import json
from pathlib import Path

import evaluate
from publish_evals import FIELDS, TARGET
from recover import RETRYABLE, targets


def resolve(first, state, cases):
    source = hashlib.sha256(json.dumps(first, sort_keys=True).encode()).hexdigest()
    if state["source"] != source or state["model"] != first["model"]:
        raise ValueError("Recovery belongs to another run")
    pending = {c["id"]: c for c in targets(first, cases)}
    completed = {}
    for row in state["attempts"]:
        key = row["id"]
        if (
            key not in pending
            or row["model"] not in (None, first["model"])
            or any(row[k] != pending[key][k] for k in ("split", "type"))
        ):
            raise ValueError("Unexpected retry")
        if row["status"] not in RETRYABLE:
            completed[key] = row
            del pending[key]
    if pending or state["remaining"] != 0:
        raise ValueError("Recovery incomplete")
    return [completed.get(r["id"], r) for r in first["results"]]


def main(folder):
    def read(name):
        return json.loads((folder / name).read_text(encoding="utf8"))

    first = read("baseline-live-all-200.json")
    state = read("baseline-recovery-200.json")
    rules = read("baseline-rules-all-200.json")
    cases = evaluate.approved_cases()
    resolved = resolve(first, state, cases)
    if (
        rules["benchmark_sha256"] != evaluate.APPROVED_SHA
        or rules["mode"] != "rules"
        or len(rules["results"]) != len(cases)
    ):
        raise ValueError("Wrong rules report")
    report = {
        **first,
        "results": resolved,
        "overall": evaluate.summary(resolved),
        "selection": "First available result per case",
    }
    for field in ("split", "type"):
        report[field] = {
            key: evaluate.summary([r for r in resolved if r[field] == key])
            for key in sorted({r[field] for r in resolved})
        }
    groups = {
        "first": first["results"],
        "resolved": resolved,
        "rules": rules["results"],
    }
    public = {}
    for name, rows in groups.items():
        for row, c in zip(rows, cases, strict=True):
            if (
                any(row[k] != c[k] for k in ("id", "split", "type"))
                or row["status"]
                not in {
                    "ok",
                    "unsafe",
                    "ambiguous",
                    "out_of_scope",
                    "error",
                    "timeout",
                    "unavailable",
                }
                or type(row["passed"]) is not bool
                or any(
                    type(row[k]) is not int or row[k] < 0
                    for k in ("tokens", "latency_ms")
                )
            ):
                raise ValueError("Invalid row")
        public[name] = [{k: r[k] for k in FIELDS} for r in rows]
        print(name, evaluate.summary(rows))
    print(
        "All recorded attempts", evaluate.summary(first["results"] + state["attempts"])
    )
    TARGET.with_name("task18.json").write_text(json.dumps(public, indent=2) + "\n")
    (folder / "resolved-live-200.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    main(parser.parse_args().folder)
