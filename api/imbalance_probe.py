# /// script
# requires-python = ">=3.11,<3.12"
# dependencies = ["numpy==2.2.6","scikit-learn==1.7.2","imbalanced-learn==0.14.0"]
# ///
"""Offline sensitivity check. Run with uv run --script imbalance_probe.py."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from imblearn.over_sampling import SMOTE, SMOTENC, RandomOverSampler
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from app.router import Rules
from app.routing_features import Features
from routing_eda import COLUMNS, TARGET, folds, overview, records


def probe(rows, parts, method):
    x = np.array([r[0] for r in rows], dtype=float)
    y = np.array([TARGET[r[3]] for r in rows], dtype=float)
    pred = np.full(len(rows), -1)
    violations = generated = 0
    for val in parts:
        if method == "Rules":
            pred[val] = [
                Rules().decide(Features(*rows[i][0])).tier == "strong" for i in val
            ]
            continue
        train = np.setdiff1d(np.where(np.isfinite(y))[0], val)
        a, b = x[train].copy(), y[train]
        test = x[val].copy()
        scale = StandardScaler()
        a[:, :3] = scale.fit_transform(a[:, :3])
        test[:, :3] = scale.transform(test[:, :3])
        samplers = {
            "Random copies": RandomOverSampler(random_state=42),
            "SMOTE": SMOTE(k_neighbors=2, random_state=42),
            "SMOTENC": SMOTENC(
                categorical_features=list(range(3, len(COLUMNS))),
                k_neighbors=2,
                random_state=42,
            ),
        }
        if method in samplers:
            a, b = samplers[method].fit_resample(a, b)
            new = a[len(train) :, 3:]
            generated += len(new)
            violations += int(np.any((new != 0) & (new != 1), axis=1).sum())
        model = LogisticRegression(
            class_weight="balanced" if method == "Weighted" else None, max_iter=1000
        )
        pred[val] = model.fit(a, b).predict(test)
    assert set(pred) <= {0, 1}
    return {
        "method": method,
        "caught": int(sum((pred == 1) & (y == 1))),
        "extra": int(sum((pred == 1) & (y == 0))),
        "strong": int(pred.sum()),
        "passed": sum(
            int(
                o == "both"
                or (o == "fast_only" and p == 0)
                or (o == "strong_only" and p == 1)
            )
            for p, (*_, o) in zip(pred, rows, strict=True)
        ),
        "generated": generated,
        "fractional_flags": violations,
    }


def analyze(rows):
    result = overview(rows)
    x = np.array([r[0] for r in rows])
    y = np.array([TARGET[r[3]] for r in rows], dtype=float)
    mask = np.isfinite(y)
    with np.errstate(invalid="ignore", divide="ignore"):
        corr = np.corrcoef(np.column_stack((x[mask], y[mask])), rowvar=False)
    result["correlation"] = [
        [round(float(v), 3) if np.isfinite(v) else None for v in row] for row in corr
    ]
    result["features"] = {
        name: [
            float(col.min()),
            float(np.median(col)),
            float(col.max()),
            int(sum(col > 0)),
            int(sum((col > 0) & (y == 1))),
        ]
        for name, col in zip(COLUMNS, x.T, strict=True)
    }
    for key in ("topic", "vector"):
        parts = folds(rows, key == "topic")
        result[key] = {
            "validation": parts,
            "positive_counts": [int(sum(y[p] == 1)) for p in parts],
            "methods": [
                probe(rows, parts, m)
                for m in (
                    "Rules",
                    "Unweighted",
                    "Weighted",
                    "Random copies",
                    "SMOTE",
                    "SMOTENC",
                )
            ],
        }
    return result


def load_inputs(dataset, pack):
    data = json.loads(dataset.read_bytes())
    raw = pack.read_bytes().replace(b"\r\n", b"\n")
    if (
        hashlib.sha256(raw).hexdigest()
        != "e60e1296ac742dd0705b7c6ebca2d2a9a0a5997748b682518147c6a8ea13e60b"
        or data["benchmark"]
        != "1f06838cffb8d406d742d684da4b612def8b176c117661895b8b0d24c76508e3"
    ):
        raise ValueError("Wrong development pack or benchmark")
    return data, list(map(json.loads, raw.splitlines()))


if __name__ == "__main__":
    print(
        json.dumps(
            analyze(records(*load_inputs(Path(sys.argv[1]), Path(sys.argv[2])))),
            indent=2,
            allow_nan=False,
        )
    )
