"""Tune on training groups only, then replay frozen choices on saved attempts."""

import csv
import hashlib
import json
import sys
from pathlib import Path

from router_study import Rules, candidate, extract, load, passes


def select(grid):
    return max(grid, key=lambda row: (row["passed"], -row["strong"], row["start"]))


def fit(x, codes, indices, start):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    train = [i for i in indices if codes[i] != "N"]
    return make_pipeline(
        StandardScaler(), LogisticRegression(class_weight="balanced")
    ).fit(x[train, start:], [int(codes[i] == "S") for i in train])


def tune(rows):
    import numpy as np
    from sklearn.model_selection import GroupKFold

    _, groups, codes, vectors, _ = zip(*rows, strict=True)
    x = np.array(vectors)
    grid = []
    # Compare all signals with just the binary flags, dropping the three counts.
    for start in (0, 3):
        scores = np.full(len(rows), np.nan)
        for train, test in GroupKFold(5).split(x, groups=groups):
            scores[test] = fit(x, codes, train, start).predict_proba(x[test, start:])[
                :, 1
            ]
        if not np.isfinite(scores).all():
            raise ValueError("Incomplete validation")
        for step in range(1, 20):
            choices = scores >= step / 20
            grid.append(
                {
                    "start": start,
                    "threshold": step / 20,
                    "passed": sum(
                        int(passes(c, s)) for c, s in zip(codes, choices, strict=True)
                    ),
                    "strong": int(choices.sum()),
                }
            )
    best = select(grid)
    return grid, best, fit(x, codes, range(len(rows)), best["start"])


def attempts(report, digest, cases, model):
    if (
        report["benchmark_sha256"] != digest
        or report["model"] != model
        or not report["complete"]
    ):
        raise ValueError("Incompatible report")
    by_id = {}
    for a in report["attempts"]:
        key = a["id"]
        history = by_id.setdefault(key, [])
        if (
            a["attempt"] != len(history) + 1
            or a["split"] != cases[key]["split"]
            or a["model"] not in (None, model)
            or type(a["passed"]) is not bool
        ):
            raise ValueError("Invalid attempt")
        history.append(a)
    if by_id.keys() != cases.keys():
        raise ValueError("Incomplete coverage")
    return by_id


def replay(path, files, best, model):
    raw = path.read_bytes()
    cases = {c["id"]: c for c in map(json.loads, raw.splitlines())}
    if len(cases) != 200 or len(raw.splitlines()) != 200:
        raise ValueError("Expected 200 unique cases")
    reports = [
        attempts(
            json.loads(file.read_text()), hashlib.sha256(raw).hexdigest(), cases, name
        )
        for file, name in zip(
            files, ("openai/gpt-oss-20b", "openai/gpt-oss-120b"), strict=True
        )
    ]
    summary = {}
    choices = []
    for key, c in cases.items():
        q = c["question"]
        score = float(
            model.predict_proba([candidate(q).vector()[best["start"] :]])[0, 1]
        )
        policies = {
            "fast": False,
            "strong": True,
            "rules": Rules().decide(extract(q)).tier == "strong",
            "tuned": score >= best["threshold"],
        }
        for stage, index in (("first", 0), ("latest", -1)):
            pair = [report[key][index] for report in reports]
            local = pair[0]["model"] is None
            if local != (pair[1]["model"] is None) or (
                local and pair[0]["passed"] != pair[1]["passed"]
            ):
                raise ValueError("Local mismatch")
            choices.append(
                [
                    key,
                    stage,
                    c["split"],
                    "local" if local else "strong" if policies["tuned"] else "fast",
                    *[int(a["passed"]) for a in pair],
                ]
            )
            for name, strong in policies.items():
                a = pair[int(strong and not local)]
                for split in ("all", c["split"]):
                    stats = (
                        summary.setdefault(stage, {})
                        .setdefault(split, {})
                        .setdefault(
                            name,
                            {
                                "passed": 0,
                                "total": 0,
                                "strong": 0,
                                "local": 0,
                                "tokens": 0,
                            },
                        )
                    )
                    stats["passed"] += a["passed"]
                    stats["total"] += 1
                    stats["local"] += local
                    stats["strong"] += strong and not local
                    stats["tokens"] += a["tokens"]
    return summary, choices


if __name__ == "__main__":
    audit, pack, benchmark, fast, strong, out = map(Path, sys.argv[1:])
    with audit.open() as f:
        rows = load(csv.DictReader(f), json.loads(pack.read_text()))
    grid, best, model = tune(rows)
    summary, choices = replay(benchmark, [fast, strong], best, model)
    out.mkdir(exist_ok=True)
    (out / "results.json").write_text(
        json.dumps(
            {
                "selected": best,
                "training_size": len(rows),
                "grid": grid,
                "benchmark": summary,
            },
            indent=2,
        )
    )
    with (out / "choices.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "stage", "split", "route", "fast_pass", "strong_pass"])
        writer.writerows(choices)
    print(best, summary)
