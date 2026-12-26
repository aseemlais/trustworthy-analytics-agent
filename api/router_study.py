"""Offline paired replay. ML libraries are isolated from API dependencies."""

import csv
import json
import sys
from pathlib import Path

from app.router import Rules
from app.routing_features import extract
from app.routing_features_v2 import COLUMNS, candidate


def load(audit, pack):
    cases = {c["id"]: c for c in pack}
    seen = {}
    ids = set()
    rows = []
    for row in audit:
        key = row["id"]
        c = cases[key]
        code = row["code"]
        if (
            key in ids
            or c["split"] != "training"
            or code not in set("BFSNbfsn-")
            or c["eligible"] != (code != "-")
        ):
            raise ValueError("Invalid training record")
        ids.add(key)
        if code not in "BFSN":
            continue
        v = candidate(c["question"]).vector()
        if v != tuple(int(row[k]) for k in COLUMNS):
            raise ValueError("Feature drift")
        group = row["group"]
        for token in (v, c["family"]):
            if not group or seen.setdefault(token, group) != group:
                raise ValueError("Group leakage")
        rows.append(
            (
                key,
                group,
                code,
                v,
                Rules().decide(extract(c["question"])).tier == "strong",
            )
        )
    if ids != set(cases) or len(ids) != len(pack):
        raise ValueError("Incomplete pack")
    return rows


def passes(code, strong):
    return code == "B" or code == ("S" if strong else "F")


def run(rows, out):
    import numpy as np
    from imblearn.over_sampling import SMOTENC
    from imblearn.pipeline import make_pipeline
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import GroupKFold
    from sklearn.preprocessing import StandardScaler
    from xgboost import XGBClassifier

    ids, groups, codes, vectors, rules = zip(*rows, strict=True)
    X = np.array(vectors, dtype=float)
    y = np.array([int(c == "S") for c in codes])
    n = len(rows)
    routes = {
        "fast": np.zeros(n, int),
        "strong": np.ones(n, int),
        "rules": np.array(rules, int),
    }
    folds = np.zeros(n, int)
    importance = np.zeros(len(COLUMNS))
    rng = np.random.default_rng(213)
    for fold, (train, test) in enumerate(GroupKFold(5).split(X, groups=groups), 1):
        folds[test] = fold
        # Neither-pass pairs have no winning label but count in policy evaluation.
        train = train[np.array(codes)[train] != "N"]
        models = {
            "logistic": make_pipeline(StandardScaler(), LogisticRegression()),
            "balanced": make_pipeline(
                StandardScaler(), LogisticRegression(class_weight="balanced")
            ),
            "smotenc": make_pipeline(
                StandardScaler(),
                SMOTENC(
                    categorical_features=list(range(3, X.shape[1])), random_state=213
                ),
                LogisticRegression(),
            ),
            "forest": RandomForestClassifier(
                n_estimators=200, min_samples_leaf=3, random_state=213
            ),
            "xgboost": XGBClassifier(
                n_estimators=80,
                max_depth=3,
                learning_rate=0.08,
                n_jobs=1,
                random_state=213,
            ),
        }
        for name, model in models.items():
            model.fit(X[train], y[train])
            routes.setdefault(name, np.full(n, -1))[test] = model.predict(X[test])

        # Measure sensitivity of balanced logistic replay passes to held-out feature shuffling.
        def score(data, estimator=models["balanced"], indices=test):
            return sum(
                passes(codes[i], p)
                for i, p in zip(indices, estimator.predict(data), strict=True)
            )

        base = score(X[test])
        for j in range(len(COLUMNS)):
            batch = np.tile(X[test], (10, 1))
            for chunk in np.split(batch, 10):
                rng.shuffle(chunk[:, j])
            predictions = models["balanced"].predict(batch)
            importance[j] += (
                base
                - sum(
                    passes(codes[i], p)
                    for i, p in zip(np.tile(test, 10), predictions, strict=True)
                )
                / 10
            )
    summary = {}
    for name, p in routes.items():
        if not np.isin(p, [0, 1]).all():
            raise ValueError("Missing prediction")
        ok = np.array([passes(c, s) for c, s in zip(codes, p, strict=True)])
        summary[name] = {
            "passed": int(ok.sum()),
            "total": n,
            "strong": int(p.sum()),
            "by_fold": [int(ok[folds == f].sum()) for f in range(1, 6)],
        }
    out.mkdir(exist_ok=True)
    with (out / "routes.csv").open("w", newline="") as file:
        w = csv.writer(file)
        w.writerow(["id", "group", "code", "fold", *routes])
        w.writerows(zip(ids, groups, codes, folds, *routes.values(), strict=True))
    (out / "results.json").write_text(
        json.dumps(
            {
                "policies": summary,
                "balanced_pass_drop": dict(
                    zip(COLUMNS, importance.tolist(), strict=True)
                ),
            },
            indent=2,
        )
    )
    print(summary)


if __name__ == "__main__":
    audit, pack, out = map(Path, sys.argv[1:])
    with audit.open() as f:
        run(load(csv.DictReader(f), json.loads(pack.read_text())), out)
