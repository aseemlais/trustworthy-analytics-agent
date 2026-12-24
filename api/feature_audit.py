# /// script
# requires-python = ">=3.11,<3.12"
# dependencies = ["numpy==2.2.6","scikit-learn==1.7.2","imbalanced-learn==0.14.0"]
# ///
"""Recheck coverage and compare candidate predictors on frozen development folds."""

import json
import sys
from pathlib import Path

from app import routing_features as v1
from app import routing_features_v2 as v2
from imbalance_probe import probe
from routing_eda import folds, records


def coverage(columns, vectors):
    return {
        k: sum(v > 0 for v in col)
        for k, col in zip(columns, zip(*vectors, strict=True), strict=True)
    }


def audit(data, cases):
    old = records(data, cases)
    dev = {c["id"]: c["question"] for c in cases if c["split"] == "dev"}
    ids = data["features"]["ids"]
    report = {}
    for name, keys in [
        ("development", list(dev)),
        ("paired", ids),
        ("local", [k for k, v in data["excluded"].items() if v == "local"]),
        ("interrupted", [k for k, v in data["excluded"].items() if v == "interrupted"]),
    ]:
        if keys:
            report[name] = {
                "size": len(keys),
                "v1": coverage(v1.COLUMNS, [v1.extract(dev[k]).vector() for k in keys]),
                "v2": coverage(
                    v2.COLUMNS, [v2.candidate(dev[k]).vector() for k in keys]
                ),
            }
    new = [
        (v2.candidate(dev[k]).vector(), *r[1:]) for k, r in zip(ids, old, strict=True)
    ]
    for name in ("topic", "vector"):
        parts = folds(old, name == "topic")
        # Retain the original partitions unless a new collision crosses folds.
        owners = {}
        for n, p in enumerate(parts):
            for i in p:
                if owners.setdefault(new[i][0], n) != n:
                    raise ValueError("New feature collision across validation folds")
        report[name] = {
            k: [probe(rows, parts, m) for m in ("Unweighted", "Weighted")]
            for k, rows in (("v1", old), ("v2", new))
        }
    report["features"] = {
        "version": v2.VERSION,
        "columns": v2.COLUMNS,
        "ids": ids,
        "rows": [r[0] for r in new],
    }
    return report


if __name__ == "__main__":
    from imbalance_probe import load_inputs

    print(
        json.dumps(audit(*load_inputs(Path(sys.argv[1]), Path(sys.argv[2]))), indent=2)
    )
