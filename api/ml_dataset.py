"""Build a private historical routing dataset without calling providers."""

import argparse
import json
from collections import Counter
from pathlib import Path

import batch
import evaluate
from app.router import Rules
from route_replay import outcomes, replay
from routing_dataset import matrix


def build(cases, fast, strong, routed):
    dev = sorted((c for c in cases if c["split"] == "dev"), key=lambda c: c["id"])
    # Reuse the paired replay's digest, model, attempt and summary checks.
    replay(dev, fast, strong, Rules())
    small, large = (outcomes(report, dev)["first"] for report in (fast, strong))
    config = routed["config"]
    if (
        config["benchmark"] != evaluate.APPROVED_SHA
        or config["version"] not in (1, 2)
        or any(
            config["models"][k] != r["model"]
            for k, r in (("fast", fast), ("strong", strong))
        )
    ):
        raise ValueError("Incompatible routing report")
    local = {}
    for row in routed["results"]:
        key = row["id"]
        tier = row["path"][0]["tier"]
        if (
            key in local
            or row["split"] != "dev"
            or tier not in ("local", "fast", "strong")
            or (tier == "local") == bool(row["requests"])
        ):
            raise ValueError("Invalid route or duplicate")
        local[key] = tier == "local"
    if local.keys() != small.keys():
        raise ValueError("Unmatched development IDs")
    selected, labels, excluded = [], [], {}
    for case in dev:
        key = case["id"]
        pair = small[key], large[key]
        if local[key]:
            excluded[key] = "local"
        elif any(r["model"] is None for r in pair):
            excluded[key] = "missing_pair"
        elif any(r["status"] in batch.INTERRUPTED for r in pair):
            excluded[key] = "interrupted"
        else:
            if any(type(r["passed"]) is not bool for r in pair):
                raise ValueError("Invalid outcome")
            a, b = (r["passed"] for r in pair)
            selected.append(case)
            labels.append(
                "both"
                if a and b
                else "fast_only"
                if a
                else "strong_only"
                if b
                else "neither"
            )
    features = matrix(selected)
    groups = {}
    # Keep identical predictors together when splitting, even across IDs.
    group_ids = [groups.setdefault(tuple(row), len(groups)) for row in features["rows"]]
    return {
        "benchmark": evaluate.APPROVED_SHA,
        "batch_version": fast["version"],
        "routing_version": config["version"],
        "models": [fast["model"], strong["model"]],
        "stage": "first",
        "features": features,
        "groups": group_ids,
        "outcomes": labels,
        "strong_only": [
            int(label == "strong_only") if label != "neither" else None
            for label in labels
        ],
        "excluded": excluded,
        "summary": {
            "development": len(dev),
            "paired": len(labels),
            "groups": len(groups),
            "excluded": dict(Counter(excluded.values())),
            "outcomes": dict(Counter(labels)),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("fast", "strong", "routed"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    dataset = build(
        evaluate.approved_cases(),
        *(json.loads(p.read_bytes()) for p in (args.fast, args.strong, args.routed)),
    )
    print(json.dumps(dataset, indent=2))
